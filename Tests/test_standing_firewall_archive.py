"""Tests for the RICA integrated-state bundle the console ships with.

The console is one artifact in a chain of ten checkpoints plus the original
module archives they preserve. These tests hold the console to indexing that
bundle honestly: every nested level reached, every published digest recomputed,
and the bundle's own discrepancies reported rather than smoothed over.
"""

from __future__ import annotations

import json
import threading
import unittest
import urllib.error
import urllib.request

from StandingFirewall import archive, server

#: The bundle is a fixed artifact; pinning its digest keeps the console's
#: claims tied to the bytes a reviewer was handed.
EXPECTED_SHA256 = "051f0dbcc80a0a0c8e0cdd14cc26ce6d31ef076c92e9bfede712aca5005d6717"

TOP = "RICA_Full_Integrated_State_059"


class BundleIndexTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = archive.index()
        cls.summary = cls.bundle.summary()

    def test_the_bundle_is_the_one_that_was_handed_over(self):
        self.assertEqual(self.summary["bundle"]["sha256"], EXPECTED_SHA256)

    def test_every_nested_level_is_indexed(self):
        bundle = self.summary["bundle"]
        self.assertGreaterEqual(bundle["archives"], 58)
        self.assertGreaterEqual(bundle["files"], 1400)
        self.assertGreaterEqual(bundle["depth"], 13)

    def test_the_chain_runs_newest_first(self):
        names = [item["name"] for item in self.summary["checkpoints"]]
        self.assertEqual(len(names), 10, names)
        self.assertEqual(names[0], "RICA_Full_Integrated_State_059.zip")
        self.assertEqual(names[-1], "RICA_Full_Connected_State_050.zip")

    def test_every_checkpoint_publishes_something_verifiable(self):
        for item in self.summary["checkpoints"]:
            with self.subTest(checkpoint=item["name"]):
                self.assertGreater(item["checked"], 0)

    def test_the_eight_newer_checkpoints_record_a_status(self):
        # 057 and 050 predate the receipt convention; they carry a digest list only.
        statuses = [item["name"] for item in self.summary["checkpoints"] if item["status"]]
        self.assertEqual(len(statuses), 8, statuses)

    def test_published_digests_are_recomputed(self):
        verification = self.summary["verification"]
        self.assertGreater(verification["checked"], 900)
        for discrepancy in verification["discrepancies"]:
            self.assertTrue(discrepancy["archive"])
            self.assertTrue(discrepancy["entry"])
            self.assertIn(discrepancy["problem"], {"digest differs", "not in archive"})

    def test_the_bundles_own_discrepancies_are_reported_not_hidden(self):
        archives = {item["archive"] for item in self.summary["verification"]["discrepancies"]}
        self.assertTrue(
            any(path.endswith("RICA_Full_Integrated_State_055.zip") for path in archives),
            archives,
        )
        self.assertTrue(
            any("RICA_Integrated_Replay_018.zip" in path for path in archives), archives
        )
        self.assertFalse(self.summary["verification"]["verified"])

    def test_the_spine_verifies_apart_from_the_one_stale_self_entry(self):
        failing = [item["name"] for item in self.summary["checkpoints"] if item["failures"]]
        self.assertEqual(failing, ["RICA_Full_Integrated_State_055.zip"])

    def test_obligations_come_from_the_newest_tally(self):
        obligations = self.summary["obligations"]
        self.assertEqual(len(obligations), 20)
        self.assertEqual(self.summary["obligation_counts"]["PENDING"], 14)
        self.assertTrue(all(row["obligation"] for row in obligations))

    def test_the_comparator_receipt_travels_with_the_bundle(self):
        comparator = self.summary["comparator"]
        self.assertEqual(comparator["cycle"], "RICA-STRONG-COMPARATOR-059")
        self.assertEqual(comparator["case_count"], 9)
        self.assertEqual(len(comparator["cases"]), 9)
        self.assertEqual(comparator["outcome"]["different"], 0)
        self.assertEqual(
            comparator["outcome"]["claim"],
            "NO_SECURITY_ADVANTAGE_DEMONSTRATED_OVER_MATCHED_STRONG_BASELINE",
        )

    def test_prior_art_patent_and_translator_material_are_indexed(self):
        self.assertEqual(len(self.summary["prior_art"]), 5)
        self.assertTrue(
            all(item["url"].startswith("http") for item in self.summary["prior_art"])
        )
        self.assertEqual(len(self.summary["patent"]["excerpts"]), 10)
        self.assertEqual(len(self.summary["translator"]), 5)

    def test_preserved_archives_are_listed_separately_from_the_spine(self):
        self.assertGreaterEqual(len(self.summary["preserved"]), 40)
        self.assertTrue(all(item["files"] > 0 for item in self.summary["preserved"]))


class EntryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundle = archive.index()

    def _id(self, path: str) -> int:
        for node in self.bundle.nodes:
            if self.bundle.logical_path(node["id"]) == path:
                return node["id"]
        self.fail(f"{path} is not indexed")

    def test_a_receipt_reads_back_byte_for_byte(self):
        node_id = self._id(f"{TOP}/replay_059/receipt_059.json")
        payload = archive.content(node_id)
        self.assertTrue(payload["text"])
        receipt = json.loads(payload["content"])
        self.assertEqual(receipt["cycle"], "RICA-STRONG-COMPARATOR-059")
        self.assertEqual(len(payload["sha256"]), 64)

    def test_a_nested_archive_reads_as_an_archive(self):
        node_id = self._id(
            f"{TOP}/previous_full_checkpoint/RICA_Full_Integrated_State_058.zip"
        )
        payload = archive.content(node_id)
        self.assertEqual(payload["kind"], "archive")
        self.assertGreater(payload["entries"], 0)

    def test_directories_are_not_files(self):
        node_id = self._id(f"{TOP}/replay_059")
        with self.assertRaises(ValueError):
            archive.content(node_id)

    def test_unknown_entries_are_rejected(self):
        with self.assertRaises(ValueError):
            archive.content(10**6)


class ArchiveEndpointTests(unittest.TestCase):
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

    def test_summary_endpoint_serves_the_chain(self):
        with urllib.request.urlopen(
            f"http://127.0.0.1:{self.port}/api/archive", timeout=30
        ) as response:
            self.assertEqual(response.status, 200)
            data = json.loads(response.read())
        self.assertEqual(len(data["checkpoints"]), 10)
        self.assertGreater(data["verification"]["checked"], 900)

    def test_file_endpoint_serves_an_entry(self):
        node_id = next(
            node["id"]
            for node in archive.index().nodes
            if archive.index().logical_path(node["id"]) == f"{TOP}/replay_059/README.md"
        )
        with urllib.request.urlopen(
            f"http://127.0.0.1:{self.port}/api/archive/file?id={node_id}", timeout=30
        ) as response:
            self.assertEqual(response.status, 200)
            data = json.loads(response.read())
        self.assertIn("matched-feature strong comparator", data["content"])

    def test_bad_entry_id_is_a_client_error(self):
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(
                f"http://127.0.0.1:{self.port}/api/archive/file?id=nope", timeout=10
            )
        self.assertEqual(caught.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
