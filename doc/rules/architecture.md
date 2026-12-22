# Architecture rules (mandatory)

To deviate from a rule, write a new ADR first.

## Specification

- The package must follow the [specification](https://github.com/quodlex/lexlegis-spec/blob/main/doc/spec/lexlegis.md), including its shape.
- The specification is shared by every language library. This project never changes it and never proposes a change on its own.
- If the package cannot follow a requirement, stop and tell the project owner. Use only a case that the [Language limits](https://github.com/quodlex/lexlegis-spec/blob/main/doc/spec/lexlegis.md#language-limits) section already allows, document it, and write an ADR.

## Boundaries

- The core must not import pytest, database code or an application framework.
- The pytest plugin and the command import the core. The core never imports them.
- An adapter is optional and has its own module.

## Structure

- Keep `src/lexlegis/` flat. No layer folders. The plugin is `pytest_plugin.py` and the command is in `cli/`.
- A name is public only if `lexlegis/__init__.py` exports it. Each change to the public API needs an ADR.
- Pass dependencies (random source, output writers, environment) as arguments. No mutable module state.
- Keep logic free of input and output, so that a unit test can run it alone.
- `main` in the command only calls a function that takes arguments, writers and the environment, and returns the exit code.
- Never use the `random` module, `set` iteration, `hash()` or `id()` for an order or a draw ([ADR 0002](../adr/0002-own-generation-and-shrinking.md)).
- Code is fully typed and passes `mypy --strict` and `ruff`.
- Run Python, pytest and the tools in Docker through `scripts/`, with a CPU and memory limit.

## Simplicity

- No abstraction before a second real use exists.
- No runtime dependency for the core. The package depends on pytest only for the plugin and the command.
- Do not add a dependency for a few lines of code.
