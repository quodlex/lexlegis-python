# Testing rules (mandatory)

To deviate from a rule, write a new ADR first.

## Levels

- Unit tests cover pure logic with no pytest glue: the generator, the shrinker, seed and name parsing, error types.
- Integration tests run real laws through the `lexlegis` command in a child process and check the exit code, the text report and the JSON file.
- The [wallet case](https://github.com/quodlex/lexlegis-spec/blob/main/doc/conformance/wallet.md) and the [behavior cases](https://github.com/quodlex/lexlegis-spec/blob/main/doc/conformance/behavior.md) are integration tests of this package. They run in CI.

## Required kinds of test

- Golden tests: a fixed seed gives a fixed sequence, so a change to a draw is visible.
- Determinism: the same law under two values of `PYTHONHASHSEED` gives identical steps.
- Shrinker properties, tested with Hypothesis: a result has the same reason, is never larger than the input, and uses at most 1000 candidate runs.
- Seed parsing: Unicode digits, underscores, signs, white space, an empty value and a long string are all configuration errors.
- Process death: a law that calls `os._exit(0)` gives exit code 2.
- Project settings: `addopts`, `PYTEST_ADDOPTS` and extra plugins do not change which laws run.
- Mutation testing with `mutmut` runs in a Docker container with CPU and memory limits. Never run it on the host.

## PRD, user story and test

- A PRD states each requirement as a user story with Given, When and Then acceptance criteria.
- Each user story maps to at least one integration test, and the plan maps each story to its test file.
- A phase is complete only when those tests exist and pass.

## Bug fixes

- Write a failing test first, then fix the bug.

## Fakes

- Use hand-written fakes. No mock framework and no `unittest.mock`.
