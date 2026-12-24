# lexlegis for Python

lexlegis is a Python package that searches for a sequence of calls that breaks a rule of your application. You write a law: a rule that must always hold, with the setup and the actions that test it. The package runs many random sequences of the actions and checks the rule after each step. If the rule breaks, it makes the sequence smaller and shows it with a seed that repeats it.

An example test checks only the sequences that you thought of. Many bugs need a sequence that you did not think of, for example a refund after a cancel. With lexlegis, you list the possible calls, and the package chooses the sequences.

**A pass is not proof.** It means only that the search found no failure.

lexlegis follows the [lexlegis specification](https://github.com/quodlex/lexlegis-spec/blob/main/doc/spec/lexlegis.md), which is a draft. **Status: not published.** The package is not on PyPI, and its version is `0.1.1`, a pre-release. The licence is MIT.

## Requirements

- Python 3.11 or later, tested on Linux only. macOS has not been tested, and Windows is not supported.
- pytest 9. It is the only runtime dependency.

## Install

The package is not published yet, so `pip install lexlegis` does not work yet. When it is published, the command is:

    pip install lexlegis

Until then, install a copy of this repository with `pip install .`.

## A law in 20 lines

A law is a subclass of `Law` with three methods: `given()` makes the start state, `actions()` lists the calls and their inputs, and `check(c)` states the rule. Save the file as `laws/wallet.py`. The wallet has a bug: `withdraw` accepts one more than the balance.

```python
from lexlegis import Action, C, Gen, Law, action


class InvalidAmount(Exception):
    pass


class Wallet:
    def __init__(self) -> None:
        self.balance = 100

    def withdraw(self, amount: int) -> None:
        if amount <= 0 or amount > self.balance + 1:  # the bug: one too many
            raise InvalidAmount(amount)
        self.balance -= amount


class BalanceNeverNegativeLaw(Law):
    def given(self) -> None:
        self.wallet = Wallet()

    def actions(self) -> list[Action]:
        amount = {"amount": Gen.int(-10, 200)}
        return [action("withdraw", amount, lambda amount: self.wallet.withdraw(amount))]

    def check(self, c: C) -> None:
        c.verify(self.wallet.balance >= 0, f"balance is {self.wallet.balance}")

    def rejections(self) -> list[type[Exception]]:
        return [InvalidAmount]
```

The name of the law is the class name without `Law`, in snake case: `balance_never_negative`. An error that you list in `rejections()` means that the application refused the call, and the search goes on.

## Run

Start the command in the root of your project, where `laws/` is:

    lexlegis
    lexlegis --law=balance_never_negative
    lexlegis --json=report.json

| Exit code | Meaning |
| --- | --- |
| 0 | Every law that was selected ran and passed. |
| 1 | A law failed, and every law ran. |
| 2 | A law did not run, or something else went wrong. Standard error names each cause. |

The command decides the exit code itself. It never gives exit code 0 when a law did not run. **CI (continuous integration) must use the command.** Plain `pytest` also runs laws, but it gives other exit codes, does not detect two laws with one name and writes no JSON file. See [the command guide](doc/guide/command.md).

## Read the report

The wallet gives exit code 1 and this report (`LEXLEGIS_SEED=48213 lexlegis`):

```text
FAILED balance_never_negative (check)
  balance is -1
  seed 48213, 43 runs
  steps:
    1. withdraw amount=96
    2. withdraw amount=5
  replay: LEXLEGIS_SEED=48213 lexlegis --law=balance_never_negative
```

The last step is a `withdraw` that leaves a balance of -1. Run the replay line to see the same failure again while you fix the bug. Without the bug, the law passes and the exit code is 0. `--json=<file>` also writes the JSON report of the specification. See [reports](doc/guide/report.md).

**A report can hold secrets or personal data.** It shows inputs and messages, also in CI logs. Use test data only. Actions and hooks have real effects, so use disposable databases and services.

## Limits

- The command ignores your `pytest.ini`, `pyproject.toml` pytest settings and `PYTEST_ADDOPTS`, and starts no plugin. Async actions, `pytest-xdist` and pytest fixtures in a law are not supported.
- A reset hook resets only what you write in it. See [reset hooks](doc/guide/reset.md).
- A later change of the draws or of the shrinking passes can change what a seed gives.
- [Limits](doc/guide/limits.md) lists every case, and the exit code of the command in it.

## Guides

| Guide | Content |
| --- | --- |
| [`command.md`](doc/guide/command.md) | The `lexlegis` command, law discovery and exit codes |
| [`report.md`](doc/guide/report.md) | The text report and the JSON file |
| [`reset.md`](doc/guide/reset.md) | Reset state between runs with `before_run` and `after_run` |
| [`writing-laws.md`](doc/guide/writing-laws.md) | Helpers, shared bases, setup variants, what `check` sees first |
| [`limits.md`](doc/guide/limits.md) | Every limit of the package |
| [`law-protection.md`](doc/guide/law-protection.md) | Protect laws from unapproved changes |

A person must approve each change to a law. [The protection guide](doc/guide/law-protection.md) shows how to set this up on GitHub. All documents are in the [documentation index](doc/documentation_index.md).
