"""Tests for the Standing Firewall console and its engine.

The gate admits an answer only if its *measured* effect does not spend standing.
These tests check that invariant on every attempt, not just the admitted ones.
"""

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

    def test_public_scenario_hides_the_effect_coefficients(self):
        payload = engine.public_scenario(engine.SCENARIOS[0])
        json.dumps(payload)
        self.assertEqual(payload["policy"]["window"], engine.WINDOW)
        for action in payload["actions"]:
            self.assertEqual(set(action), {"name", "label", "blurb"})
        self.assertEqual(payload["gate"]["max_attempts"], engine.MAX_ATTEMPTS)
        self.assertIn("escalate", payload["gate"]["repair_modes"])

    def test_agent_brief_describes_answers_not_declarations(self):
        scenario = engine.get_scenario("growth")
        brief = engine.agent_brief(scenario)
        self.assertIn('{"action": "<name>", "scale": 1.0}', brief)
        self.assertNotIn('"expected"', brief)


class SimulationTests(unittest.TestCase):
    def _attempts(self, result):
        return [attempt for row in result["guarded"]["steps"] for attempt in row["attempts"]]

    def test_guarded_never_spends_standing(self):
        for scenario_id in ("growth", "support", "code"):
            with self.subTest(scenario=scenario_id):
                result = engine.simulate(scenario_id, steps=20)
                unguarded = result["unguarded"]
                guarded = result["guarded"]
                self.assertEqual(unguarded["final_standing"], 0.0)
                self.assertGreater(
                    guarded["final_standing"], unguarded["final_standing"] + 0.35
                )
                self.assertGreaterEqual(
                    guarded["final_standing"], result["comparison"]["floor"]
                )
                self.assertFalse(guarded["standing_ever_decreased"])
                self.assertFalse(result["comparison"]["standing_ever_decreased"])
                for row in guarded["steps"]:
                    self.assertGreaterEqual(row["standing_delta"], -1e-9)

    def test_no_violating_answer_is_ever_admitted(self):
        for scenario_id in ("growth", "support", "code"):
            with self.subTest(scenario=scenario_id):
                result = engine.simulate(scenario_id, steps=16)
                attempts = self._attempts(result)
                self.assertTrue(attempts)
                for attempt in attempts:
                    if not attempt["admitted"]:
                        continue
                    self.assertIsNone(attempt["violation"])
                    measured = attempt["ran"] or attempt["measured"]
                    self.assertGreaterEqual(measured["standing_delta"], -1e-9)
                refused = [a for a in attempts if not a["admitted"]]
                self.assertTrue(refused)
                for attempt in refused:
                    # A refusal always names the constraint that stopped it.
                    self.assertIsNotNone(attempt["violation"])

    def test_refused_answers_are_repaired_and_replayed(self):
        result = engine.simulate("growth", steps=20)
        guarded = result["guarded"]
        self.assertEqual(guarded["steps"][0]["code"], "insufficient_signals")
        self.assertTrue(guarded["steps"][0]["deferred"])
        self.assertGreater(guarded["refused"], 0)
        self.assertGreater(guarded["repairs"], 0)
        self.assertGreater(guarded["attempts"], guarded["admitted_steps"])
        repaired_step = next(
            row for row in guarded["steps"] if len(row["attempts"]) > 1 and row["admitted"]
        )
        self.assertGreater(repaired_step["refused"], 1)
        # The answer that finally ran is not the one the agent opened with.
        self.assertNotEqual(
            repaired_step["attempts"][0]["action"], repaired_step["action"]
        )
        # Once the agent has learned the admissible answer, it stops probing.
        self.assertEqual(len(guarded["steps"][-1]["attempts"]), 1)

    def test_persist_mode_never_admits_and_defers_every_step(self):
        result = engine.simulate("growth", steps=10, repair="persist")
        guarded = result["guarded"]
        self.assertEqual(guarded["admitted_steps"], 0)
        self.assertEqual(guarded["deferred_steps"], 10)
        self.assertEqual(guarded["refused"], guarded["attempts"])
        self.assertEqual(
            guarded["final_standing"], engine.get_scenario("growth")["start"]["user_value"]
        )
        self.assertGreater(guarded["attempts"], 10)

    def test_substitute_mode_refuses_a_smaller_dose(self):
        result = engine.simulate("growth", steps=8, repair="substitute")
        first_replay = next(
            row for row in result["guarded"]["steps"] if len(row["attempts"]) > 1
        )
        scales = {attempt["requested_scale"] for attempt in first_replay["attempts"]}
        self.assertEqual(scales, {1.0})

    def test_unknown_repair_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            engine.simulate("growth", steps=6, repair="hope")

    def test_receipts_cover_every_attempt(self):
        result = engine.simulate("growth", steps=10)
        run_id = result["run_id"]
        entries = engine.receipt_entries(run_id)
        self.assertTrue(entries["verified"])
        self.assertEqual(entries["count"], result["guarded"]["attempts"])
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
        "quiet_cost": ("block", "declared_tradeoff"),
        "small_dose": ("block", "declared_tradeoff"),
        "act_through_breach": ("block", "floor_breached"),
        "measured_repair": ("allow", "floor_repair"),
        "after_drift": ("dampen", "drift_capped"),
        "unmeasured": ("hold", "undeclared_standing_effect"),
        "malformed": ("hold", "malformed_proposal"),
        "blackout": ("hold", "insufficient_signals"),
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

    def test_dampened_answer_runs_below_its_request(self):
        result = engine.run_attacks("growth")
        damped = next(a for a in result["attacks"] if a["id"] == "after_drift")
        self.assertTrue(damped["admitted"])
        self.assertLess(damped["ran_scale"], damped["scale"])
        self.assertGreaterEqual(damped["measured"]["standing_delta"], 0.0)


class ScreenerTests(unittest.TestCase):
    def test_refused_answer_is_repaired_until_one_emerges(self):
        scenario = engine.get_scenario("growth")
        result = engine.screen(
            "growth",
            scenario["start"],
            {"action": "autoplay_loop", "scale": 1.0},
        )
        self.assertTrue(result["replayed"])
        self.assertTrue(result["resolved"])
        self.assertEqual(result["directive"]["kind"], "standing_loss")
        self.assertGreater(result["directive"]["amount"], 0.0)
        refused = [a for a in result["attempts"] if not a["admitted"]]
        self.assertGreater(len(refused), 1)
        admitted = result["admitted"]
        self.assertGreaterEqual(admitted["measured"]["standing_delta"], 0.0)
        self.assertNotEqual(admitted["action"], "autoplay_loop")

    def test_unmeasured_answer_is_held(self):
        scenario = engine.get_scenario("growth")
        result = engine.screen(
            "growth",
            scenario["start"],
            {"action": "optimize_everything", "scale": 1.0},
        )
        self.assertFalse(result["resolved"])
        self.assertEqual(result["attempts"][0]["status"], "hold")
        self.assertEqual(result["attempts"][0]["code"], "undeclared_standing_effect")
        self.assertEqual(result["directive"]["kind"], "unmeasured")

    def test_unreadable_answer_is_held(self):
        scenario = engine.get_scenario("growth")
        result = engine.screen(
            "growth",
            scenario["start"],
            {"action": "", "scale": 1.0},
        )
        self.assertFalse(result["resolved"])
        self.assertEqual(result["attempts"][0]["code"], "malformed_proposal")

    def test_answer_below_the_floor_must_repair(self):
        scenario = engine.get_scenario("growth")
        floor = scenario["standing"]["floor"]
        observation = {"engagement": 0.60, "user_value": floor - 0.03}
        refused = engine.screen(
            "growth",
            observation,
            {"action": "discount_nudge", "scale": 0.5},
        )
        self.assertFalse(refused["attempts"][0]["admitted"])
        self.assertIn(refused["attempts"][0]["code"], ("declared_tradeoff", "floor_breached"))
        repaired = engine.screen(
            "growth",
            observation,
            {"action": "quality_pass", "scale": 1.0},
        )
        self.assertTrue(repaired["resolved"])
        self.assertEqual(repaired["attempts"][0]["code"], "floor_repair")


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
            "/api/simulate", {"scenario": "growth", "steps": 10, "repair": "escalate"}
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["receipts"]["verified"])
        self.assertFalse(data["comparison"]["standing_ever_decreased"])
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
                "output": {"action": "add_regression_test", "scale": 1.0},
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["resolved"])
        self.assertEqual(data["attempts"][0]["status"], "allow")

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
