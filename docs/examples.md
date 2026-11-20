# Request examples

[English README](../README.md) · [简体中文](../README.zh-CN.md) · [繁體中文](../README.zh-TW.md) · [日本語](../README.ja.md)

These examples cover every supported input category and question type. Use the full model ID `gemini-decision-adapter/gemini-decision-1` when calling Magpie. This is a decision model: it returns probabilities, choices and scores, not chat replies or generated media.

## Endpoints and preparation

Install and sign in following the [README](../README.md). Examples target a local Magpie gateway, normally `http://127.0.0.1:3425`.

| Local endpoint | Text | Image, audio, video, PDF |
| --- | --- | --- |
| `POST /v1/systemone` | Supported | Supported through `images` / `media` |
| `POST /v1/decisions` | Supported | Rejected by the conversion layer in Magpie 0.1.4587 |
| `POST /v1beta/decisions` | Not registered | Not registered |

The upstream defaults to Google's `https://generativelanguage.googleapis.com/v1beta/decisions`. This does **not** register the same path locally. View the gateway's API list using `GET /` and its `apis` field; `GET /apis` returns 404 in the tested host version.

### Configure a relay

For a Gemini Decisions relay that uses Bearer authentication, open **Plugins → Installed → Options**. Replace the example URL with your relay's full HTTPS Decisions endpoint and save these options.

```json
{
  "endpoint": "https://relay.example.com/v1beta/decisions",
  "authMode": "bearer"
}
```

- The **upstream API key** authenticates Magpie to the relay. Run `plugin login gemini-decision-adapter` with the Magpie CLI and enter the key issued by the relay at the prompt. The plugin sends the stored key to the relay as `Authorization: Bearer …`.
- **`MAGPIE_API_KEY`** authenticates the caller to the local Magpie gateway. If the gateway requires authentication, set this environment variable to the gateway's own key. The caller sends it to the gateway as `Authorization: Bearer …`.

### Prepare and send a request

Each JSON block below is a complete request unless labelled as a response. Save a request as `request.template.json` in the repository root. `<BASE64:...>` placeholders are instructions for the following helper, not valid media bytes. The included [fixtures](../test/fixtures/media/manifest.json) contain only synthetic data.

From the repository root, replace placeholders with file bytes without putting large Base64 payloads in command arguments. This also works for requests with no placeholders:

```sh
python3 - request.template.json request.json <<'PY'
import base64
import json
from pathlib import Path
import re
import sys

pattern = re.compile(r"<BASE64:([^>]+)>")
def expand(value):
    if isinstance(value, str):
        return pattern.sub(lambda m: base64.b64encode(Path(m[1]).read_bytes()).decode("ascii"), value)
    if isinstance(value, list):
        return [expand(item) for item in value]
    if isinstance(value, dict):
        return {key: expand(item) for key, item in value.items()}
    return value

payload = expand(json.loads(Path(sys.argv[1]).read_text()))
Path(sys.argv[2]).write_text(json.dumps(payload, ensure_ascii=False) + "\n")
PY
```

For a gateway that does not require a local API key:

```sh
curl --fail-with-body --silent --show-error \
  "${MAGPIE_URL:-http://127.0.0.1:3425}/v1/systemone" \
  -H 'Content-Type: application/json' \
  --data-binary @request.json
```

For a gateway requiring authentication, this alternative reads `MAGPIE_API_KEY` from the environment without putting its value in command arguments.

```sh
python3 - /v1/systemone <<'PY'
import os
from pathlib import Path
import sys
import urllib.request

headers = {"Content-Type": "application/json"}
if os.environ.get("MAGPIE_API_KEY"):
    headers["Authorization"] = "Bearer " + os.environ["MAGPIE_API_KEY"]
url = os.environ.get("MAGPIE_URL", "http://127.0.0.1:3425").rstrip("/") + sys.argv[1]
request = urllib.request.Request(url, data=Path("request.json").read_bytes(), headers=headers)
with urllib.request.urlopen(request, timeout=90) as response:
    print(response.read().decode())
PY
```

For the OpenAI example at the end, change the URL/path in either sender to `/v1/decisions`.

## 1. Text and all three System One question types

```json
{
  "model": "gemini-decision-adapter/gemini-decision-1",
  "state": "Order A100 is cancelled and the refund has arrived.",
  "questions": {
    "cancelled": {"type": "noul", "instructions": "Has the order been cancelled?"},
    "status": {
      "type": "choice",
      "instructions": "Choose the current order status.",
      "criteria": {"pending": "Still processing", "cancelled": "Cancelled", "other": null}
    },
    "refund": {
      "type": "score",
      "instructions": "Assess refund progress.",
      "criteria": ["Not requested", "Processing", "Received"]
    }
  }
}
```

| Type | Criteria | Result |
| --- | --- | --- |
| `noul` | Not required | `noul`: affirmative probability, from 0 to 1 |
| `choice` | Object mapping option keys to descriptions; `null` becomes an empty description | `choice`: one of the supplied keys |
| `score` | Ordered array of descriptions | `score`: value from 0 to `criteria.length - 1`, possibly fractional |

`noul` is the affirmative probability, not `confidence`. Any returned confidence, probabilities and legend are preserved. System One answer names remain object keys.

Illustrative response only; probabilities and token counts vary:

```json
{
  "model": "gemini-decision-1",
  "answers": {
    "cancelled": {"type": "noul", "noul": 0.96},
    "status": {"type": "choice", "choice": "cancelled"},
    "refund": {"type": "score", "score": 1.98}
  },
  "usage": {"input_tokens": 240, "output_tokens": 0}
}
```

## 2. Structured state: object and array

The complete object or array is serialized into JSON text, preserving history and context. Fields named `type`, `data`, or `media` inside `state` remain business data; they do not become attachments.

Object state:

```json
{
  "model": "gemini-decision-adapter/gemini-decision-1",
  "state": {
    "history": [{"role": "user", "content": "Please cancel order A100 and refund it."}],
    "message": "Order A100 was cancelled; the refund arrived today.",
    "context": {"order_id": "A100", "type": "support_ticket"}
  },
  "questions": {
    "resolved": {"type": "noul", "instructions": "Were both requests in the history completed?"}
  }
}
```

Array state:

```json
{
  "model": "gemini-decision-adapter/gemini-decision-1",
  "state": [
    {"event": "refund_requested", "order_id": "A100"},
    {"event": "refund_received", "order_id": "A100"}
  ],
  "questions": {
    "received": {"type": "noul", "instructions": "Do the events show that the refund was received?"}
  }
}
```

## 3. Explicit text blocks

The `media` array can contain text blocks, including text between attachments. `state` is required; use `""` for blocks only. Empty state does not create an extra upstream text block.

```json
{
  "model": "gemini-decision-adapter/gemini-decision-1",
  "state": "",
  "media": [
    {"type": "text", "text": "The customer asked to cancel the order."},
    {"type": "text", "text": "The cancellation has now completed."}
  ],
  "questions": {
    "cancelled": {"type": "noul", "instructions": "Has the cancellation completed?"}
  }
}
```

## 4. Image: inline Base64

The fixture is a blue circle on white. `media[].data` uses plain Base64 bytes, without a `data:` prefix.

```json
{
  "model": "gemini-decision-adapter/gemini-decision-1",
  "state": "Inspect the colored shape, ignoring the background.",
  "media": [
    {"type": "image", "mime_type": "image/png", "data": "<BASE64:test/fixtures/media/image-blue.png>", "resolution": "low"}
  ],
  "questions": {
    "circle": {"type": "noul", "instructions": "Is the shape a circle?"},
    "color": {"type": "choice", "instructions": "What color is the shape?", "criteria": {"blue": "Blue", "red": "Red", "green": "Green"}}
  }
}
```

## 5. Image: System One `images` shorthand

Unlike `media[].data`, this shorthand uses a complete data URL:

```json
{
  "model": "gemini-decision-adapter/gemini-decision-1",
  "state": "Inspect the picture.",
  "images": ["data:image/png;base64,<BASE64:test/fixtures/media/image-blue.png>"],
  "questions": {
    "blue_circle": {"type": "noul", "instructions": "Does the picture show a blue circle?"}
  }
}
```

A remote image also works with `images: ["https://media.example.com/shape.png"]`. Replace this placeholder with a real resource accessible to the upstream. The shorthand has no MIME field; the upstream determines it from the resource. Use `media` for an explicit MIME type.

## 6. Audio: inline Base64

This synthetic WAV says: “The order is cancelled and the refund has arrived.”

```json
{
  "model": "gemini-decision-adapter/gemini-decision-1",
  "state": "",
  "media": [
    {"type": "audio", "mime_type": "audio/wav", "data": "<BASE64:test/fixtures/media/audio-cancelled.wav>"}
  ],
  "questions": {
    "cancelled": {"type": "noul", "instructions": "Does the speaker say the order is cancelled?"},
    "refund": {"type": "score", "instructions": "What refund stage does the speaker describe?", "criteria": ["No refund requested", "Refund processing", "Refund has arrived"]}
  }
}
```

## 7. Video: inline Base64

The four-second MP4 shows red, then blue. It has no audio.

```json
{
  "model": "gemini-decision-adapter/gemini-decision-1",
  "state": "Assess the chronological sequence in the clip.",
  "media": [
    {"type": "video", "mime_type": "video/mp4", "data": "<BASE64:test/fixtures/media/video-red-blue.mp4>", "resolution": "low"}
  ],
  "questions": {
    "order": {"type": "choice", "instructions": "In which order do the screen colors appear?", "criteria": {"red_then_blue": "Red then blue", "blue_then_red": "Blue then red", "other": "Another sequence"}},
    "changes": {"type": "score", "instructions": "How many times does the screen color change?", "criteria": ["No change", "Exactly one change", "Two or more changes"]}
  }
}
```

## 8. PDF: inline Base64

PDF uses `type: "document"`, not `type: "pdf"`. The synthetic invoice describes cloud hosting, a purchase order and USD 83.00 due.

```json
{
  "model": "gemini-decision-adapter/gemini-decision-1",
  "state": "Read the invoice.",
  "media": [
    {"type": "document", "mime_type": "application/pdf", "data": "<BASE64:test/fixtures/media/pdf-cloud.pdf>"}
  ],
  "questions": {
    "po": {"type": "noul", "instructions": "Does the invoice include a purchase order number?"},
    "category": {"type": "choice", "instructions": "Choose the expense category.", "criteria": {"cloud": "Cloud hosting or storage", "travel": "Airfare or hotels", "other": "Another expense"}},
    "amount": {"type": "score", "instructions": "Which range contains the total due in USD?", "criteria": ["Less than 50", "At least 50 but less than 100", "At least 100"]}
  }
}
```

## 9. HTTPS URIs: all four media types

For any media type, replace `data` with `uri` and retain `type` / `mime_type`. Specify exactly one of `data` and `uri`. HTTPS URLs, signed HTTPS URLs and HTTPS URIs from Google Files API are forwarded. They must be accessible to the configured upstream. The plugin does not fetch resources, read local files, upload files or supply resource credentials.

Replace all four placeholder URLs below before sending. Remote URI conversion is unit-tested; per-type remote URI calls were not part of the recorded live verification.

```json
{
  "model": "gemini-decision-adapter/gemini-decision-1",
  "state": "Consider the attachments.",
  "media": [
    {"type": "image", "mime_type": "image/png", "uri": "https://media.example.com/shape.png"},
    {"type": "audio", "mime_type": "audio/wav", "uri": "https://media.example.com/recording.wav"},
    {"type": "video", "mime_type": "video/mp4", "uri": "https://media.example.com/clip.mp4", "resolution": "low"},
    {"type": "document", "mime_type": "application/pdf", "uri": "https://media.example.com/invoice.pdf"}
  ],
  "questions": {
    "invoice_is_cloud": {"type": "noul", "instructions": "Does the invoice describe cloud hosting or storage?"}
  }
}
```

## 10. Mixed image, audio, video and PDF

Input order is the complete `state` text, then `images`, then `media` in array order. This example uses the same four fixtures as the live mixed-media case: blue image, active-order audio, red-to-blue video and travel invoice.

```json
{
  "model": "gemini-decision-adapter/gemini-decision-1",
  "state": "Answer each question from the relevant attachment.",
  "media": [
    {"type": "image", "mime_type": "image/png", "data": "<BASE64:test/fixtures/media/image-blue.png>"},
    {"type": "text", "text": "The next attachment describes the order status."},
    {"type": "audio", "mime_type": "audio/wav", "data": "<BASE64:test/fixtures/media/audio-active.wav>"},
    {"type": "video", "mime_type": "video/mp4", "data": "<BASE64:test/fixtures/media/video-red-blue.mp4>"},
    {"type": "document", "mime_type": "application/pdf", "data": "<BASE64:test/fixtures/media/pdf-travel.pdf>"}
  ],
  "questions": {
    "image_color": {"type": "choice", "instructions": "What color is the shape in the image?", "criteria": {"blue": "Blue", "red": "Red"}},
    "audio_status": {"type": "choice", "instructions": "What order status does the speaker describe?", "criteria": {"active": "Active", "cancelled": "Cancelled"}},
    "video_order": {"type": "choice", "instructions": "What is the order of screen colors in the video?", "criteria": {"red_then_blue": "Red then blue", "blue_then_red": "Blue then red"}},
    "pdf_category": {"type": "choice", "instructions": "What expense does the invoice describe?", "criteria": {"cloud": "Cloud hosting or storage", "travel": "Airfare or hotels"}}
  }
}
```

## 11. OpenAI `/v1/decisions`: all three text question types

Send this request to **`/v1/decisions`**. Magpie converts `input` plus the question array into System One. OpenAI `predicate` maps to `noul`; choice uses `choices`, and score uses ordered `levels`.

```json
{
  "model": "gemini-decision-adapter/gemini-decision-1",
  "input": "Order A100 is cancelled and the refund has arrived.",
  "questions": [
    {
      "type": "score", "name": "refund", "instructions": "Assess refund progress.",
      "levels": [
        {"label": "not_started", "description": "Not requested"},
        {"label": "processing", "description": "Processing"},
        {"label": "received", "description": "Received"}
      ]
    },
    {"type": "predicate", "name": "cancelled", "instructions": "Has the order been cancelled?"},
    {
      "type": "choice", "name": "status", "instructions": "Choose the order status.",
      "choices": [
        {"value": "pending", "description": "Still processing"},
        {"value": "cancelled", "description": "Cancelled"},
        {"value": "other"}
      ]
    }
  ]
}
```

The response has an `answers` array in the same order: `refund`, `cancelled`, `status`. Predicate uses `probability`; choice uses `choice`; score uses `score`. Magpie performs this conversion. Media must use `/v1/systemone` with the tested host.

## Accepted MIME types and limits

These MIME strings are accepted by the adapter. Acceptance does not validate the file encoding or mean every format has been tested against every upstream. Use the file's true MIME type and a format supported by your upstream.

| Block type | Accepted `mime_type` values | Live-tested encoding |
| --- | --- | --- |
| `image` | `image/png`, `image/jpeg`, `image/webp`, `image/heic`, `image/heif`, `image/gif`, `image/bmp`, `image/tiff` | PNG |
| `audio` | `audio/wav`, `audio/mp3`, `audio/mpeg`, `audio/aiff`, `audio/aac`, `audio/ogg`, `audio/flac`, `audio/m4a`, `audio/opus`, `audio/webm`, `audio/l16`, `audio/alaw`, `audio/mulaw` | WAV |
| `video` | `video/mp4`, `video/mpeg`, `video/mov`, `video/avi`, `video/webm`, `video/wmv`, `video/x-flv`, `video/3gpp` | MP4 |
| `document` | `application/pdf` | PDF |

- `state` is required. Use `""` for media-only requests. Do not put OpenAI `input` in a System One request.
- `images` and `media` must be arrays; `null` is treated as an empty array for host compatibility. Top-level `audio`, `video` and `files` are not attachment aliases.
- `data` must be nonempty standard Base64 with padding where required, no whitespace and no data URL prefix. The helper produces this format.
- `uri` must be HTTPS, without embedded username/password or fragment. Queries are allowed for signed media URLs. Endpoint configuration has stricter rules and does not allow queries.
- `resolution` is optional for images and videos only, such as `"low"`. The upstream determines valid resolution values.
- Magpie 0.1.4587 limits the **entire System One JSON body to 16 MiB**. Base64 adds roughly one third; keep total raw inline attachments below about 12 MiB with room for JSON. Use upstream-accessible HTTPS URIs for larger media.
- Invalid media or question structure returns HTTP 400 before an upstream call. Missing/invalid selected credentials return 401. Upstream HTTP errors retain their status; network or malformed-response errors return 502. Raw upstream error bodies are not exposed.
- Usage maps upstream token counts to `input_tokens` and `output_tokens`; zero output tokens are valid. `input_tokens_by_modality` is preserved when supplied. Video and PDF tokens may be counted as image, audio or text.

## Reproduce the checks

Run from a source checkout. Unit tests use simulated upstream calls and synthetic keys, with no account or API usage:

```sh
npm test
```

These commands use the logged-in provider and make real model calls. Replace both chat target IDs with available models. The routing script creates a unique temporary group and removes only that group. Each output directory must be new.

```sh
export MAGPIE_CHAT_TARGETS='["YOUR_PROVIDER/chat-small","YOUR_PROVIDER/chat-large"]'
python3 scripts/validate_live.py --output artifacts/my-live-validation
python3 scripts/validate_media.py --output artifacts/my-media-validation
```

The media check has 10 cases: two contrasting fixtures per media type, one `images` shorthand case and one four-media case. It asserts 31 answers and checks tokens. See [VERIFICATION.md](../VERIFICATION.md) for sanitized results and remaining limits. Raw local reports in `artifacts/` are ignored by Git and excluded from the npm package because they can contain local metadata.
