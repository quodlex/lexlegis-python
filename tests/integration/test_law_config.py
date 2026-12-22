"""EN-4: a law class goes through the checks of the library, as the engine will run them."""

import pytest

from lexlegis.errors import ConfigurationError
from lexlegis.gen import Gen
from lexlegis.law import Action, C, Law, action
from lexlegis.name import law_name
from lexlegis.validate import check_actions, read_limit, read_rejections

PREFIX = "lexlegis: configuration error: "


def noop(**_: object) -> None:
    return None


class WalletBase(Law):
    def given(self) -> None: ...

    def actions(self) -> list[Action]:
        return [action("deposit", {"amount": Gen.int(-10, 200)}, noop)]

    def check(self, c: C) -> None:
        c.verify(True, "ok")


class InvalidAmount(Exception):
    pass


def message(fn: object) -> str:
    assert callable(fn)
    with pytest.raises(ConfigurationError) as info:
        fn()
    return str(info.value)


def test_a_good_law_passes_every_check() -> None:
    class BalanceNeverNegativeLaw(WalletBase):
        def rejections(self) -> list[type[Exception]]:
            return [InvalidAmount]

    law = BalanceNeverNegativeLaw()
    assert law_name(type(law).__name__) == "balance_never_negative"
    assert [a.name for a in check_actions(law.actions())] == ["deposit"]
    assert read_rejections(law) == (InvalidAmount,)
    assert (read_limit(law, "runs"), read_limit(law, "max_actions")) == (500, 20)


def test_the_name_of_a_law_class() -> None:
    assert law_name("BalanceNeverNegativeLaw") == "balance_never_negative"
    assert message(lambda: law_name("Law")) == (
        PREFIX + "class Law: the law name is empty, because the class name is only Law"
    )
    assert message(lambda: law_name("Wallet-Law")) == (
        PREFIX + "class Wallet-Law: a law class name can hold only ASCII letters, digits and _"
    )


def test_two_actions_with_one_name() -> None:
    class L(WalletBase):
        def actions(self) -> list[Action]:
            return [action("a", {}, noop), action("a", {"n": Gen.bool()}, noop)]

    assert message(lambda: check_actions(L().actions())) == (
        PREFIX + "actions(): two actions have the name a"
    )


def test_a_law_with_no_action() -> None:
    class L(WalletBase):
        def actions(self) -> list[Action]:
            return []

    assert message(lambda: check_actions(L().actions())) == (
        PREFIX + "actions(): it returned no action. A law needs at least one action"
    )


@pytest.mark.parametrize("method", ["runs", "max_actions"])
@pytest.mark.parametrize(
    ("value", "shown"), [(0, "0"), (-1, "-1"), (1.5, "1.5"), (True, "True"), ("3", "'3'")]
)
def test_a_limit_below_one_or_not_an_int(method: str, value: object, shown: str) -> None:
    class L(WalletBase):
        pass

    setattr(L, method, lambda self: value)
    assert message(lambda: read_limit(L(), method)) == (  # type: ignore[arg-type]
        PREFIX + f"{method}(): it must return an int of 1 or more, got {shown}"
    )


@pytest.mark.parametrize("method", ["runs", "max_actions"])
def test_a_limit_of_one_is_valid(method: str) -> None:
    class L(WalletBase):
        pass

    setattr(L, method, lambda self: 1)
    assert read_limit(L(), method) == 1  # type: ignore[arg-type]


def test_rejections_with_exception_itself() -> None:
    class L(WalletBase):
        def rejections(self) -> list[type[Exception]]:
            return [Exception]

    assert message(lambda: read_rejections(L())) == (
        PREFIX + "rejections(): entry 0 is Exception itself, which would accept almost every"
        " error. Name a subclass"
    )


def test_rejections_with_a_class_that_is_not_an_exception() -> None:
    class L(WalletBase):
        def rejections(self) -> list[type[Exception]]:
            return [dict]  # type: ignore[list-item]

    assert message(lambda: read_rejections(L())) == (
        PREFIX + "rejections(): entry 0 must be an exception class, got a function"
    )


def test_when_called_twice() -> None:
    class L(WalletBase):
        def actions(self) -> list[Action]:
            return [action("a", {}, noop).when(lambda: True).when(lambda: False)]

    assert message(lambda: L().actions()) == (
        PREFIX + "action a: when is called twice. Combine the conditions in one function"
    )
