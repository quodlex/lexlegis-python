# Engine PRD (phase 1)

Status: Draft · Owner: project owner · Last updated: 2026-12-22

Rules read: [architecture](../rules/architecture.md), [testing](../rules/testing.md). Decisions: [ADR 0001](../adr/0001-public-api-package-and-build.md) to [ADR 0003](../adr/0003-verification.md).

Prefix: `EN`

## Problem and goal

A Python developer needs to declare a law and have the library search for a sequence of actions that breaks it, then report the sequence with a seed that repeats it. This PRD covers the core, with no pytest, no command and no files. A function runs one law in process and returns a report as a Python value.

Success criteria:

- The wallet case from the [specification](https://github.com/quodlex/lexlegis-spec/blob/main/doc/conformance/wallet.md) fails with reason `check`, ends with a `withdraw` that leaves a balance of -1, repeats with its seed, and passes with the bug removed.
- The fixed seeds in EN-2 give the same draws on every supported Python version and under any `PYTHONHASHSEED`.
- The library never reports a sequence that it did not see fail.

## Scope

| Topic | In or out | Document |
| --- | --- | --- |
| Seed and random source (EN-1, EN-2) | In | This file |
| Generators (EN-3) | In | This file |
| Law, action, condition, configuration errors (EN-4, EN-5) | In | This file |
| Run loop, rejections, errors, vacuity, verification (EN-6 to EN-9) | In | This file |
| Repeat and shrinking (EN-10, EN-11) | In | This file |
| Report value (EN-12) | In | This file |
| Reset hooks, text report, JSON file, command, pytest plugin, exit codes | Out | Later PRDs (plan phases 2 and 3) |
| Law protection, packaging, documentation | Out | Plan phase 5 |

Out of scope everywhere in version 0.1: concurrent or async actions, a saved store of past failures, replay between versions or libraries, a setting that turns shrinking off.

## Public API (phase 1)

```python
from lexlegis import Law, Action, C, Gen, action, execute

class BalanceNeverNegativeLaw(Law):
    def given(self) -> None:
        self.wallet = Wallet(100)

    def actions(self) -> list[Action]:
        return [
            action("deposit", {"amount": Gen.int(-10, 200)}, lambda amount: self.wallet.deposit(amount)),
            action("withdraw", {"amount": Gen.int(-10, 200)}, lambda amount: self.wallet.withdraw(amount)),
        ]

    def check(self, c: C) -> None:
        c.verify(self.wallet.balance >= 0, f"balance is {self.wallet.balance}")

    def rejections(self) -> list[type[Exception]]:
        return [InvalidAmount]
```

- `action(name, inputs, call)` gets the inputs as keyword arguments. `.when(fn)` sets the condition and returns the action.
- `Gen.choice` takes a list or a function that returns a list during the run.
- `execute(law_class, *, seed=None, propagate=())` runs one law in process and returns a report value. It reads `LEXLEGIS_SEED` only through the `env` argument of an internal function, so unit tests pass an environment.
- `Law.runs()` and `Law.max_actions()` default to 500 and 20. `before_run` and `after_run` are no-op methods until phase 2.
- The public names are exactly those exported by `lexlegis/__init__.py`.

## User stories

Each story has an ID.

**EN-1 Seed.** Given `LEXLEGIS_SEED` is set, when the library starts a law, then it uses that seed. Given it is not set, then it takes a new seed from `secrets.randbits(63)`. Given a value that is not ASCII digits only, or has more than 19 digits after its leading zeros, or is above 9223372036854775807, or is longer than 1000 characters, or is empty, then a configuration error names the variable. Leading zeros are valid. Given `"٣٤"`, `"1_0"`, `" 12"`, `"+5"`, `"-1"`, `"12\n"` or a 5000-digit string, then it is a configuration error. ([ADR 0002](../adr/0002-own-generation-and-shrinking.md))

**EN-2 Random source.** Given seed 0, then the first three outputs of the generator are `0xe220a8397b1dcdaf`, `0x6e789e6aa1b965f4` and `0x06c45d188009454f`. Given the same seed and law, then two executions give the same steps, also in child processes with `PYTHONHASHSEED` 0 and 1. The engine never imports `random`, and never iterates a `set` or calls `hash()` or `id()` for an order.

**EN-3 Generators.** Given `Gen.int(lo, hi)`, then values are in the range, the bounds and zero (if in range) appear more often than chance gives (about 1 in 5 for the special values), and `lo > hi`, a `bool` bound or a non-`int` bound is a configuration error. `Gen.bool()` gives both values. `Gen.string()` gives 0 to 32 code points, never a surrogate. `Gen.choice(list)` gives one entry. A fixed empty list is a configuration error (as in the TypeScript and Go libraries). A computed list that is empty makes the action unavailable.

**EN-4 Law shape and names.** Given `BalanceNeverNegativeLaw`, then its name is `balance_never_negative`. A name with a character other than ASCII letters, digits and `_`, a class named only `Law`, two laws with one name, two actions with one name, a law with no action, `runs()` or `max_actions()` below 1 or not an `int`, `rejections()` with `Exception` itself or a class that is not an `Exception` subclass, and `when` called twice are configuration errors.

**EN-5 Stable declarations.** Given an action name, an input name, an input type or range, or a fixed list length that differs between runs, then the library stops with a configuration error. A choice list may change its content.

**EN-6 Run loop.** Given a law, when it runs, then each run starts with a new law object and `given`. The library runs every check after `given` and after each action. A run takes at most `max_actions()` steps and ends early if no action is available. Each step picks one available action with equal chance, then draws each input in the declared order. The search stops at the first failing run and reports its `runs` count.

**EN-7 Rejections.** Given an action that raises a declared rejection, then the step is recorded with `rejected` true, the run continues, and the checks still run. The same exception from `given` or `check` is reason `error`.

**EN-8 Errors.** Given `given`, a condition, a choice function, an action or a check that raises an `Exception` that is not a rejection or a failed verification, then the law fails with reason `error` and the message holds the type and text. `SystemExit` is reason `error`. `KeyboardInterrupt`, `Skipped` and `Failed` propagate. An exception whose type is in `propagate` propagates. Other wrong uses (a condition that returns a non-bool, a choice function that returns a non-list, an action or hook that returns a coroutine or other awaitable, because async is unsupported in version 0.1) are configuration errors.

**EN-9 Verification and vacuity.** Given `c.verify(True, m)`, it counts. Given `c.verify(False, m)`, the law fails with reason `check` and the first message, and the check continues. Given an `AssertionError` (any `isinstance`), the law fails with reason `check`. Given `c.verify(1, m)` or any non-bool, it is a configuration error. Given an action that was never accepted in any run, or checks that verified nothing in any run, then the law fails with reason `vacuous`, with no steps. A run in which a check verifies nothing is allowed. ([ADR 0003](../adr/0003-verification.md))

**EN-10 Repeat.** Given a failure, then the library runs the recorded steps once. If the same reason (and error type) does not repeat, it reports the original steps and the message says so. The repeat counts in `runs`.

**EN-11 Shrinking.** Given a repeated failure, then the library tries shorter sequences, then smaller values, then pairs of integers, with no random choice, until a full round changes nothing or 1000 candidate runs started. It accepts a candidate only with the same reason, the same error type for `error`, and a smaller size. Two executions with one seed give the same shrunk steps. Each candidate runs through the same code as a search run, with a new law object. The error type is the tuple of `module.qualname` along the `__cause__` chain, at most 100 deep, safe against a cycle.

**EN-12 Report.** Given any execution, then it returns a value with `name`, `status`, `seed` and `runs`. A passed law has no `reason`, `message` or `steps`. A failed law has all three. `steps` is a list of `{action, input, rejected}`, with `input` as `{}` for an action with no input and empty for a vacuous law.

## Test scenarios

- The wallet case, in process, with the bug and without it (EN-6, EN-8, EN-10, EN-11, EN-12).
- The behavior cases that need no hooks or command: Rejected action, No verification, Late verification, Unexpected error, Check after rejection, Condition (EN-6 to EN-9).
- Golden test: seed 1 on the wallet law gives fixed steps. A change to this test needs a release note.
- Shrinker properties with Hypothesis: the result fails with the same reason, is never larger than the input, and used at most 1000 candidate runs.
- Determinism across two `PYTHONHASHSEED` values, in child processes.
- `mypy --strict` on `Gen` (ADR 0001).

## Assumptions pending validation

- The chances (1 in 5 for special integers and the empty string) are design choices with no measurement behind them.
- 500 runs of 20 actions may be slow with a real database (spec open question).
