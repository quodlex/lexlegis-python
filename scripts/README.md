# Scripts

`scripts/py.sh <python version> <command...>` runs a command in the `python:<version>` Docker image (user: you, `PY_CPUS` default 4, `PY_MEMORY` default 8g). The venv lives in `.venv/<version>`.

    scripts/py.sh 3.12 pip install -e '.[dev]'
    scripts/py.sh 3.12 ruff check . && scripts/py.sh 3.12 ruff format --check .
    scripts/py.sh 3.12 mypy --strict src tests
    scripts/py.sh 3.12 pytest

## Mutation testing

`scripts/mutate.sh [mutant filter ...]` runs `mutmut` over `src/lexlegis` in a Docker container. Never run `mutmut` on the host.

    scripts/mutate.sh                       # all modules
    scripts/mutate.sh 'lexlegis.shrink.*'   # one module

- Limits: `MUTATE_CPUS` (default 4) and `MUTATE_MEM` (default 16g, also used as the swap cap) are hard container limits. `MUTATE_TIMEOUT` (default 3600 seconds) stops a run that takes too long.
- The project is mounted read-only. The script copies it into the container and mutates the copy, so the mutated code never reaches `src/`. The container needs network once per run, for `pip install`.
- The run starts with a pass of the whole test suite to learn which test covers which mutant. This takes about two minutes.
- The output has a count per status, a count per module, then the diff of each mutant that was not killed.
- The settings are in `[tool.mutmut]` in `pyproject.toml`. Two tests are skipped there on purpose: the mypy test on `gen` types (it checks the mutated copy) and one timing test (the mutation tooling makes it slow).
- Tests that start `lexlegis` in a child process use the installed, unmutated package. Only the tests that run in the pytest process can kill a mutant.
