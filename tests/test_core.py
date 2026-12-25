import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from seedscopepytest import seed_for


class TestPytest(unittest.TestCase):
    def test_seed(self):
        self.assertEqual(seed_for(1, "x"), seed_for(1, "x"))
        self.assertNotEqual(seed_for(1, "x"), seed_for(1, "y"))

    def test_actual_pytest(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "test_demo.py").write_text(
                "import pytest,random\n@pytest.mark.seed_scope\ndef test_marked(scope_seed):\n    assert random.random()==random.Random(scope_seed).random()\ndef test_plain(scope_seed):\n    assert scope_seed is None\n",
                encoding="utf8",
            )
            env = dict(
                os.environ,
                PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                PYTHONPATH=str(Path(__file__).resolve().parents[1]),
            )
            args = [
                sys.executable,
                "-m",
                "pytest",
                "-p",
                "seedscopepytest",
                "-q",
                "--seed-scope",
                "18",
                "--seed-receipt",
                "receipt.json",
            ]
            subprocess.run(args, cwd=p, env=env, check=True, capture_output=True, timeout=30)
            a = json.loads((p / "receipt.json").read_text())
            subprocess.run(args, cwd=p, env=env, check=True, capture_output=True, timeout=30)
            b = json.loads((p / "receipt.json").read_text())
            self.assertEqual(a, b)
            self.assertEqual(a["tests"]["test_demo.py::test_marked"]["outcomes"]["call"], "passed")
            self.assertEqual(len(a["tests"]), 1)
