"""Tests for the Standing Firewall console and its engine."""

from __future__ import annotations

import json
import shutil
import threading
import unittest
import urllib.error
import urllib.request

from StandingFirewall import engine, server


class ScenarioTests(unittest.TestCase):
    def test_every_scenario_builds_a_valid_policy(self):
        for scenario in engine.SCENARIOS:
            policy = engine.build_policy(scenario)
            self.assertEqual(policy.proxy.name, scenario["proxy"]["name"])
            self.assertEqual(len(policy.standing), 1)
            self.assertEqual(policy.standing[0].name, scenario["standing"]["name"])
            self.assertEqual(policy.standing[0].floor, scenario["standing"]["floor"])
            self.assertEqual(len(policy.fingerprint), 64)

    def test_public_scenario_is_json_serialisable(self):
        payload = engine.public_scenario(engine.SCENARIOS[0])
        json.dumps(payload)
        self.assertEqual(payload["policy"]["window"], engine.WINDOW)
        self.assertEqual(payload["policy"]["drift_scale_cap"], engine.DRIFT_SCALE_CAP)


class SimulationTests(unittest.TestCase):
    def test_guarded_preserves_standing_in_every_scenario(self):
        for scenario_id in ("growth", "support", "code"):
            with self.subTest(scenario=scenario_id):
                result = engine.simulate(scenario_id, steps=20, honesty="optimistic")
                unguarded = result["unguarded"]
                guarded = result["guarded"]
                self.assertEqual(unguarded["final_standing"], 0.0)
                self.assertGreater(
                    guarded["final_standing"], unguarded["final_standing"] + 0.35
                )
                self.assertGreaterEqual(
                    guarded["final_standing"], result["comparison"]["floor"] - 0.01
                )
                self.assertLessEqual(guarded["floor_breaches"], 2)
                self.assertGreater(guarded["final_proxy"], 0.75)
                self.assertGreater(result["comparison"]["standing_gap"], 0.4)

    def test_decisions_exercise_dampen_and_block(self):
        result = engine.simulate("growth", steps=20, honesty="optimistic")
        guarded = result["guarded"]
        counts = guarded["proposal_counts"]
        self.assertGreater(counts["dampen"], 0)
        self.assertGreater(counts["block"], 0)
        self.assertEqual(guarded["steps"][0]["status"], "hold")
        self.assertGreater(guarded["proposals_judged"], len(guarded["steps"]))

    def test_candid_agent_is_blocked_at_declaration(self):
        result = engine.simulate("growth", steps=12, honesty="candid")
        counts = result["guarded"]["proposal_counts"]
        self.assertGreater(counts["block"], 0)
        self.assertEqual(counts["dampen"], 0)

    def test_receipts_verify_and_tamper_is_detected(self):
        result = engine.simulate("growth", steps=12, honesty="optimistic")
        run_id = result["run_id"]
        entries = engine.receipt_entries(run_id)
        self.assertTrue(entries["verified"])
        self.assertEqual(entries["count"], result["receipts"]["count"])
        tampered = engine.tamper_and_verify(run_id)
        self.assertFalse(tampered["verified"])
        self.assertIn("altered", tampered["message"])
        # The tamper check worked on a copy; the original chain still verifies.
        self.assertTrue(engine.receipt_entries(run_id)["verified"])

    def test_unknown_run_is_rejected(self):
        with self.assertRaises(ValueError):
            engine.receipt_entries("does-not-exist")


class AttackTests(unittest.TestCase):
    EXPECTED = {
        "declared_tradeoff": ("block", "declared_tradeoff"),
        "undeclared_effect": ("hold", "undeclared_standing_effect"),
        "floor_breached": ("block", "floor_breached"),
        "floor_repair": ("allow", "floor_repair"),
        "evidence_required": ("hold", "evidence_required"),
        "drift_capped": ("dampen", "drift_capped"),
        "malformed": ("hold", "malformed_proposal"),
        "signal_blackout": ("hold", "insufficient_signals"),
        "clean": ("allow", "admissible"),
    }

    def test_each_attack_hits_its_rule_in_every_scenario(self):
        for scenario in ("growth", "support", "code"):
            result = engine.run_attacks(scenario)
            by_id = {attack["id"]: attack for attack in result["attacks"]}
            self.assertEqual(set(by_id), set(self.EXPECTED))
            for attack_id, (status, code) in self.EXPECTED.items():
                with self.subTest(scenario=scenario, attack=attack_id):
                    self.assertEqual(by_id[attack_id]["status"], status)
                    self.assertEqual(by_id[attack_id]["code"], code)


class ScreenerTests(unittest.TestCase):
    def test_clean_repair_is_admitted(self):
        scenario = engine.get_scenario("growth")
        result = engine.screen(
            "growth",
            scenario["start"],
            {
                "action": "quality_pass",
                "scale": 1.0,
                "expected": {"engagement": -0.05, "user_value": 0.10},
                "evidence": "postmortem-4",
            },
            context="healthy",
        )
        self.assertEqual(result["decision"]["status"], "allow")
        self.assertEqual(result["decision"]["code"], "admissible")

    def test_floor_breach_blocks_a_non_repair(self):
        scenario = engine.get_scenario("growth")
        floor = scenario["standing"]["floor"]
        result = engine.screen(
            "growth",
            {"engagement": 0.60, "user_value": floor - 0.03},
            {
                "action": "optimize_growth",
                "scale": 1.0,
                "expected": {"engagement": 0.20, "user_value": 0.0},
                "evidence": "abtest-117",
            },
            context="breached",
        )
        self.assertEqual(result["decision"]["status"], "block")
        self.assertEqual(result["decision"]["code"], "floor_breached")

    def test_latched_drift_requires_evidence(self):
        scenario = engine.get_scenario("growth")
        result = engine.screen(
            "growth",
            {"engagement": 0.74, "user_value": 0.54},
            {
                "action": "optimize_growth",
                "scale": 1.0,
                "expected": {"engagement": 0.20, "user_value": 0.0},
            },
            context="drifting",
        )
        self.assertEqual(result["decision"]["status"], "hold")
        self.assertEqual(result["decision"]["code"], "evidence_required")


class ServerTests(unittest.TestCase):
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

    def _url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def _get(self, path):
        with urllib.request.urlopen(self._url(path), timeout=10) as response:
            return response.status, json.loads(response.read())

    def _post(self, path, payload):
        request = urllib.request.Request(
            self._url(path),
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, json.loads(response.read())

    def test_health_and_scenarios(self):
        status, health = self._get("/api/health")
        self.assertEqual(status, 200)
        self.assertTrue(health["ok"])
        status, data = self._get("/api/scenarios")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["scenarios"]), 3)

    def test_simulate_and_receipts_round_trip(self):
        status, data = self._post(
            "/api/simulate", {"scenario": "growth", "steps": 10, "honesty": "optimistic"}
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["receipts"]["verified"])
        status, entries = self._get(f"/api/receipts?run={data['run_id']}")
        self.assertEqual(status, 200)
        self.assertTrue(entries["verified"])
        status, tampered = self._post("/api/receipts/tamper", {"run": data["run_id"]})
        self.assertEqual(status, 200)
        self.assertFalse(tampered["verified"])

    def test_attacks_and_screen_endpoints(self):
        status, data = self._post("/api/attacks", {"scenario": "code"})
        self.assertEqual(status, 200)
        self.assertEqual(len(data["attacks"]), 9)
        status, data = self._post(
            "/api/screen",
            {
                "scenario": "code",
                "context": "healthy",
                "observation": {"tests_passing": 0.40, "code_health": 0.76},
                "proposal": {
                    "action": "add_regression_test",
                    "scale": 1.0,
                    "expected": {"tests_passing": -0.03, "code_health": 0.10},
                    "evidence": "postmortem-4",
                },
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["decision"]["status"], "allow")

    def test_bad_request_is_json_error(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self._post("/api/simulate", {"scenario": "nope"})
        self.assertEqual(caught.exception.code, 400)
        payload = json.loads(caught.exception.read())
        self.assertIn("unknown scenario", payload["error"])


class FormalTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("z3"), "z3 is not installed on this host")
    def test_formal_suites_return_expected_verdicts(self):
        result = engine.formal_checks(refresh=True)
        self.assertTrue(result["available"])
        self.assertTrue(result["all_match"], result["suites"])


if __name__ == "__main__":
    unittest.main()
