"""Bounded real-CLI tests; networking denied in parent and CLI children."""
import copy
import json
from pathlib import Path
import socket
import tempfile
import unittest

import offline_cli  # Installs the network audit guard before tests run.
import runner


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=runner.ROOT)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.fixtures = self.root / "fixtures"
        self.fixtures.mkdir()
        for source in (runner.ROOT / "fixtures").glob("*.sql"):
            (self.fixtures / source.name).write_bytes(source.read_bytes())
        self.manifest = self.root / "manifest.json"
        self.data = json.loads((runner.ROOT / "manifest.json").read_text())

    def evaluate(self):
        self.manifest.write_text(json.dumps(self.data), encoding="utf-8")
        return runner.run(self.manifest, self.fixtures)

    def test_all_fixtures_and_stable_order(self):
        first, status = self.evaluate()
        self.assertEqual(status, 0)
        self.assertEqual(first, self.evaluate()[0])
        records = first["records"]
        self.assertEqual([r["id"] for r in records], sorted(r["id"] for r in records))
        self.assertEqual(len(records), 4)
        self.assertEqual(len({p.read_bytes() for p in self.fixtures.glob("*.sql")}), 4)
        self.assertEqual([r["observed"] for r in records].count("clean"), 2)
        documented = next(r for r in records if r["id"] == "damaged-documented")
        self.assertEqual(documented["exit_status"], 1)
        self.assertEqual(documented["diagnostics"], [{"code": "PRS", "line": 1,
                         "position": 10, "description":
                         "Line 1, Position 10: Found unparsable section: '2 3'"}])

    def test_flipped_expectation(self):
        self.data["fixtures"][0]["expected"] = "clean"
        report, status = self.evaluate()
        self.assertEqual(status, 1)
        self.assertTrue(any(not r["match"] for r in report["records"]))

    def test_clean_replacement_rejects_missing_prs(self):
        (self.fixtures / "damaged.sql").write_bytes((self.fixtures / "clean.sql").read_bytes())
        report, status = self.evaluate()
        self.assertEqual(status, 1)
        record = next(r for r in report["records"] if r["id"] == "damaged-documented")
        self.assertEqual(record["observed"], "clean")
        self.assertFalse(record["match"])
        self.assertEqual(record["diagnostics"], [])

    def test_invalid_dialect_never_counts_as_prs(self):
        result = runner.parse_sql("select 1 2 3\nfrom my_table\n", "invalid_dialect")
        self.assertEqual(result["observed"], "configuration_error")
        self.assertNotEqual(result["exit_status"], 0)
        self.assertEqual(result["diagnostics"], [])
        self.data["fixtures"][0]["dialect"] = "invalid_dialect"
        self.assertEqual(self.evaluate()[1], 2)

    def test_bad_manifests(self):
        original = copy.deepcopy(self.data)
        mutations = [("id", original["fixtures"][1]["id"]), ("file", "missing.sql"),
                     ("file", "../outside.sql"), ("expected", "unknown"),
                     ("dialect", "postgres"), ("file", str(self.root.resolve()))]
        for key, value in mutations:
            with self.subTest(key=key, value=value):
                self.data = copy.deepcopy(original)
                self.data["fixtures"][0][key] = value
                first = self.evaluate()
                self.assertEqual(first, self.evaluate())
                self.assertEqual(first[1], 2)
                self.assertEqual(first[0]["error"], "configuration_error")
        self.data = {"version": 99, "fixtures": []}
        self.assertEqual(self.evaluate()[1], 2)

    def test_symlink_escape(self):
        outside = self.root / "outside.sql"
        outside.write_text("select 1;", encoding="utf-8")
        link = self.fixtures / "escape.sql"
        try:
            link.symlink_to(outside)
        except OSError as error:
            self.skipTest(f"OS denies symlink creation: {error}")
        self.data["fixtures"][0]["file"] = "escape.sql"
        self.assertEqual(self.evaluate()[1], 2)

    def test_network_denied(self):
        with self.assertRaisesRegex(RuntimeError, "Network access is forbidden"):
            socket.socket()


if __name__ == "__main__":
    unittest.main(verbosity=2)
