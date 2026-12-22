"""CM-11: the wallet case of doc/conformance/wallet.md, through the real command."""

from pathlib import Path
from typing import Any

from throwaway import lexlegis, make_project

WALLET = """
from lexlegis import Gen, Law, action


class InvalidAmount(Exception):
    pass


class Wallet:
    def __init__(self):
        self.balance = 100

    def deposit(self, amount):
        if amount <= 0:
            raise InvalidAmount(amount)
        self.balance += amount

    def withdraw(self, amount):
        if amount <= 0:
            raise InvalidAmount(amount)
        if amount > self.balance + 1:
            raise InvalidAmount(amount)
        self.balance -= amount


class BalanceNeverNegativeLaw(Law):
    def given(self):
        self.wallet = Wallet()

    def actions(self):
        amount = {"amount": Gen.int(-10, 200)}
        return [
            action("deposit", amount, lambda amount: self.wallet.deposit(amount)),
            action("withdraw", amount, lambda amount: self.wallet.withdraw(amount)),
        ]

    def check(self, c):
        c.verify(self.wallet.balance >= 0, f"balance is {self.wallet.balance}")

    def rejections(self):
        return [InvalidAmount]
"""
FIXED = WALLET.replace("self.balance + 1", "self.balance")


def balance_after(steps: list[dict[str, Any]]) -> int:
    balance = 100
    for s in steps:
        amount = s["input"]["amount"]
        if amount <= 0 or (s["action"] == "withdraw" and amount > balance + 1):
            assert s["rejected"]
            continue
        assert not s["rejected"]
        balance += amount if s["action"] == "deposit" else -amount
    return balance


def test_the_buggy_wallet_fails_with_reason_check_and_exit_1(tmp_path: Path) -> None:
    p = make_project(tmp_path / "p", {"laws/wallet.py": WALLET})
    r = lexlegis(p, "--json=out.json")
    assert r.code == 1, r.out + r.err
    (law,) = r.json()["laws"]
    assert (law["name"], law["status"], law["reason"]) == (
        "balance_never_negative",
        "failed",
        "check",
    )
    assert law["message"] == "balance is -1"
    last = law["steps"][-1]
    assert (last["action"], last["rejected"]) == ("withdraw", False)
    assert balance_after(law["steps"]) == -1
    assert f"LEXLEGIS_SEED={law['seed']} lexlegis --law=balance_never_negative" in r.out
    assert r.err == ""


def test_the_reported_seed_replays_the_same_steps(tmp_path: Path) -> None:
    p = make_project(tmp_path / "p", {"laws/wallet.py": WALLET})
    first = lexlegis(p, "--json=out.json")
    seed = first.json()["laws"][0]["seed"]
    again = lexlegis(
        p, "--json=again.json", "--law=balance_never_negative", env={"LEXLEGIS_SEED": str(seed)}
    )
    assert again.code == 1
    assert again.json("again.json") == first.json()


def test_without_the_bug_the_law_passes_with_exit_0(tmp_path: Path) -> None:
    p = make_project(tmp_path / "p", {"laws/wallet.py": FIXED})
    r = lexlegis(p, "--json=out.json")
    assert r.code == 0, r.out + r.err
    (law,) = r.json()["laws"]
    assert (law["status"], law["runs"]) == ("passed", 500)
    assert "PASSED balance_never_negative (500 runs" in r.out
