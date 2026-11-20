#!/usr/bin/env python3
"""Validate synthetic media through the installed provider, without reading upstream keys."""
import argparse
import base64
import copy
import hashlib
import json
from pathlib import Path
import sys

from validate_live import ROOT, MODEL, PROVIDER, call, get, now, save, usage_since

FIXTURES = ROOT / "test" / "fixtures" / "media"


def noul(instructions):
    return {"type": "noul", "instructions": instructions}


def choice(instructions, criteria):
    return {"type": "choice", "instructions": instructions, "criteria": criteria}


def score(instructions, criteria):
    return {"type": "score", "instructions": instructions, "criteria": criteria}


def block(filename, kind, mime):
    return {"type": kind, "mime_type": mime, "data": base64.b64encode((FIXTURES / filename).read_bytes()).decode()}


def cases():
    result = []
    image_q = {"circle": noul("Is the colored shape a circle?"), "color": choice("What is the color of the shape, ignoring the background?", {"blue": "Blue", "red": "Red", "green": "Green"}), "blue_presence": score("How much of the colored shape is blue? Ignore the background.", ["None of the shape is blue", "Some but not all of the shape is blue", "The entire shape is blue"])}
    for name, color, circle in [("image-blue", "blue", True), ("image-red", "red", False)]:
        result.append((name, [(name + ".png", "image", "image/png")], image_q, {"circle": circle, "color": color, "blue_presence": (1.7, 2) if circle else (0, 0.3)}))
    audio_q = {"cancelled": noul("Does the speaker say the order is cancelled?"), "status": choice("What order status does the speaker describe?", {"cancelled": "Cancelled", "active": "Active", "unknown": "Not stated"}), "refund": score("What refund stage does the speaker describe?", ["No refund requested", "Refund processing", "Refund has arrived"])}
    for name, status, cancelled in [("audio-cancelled", "cancelled", True), ("audio-active", "active", False)]:
        result.append((name, [(name + ".wav", "audio", "audio/wav")], audio_q, {"cancelled": cancelled, "status": status, "refund": (1.7, 2) if cancelled else (0, 0.3)}))
    video_q = {"red_first": noul("Does the video show a red screen before a blue screen?"), "order": choice("What is the chronological order of the screen colors?", {"red_then_blue": "Red first, then blue", "blue_then_red": "Blue first, then red", "other": "Another sequence"}), "changes": score("How many times does the screen color change during the clip?", ["No change", "Exactly one change", "Two or more changes"])}
    for name, order, red_first in [("video-red-blue", "red_then_blue", True), ("video-blue-red", "blue_then_red", False)]:
        result.append((name, [(name + ".mp4", "video", "video/mp4")], video_q, {"red_first": red_first, "order": order, "changes": (0.7, 1.3)}))
    pdf_q = {"po": noul("Does the invoice contain a purchase order number labeled Purchase Order or PO?"), "category": choice("Which expense category describes the invoice line item?", {"cloud": "Cloud server hosting or storage", "travel": "Airfare or hotel accommodation", "other": "Another category"}), "amount": score("Which range contains the total amount due in USD?", ["Less than 50 dollars", "At least 50 but less than 100 dollars", "At least 100 dollars"])}
    for name, category, po in [("pdf-cloud", "cloud", True), ("pdf-travel", "travel", False)]:
        result.append((name, [(name + ".pdf", "document", "application/pdf")], pdf_q, {"po": po, "category": category, "amount": (0.7, 1.3) if po else (1.7, 2)}))
    result.append(("images-compatibility", [("image-blue.png", "image", "image/png")], image_q, {"circle": True, "color": "blue", "blue_presence": (1.7, 2)}))
    result.append(("mixed-four-modalities", [("image-blue.png", "image", "image/png"), ("audio-active.wav", "audio", "audio/wav"), ("video-red-blue.mp4", "video", "video/mp4"), ("pdf-travel.pdf", "document", "application/pdf")], {"image_color": image_q["color"], "audio_status": audio_q["status"], "video_order": video_q["order"], "pdf_category": pdf_q["category"]}, {"image_color": "blue", "audio_status": "active", "video_order": "red_then_blue", "pdf_category": "travel"}))
    return result


def validate_answers(response, expected):
    failures = []
    for key, wanted in expected.items():
        answer = response.get("answers", {}).get(key, {})
        if isinstance(wanted, bool):
            value = answer.get("noul")
            valid = isinstance(value, (int, float)) and (value >= 0.8 if wanted else value <= 0.2)
        elif isinstance(wanted, tuple):
            value = answer.get("score")
            valid = isinstance(value, (int, float)) and wanted[0] <= value <= wanted[1]
        else:
            value = answer.get("choice")
            valid = value == wanted
        if not valid:
            failures.append({"question": key, "expected": wanted, "actual": value})
    usage = response.get("usage", {})
    if not (usage.get("input_tokens", 0) > 0 and usage.get("output_tokens") == 0):
        failures.append({"usage": "expected positive input tokens and zero output tokens"})
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    directory = args.output
    directory.mkdir(parents=True, exist_ok=False)
    results = []
    cursor = get("/v1/magpie/usage/requests?cursor=now")["next_cursor"]
    save(directory, "preflight", {"classifier_model": MODEL, "cursor": cursor, "started_at": now()})
    for name, files, questions, expected in cases():
        body = {"model": MODEL, "state": "", "media": [block(*file) for file in files], "questions": questions}
        if name == "images-compatibility":
            body["images"] = ["data:image/png;base64," + body.pop("media")[0]["data"]]
        evidence = copy.deepcopy(body)
        # The actual bytes live in reproducible fixtures. Keep large base64 strings out of reports.
        if "media" in evidence:
            for media, file in zip(evidence["media"], files):
                media["data"] = "<base64 of test/fixtures/media/" + file[0] + ">"
        else:
            evidence["images"] = ["<data URL of test/fixtures/media/" + files[0][0] + ">"]
        save(directory, name + "-request", {"path": "/v1/systemone", "body": evidence, "files": [{"file": file[0], "bytes": (FIXTURES / file[0]).stat().st_size, "sha256": hashlib.sha256((FIXTURES / file[0]).read_bytes()).hexdigest()} for file in files], "expected": expected})
        result = call("/v1/systemone", body, "gd-media-" + directory.parent.name + "-" + name)
        save(directory, name + "-response", result)
        failures = validate_answers(result["response"], expected) if result["status"] == 200 else [{"http_status": result["status"]}]
        row = {"case": name, "status": result["status"], "seconds": result["seconds"], "passed": not failures, "failures": failures, "usage": result["response"].get("usage", {})}
        results.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
        save(directory, "results", results)
        if result["status"] in [401, 403]:
            break
    usage = usage_since(cursor, "")
    save(directory, "usage", usage)
    rows = [row for row in usage["rows"] if row.get("provider") == PROVIDER and row.get("status") == 200]
    summary = {"finished_at": now(), "passed": len(results) == 10 and all(row["passed"] for row in results), "cases": len(results), "cases_passed": sum(row["passed"] for row in results), "successful_usage_rows": len(rows), "input_tokens": sum(row["usage"].get("input_tokens", 0) for row in results), "output_tokens": sum(row["usage"].get("output_tokens", 0) for row in results), "results": results}
    save(directory, "summary", summary)
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2), flush=True)
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
