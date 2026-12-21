"""One-shot local JSON request/response adapter. No network or dispatch."""
import argparse
import json
import re
import sqlite3
import sys

from offline_intake import (Sandbox, Blocked, FLAGS, FIELDS, MAPPING, canonical,
                            digest, valid_id, verify_receipt)

MAX_BYTES = 4096


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise Blocked("DUPLICATE_JSON_KEY")
        obj[key] = value
    return obj


def decode_request(raw):
    if len(raw) > MAX_BYTES:
        raise Blocked("REQUEST_TOO_LARGE")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        raise Blocked("JSON_INVALID") from None


def roundtrip(box, request, expected_head):
    if not isinstance(request, dict) or set(request) != FIELDS:
        raise Blocked("SCHEMA_INVALID")
    if not all(valid_id(request[k]) for k in ("task_id", "correlation_id")):
        raise Blocked("ID_INVALID")
    if request["operation"] != "health_check":
        raise Blocked("OPERATION_NOT_ALLOWED")
    if not isinstance(expected_head, str) or not re.fullmatch(r"[a-f0-9]{40}", expected_head):
        raise Blocked("EXPECTED_HEAD_INVALID")
    if request["head_sha"] != expected_head:
        raise Blocked("HEAD_MISMATCH")
    if request["mapping_sha"] != MAPPING:
        raise Blocked("MAPPING_MISMATCH")
    if type(request["expires_at"]) is not int:
        raise Blocked("EXPIRY_INVALID")
    # Exact retry is safe even if the original request has since expired.
    # A previously queued expired task will become BLOCKED, never TESTED.
    try:
        saved = box.lookup(request["task_id"])
    except Blocked as exc:
        if str(exc) != "TASK_NOT_FOUND":
            raise
        try:
            box.accept(request)
        except Blocked as exc:
            if str(exc) != "DUPLICATE_REQUEST":
                raise
        try:
            saved = box.lookup(request["task_id"])
        except Blocked as exc:
            if str(exc) != "TASK_NOT_FOUND":
                raise
            raise Blocked("REQUEST_ID_CONFLICT") from None
    ack = saved["ack"]
    if ack.get("request_sha256") != digest(request):
        raise Blocked("REQUEST_ID_CONFLICT")
    if not verify_receipt(ack, request) or ack.get("state") != "QUEUED" or ack.get("sandbox_id") != box.sandbox_id:
        raise Blocked("ACK_INTEGRITY_INVALID")
    if saved["result"] is None:
        box.process_one(request["task_id"])
        saved = box.lookup(request["task_id"])
    result = saved["result"]
    if (not verify_receipt(result, request) or result.get("state") not in ("TESTED", "BLOCKED")
            or result.get("sandbox_id") != ack.get("sandbox_id")
            or result.get("accepted_at") != ack.get("accepted_at")):
        raise Blocked("RESULT_INTEGRITY_INVALID")
    return {"schema": 1, "transport": "LOCAL_STDIO", "state": result["state"],
            "reason_code": result["reason_code"], "ack": ack, "result": result, **FLAGS}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--expected-head", required=True, help="Locally supplied comparison value, not checkout proof")
    args = parser.parse_args()
    box = None
    try:
        request = decode_request(sys.stdin.buffer.read(MAX_BYTES + 1))
        box = Sandbox(args.state_dir)
        response = roundtrip(box, request, args.expected_head)
    except Blocked as exc:
        response = {"schema": 1, "transport": "LOCAL_STDIO", "state": "BLOCKED",
                    "reason_code": str(exc), **FLAGS}
    except (OSError, sqlite3.Error):
        response = {"schema": 1, "transport": "LOCAL_STDIO", "state": "BLOCKED",
                    "reason_code": "LOCAL_STATE_UNAVAILABLE", **FLAGS}
    finally:
        if box is not None:
            box.close()
    print(canonical(response))
    return 0 if response["state"] == "TESTED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
