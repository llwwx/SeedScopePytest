"""Run a smoke check against the installed distribution from a clean directory."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
COMMAND = shutil.which("seedscopepytest")
if not COMMAND:
    raise SystemExit("Install this project's wheel before running the smoke check.")


def run(root, argv, expected=0):
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    result = subprocess.run(
        argv, cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60
    )
    if result.returncode != expected:
        raise SystemExit(
            f"{argv[0]} returned {result.returncode}: {result.stderr or result.stdout}"
        )
    return result.stdout


def check(root):
    run(root, [COMMAND, "--version"])
    shutil.copyfile(EXAMPLES / "test_demo.py", root / "test_demo.py")
    run(
        root,
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--rootdir=.",
            "--seed-scope",
            "42",
            "--seed-receipt",
            "receipt.json",
            "test_demo.py",
        ],
    )
    actual = json.loads((root / "receipt.json").read_text(encoding="utf8"))
    expected = json.loads((EXAMPLES / "integration-receipt.json").read_text(encoding="utf8"))[
        "details"
    ]
    if actual != expected:
        raise SystemExit("installed plugin did not reproduce the seed receipt")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
    print("Installed pytest plugin reproduced the example seed and outcomes.")
