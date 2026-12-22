# ADR: Public API, package and build

## Status

ACCEPTED (2026-12-22)

## RACI

| Who | Role | RACI |
| --- | --- | --- |
| Project owner | Author and sole engineer | R, A |

## Context

The [specification](https://github.com/quodlex/lexlegis-spec/blob/main/doc/spec/lexlegis.md#shape) lists the parts of a law and their names. A library changes only the letter case and syntax that its language requires ([spec ADR 0003](https://github.com/quodlex/lexlegis-spec/blob/main/doc/adr/0003-one-shape-for-all-languages.md)). Python uses snake case for functions and methods and CapWords for classes.

## Decision

### Names

| Spec | Python |
| --- | --- |
| `Law` | `Law`, a base class |
| `given`, `actions`, `when`, `check`, `rejections` | methods with the same names, in snake case where needed |
| `action(name, inputs, call)` | `action(name, inputs, call)` |
| `runs`, `maxActions` | `runs()`, `max_actions()` |
| `beforeRun`, `afterRun` | `before_run`, `after_run` |
| `Gen.int`, `Gen.bool`, `Gen.string`, `Gen.choice` | `Gen.int`, `Gen.bool`, `Gen.string`, `Gen.choice` (static methods) |

Inside the body of `Gen`, the names `int` and `bool` are the static methods, so a later annotation `x: int` there means the method. A check on 2026-12-22 showed that `mypy --strict` rejects it (`Function "Gen.int" is not valid as a type`). The module that defines `Gen` imports `builtins` and annotates with `builtins.int` and `builtins.bool`. A test runs `mypy --strict` on it.

`when` is a method that the law calls on an action, as in the other libraries. The exact signatures are in the law authoring PRD.

### Package

- The import name is `lexlegis`. On 2026-12-22 `https://pypi.org/pypi/lexlegis/json` returned 404, so the distribution name `lexlegis` is free. Claim it early with a first release.
- The minimum Python version is 3.11, because Python 3.10 reaches end of life in October 2026. The package depends on `pytest>=9,<10`, which requires Python 3.10 or later (`requires_python` of pytest 9.2.0). CI tests every supported minor version.
- The core (`lexlegis`) has no runtime dependency and imports neither pytest nor a database or application framework.
- The pytest glue is `lexlegis.pytest_plugin`. pytest is a runtime dependency of the command, so it is a normal dependency of the package, not of the core import.
- The command is a console script `lexlegis` (`[project.scripts]`).
- The package ships type information (`py.typed`) and passes `mypy --strict`.
- Code is formatted and linted with `ruff`.
- Python, pytest and the tools run in Docker through a script in `scripts/`, with a CPU and memory limit, as in the other repositories.

## Consequences

- Every public name needs an ADR before it changes.
- A law class name ends in `Law`. The name in reports follows [ADR 0004](0004-command-pytest-discovery-and-exit-codes.md).
