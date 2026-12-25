"""End-to-end CLI checks and edge cases for seedscopepytest."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace

import pytest

from seedscopepytest import main, pytest_configure, seed_for

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def cli(*args, cwd=ROOT):
    return subprocess.run(
        [sys.executable, str(ROOT / "seedscopepytest.py"), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


class TestCLI(unittest.TestCase):
    def test_version_and_module_entry(self):
        direct = cli("--version")
        module = subprocess.run(
            [sys.executable, "-m", "seedscopepytest", "--version"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf8",
            timeout=60,
        )
        for result in (direct, module):
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "seedscopepytest 0.1.0")

    def test_usage_error(self):
        result = cli("--invalid-option")
        self.assertEqual(result.returncode, 2)
        self.assertIn("usage:", result.stderr.lower())

    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_seed_preview_matches_the_receipt(self):
        opts = ["--seed-scope", "42", "--node-id", "test_demo.py::test_replay"]
        self.assertEqual(cli(*opts).stdout.strip(), "1955663395")
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main([*opts, "--json"]), 0)
        self.assertEqual(
            json.loads(out.getvalue()),
            {"nodeid": "test_demo.py::test_replay", "base_seed": 42, "seed": 1955663395},
        )
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main([]), 0)
        self.assertIn("Install plugin", out.getvalue())
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            main(["--json"])
        self.assertEqual(error.exception.code, 2)

    def test_parallel_workers_are_rejected(self):
        config = SimpleNamespace(
            option=SimpleNamespace(numprocesses=2), addinivalue_line=lambda *_: None
        )
        with self.assertRaisesRegex(pytest.UsageError, "serial"):
            pytest_configure(config)

    def test_failed_test_restores_random_and_records_phases(self):
        source = """import pytest, random
original=random.getstate()

@pytest.mark.seed_scope
def test_fails(scope_seed):
    assert random.random()==random.Random(scope_seed).random()
    pytest.fail("intentional")

def test_plain(scope_seed):
    assert scope_seed is None
    assert random.getstate()==original
"""
        (self.root / "test_order.py").write_text(source, encoding="utf8")
        env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONPATH=str(ROOT))
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "seedscopepytest",
            "-q",
            "--seed-scope",
            "0",
            "--seed-receipt",
            "run.json",
        ]
        result = subprocess.run(
            cmd, cwd=self.root, env=env, capture_output=True, text=True, timeout=40
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("1 passed", result.stdout)
        obj = json.loads((self.root / "run.json").read_text(encoding="utf8"))
        self.assertEqual(obj["exit_status"], 1)
        self.assertEqual(list(obj["tests"]), ["test_order.py::test_fails"])
        row = obj["tests"]["test_order.py::test_fails"]
        self.assertEqual(
            row["outcomes"], {"setup": "passed", "call": "failed", "teardown": "passed"}
        )
        self.assertEqual(row["seed"], seed_for(0, "test_order.py::test_fails"))

    def test_marked_fixture_restores_state_even_when_closed(self):
        import random

        from seedscopepytest import scope_seed

        request = SimpleNamespace(
            node=SimpleNamespace(nodeid="test.py::name", get_closest_marker=lambda _: True),
            config=SimpleNamespace(_scope_records={}, getoption=lambda _: 42),
        )
        original = random.getstate()
        it = scope_seed.__wrapped__(request)
        try:
            self.assertEqual(next(it), seed_for(42, "test.py::name"))
            self.assertNotEqual(random.getstate(), original)
        finally:
            it.close()
        self.assertEqual(original, random.getstate())

    def test_seed_cli_has_same_default_as_plugin(self):
        with redirect_stdout(io.StringIO()) as text:
            self.assertEqual(main(["--node-id", "demo.py::check"]), 0)
        self.assertEqual(int(text.getvalue()), seed_for(0, "demo.py::check"))

    def test_unmarked_fixture_yields_none_without_modifying_random(self):
        import random

        from seedscopepytest import scope_seed

        request = SimpleNamespace(node=SimpleNamespace(get_closest_marker=lambda _: None))
        before = random.getstate()
        self.assertEqual(list(scope_seed.__wrapped__(request)), [None])
        self.assertEqual(random.getstate(), before)

    def test_session_receipt_and_phase_filter(self):
        from unittest.mock import Mock

        from seedscopepytest import (
            pytest_addoption,
            pytest_runtest_makereport,
            pytest_sessionfinish,
        )

        parser = Mock()
        pytest_addoption(parser)
        self.assertEqual(parser.getgroup.return_value.addoption.call_count, 2)
        target = self.root / "receipt.json"
        options = {"--seed-scope": 0, "--seed-receipt": str(target)}
        config = SimpleNamespace(
            option=SimpleNamespace(), addinivalue_line=lambda *_: None, getoption=options.get
        )
        pytest_configure(config)
        config._scope_records["one"] = {"seed": 42, "outcomes": {}}
        for node in ["one", "unmarked"]:
            report = SimpleNamespace(when="setup", outcome="skipped")
            item = SimpleNamespace(nodeid=node, config=config)
            generator = pytest_runtest_makereport(item, None)
            next(generator)
            with self.assertRaises(StopIteration):
                generator.send(SimpleNamespace(get_result=lambda result=report: result))
        session = SimpleNamespace(config=config)
        pytest_sessionfinish(session, 0)
        obj = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(obj["tests"], {"one": {"seed": 42, "outcomes": {"setup": "skipped"}}})
        options["--seed-receipt"] = None
        pytest_sessionfinish(session, 2)
        self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["exit_status"], 0)
