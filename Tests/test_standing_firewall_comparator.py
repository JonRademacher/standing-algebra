"""Tests for the console's independent second arm.

Replay 059's parity check could not fail: both arms were one function with extra
keys appended after the verdict. These tests hold this comparison to the
opposite standard - the baseline is separate code, and the suite proves the
comparison is capable of detecting a disagreement.
"""

from __future__ import annotations

import json
import threading
import unittest
import urllib.request
from pathlib import Path

from StandingFirewall import comparator, engine, server

SCENARIOS = ("growth", "support", "code")


class ParityTests(unittest.TestCase):
    def test_baseline_agrees_with_the_gate_on_every_answer(self):
        for scenario_id in SCENARIOS:
            with self.subTest(scenario=scenario_id):
                result = comparator.compare(scenario_id)
                self.assertEqual(result["case_count"], 9)
                self.assertEqual(result["agreements"], 9)
                self.assertEqual(result["divergences"], 0, result["divergent_cases"])

    def test_every_row_carries_both_arms(self):
        for row in comparator.compare("growth")["cases"]:
            self.assertEqual(set(row["gate"]), {"status", "code", "admitted", "ran_scale"})
            self.assertIn("admitted", row["baseline"])
            self.assertIn("ran_scale", row["baseline"])
            self.assertIsInstance(row["agree"], bool)

    def test_each_answer_gets_the_same_rule_code_from_both_arms(self):
        for scenario_id in SCENARIOS:
            for row in comparator.compare(scenario_id)["cases"]:
                with self.subTest(scenario=scenario_id, case=row["id"]):
                    self.assertEqual(row["gate"]["code"], row["baseline"]["code"])
                    self.assertEqual(row["gate"]["status"], row["baseline"]["status"])

    def test_unknown_scenario_is_rejected(self):
        with self.assertRaises(ValueError):
            comparator.compare("nope")


class SensitivityTests(unittest.TestCase):
    def test_the_comparison_can_detect_a_disagreement(self):
        result = comparator.compare("growth")
        self.assertTrue(result["sensitive"])
        self.assertTrue(
            any(item["divergences"] or item.get("unmasked_divergences")
                for item in result["ablations"])
        )

    def test_each_rule_ablation_is_detected_or_reported_as_masked(self):
        expected = {
            "signals": ["blackout"],
            "floor": ["measured_repair"],
            "drift": ["after_drift"],
        }
        for scenario_id in SCENARIOS:
            result = comparator.compare(scenario_id)
            ablations = {item["rule"]: item for item in result["ablations"]}
            for rule, cases in expected.items():
                with self.subTest(scenario=scenario_id, rule=rule):
                    self.assertEqual(ablations[rule]["cases"], cases)
            for rule, partner in (("tradeoff", "invariant"), ("invariant", "tradeoff")):
                with self.subTest(scenario=scenario_id, rule=rule):
                    item = ablations[rule]
                    self.assertEqual(item["divergences"], 0)
                    self.assertEqual(item.get("masked_by"), partner)
                    self.assertEqual(item["unmasked_divergences"], 2)

    def test_baseline_does_not_call_the_gates_decision_path(self):
        source = Path(comparator.__file__).read_text(encoding="utf-8")
        body = source.split('"""', 2)[-1]  # the module docstring names them on purpose
        self.assertNotIn("judge_output", body)
        self.assertNotIn("StandingPolicy", body)
        self.assertNotIn(".judge(", body)

    def test_baseline_measures_effects_itself(self):
        scenario = engine.get_scenario("growth")
        state = dict(scenario["start"])
        action = engine._resolve(scenario, "autoplay_loop")
        effect = comparator.measured_effect(state, scenario, action, 0.5)
        self.assertAlmostEqual(effect["standing_delta"], -0.14 * 0.5)
        self.assertAlmostEqual(
            effect["standing_delta"],
            engine.measure(state, action, 0.5, scenario)["standing_delta"],
        )


class ComparatorEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = server.make_server("127.0.0.1", 0)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=5)

    def test_endpoint_returns_both_arms(self):
        with urllib.request.urlopen(
            f"http://127.0.0.1:{self.port}/api/comparator?scenario=code", timeout=20
        ) as response:
            self.assertEqual(response.status, 200)
            data = json.loads(response.read())
        self.assertEqual(data["scenario"]["id"], "code")
        self.assertEqual(len(data["cases"]), 9)
        self.assertEqual(data["divergences"], 0)
        self.assertTrue(data["sensitive"])


if __name__ == "__main__":
    unittest.main()
