import hashlib
import json
import random
from pathlib import Path

import pytest


def seed_for(base, nodeid):
    return int.from_bytes(hashlib.sha256(f"{base}\0{nodeid}".encode()).digest()[:4], "big")


def pytest_addoption(parser):
    g = parser.getgroup("seed-scope")
    g.addoption("--seed-scope", type=int, default=0)
    g.addoption("--seed-receipt", default=None)


def pytest_configure(config):
    config.addinivalue_line("markers", "seed_scope: isolate Python random state")
    config._scope_records = {}
    if getattr(config.option, "numprocesses", None):
        raise pytest.UsageError("SeedScopePytest supports serial runs only")


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    # Skips and setup failures may precede autouse fixture execution.
    if item.get_closest_marker("seed_scope") is not None:
        seed = seed_for(item.config.getoption("--seed-scope"), item.nodeid)
        item.config._scope_records[item.nodeid] = {"seed": seed, "outcomes": {}}


@pytest.fixture(autouse=True)
def scope_seed(request):
    marked = request.node.get_closest_marker("seed_scope") is not None
    if not marked:
        yield None
        return
    seed = seed_for(request.config.getoption("--seed-scope"), request.node.nodeid)
    request.config._scope_records[request.node.nodeid] = {"seed": seed, "outcomes": {}}
    state = random.getstate()
    random.seed(seed)
    try:
        yield seed
    finally:
        random.setstate(state)


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    r = item.config._scope_records.get(item.nodeid)
    if r is not None:
        r["outcomes"][report.when] = report.outcome


def pytest_sessionfinish(session, exitstatus):
    path = session.config.getoption("--seed-receipt")
    if path:
        dest = Path(path)
        dest.write_text(
            json.dumps(
                {
                    "base_seed": session.config.getoption("--seed-scope"),
                    "exit_status": int(exitstatus),
                    "tests": session.config._scope_records,
                },
                indent=2,
            )
            + "\n",
            encoding="utf8",
        )


_PHASES = ("setup", "call", "teardown")


def _validate(receipt):
    if (
        not isinstance(receipt, dict)
        or type(receipt.get("base_seed")) is not int
        or type(receipt.get("exit_status")) is not int
        or not isinstance(receipt.get("tests"), dict)
    ):
        raise ValueError("expected a pytest seed receipt")
    for node, row in receipt["tests"].items():
        if not isinstance(node, str) or not node or not isinstance(row, dict):
            raise ValueError("invalid test record")
        if type(row.get("seed")) is not int or row["seed"] != seed_for(receipt["base_seed"], node):
            raise ValueError(f"recorded seed does not match node ID {node!r}")
        phases = row.get("outcomes")
        if not isinstance(phases, dict) or any(
            k not in _PHASES or v not in ("passed", "failed", "skipped") for k, v in phases.items()
        ):
            raise ValueError(f"invalid outcomes for {node!r}")


def compare_receipts(before, after):
    """Compare recorded outcomes. Identical failures are also reproducible."""
    _validate(before)
    _validate(after)
    left, right = before["tests"], after["tests"]
    common = left.keys() & right.keys()
    changed = []
    for node in sorted(common):
        a, b = left[node], right[node]
        phases = {
            phase: [a["outcomes"].get(phase), b["outcomes"].get(phase)]
            for phase in _PHASES
            if a["outcomes"].get(phase) != b["outcomes"].get(phase)
        }
        if phases or a["seed"] != b["seed"]:
            changed.append({"nodeid": node, "seeds": [a["seed"], b["seed"]], "phases": phases})
    session = {
        k: [before[k], after[k]] for k in ("base_seed", "exit_status") if before[k] != after[k]
    }
    missing = sorted(left.keys() - right.keys())
    added = sorted(right.keys() - left.keys())
    return {
        "match": not (missing or added or changed or session),
        "common": len(common),
        "missing": missing,
        "added": added,
        "changed": changed,
        "session": session,
    }


def _load_receipt(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate receipt key")
            result[key] = value
        return result

    def reject(token):
        raise ValueError(f"invalid receipt number {token}")

    with path.open("rb") as f:
        raw = f.read(16_000_001)
    if len(raw) > 16_000_000:
        raise ValueError("receipt exceeds 16 MB")
    return json.loads(
        raw.decode("utf8"), object_pairs_hook=unique, parse_constant=reject, parse_float=reject
    )


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="Preview the Python seed for a pytest node ID.")
    parser.add_argument("--version", action="version", version="seedscopepytest 0.1.0")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--compare",
        nargs=2,
        type=Path,
        metavar=("BEFORE", "AFTER"),
        help="Check seeds and compare recorded phases without rerunning pytest",
    )
    mode.add_argument("--node-id", help="Exact pytest node ID including any parameters")
    parser.add_argument("--seed-scope", type=int, default=0, help="Base seed, as passed to pytest")
    parser.add_argument("--json", action="store_true", help="Include both seed inputs")
    opts = parser.parse_args(argv)
    if opts.compare:
        if opts.seed_scope != 0:
            parser.error("comparison reads the base seeds from both receipts")
        try:
            result = compare_receipts(*(_load_receipt(path) for path in opts.compare))
        except (OSError, ValueError, RecursionError) as exc:
            parser.error(str(exc))
        if opts.json:
            print(json.dumps(result, indent=2))
        else:
            verdict = "MATCH" if result["match"] else "DIFFER"
            print(
                f"{verdict}  common={result['common']}  missing={len(result['missing'])}  added={len(result['added'])}  changed={len(result['changed'])}  session_changed={bool(result['session'])}"
            )
        return int(not result["match"])
    if opts.node_id is None and not opts.json and opts.seed_scope == 0:
        print("Install plugin and run pytest --seed-scope 123 --seed-receipt receipt.json")
        return 0
    if not opts.node_id:
        parser.error("provide a nonempty --node-id")
    seed = seed_for(opts.seed_scope, opts.node_id)
    if opts.json:
        print(json.dumps({"base_seed": opts.seed_scope, "nodeid": opts.node_id, "seed": seed}))
    else:
        print(seed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
