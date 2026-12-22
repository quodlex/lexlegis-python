# Release notes: lexlegis 0.1.0 (draft)

**Status: draft.** The owner has not published this version. The version in `pyproject.toml` stays `0.0.0` until the owner decides. The licence is MIT.

This is the first version of lexlegis for Python. It follows version 0.1 of the [lexlegis specification](https://github.com/quodlex/lexlegis-spec/blob/main/doc/spec/lexlegis.md). **The specification is a draft**, so the shape of laws, reports and exit codes can still change in a later version.

## What it does

- You write a law: a class with `given()`, `actions()` and `check(c)`. The package searches for a sequence of calls that breaks the law, shrinks it and shows it with a seed that repeats it.
- Laws run under pytest 9. The command `lexlegis` runs the laws under `laws/` and exits with 0 when each law passed, 1 when a law failed and 2 when laws did not run. It writes a text report and, with `--json=<file>`, the JSON report of the specification. `--law=<name>` runs one law.
- `before_run` and `after_run` reset stored state between runs.
- The package has one runtime dependency: pytest.

## Requirements

- Python 3.11 or later, tested on Linux only. macOS has not been tested, and Windows is not supported.
- pytest 9.

## Things to know

- A pass is not proof. It means only that the search found no failure.
- A later change of the draws or of the shrinking passes changes what a seed gives.
- CI must use the command. Plain `pytest` cannot give exit code 2 for every case, does not detect two laws with one name and writes no JSON report.
- The command ignores `pytest.ini`, `pyproject.toml` settings, `PYTEST_ADDOPTS` and `PYTEST_PLUGINS`, and loads no other plugin. A `conftest.py` is still read. Async actions, `pytest-xdist` and pytest fixtures in a law are not supported.
- `--json=<file>` needs a file system that allows hard links. If it does not, the exit code is 2.
- A report can hold secrets or personal data. Use test data only.
- [`guide/limits.md`](guide/limits.md) lists every limit.

## Install

When the package is published:

    pip install lexlegis

Until then, `pip install .` in a copy of the repository. See the [README](../README.md) for a first law.
