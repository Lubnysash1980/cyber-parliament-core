import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from offline_intake import Sandbox, Blocked, MAPPING
from offline_response import decode_request, roundtrip, MAX_BYTES


class ResponseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "state"
        self.now = 1000
        self.box = Sandbox(self.path, lambda: self.now)
        self.req = dict(task_id="t", correlation_id="c", operation="health_check",
                        mapping_sha=MAPPING, head_sha="a"*40, expires_at=1100)

    def tearDown(self):
        self.box.close()
        self.tmp.cleanup()

    def run_req(self, **changes):
        return roundtrip(self.box, dict(self.req, **changes), "a"*40)

    def test_roundtrip_retry(self):
        first = self.run_req()
        self.assertEqual(first["state"], "TESTED")
        self.assertEqual(first["ack"]["state"], "QUEUED")
        self.now = 1200
        self.assertEqual(first, self.run_req())
        self.assertEqual(self.box.status()["counts"]["TESTED"], 1)
        self.assertFalse(first["runtime_dispatch"])
        self.assertEqual(first["ledger"], "PENDING")

    def test_resume_queued(self):
        ack = self.box.accept(self.req)
        self.box.close()
        self.box = Sandbox(self.path, lambda: self.now)
        self.assertEqual(self.run_req()["ack"], ack)

    def test_expired_queued(self):
        self.box.accept(self.req)
        self.now = 1100
        self.assertEqual(self.run_req()["reason_code"], "EXPIRY_INVALID")

    def test_conflicting_retry(self):
        self.run_req()
        with self.assertRaisesRegex(Blocked, "REQUEST_ID_CONFLICT"):
            self.run_req(expires_at=1101)

    def test_correlation_conflict(self):
        self.run_req()
        with self.assertRaisesRegex(Blocked, "REQUEST_ID_CONFLICT"):
            self.run_req(task_id="other")

    def test_only_requested_task(self):
        self.box.accept(dict(self.req, task_id="old", correlation_id="old"))
        self.run_req()
        self.assertIsNone(self.box.lookup("old")["result"])

    def test_bad_head(self):
        with self.assertRaisesRegex(Blocked, "HEAD_MISMATCH"):
            self.run_req(head_sha="b"*40)

    def test_forbidden(self):
        with self.assertRaisesRegex(Blocked, "OPERATION_NOT_ALLOWED"):
            self.run_req(operation="payment")

    def test_malformed(self):
        for raw, reason in [(b"{", "JSON_INVALID"), (b'{"x":1,"x":2}', "DUPLICATE_JSON_KEY"),
                            (b"x"*(MAX_BYTES+1), "REQUEST_TOO_LARGE")]:
            with self.assertRaisesRegex(Blocked, reason):
                decode_request(raw)

    def test_tampered_ack(self):
        ack = self.box.accept(self.req)
        ack["evidence_sha256"] = "bad"
        with self.box.db:
            self.box.db.execute("UPDATE tasks SET ack=? WHERE task_id='t'", (json.dumps(ack),))
        with self.assertRaisesRegex(Blocked, "ACK_INTEGRITY_INVALID"):
            self.run_req()

    def test_stdio(self):
        path = Path(__file__).with_name("offline_response.py")
        argv = [sys.executable, str(path), "--state-dir", str(self.path), "--expected-head", "a"*40]
        request = dict(self.req, expires_at=int(time.time())+300)
        first = subprocess.run(argv, input=json.dumps(request), capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(first.stdout)["state"], "TESTED")
        retry = subprocess.run(argv, input=json.dumps(request), capture_output=True, text=True, check=True)
        self.assertEqual(first.stdout, retry.stdout)
        bad = subprocess.run(argv, input="{", capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(json.loads(bad.stdout)["reason_code"], "JSON_INVALID")


if __name__ == "__main__":
    unittest.main()
