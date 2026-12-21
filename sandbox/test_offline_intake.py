import tempfile
import unittest
from pathlib import Path
from offline_intake import Sandbox, Blocked, MAPPING, verify_receipt

class SandboxTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.now = 1000
        self.path = Path(self.tmp.name) / "isolated"
        self.box = Sandbox(self.path, lambda: self.now)
        self.request = {"task_id":"test-1","correlation_id":"corr-1","operation":"health_check",
                        "mapping_sha":MAPPING,"head_sha":"a"*40,"expires_at":1100}
    def tearDown(self):
        self.box.close()
        self.tmp.cleanup()
    def rejects(self, reason, **changes):
        with self.assertRaisesRegex(Blocked, reason):
            self.box.accept(dict(self.request, **changes))
    def test_roundtrip(self):
        ack = self.box.accept(self.request)
        self.assertEqual(ack["state"], "QUEUED")
        self.assertEqual(self.box.status()["counts"]["QUEUED"], 1)
        result = self.box.process_one()
        self.assertEqual(result["state"], "TESTED")
        self.assertTrue(verify_receipt(ack, self.request))
        self.assertTrue(verify_receipt(result, self.request))
        self.assertEqual(self.box.lookup("test-1"), {"ack":ack,"result":result})
        self.assertEqual(self.box.status()["counts"]["TESTED"], 1)
        self.assertIsNone(self.box.process_one())
    def test_replay_task(self):
        self.box.accept(self.request)
        self.rejects("DUPLICATE_REQUEST", correlation_id="corr-2")
    def test_replay_correlation(self):
        self.box.accept(self.request)
        self.rejects("DUPLICATE_REQUEST", task_id="test-2")
    def test_forbidden_operation(self):
        self.rejects("OPERATION_NOT_ALLOWED", operation="payment")
    def test_unknown_fields(self):
        self.rejects("SCHEMA_INVALID", command="echo nope")
    def test_mapping_mismatch(self):
        self.rejects("MAPPING_MISMATCH", mapping_sha="b"*40)
    def test_bad_revision(self):
        self.rejects("HEAD_INVALID", head_sha="main")
    def test_invalid_id(self):
        self.rejects("ID_INVALID", task_id="../foo")
    def test_expiry(self):
        self.rejects("EXPIRY_INVALID", expires_at=1000)
    def test_expiry_after_intake(self):
        self.box.accept(self.request)
        self.now = 1100
        result = self.box.process_one()
        self.assertEqual(result["state"], "BLOCKED")
        self.assertEqual(result["reason_code"], "EXPIRY_INVALID")
        self.assertTrue(verify_receipt(result, self.request))
    def test_tamper(self):
        ack = self.box.accept(self.request)
        self.assertFalse(verify_receipt(dict(ack, financial_posting=True), self.request))
        self.assertFalse(verify_receipt(ack, dict(self.request, head_sha="b"*40)))
    def test_restart_persistence(self):
        ack = self.box.accept(self.request)
        self.box.close()
        self.box = Sandbox(self.path, lambda: self.now)
        self.assertEqual(self.box.lookup("test-1")["ack"], ack)
        self.assertEqual(self.box.status()["sandbox_id"], ack["sandbox_id"])
    def test_limits(self):
        for i in range(100):
            self.box.accept(dict(self.request, task_id=f"t-{i}", correlation_id=f"c-{i}"))
        self.rejects("QUEUE_LIMIT")
    def test_missing(self):
        with self.assertRaisesRegex(Blocked, "TASK_NOT_FOUND"):
            self.box.lookup("missing")

if __name__ == "__main__":
    unittest.main()
