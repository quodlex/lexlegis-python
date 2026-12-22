# ADR: What a verification is

## Status

ACCEPTED (2026-12-22)

## RACI

| Who | Role | RACI |
| --- | --- | --- |
| Project owner | Author and sole engineer | R, A |

## Context

The [specification](https://github.com/quodlex/lexlegis-spec/blob/main/doc/spec/lexlegis.md#execution) fails a law as vacuous if its checks verify nothing in any run. The test runner defines what a verification is, or the library must define one.

pytest has no count of assertions. It has the hook `pytest_assertion_pass`, which is off by default and needs `enable_assertion_pass_hook`. A check on pytest 9.2.0 showed that it fires only for modules that pytest imports and rewrites. The plugin imports law files itself, so a bare `assert` in a law is invisible to the hook. Rewriting `assert` in the law files ourselves would depend on pytest internals, and stale `.pyc` files break the hook.

## Decision

`check` receives a `C`. These are verifications:

| Event in `check` | Verification | Result |
| --- | --- | --- |
| `c.verify(True, message)` | Yes, passed | None |
| `c.verify(False, message)` | Yes, failed | Reason `check`. The check continues |
| A raised exception that is an instance of `AssertionError` (including `unittest` failures and subclasses from any library) | Yes, failed | Reason `check`. The message is the message of the exception |
| A bare `assert` that passes | No | None |
| Any other exception | No | Reason `error` |

- `pytest.fail()` raises `Failed`, which derives from `BaseException` and not from `AssertionError`. The library does not catch it. The test fails with no failed law record, so the command exits with 2. The guide tells developers to use `c.verify`.
- `c.verify` accepts only `True` or `False` as its first argument. Any other value (a truthy object, `None`, a number) is a configuration error, so that `c.verify(balance)` cannot pass by accident.
- If several verifications fail in one check, the message is the first failure message.
- If a check raises an exception that is not an `AssertionError`, the reason is `error`, also when an earlier `c.verify` in the same check failed.
- The core counts verifications itself. It does not import pytest and does not read the assertion hook.
- The vacuous message for a law with no verification says to use `c.verify`.

## Consequences

- A developer who writes only bare `assert` statements in a check gets a vacuous failure, not a false pass. The guide must say so and must show `c.verify`.
- A bare `assert` that fails still gives reason `check`, because it raises `AssertionError`. A passing one counts nothing.
- Under `python -O`, `assert` statements are removed. The command starts its child process without `-O`, and the guide says that a law must not run under `-O`.
- A later pytest adapter can add the count of passing assertions behind its own ADR.
