from lexlegis import Action, C, Gen, Law, action


class InvalidAmount(Exception):
    pass


class BalanceNeverNegativeLaw(Law):
    def given(self) -> None:
        self.balance = 100

    def actions(self) -> list[Action]:
        def withdraw(amount: int) -> None:
            if amount <= 0 or amount > self.balance:
                raise InvalidAmount(amount)
            self.balance -= amount

        return [action("withdraw", {"amount": Gen.int(-10, 200)}, withdraw)]

    def check(self, c: C) -> None:
        c.verify(self.balance >= 0, f"balance is {self.balance}")

    def rejections(self) -> list[type[Exception]]:
        return [InvalidAmount]
