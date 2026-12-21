"""Offline-only intake and receipt demonstrator. Not a Path B runner."""
import argparse
import hashlib
import json
import re
import sqlite3
import time
import uuid
from pathlib import Path

PROFILE = "offline-intake-v1"
MAPPING = "a41e8ae1de4cfaccf62776e59fffe50c5e78a021"
MAX_QUEUE = 100
MAX_RECORDS = 1000
FIELDS = {"task_id", "correlation_id", "operation", "head_sha", "mapping_sha", "expires_at"}
FLAGS = {"runtime_dispatch": False, "financial_posting": False, "production_ready": False,
         "ledger": "PENDING", "provenance": "LOCAL_OFFLINE_UNAUTHENTICATED"}


class Blocked(ValueError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def valid_id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value) is not None


def validate(request, now):
    if not isinstance(request, dict) or set(request) != FIELDS:
        raise Blocked("SCHEMA_INVALID")
    if not all(valid_id(request[k]) for k in ("task_id", "correlation_id")):
        raise Blocked("ID_INVALID")
    if request["operation"] != "health_check":
        raise Blocked("OPERATION_NOT_ALLOWED")
    if not isinstance(request["head_sha"], str) or not re.fullmatch(r"[a-f0-9]{40}", request["head_sha"]):
        raise Blocked("HEAD_INVALID")
    if request["mapping_sha"] != MAPPING:
        raise Blocked("MAPPING_MISMATCH")
    expires = request["expires_at"]
    if type(expires) is not int or not now < expires <= now + 3600:
        raise Blocked("EXPIRY_INVALID")
    return request


class Sandbox:
    def __init__(self, directory, clock=time.time):
        self.clock = clock
        target = Path(directory)
        target.mkdir(mode=0o700, parents=False, exist_ok=True)
        if target.is_symlink() or not target.is_dir() or target.stat().st_mode & 0o077:
            raise Blocked("STATE_DIRECTORY_NOT_PRIVATE")
        dbpath = target / "offline-intake.sqlite3"
        if dbpath.is_symlink() or (dbpath.exists() and not dbpath.is_file()):
            raise Blocked("STATE_FILE_INVALID")
        self.db = sqlite3.connect(dbpath, timeout=5, isolation_level="IMMEDIATE")
        dbpath.chmod(0o600)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS meta (id INTEGER PRIMARY KEY CHECK(id=1), sandbox_id TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tasks (
          task_id TEXT PRIMARY KEY, correlation_id TEXT UNIQUE NOT NULL,
          request TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('QUEUED','TESTED','BLOCKED')),
          ack TEXT NOT NULL, result TEXT);
        """)
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO meta VALUES (1,?)", (str(uuid.uuid4()),))
        self.sandbox_id = self.db.execute("SELECT sandbox_id FROM meta WHERE id=1").fetchone()[0]

    def close(self):
        self.db.close()

    def receipt(self, request, state, reason, accepted_at):
        body = {"schema": 1, "sandbox_id": self.sandbox_id, "runner_profile": PROFILE,
                "task_id": request["task_id"], "correlation_id": request["correlation_id"],
                "head_sha": request["head_sha"], "mapping_sha": MAPPING,
                "request_sha256": digest(request), "accepted_at": accepted_at,
                "observed_at": int(self.clock()), "state": state, "reason_code": reason, **FLAGS}
        return {**body, "evidence_sha256": digest(body)}

    def accept(self, request):
        now = int(self.clock())
        validate(request, now)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.db.execute("SELECT 1 FROM tasks WHERE task_id=? OR correlation_id=?",
                               (request["task_id"], request["correlation_id"])).fetchone():
                raise Blocked("DUPLICATE_REQUEST")
            total = self.db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
            queued = self.db.execute("SELECT COUNT(*) FROM tasks WHERE state='QUEUED'").fetchone()[0]
            if total >= MAX_RECORDS or queued >= MAX_QUEUE:
                raise Blocked("QUEUE_LIMIT")
            ack = self.receipt(request, "QUEUED", "INTAKE_ACK", now)
            self.db.execute("INSERT INTO tasks VALUES (?,?,?,'QUEUED',?,NULL)",
                           (request["task_id"], request["correlation_id"], canonical(request), canonical(ack)))
        return ack

    def process_one(self, task_id=None):
        if task_id is not None and not valid_id(task_id):
            raise Blocked("ID_INVALID")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute("SELECT request,ack FROM tasks WHERE state='QUEUED' AND (? IS NULL OR task_id=?) ORDER BY rowid LIMIT 1", (task_id, task_id)).fetchone()
            if row is None:
                return None
            request, ack = map(json.loads, row)
            try:
                validate(request, int(self.clock()))
                state, reason = "TESTED", "OFFLINE_HEALTH_CHECK_OK"
            except Blocked as exc:
                state, reason = "BLOCKED", str(exc)
            result = self.receipt(request, state, reason, ack["accepted_at"])
            self.db.execute("UPDATE tasks SET state=?,result=? WHERE task_id=?",
                           (state, canonical(result), request["task_id"]))
        return result

    def lookup(self, task_id):
        if not valid_id(task_id):
            raise Blocked("ID_INVALID")
        row = self.db.execute("SELECT ack,result FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        if row is None:
            raise Blocked("TASK_NOT_FOUND")
        return {"ack": json.loads(row[0]), "result": json.loads(row[1]) if row[1] else None}

    def status(self):
        counts = dict(self.db.execute("SELECT state, COUNT(*) FROM tasks GROUP BY state"))
        return {"sandbox_id": self.sandbox_id, "profile": PROFILE, "observed_at": int(self.clock()),
                "counts": {k: counts.get(k, 0) for k in ("QUEUED","TESTED","BLOCKED")}, **FLAGS}


def verify_receipt(receipt, request):
    """Integrity only; no signature or external provenance verification."""
    try:
        body = {k: v for k, v in receipt.items() if k != "evidence_sha256"}
        return (receipt["evidence_sha256"] == digest(body)
                and body["request_sha256"] == digest(request)
                and all(body[k] == request[k] for k in ("task_id", "correlation_id", "head_sha", "mapping_sha"))
                and all(body[k] == v for k, v in FLAGS.items())
                and body["runner_profile"] == PROFILE
                and (body["state"], body["reason_code"]) in {
                    ("QUEUED", "INTAKE_ACK"), ("TESTED", "OFFLINE_HEALTH_CHECK_OK"),
                    ("BLOCKED", "EXPIRY_INVALID"), ("BLOCKED", "SCHEMA_INVALID"),
                    ("BLOCKED", "ID_INVALID"), ("BLOCKED", "OPERATION_NOT_ALLOWED"),
                    ("BLOCKED", "HEAD_INVALID"), ("BLOCKED", "MAPPING_MISMATCH")})
    except (TypeError, KeyError, AttributeError, ValueError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", required=True, help="Dedicated private offline directory")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("status")
    sub.add_parser("process-one")
    submit = sub.add_parser("submit-health")
    submit.add_argument("--task-id", required=True)
    submit.add_argument("--correlation-id", required=True)
    submit.add_argument("--head-sha", required=True)
    lookup = sub.add_parser("receipt")
    lookup.add_argument("--task-id", required=True)
    args = parser.parse_args()
    box = None
    try:
        box = Sandbox(args.state_dir)
        if args.action == "status":
            result = box.status()
        elif args.action == "process-one":
            result = box.process_one()
        elif args.action == "receipt":
            result = box.lookup(args.task_id)
        else:
            result = box.accept({"task_id": args.task_id, "correlation_id": args.correlation_id,
                                 "operation": "health_check", "head_sha": args.head_sha,
                                 "mapping_sha": MAPPING, "expires_at": int(time.time()) + 300})
        print(canonical(result))
        return 0
    except Blocked as exc:
        print(canonical({"state": "BLOCKED", "reason_code": str(exc), **FLAGS}))
        return 2
    except (OSError, sqlite3.Error):
        print(canonical({"state": "BLOCKED", "reason_code": "LOCAL_STATE_UNAVAILABLE", **FLAGS}))
        return 2
    finally:
        if box is not None:
            box.close()


if __name__ == "__main__":
    raise SystemExit(main())
