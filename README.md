<h1 align="center">SeedScopePytest</h1>

<p align="center"><strong>Replay one pytest node with the same seed and compare each test phase.</strong></p>

<p align="center"><strong>English</strong> · <a href="README.zh-CN.md">简体中文</a> · <a href="examples/">Examples</a> · <a href="tests/">Tests</a></p>

<p align="center"><img src="assets/banner.svg" alt="Base seed 42 and the example node ID reproduce the 32-bit integer 1955663395." width="960"></p>

**One minute after installation** · Rerun the marked [example test](examples/test_demo.py) with base seed `42`. Compare its receipt with a [recorded run](examples/receipt.json). The final line below comes from the comparison.

```bash
python -m pytest -q --rootdir=examples examples/test_demo.py --seed-scope 42 --seed-receipt replay.json
python seedscopepytest.py --compare examples/receipt.json replay.json
```

```text
MATCH  common=1  missing=0  added=0  changed=0  session_changed=False
```

`MATCH` means the recorded phases and seeds agree. Two identical failures also match. Keep the same pytest root so node IDs stay stable.

<p align="center"><img src="assets/badges.svg" alt="Python 3.11+ · Dependencies 1 · Version 0.1.0 · Ruff 0.17.8 · License 0BSD" width="635"></p>

[Quick start](#quick-start) · [Integration](#integration) · [Data contract](#data-contract) · [CLI reference](#cli-reference) · [Scope and limits](#scope-and-limits) · [Development and verification](#development-and-verification)

## Why SeedScopePytest?

Base seed `42` and node ID `test_demo.py::test_replay` produce `1955663395`. This is the seed in the example receipt. Use the same pytest root when reproducing it so the relative node ID stays identical.

- An earlier test consumes a different number of random draws.
- A failing test gets a different seed when run alone.
- A single exit status hides whether setup, the test or teardown failed.

![Both receipts contain the same seed, three passed phases and exit status zero.](assets/concept.svg)

## Quick start

From the repository root, use Python 3.11+ · `pytest>=8,<10`.

The first command previews a seed. The second runs the marked test and writes `receipt.json` with its phase outcomes.

```bash
python -m pip install .
seedscopepytest --seed-scope 42 --node-id test_demo.py::test_replay
python -m pytest --rootdir=examples examples/test_demo.py --seed-scope 42 --seed-receipt receipt.json
```

![The plain and JSON previews agree. The recorded test also matches its replay.](assets/demo.svg)

See the [integration receipt](examples/integration-receipt.json) for the original example.

## Integration

Mark selected tests with `@pytest.mark.seed_scope`. For each marked item the fixture computes SHA-256 over the decimal base seed, a NUL separator and the UTF-8 node ID, then interprets the first four bytes as a big-endian integer. It snapshots Python’s global random state and restores it in a finally block.

```python
from seedscopepytest import seed_for
from random import Random

seed = seed_for(42, "test_demo.py::test_replay")
assert seed == 1955663395
print(Random(seed).random())
```

The installed `pytest11` entry point loads the plugin. The [example](examples/test_demo.py) checks the generated value against a separate `random.Random(scope_seed)`. To compute the seed without running pytest, use `python seedscopepytest.py --seed-scope 42 --node-id test_demo.py::test_replay`.

After installation, add this step to your workflow.

```yaml
- name: Run marked tests and save seeds
  run: python -m pytest --rootdir=examples examples/test_demo.py --seed-scope 42 --seed-receipt receipt.json
```

### Diagnose a changed replay

Use `compare_receipts(before, after)` on two parsed receipt dictionaries or add `--json` to the comparison command. Each `changed` row carries both seeds and the changed phase outcomes in before/after order. A missing phase is null. `session` records base-seed and exit-code changes. Added and missing IDs remain separate, including parameter changes.

The CLI reads UTF-8 receipts up to 16,000,000 bytes each. Duplicate keys and seeds inconsistent with a node’s ID or base seed are input errors. A test skipped before fixture setup records its derived seed and observed phases even if the random state was never installed.

## Data contract

| Field | Contract |
|---|---|
| `seed_scope` | Explicit pytest marker. The fixture yields `None` for unmarked items. |
| `scope_seed` | Unsigned 32-bit per-test seed for a marked item. |
| `base_seed, exit_status` | The chosen integer and the pytest session result. |
| `tests` | Map keyed by node ID with `seed` and observed phase `outcomes`. |

```json
{
  "base_seed": 42,
  "exit_status": 0,
  "tests": {
    "test_demo.py::test_replay": {
      "seed": 1955663395,
      "outcomes": {
        "setup": "passed",
        "call": "passed",
        "teardown": "passed"
      }
    }
  }
}
```

## CLI reference

| Argument | Behavior |
|---|---|
| `pytest --seed-scope INT` | Base integer seed, default 0. |
| `pytest --seed-receipt FILE` | Write the JSON outcomes to this path after the session. |
| `--node-id ID` | CLI preview for one node. Combine with `--seed-scope` and optionally `--json`. |
| `--compare BEFORE AFTER` | Check two raw JSON receipts. Use `--json` for per-node details. |
| `--version` | Show the release version. |
| `-h, --help` | List options and usage. |

| Exit | Meaning |
|---|---|
| `0` | Seed preview succeeded, receipts matched or pytest passed. |
| `1` | Receipts differed or pytest reported a failing test. |
| `2` | Invalid preview arguments or receipt. For pytest, inspect its own session status in the receipt. |

## Scope and limits

Use serial pytest. Active xdist workers are unsupported. Only Python’s module-level `random` state is restored. NumPy, Torch, custom generators, subprocesses and threads need their own controls. A receipt path is overwritten on each run.

## Development and verification

Use a fresh environment and a clean `dist/` directory. [CI](.github/workflows/ci.yml) covers Python 3.11 and 3.12 on Linux, Windows and macOS.

```bash
python -m pip install build "ruff==0.17.8"
ruff check .
ruff format --check .
python -m build
python -m pip install dist/*.whl
python -m unittest discover -s tests -v
python tools/check_release.py
```

The wheel wildcard above uses Bash. In PowerShell pass the full path to the built wheel.

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [GitHub Actions](https://github.com/llwwx/SeedScopePytest/actions/workflows/ci.yml)

## License

[0BSD](LICENSE)
