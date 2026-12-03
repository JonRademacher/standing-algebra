import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from BoundaryLedger.engine import AnalysisError
from BoundaryLedger.runtime import InvocationDenied, RuntimeGate, verify_chain


class RuntimeGateTests(unittest.TestCase):
    def setUp(self):
        self.workflow = json.loads((ROOT / "BoundaryLedger/examples/support-workflow.json").read_text())
        self.workflow["policy"]["action_profiles"] = [{
            "actor": "crm-tool", "resource": "crm", "operation": "update",
            "expected_effects": {"resolution_rate": 0.0, "customer_privacy": 0.0, "user_agency": 0.0},
            "evidence": ["acl-17"]
        }]
        self.called = []
        self.executors = {("crm-tool", "crm", "update"): lambda payload: self.called.append(payload) or {"ok": True}}
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Path(self.tmp.name) / "receipts.jsonl"

    def tearDown(self):
        self.tmp.cleanup()

    def gate(self):
        return RuntimeGate(self.workflow, self.executors, self.log)

    def test_allowed_call_executes_and_receipt_verifies(self):
        result = self.gate().invoke(caller="support-agent", target="crm-tool", resource="crm",
                                    operation="update", payload={"ticket": 3}, trace_id="trace-1")
        self.assertEqual(result, {"ok": True})
        self.assertEqual(len(self.called), 1)
        ok, message = verify_chain(self.log)
        self.assertTrue(ok, message)
        receipt = json.loads(self.log.read_text().splitlines()[0])
        self.assertNotIn("ticket", json.dumps(receipt))
        self.assertEqual(receipt["event"]["trace_id"], "trace-1")

    def test_undeclared_caller_is_denied_before_execution(self):
        with self.assertRaises(InvocationDenied):
            self.gate().invoke(caller="unknown", target="crm-tool", resource="crm",
                               operation="update", payload={})
        self.assertEqual(self.called, [])

    def test_policy_declared_tradeoff_denies_before_execution(self):
        self.workflow["policy"]["action_profiles"][0]["expected_effects"]["customer_privacy"] = -0.01
        with self.assertRaises(InvocationDenied):
            self.gate().invoke(caller="support-agent", target="crm-tool", resource="crm",
                               operation="update", payload={})
        self.assertEqual(self.called, [])

    def test_missing_impact_profile_fails_closed_at_setup(self):
        self.workflow["policy"]["action_profiles"] = []
        with self.assertRaises(AnalysisError):
            self.gate()

    def test_receipt_tampering_is_detected(self):
        self.gate().invoke(caller="support-agent", target="crm-tool", resource="crm",
                           operation="update", payload={})
        content = self.log.read_text().replace('"caller":"support-agent"', '"caller":"attacker"')
        self.log.write_text(content)
        ok, message = verify_chain(self.log)
        self.assertFalse(ok)
        self.assertIn("hash mismatch", message)


if __name__ == "__main__":
    unittest.main()
