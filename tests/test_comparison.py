import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from seedscopepytest import compare_receipts, main, seed_for

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "examples/receipt.json"


class Comparison(unittest.TestCase):
    def setUp(self):
        self.left = json.loads(FIXTURE.read_bytes())
        self.right = copy.deepcopy(self.left)
        self.node = next(iter(self.left["tests"]))
        self.row = self.right["tests"][self.node]

    def diff(self):
        return compare_receipts(self.left, self.right)

    def test_identical_failures_are_reproducible(self):
        self.row["outcomes"]["call"] = "failed"
        self.right["exit_status"] = 1
        self.assertTrue(compare_receipts(self.right, self.right)["match"])
        self.assertEqual(self.diff()["session"], {"exit_status": [0, 1]})

    def test_phase_diff_including_absence(self):
        self.row["outcomes"] = {"setup": "failed", "teardown": "passed"}
        change = self.diff()["changed"][0]
        self.assertEqual(
            change["phases"], {"setup": ["passed", "failed"], "call": ["passed", None]}
        )

    def test_node_rename_changes_derived_seed(self):
        self.right["tests"] = {"new": dict(self.row, seed=seed_for(42, "new"))}
        self.assertEqual(self.diff()["missing"], [self.node])
        self.assertEqual(self.diff()["added"], ["new"])

    def test_seed_drift_and_tampered_record(self):
        self.right["base_seed"] = 43
        with self.assertRaisesRegex(ValueError, "seed does not match"):
            self.diff()
        self.row["seed"] = seed_for(43, self.node)
        self.assertEqual(self.diff()["changed"][0]["phases"], {})
        self.assertFalse(self.diff()["match"])

    def test_invalid_types_and_outcomes(self):
        for patch in (
            dict(seed=True),
            dict(outcomes={"call": "unknown"}),
            dict(outcomes={"bad": "passed"}),
        ):
            self.right["tests"][self.node] = {**self.row, **patch}
            with self.assertRaises(ValueError):
                self.diff()

    def test_cli_drift_and_bad_json(self):
        with (
            tempfile.TemporaryDirectory() as d,
            redirect_stderr(io.StringIO()),
            redirect_stdout(io.StringIO()) as output,
        ):
            path = Path(d) / "other.json"
            self.row["outcomes"]["teardown"] = "failed"
            path.write_text(json.dumps(self.right), encoding="utf8")
            args = ["--compare", str(FIXTURE), str(path), "--json"]
            self.assertEqual(main(args), 1)
            self.assertFalse(json.loads(output.getvalue())["match"])
            for bad in ('{"x":0,"x":1}', "null", "NaN", "Infinity", "1e999", "{"):
                path.write_text(bad, encoding="utf8")
                with self.assertRaises(SystemExit) as error:
                    main(args)
                self.assertEqual(error.exception.code, 2)

    def test_skipped_before_fixture(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "test_skip.py").write_text(
                "import pytest\n@pytest.mark.seed_scope\n@pytest.mark.skip(reason='test')\ndef test_early(): pass\n",
                encoding="utf8",
            )
            env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONPATH=str(ROOT))
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-p",
                    "seedscopepytest",
                    "-q",
                    "--seed-receipt",
                    "out.json",
                ],
                cwd=d,
                env=env,
                check=True,
                capture_output=True,
                timeout=30,
            )
            data = json.loads((p / "out.json").read_bytes())
            self.assertEqual(
                data["tests"]["test_skip.py::test_early"]["outcomes"]["setup"], "skipped"
            )
