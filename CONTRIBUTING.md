# Contributing

## Before you start

For a large change, open an issue first. To report a security problem, read [SECURITY.md](SECURITY.md) and do not open an issue. All contributors follow the [code of conduct](CODE_OF_CONDUCT.md).

You need Docker. You do not need a local Python. The project runs Python and every tool in containers.

## Run the tests

`scripts/py.sh <python version> <command>` runs a command in a container as your user, with a CPU and memory limit. The project supports Python 3.11, 3.12 and 3.13.

```sh
scripts/py.sh 3.12 pip install -e '.[dev]'
scripts/py.sh 3.12 ruff check .
scripts/py.sh 3.12 ruff format --check .
scripts/py.sh 3.12 mypy --strict src tests
scripts/py.sh 3.12 pytest
scripts/check-package.sh
```

Before you open a pull request, run these on each supported Python version. `scripts/check-package.sh` builds the package and tests it in a clean environment. Set `PY_CPUS` and `PY_MEMORY` to change the limits of a container.

## Mutation testing

`scripts/mutate.sh` runs `mutmut` in a container with a hard CPU and memory cap. Set `MUTATE_CPUS` and `MUTATE_MEM` to change the caps. Do not run `mutmut` on the host. See [scripts/README.md](scripts/README.md).

## Rules for a change

- Read the [architecture rules](doc/rules/architecture.md) and the [testing rules](doc/rules/testing.md). Follow them.
- Keep the public API small. A change to the public API needs an ADR (architecture decision record) in `doc/adr/`.
- The package follows the specification in the [`lexlegis-spec` repository](https://github.com/quodlex/lexlegis-spec), which all languages share. If the package cannot follow a requirement, do not change the specification here. Open an issue.
- For a bug fix, write a test that fails first.
- A new requirement is a user story with Given, When and Then criteria, and each story has an integration test.
- Do not add a dependency for a few lines of code. The core has no runtime dependency.
- Add each new document to the [documentation index](doc/documentation_index.md).
- Add a line to [CHANGELOG.md](CHANGELOG.md) for each change that a user can see.
- Start the commit message with a type, such as `feat:`, `fix:`, `docs:` or `test:`.
- Write documents in plain English: short sentences, active voice, no contractions.
- Do not add private names, secrets or private paths. The project is public.

## Laws are protected

A person who is not the author must approve each change to a law in `laws/`. See [Protect your laws](doc/guide/law-protection.md).

When you contribute, you agree that your work has the [MIT licence](LICENSE).
