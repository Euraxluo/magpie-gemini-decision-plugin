# Verification

This public summary contains results from synthetic tests only. Raw local reports are excluded from Git and the npm package because they can contain machine paths, account metadata, routing configuration and private service addresses.

## Recorded live verification

The integration run on **2026-11-20** used plugin **0.2.0**, Magpie **0.1.4587** and a configured Gemini Decisions-compatible upstream with Bearer authentication. It did not use Google official credentials.

| Check | Result |
| --- | --- |
| Node unit tests | 56 / 56 passed; simulated upstream and synthetic keys |
| System One text | HTTP 200; structured history retained; all three question types passed |
| OpenAI Decisions text | HTTP 200; score, predicate and choice answers retained request order |
| Routing classifier | Both synthetic intents reached their intended chat model without fallback; classifier usage recorded |
| Media integration | 10 / 10 cases passed; all 31 answers met the declared assertions |
| Media usage | 9,555 input tokens, 0 output tokens across the 10 cases |
| Final mixed-media recheck | HTTP 200 |
| Null `images` / `media` compatibility | HTTP 200 |
| Invalid MIME type | HTTP 400 before upstream invocation |

The fixtures and expected labels are reproducible from [the fixture manifest](test/fixtures/media/manifest.json). Observed input-token counts:

| Case | Synthetic content | Input tokens |
| --- | --- | ---: |
| Image A | Blue circle PNG | 1,290 |
| Image B | Red rectangle PNG | 1,290 |
| Audio A | Cancelled order; refund received | 301 |
| Audio B | Active order; no refund requested | 316 |
| Video A | Red then blue MP4 | 524 |
| Video B | Blue then red MP4 | 524 |
| PDF A | Cloud expense, purchase order, USD 83 | 835 |
| PDF B | Travel expense, no purchase order, USD 240 | 834 |
| Image shorthand | Blue circle using `images` | 1,290 |
| Four-media request | Image, audio, video and PDF | 2,351 |

The media assertions and probability thresholds are in [validate_media.py](scripts/validate_media.py). Results describe the recorded run; outputs and usage can vary later. The final source/documentation checks before publication are independent of these earlier live calls.

## Confirmed host boundaries

| Local endpoint | Text | Media |
| --- | --- | --- |
| `/v1/systemone` | Passed | Passed |
| `/v1/decisions` | Passed | Host conversion returned HTTP 400 |
| `/v1beta/decisions` | HTTP 404; not registered | Not registered |

The API list is the `apis` field of `GET /`; `GET /apis` returned HTTP 404. A provider plugin cannot add this missing native route through the tested host's provider hooks.

Temporary test groups were deleted and absence verified. Existing provider/settings/gateway configuration checksums were unchanged by the media run. The installed plugin remained enabled and signed in.

## Limits

- These are integration and routing checks, not a classification-accuracy benchmark.
- Official Google defaults and authentication headers are unit-tested; Google direct connectivity was not tested with official credentials.
- Inline PNG, WAV, MP4 and PDF were tested live. HTTPS URI conversion is unit-tested; remote resources for each type were not tested live.
- Other accepted MIME types, large-file limits, load behavior and real multi-account switching were not exercised live.
- Token counts were checked. The plugin has no configured prices, so displayed costs are not a billing statement.

## Reproduction

See [all request examples](docs/examples.md) for formats, fixtures and credentials guidance.

```sh
npm test
export MAGPIE_CHAT_TARGETS='["YOUR_PROVIDER/chat-small","YOUR_PROVIDER/chat-large"]'
python3 scripts/validate_live.py --output artifacts/my-live-validation
python3 scripts/validate_media.py --output artifacts/my-media-validation
```

Replace both chat targets with available models. Use a new output directory each time. Live checks consume model usage; CI runs offline unit and repository checks only. `MAGPIE_API_KEY`, when needed, authenticates the local gateway, not the upstream. Upstream keys stay in Magpie's managed login storage.
