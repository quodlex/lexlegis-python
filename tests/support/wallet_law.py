"""The wallet case of the specification (doc/conformance/wallet.md)."""

from lexlegis import Action, C, Gen, Law, action


class InvalidAmount(Exception):
    pass


class Wallet:
    def __init__(self, buggy: bool) -> None:
        self.balance = 100
        self.buggy = buggy

    def deposit(self, amount: int) -> None:
        if amount <= 0:
            raise InvalidAmount(amount)
        self.balance += amount

    def withdraw(self, amount: int) -> None:
        if amount <= 0:
            raise InvalidAmount(amount)
        # The bug: an overdraft of exactly 1 is let through.
        if amount > self.balance + (1 if self.buggy else 0):
            raise InvalidAmount(amount)
        self.balance -= amount


def make_law(buggy: bool) -> type[Law]:
    class BalanceNeverNegativeLaw(Law):
        def given(self) -> None:
            self.wallet = Wallet(buggy)

        def actions(self) -> list[Action]:
            amount = {"amount": Gen.int(-10, 200)}
            return [
                action("deposit", amount, lambda amount: self.wallet.deposit(amount)),
                action("withdraw", amount, lambda amount: self.wallet.withdraw(amount)),
            ]

        def check(self, c: C) -> None:
            c.verify(self.wallet.balance >= 0, f"balance is {self.wallet.balance}")

        def rejections(self) -> list[type[Exception]]:
            return [InvalidAmount]

    return BalanceNeverNegativeLaw
