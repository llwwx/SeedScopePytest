# SeedScopePytest

> Derive replayable per-test seeds and restore the Python random state.

![Actual verification receipt](assets/demo.svg)

[中文说明](README.zh-CN.md) · [Tests](tests/) · [License](LICENSE)

## Install

Python 3.11+.

```sh
python -m pip install .
```

## Use

Install, then mark tests with `@pytest.mark.seed_scope`. Run `pytest --seed-scope 123 --seed-receipt receipt.json`. The fixture `scope_seed` yields the derived uint32; marked tests use it for Python random automatically. Pytest entry point loads plugin.

## Scope and limits

Only explicitly marked tests are seeded. Restores Python random state; not NumPy, Torch, threads or subprocesses. Receipt records setup/call/teardown outcomes and seed, not test values. Serial runs only; xdist unsupported.

## Verification

```sh
python -m unittest discover -s tests -v
python -m pip install build
python -m build
```



License: 0BSD.

See [actual local integration receipt](examples/integration-receipt.json).
