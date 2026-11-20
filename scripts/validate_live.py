#!/usr/bin/env python3
"""Exercise an installed plugin through Magpie; never reads upstream credentials."""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

ROOT = Path(__file__).resolve().parents[1]
BIN = os.environ.get("MAGPIE_BIN", "/Applications/magpie.app/Contents/MacOS/magpie")
BASE = os.environ.get("MAGPIE_URL", "http://127.0.0.1:3425").rstrip("/")
KEY = os.environ.get("MAGPIE_API_KEY", "")
PROVIDER = "gemini-decision-adapter"
MODEL = PROVIDER + "/gemini-decision-1"
INTENTS = [
    "explaining a concept or answering a question without writing or changing code",
    "writing or fixing unit tests",
]


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def save(directory, name, value):
    (directory / (name + ".json")).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def call(path, body=None, session=None):
    headers = {"Authorization": "Bearer " + KEY} if KEY else {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    if session:
        headers["X-Magpie-Session"] = session
    request = urllib.request.Request(BASE + path, data=None if body is None else json.dumps(body).encode(), headers=headers)
    started = now()
    begin = time.monotonic()
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        status, raw = error.code, error.read()
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = {"non_json_response": raw.decode(errors="replace")[:500]}
    return {"started_at": started, "finished_at": now(), "status": status, "seconds": round(time.monotonic() - begin, 3), "response": payload}


def get(path):
    result = call(path)
    assert result["status"] == 200, (path, result["status"])
    return result["response"]


def cli(*args):
    result = subprocess.run([BIN, *args], text=True, capture_output=True, timeout=60)
    if result.returncode:
        raise RuntimeError("Magpie CLI failed: " + " ".join(args) + "\n" + result.stderr)
    return result.stdout.strip()


def record(directory, name, path, body, session=None):
    save(directory, name + "-request", {"path": path, "session": session, "body": body})
    result = call(path, body, session)
    save(directory, name + "-response", result)
    assert result["status"] == 200, (name, result["status"], result["response"])
    print(f"{name}: HTTP 200, {result['seconds']} s", flush=True)
    return result["response"]


def usage_since(cursor, session):
    rows = []
    for _ in range(20):
        page = get("/v1/magpie/usage/requests?" + urllib.parse.urlencode({"cursor": cursor}))
        fields = {"id", "seq", "route_id", "t", "agent", "provider", "model", "req", "served", "in", "out", "cache_read", "cache_write", "ms", "status", "kind", "session", "ep", "priced"}
        rows.extend({k: v for k, v in row.items() if k in fields} for row in page["rows"] if row.get("provider") == PROVIDER or row.get("session") == session)
        cursor = page["next_cursor"]
        if not page["has_more"]:
            return {"rows": rows, "next_cursor": cursor, "has_more": False}
    raise RuntimeError("usage feed exceeded 20 pages")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        targets = json.loads(os.environ.get("MAGPIE_CHAT_TARGETS", "null"))
    except ValueError:
        parser.error("MAGPIE_CHAT_TARGETS must be a JSON array of two full chat model IDs")
    if not isinstance(targets, list) or len(targets) != 2 or any(not isinstance(model, str) or not model.strip() or "/" not in model or model != model.strip() or any(char.isspace() for char in model) for model in targets):
        parser.error("set MAGPIE_CHAT_TARGETS to two full chat model IDs, such as '[\"provider/chat-small\",\"provider/chat-large\"]'")
    stamp = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y%m%d-%H%M%S")
    unique = stamp + "-" + uuid.uuid4().hex[:6]
    directory = args.output or ROOT / "artifacts" / ("live-" + unique)
    directory.mkdir(parents=True, exist_ok=False)
    summary = {"started_at": now(), "directory": str(directory), "passed": False, "classifier_model": MODEL}
    group = None
    try:
        models = get("/v1/models")["data"]
        available = {m["id"] for m in models}
        assert all(model in available for model in targets), "chat target models unavailable"
        save(directory, "preflight", {"started_at": now(), "chat_targets": targets, "classifier_model": MODEL})
        state = {"history": [{"role": "user", "content": "昨天申请取消订单 A100 并退款。"}], "message": "订单 A100 已取消，退款已经到账。客户要求确认处理结果。"}
        questions = {
            "cancelled": {"type": "noul", "instructions": "订单是否已取消？"},
            "status": {"type": "choice", "instructions": "选择当前订单状态。", "criteria": {"pending": "处理中", "cancelled": "已取消", "other": None}},
            "refund": {"type": "score", "instructions": "退款进度。", "criteria": ["尚未发起", "处理中", "已到账"]},
        }
        direct = record(directory, "systemone", "/v1/systemone", {"model": MODEL, "state": state, "questions": questions})
        assert direct["answers"]["cancelled"]["noul"] > 0.5
        assert direct["answers"]["status"]["choice"] == "cancelled"
        assert 1.5 < direct["answers"]["refund"]["score"] <= 2
        assert direct["usage"]["input_tokens"] > 0 and direct["usage"]["output_tokens"] == 0

        # Deliberately use a different order from a sorted name map.
        openai = record(directory, "decisions", "/v1/decisions", {"model": MODEL, "input": state["message"], "questions": [
            {"type": "score", "name": "refund", "instructions": "退款进度。", "levels": [{"label": "not_started", "description": "尚未发起"}, {"label": "processing", "description": "处理中"}, {"label": "received", "description": "已到账"}]},
            {"type": "predicate", "name": "cancelled", "instructions": "订单是否已取消？"},
            {"type": "choice", "name": "status", "instructions": "选择当前订单状态。", "choices": [{"value": "pending", "description": "处理中"}, {"value": "cancelled", "description": "已取消"}, {"value": "other"}]},
        ]})
        assert [a["name"] for a in openai["answers"]] == ["refund", "cancelled", "status"]
        assert [a["type"] for a in openai["answers"]] == ["score", "predicate", "choice"]
        assert 1.5 < openai["answers"][0]["score"] <= 2
        assert openai["answers"][1]["probability"] > 0.5
        assert openai["answers"][2]["choice"] == "cancelled"
        assert openai["usage"]["input_tokens"] > 0 and openai["usage"]["output_tokens"] == 0
        summary["decision_usage"] = {"systemone": direct["usage"], "decisions": openai["usage"]}

        name = "GD Classifier Validation " + unique
        candidate = "gd-classifier-validation-" + unique
        assert candidate not in cli("groups"), "test group already exists"
        added = cli("group", "add", name, "models=" + ",".join(targets), "routing=order", "stays=off")
        group = candidate  # Owned only after successful creation; never clean up a collision.
        save(directory, "group-created", {"name": name, "expected_id": group, "cli_output": added})
        matches = re.findall(r"group/([a-zA-Z0-9_-]+)", added)
        assert set(matches) == {candidate}, "CLI did not return the expected unique group ID"
        group = matches[0]
        # Read the exact ID back; failure keeps the owned ID available for cleanup.
        shown = cli("group", group)
        save(directory, "group-initial", {"id": group, "cli_output": shown})
        for n, (target, intent) in enumerate(zip(targets, INTENTS)):
            args = ["group", "rule", "add", group, "use=" + target, "intent=" + intent]
            if n == 0:
                args.append("classifier=" + MODEL)
            cli(*args)
        save(directory, "group-rules", {"id": group, "group": cli("group", group), "rules": cli("group", "rule", group)})
        print("created temporary group: " + group, flush=True)

        cases = [
            ("explanation", "解释 HTTP 404 和 500 的区别。不要编写或修改代码，用两句话回答。", 256),
            ("unit-tests", "请为 Python 函数 def add(a, b): return a + b 编写 pytest 单元测试，覆盖正数、负数和零。只输出测试代码。", 512),
        ]
        summary["routes"] = []
        for n, (label, prompt, max_tokens) in enumerate(cases):
            session = "gd-validation-" + unique + "-" + label
            cursor = get("/v1/magpie/usage/requests?cursor=now")["next_cursor"]
            save(directory, label + "-window", {"cursor": cursor, "session": session, "started_at": now()})
            body = {"model": "group/" + group, "stream": False, "messages": [{"role": "user", "content": prompt + "\n验证编号：" + unique + "-" + label}], "max_tokens": max_tokens}
            answer = record(directory, label, "/v1/chat/completions", body, session)
            assert answer["choices"][0]["message"]["content"], "empty chat answer"
            envelope = get("/v1/magpie/route?" + urllib.parse.urlencode({"session": session}))
            save(directory, label + "-route", envelope)
            route = envelope["route"]
            usage = usage_since(cursor, session)
            save(directory, label + "-usage", usage)
            rule = route["rule"]
            classified = rule["classified"]
            assert route["asked"] == "group/" + group
            assert route["group"] == group
            assert classified["by"] == MODEL and not classified.get("error") and not classified.get("cached", False)
            assert classified["intents"] == INTENTS and classified["said"] == classified["intent"] == INTENTS[n]
            assert rule["n"] == n + 1 and rule["use"] == targets[n]
            assert route["model"] == targets[n]
            assert route["done"] and route["status"] == 200
            assert any(t["model"] == targets[n] and t["status"] == 200 and t.get("done") for t in route["tries"])
            routing = [r for r in usage["rows"] if r.get("provider") == PROVIDER and r.get("kind") == "routing"]
            assert routing, "missing classifier usage"
            assert all(r["agent"] == "magpie" and r["model"] == "gemini-decision-1" and r["status"] == 200 and r["in"] > 0 for r in routing)
            summary["routes"].append({"case": label, "session": session, "rule": rule["n"], "model": route["model"], "classifier_calls": len(routing), "classifier_input_tokens": sum(r["in"] for r in routing)})
            print(f"{label}: rule {n + 1}, actual model {route['model']}, {len(routing)} classifier call(s)", flush=True)
        summary["passed"] = True
    except Exception as error:
        summary["error"] = str(error)
        raise
    finally:
        if group is not None:
            try:
                removed = cli("group", "rm", group)
                remaining = cli("groups")
                assert group not in remaining
                save(directory, "cleanup", {"removed_id": group, "cli_output": removed, "confirmed_absent": True})
                summary["test_group_removed"] = True
            except Exception as error:
                summary["passed"] = False
                summary["cleanup_error"] = str(error)
        summary["finished_at"] = now()
        save(directory, "summary", summary)
        print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    if not summary["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
