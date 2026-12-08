import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from BoundaryLedger.engine import AnalysisError, analyze, verify_report


class BoundaryLedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.example = json.loads((ROOT / "BoundaryLedger/examples/support-workflow.json").read_text())

    def test_computes_transitive_reachability_and_permission_exposure(self):
        workflow = copy.deepcopy(self.example)
        workflow["invocations"].append({"from": "research-agent", "to": "crm-tool", "evidence": ["acl-17"]})
        report = analyze(workflow)
        reachable = {(f.get("from"), f.get("to")) for f in report["icg_closure"] if f["kind"] == "reachable"}
        self.assertIn(("support-agent", "crm-tool"), reachable)
        self.assertIn(("research-agent", "crm-tool"), reachable)

    def test_flags_sensitive_to_external_possible_path(self):
        report = analyze(self.example)
        flows = [f for f in report["exposure_findings"] if f["type"] == "sensitive-to-external-path"]
        self.assertEqual(len(flows), 1)
        self.assertIn("possible path only", flows[0]["status"])
        self.assertEqual(flows[0]["evidence"], ["design-42"])
        self.assertIn("reader_path", flows[0])
        self.assertIn("writer_path", flows[0])

    def test_sigma_r_policy_blocks_declared_standing_decrease(self):
        decision = analyze(self.example)["sigma_r_policy_decision"]
        self.assertFalse(decision["admitted"])
        self.assertEqual(decision["code"], "declared_tradeoff")

    def test_repeatable_digest_and_report_verification(self):
        first, second = analyze(self.example), analyze(self.example)
        self.assertEqual(first, second)
        self.assertTrue(verify_report(first)[0])
        changed = copy.deepcopy(first)
        changed["analysis"]["findings"] += 1
        self.assertFalse(verify_report(changed)[0])

    def test_invalid_evidence_reference_fails_closed(self):
        workflow = copy.deepcopy(self.example)
        workflow["invocations"][0]["evidence"] = ["missing"]
        with self.assertRaises(AnalysisError): analyze(workflow)

    def test_unknown_data_domain_is_rejected(self):
        workflow = copy.deepcopy(self.example)
        workflow["actors"][0]["reads"].append("undeclared")
        with self.assertRaises(AnalysisError): analyze(workflow)

    def test_policy_can_allow_non_decreasing_standing(self):
        workflow = copy.deepcopy(self.example)
        workflow["policy"]["expected_effects"]["customer_privacy"] = 0.0
        decision = analyze(workflow)["sigma_r_policy_decision"]
        self.assertTrue(decision["admitted"])
        self.assertEqual(decision["code"], "admissible")

    def test_external_domain_is_supported(self):
        workflow = copy.deepcopy(self.example)
        workflow["data_domains"]["external_sink"] = "external"
        workflow["actors"][2]["writes"] = ["external_sink"]
        report = analyze(workflow)
        flows = [
            finding
            for finding in report["exposure_findings"]
            if finding["type"] == "sensitive-to-external-path"
        ]
        self.assertTrue(any(finding["target_domain"] == "external_sink" for finding in flows))

    def test_duplicate_actor_ids_rejected(self):
        workflow = copy.deepcopy(self.example)
        workflow["actors"].append(copy.deepcopy(workflow["actors"][0]))
        with self.assertRaises(AnalysisError): analyze(workflow)


if __name__ == "__main__": unittest.main()
