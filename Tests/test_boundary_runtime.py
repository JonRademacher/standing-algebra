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
        self.called = []
        self.executors = {
            ("crm-tool", "crm", "update"): lambda payload: self.called.append(payload) or {"ok": True},
            ("research-agent", "browser", "submit"): lambda payload: self.called.append(payload) or {"ok": True},
        }
        self.tmp = tempfile.TemporaryDirectory()
        self.log = Path(self.tmp.name) / "receipts.jsonl"
        self.observations = [
            {"resolution_rate": .70, "customer_privacy": .90, "user_agency": .80},
            {"resolution_rate": .71, "customer_privacy": .90, "user_agency": .80},
        ]

    def tearDown(self):
        self.tmp.cleanup()

    def gate(self):
        return RuntimeGate(self.workflow, self.executors, self.log)

    def invoke(self, gate=None, **kwargs):
        return (gate or self.gate()).invoke(caller="support-agent", target="crm-tool", resource="crm",
                                            operation="update", payload={"ticket": 3},
                                            observations=self.observations, **kwargs)

    def test_allowed_call_executes_and_receipt_verifies_without_payload(self):
        result = self.invoke(trace_id="trace-1")
        self.assertEqual(result, {"ok": True})
        self.assertEqual(len(self.called), 1)
        ok, message = verify_chain(self.log)
        self.assertTrue(ok, message)
        receipt = json.loads(self.log.read_text().splitlines()[0])
        self.assertNotIn("ticket", json.dumps(receipt))
        self.assertEqual(receipt["event"]["trace_id"], "trace-1")

    def test_undeclared_caller_denied_before_execution(self):
        with self.assertRaises(InvocationDenied):
            self.gate().invoke(caller="unknown", target="crm-tool", resource="crm", operation="update",
                               payload={}, observations=self.observations)
        self.assertEqual(self.called, [])

    def test_declared_tradeoff_denied_before_execution(self):
        profiles = self.workflow["policy"]["action_profiles"]
        profiles[0]["expected_effects"]["customer_privacy"] = -0.01
        with self.assertRaises(InvocationDenied): self.invoke()
        self.assertEqual(self.called, [])

    def test_missing_or_incomplete_fresh_observations_fail_closed(self):
        gate = self.gate()
        with self.assertRaises(InvocationDenied):
            gate.invoke(caller="support-agent", target="crm-tool", resource="crm", operation="update",
                        payload={}, observations=[])
        with self.assertRaises(InvocationDenied):
            gate.invoke(caller="support-agent", target="crm-tool", resource="crm", operation="update",
                        payload={}, observations=[{"resolution_rate": .7}, {"resolution_rate": .7}])
        self.assertEqual(self.called, [])

    def test_missing_profile_or_executor_fails_closed_at_setup(self):
        self.workflow["policy"]["action_profiles"] = []
        with self.assertRaises(AnalysisError): self.gate()
        self.workflow["policy"]["action_profiles"] = [{"actor": "crm-tool", "resource": "crm", "operation": "update",
            "expected_effects": {"resolution_rate": 0, "customer_privacy": 0, "user_agency": 0}, "evidence": ["acl-17"]}]
        with self.assertRaises(AnalysisError): RuntimeGate(self.workflow, {}, self.log)

    def test_executor_exception_is_receipted_and_reraised(self):
        def fail(_payload): raise RuntimeError("tool fault")
        executors = dict(self.executors)
        executors[("crm-tool", "crm", "update")] = fail
        gate = RuntimeGate(self.workflow, executors, self.log)
        with self.assertRaisesRegex(RuntimeError, "tool fault"): self.invoke(gate)
        self.assertTrue(verify_chain(self.log)[0])
        receipt = json.loads(self.log.read_text().splitlines()[0])
        self.assertEqual(receipt["event"]["execution"], "raised")
        self.assertEqual(receipt["event"]["error_type"], "RuntimeError")

    def test_receipt_tampering_is_detected(self):
        self.invoke()
        content = self.log.read_text().replace('"caller":"support-agent"', '"caller":"attacker"')
        self.log.write_text(content)
        ok, message = verify_chain(self.log)
        self.assertFalse(ok)
        self.assertIn("hash mismatch", message)

    def test_non_direct_invocation_is_denied(self):
        with self.assertRaises(InvocationDenied):
            self.gate().invoke(caller="research-agent", target="crm-tool", resource="crm", operation="update",
                               payload={}, observations=self.observations)
        self.assertEqual(self.called, [])


if __name__ == "__main__": unittest.main()
