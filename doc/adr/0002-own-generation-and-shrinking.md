# ADR: Own generation and shrinking engine

## Status

ACCEPTED (2026-12-22)

## RACI

| Who | Role | RACI |
| --- | --- | --- |
| Project owner | Author and sole engineer | R, A |

## Context

The library must generate sequences with conditions and with choices that the law computes during a run. A seed from 0 to 9223372036854775807 must repeat a sequence. Shrinking must accept only the same failure and start at most 1000 runs. The [TypeScript](https://github.com/quodlex/lexlegis-typescript/blob/main/doc/adr/0002-own-generation-and-shrinking.md) and Go libraries made the same decision for the same reasons.

Hypothesis is the common property testing library for Python. Its stateful testing builds on `RuleBasedStateMachine`, with its own seed handling and shrinker. A review on 2026-12-22 found no documented way to meet these requirements with it: a cap on the number of shrink runs, a rule that a shrunk case must fail for the same reason, and a seed from 0 to 9223372036854775807 that repeats a sequence. `seed()` takes any hashable value, and the documentation says `@reproduce_failure` is not guaranteed to work across Hypothesis versions. This is an absence of evidence, not proof. A spike with `data()` inside a rule could change it. The libraries must also behave the same way in every language, so the library owns the engine.

Evidence from research and from checks run on pytest 9.2.0 on 2026-12-22:

- The [documentation of `random`](https://docs.python.org/3/library/random.html) says: "Most of the random module's algorithms and seeding functions are subject to change across Python versions, but two aspects are guaranteed": a backward-compatible seeder, and `random()` giving the same sequence. `randrange` changed in Python 3.2. So `random.Random(seed)` cannot give the same draws for the same seed after a Python upgrade.
- `random.seed()` on the global generator is shared with the application and with plugins such as `pytest-randomly`, which reseeds it for each test.
- The order of a `set` depends on the hash seed. `dict` keeps insertion order.
- `int()` accepts underscores, surrounding white space, a sign and non-ASCII digits, and limits the length of a digit string. Observed on Python 3.13.13 on 2026-12-22: `int("1_0")`, `int(" 12 ")`, `int("+5")`, `int("٣٤")` and `int("１２")` all succeed, a string of 5000 digits raises `ValueError` (the limit is 4300), and `str.isdigit()` is true for `"٣٤"` and `"²"`. `re.match(r"^[0-9]+$", "12\n")` matches, so the library uses `re.fullmatch`.

## Decision

### Random source

- One law execution uses one splitmix64 generator on Python `int`, seeded with the value of the seed. The library never calls the `random` module and never reads or writes the global generator.
- Without `LEXLEGIS_SEED`, the library takes a new seed for each law from `secrets.randbits(63)`.
- The library maps the 64-bit output to a range with rejection sampling, without bias. A test holds a fixed sequence for a fixed seed, so a change is visible.
- A unit test checks the generator against the published splitmix64 sequence. For seed 0 the first three outputs are `0xe220a8397b1dcdaf`, `0x6e789e6aa1b965f4` and `0x06c45d188009454f` (computed on 2026-12-22 with the constants `0x9e3779b97f4a7c15`, `0xbf58476d1ce4e5b9`, `0x94d049bb133111eb` and shifts 30, 27 and 31).

### Seed

`LEXLEGIS_SEED` must match `[0-9]+` over ASCII digits only. After the leading zeros are removed it has at most 19 digits, and its value must not pass 9223372036854775807. Any number of leading zeros is valid, because the specification accepts every whole number from 0 to 9223372036854775807. A value of more than 1000 characters is a configuration error, so that a huge value is never parsed. An empty value is a configuration error. The library checks the pattern and the length before it calls `int()`. Use `re.fullmatch` with `re.ASCII`, not `str.isdigit()`.

### Determinism rules

- The engine never iterates a `set` or `frozenset`, and never uses `hash()` or `id()` for an order or a draw.
- A choice function must return a `list` or a `tuple`. Any other value is a configuration error.
- An input map is read in the order that the law gives it.
- A test runs the same law under two values of `PYTHONHASHSEED`, in child processes, and compares the steps.

### Values

The generators follow the TypeScript decision: an integer has a chance of 1 in 5 of a special value (both bounds, and zero if in range). A string has 0 to 32 code points, with a chance of 1 in 5 of the empty string, and never holds a surrogate code point. The chances are design choices with no measurement behind them. `Gen.int` accepts `int` bounds only and rejects `bool`.

### Runs and shrinking

The runs and the shrinker follow the TypeScript decision: record each input, a choice as its position, try removing blocks of steps, then smaller values, then pairs of integers, with no random choice, until a round changes nothing or 1000 candidate runs started. A candidate counts only if it has the same reason and, for `error`, the same error type, and is smaller.

### Error type

The error type of an `error` failure is the tuple of `module.qualname` for the exception and for each exception on its `__cause__` chain, at most 100 deep, stopping at a cycle. The library compares the tuples for equality and never uses `isinstance`. It does not look into the `exceptions` of an `ExceptionGroup`. Two different classes with the same module and qualified name compare equal. This is accepted. If reading `__cause__`, `__module__` or `__qualname__` raises, the entry is the fixed text `<unreadable>` and the walk stops.

### Which exceptions the library catches

- An action, `given`, a condition or a check that raises a subclass of `Exception` gives reason `error`, unless the exception is a declared rejection (actions only) or a failed verification (checks only, [ADR 0003](0003-verification.md)).
- `SystemExit` gives reason `error`. It is caught inside the library, and pytest also turns it into a failed test, so the process does not end.
- `KeyboardInterrupt` and every other direct subclass of `BaseException` that is not `SystemExit` or `GeneratorExit` are not caught. This includes the pytest outcome exceptions `Skipped` and `Failed`, which derive from `BaseException` (checked on pytest 9.2.0). A skipped law did not run (exit code 2).
- `pytest.exit()` raises `Exit`, which derives from `Exception` (checked on pytest 9.2.0). The core does not import pytest, so its entry function takes a tuple of exception types to pass through (`propagate`). The pytest plugin passes `(pytest.exit.Exception,)`. A test proves that `pytest.exit()` in an action stops the run and is not reason `error`.
- The engine is single-threaded and runs one law at a time. An action does not run concurrently with another.
- `rejections` must list subclasses of `Exception`, and not `Exception` itself.

## Consequences

- The project owns and tests the generator and the shrinker. There is no dependency to wrap.
- A seed gives the same sequence only with the same library version, law code and stored state. This does not depend on the Python version.
- A later change to a draw, a pass or a chance changes what a seed gives. The release notes must say so.
- An `ExceptionGroup` is not inspected, so two groups with different members have the same error type. Shrinking can accept a candidate that fails for a different member. This is accepted and documented.
- Python integer arithmetic is slower than machine arithmetic, but the draws are a small part of a run that calls application code.
