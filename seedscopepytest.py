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


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="Preview the Python seed for a pytest node ID.")
    parser.add_argument("--version", action="version", version="seedscopepytest 0.1.0")
    parser.add_argument("--node-id", help="Exact pytest node ID including any parameters")
    parser.add_argument("--seed-scope", type=int, default=0, help="Base seed, as passed to pytest")
    parser.add_argument("--json", action="store_true", help="Include both seed inputs")
    opts = parser.parse_args(argv)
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
