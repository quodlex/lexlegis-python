import inspect

import pytest

from lexlegis.errors import ConfigurationError
from lexlegis.gen import Gen
from lexlegis.law import Action, C, Law, action
from lexlegis.validate import (
    Declarations,
    check_actions,
    check_condition,
    check_list,
    check_not_awaitable,
    check_same,
    declarations,
    read_limit,
    read_rejections,
)


def err(what: str, *where: str) -> str:
    return "lexlegis: configuration error: " + (", ".join(where) + ": " if where else "") + what


def noop(**_: object) -> None:
    return None


class _Law(Law):
    def given(self) -> None: ...

    def actions(self) -> list[Action]:
        return [action("a", {}, noop)]

    def check(self, c: C) -> None: ...


async def _coro() -> int:
    return 1


def test_check_not_awaitable_passes_plain_values() -> None:
    values: list[object] = [None, 1, "x", [], True]
    for v in values:
        check_not_awaitable(v, "the action", ("action a",))


def test_check_not_awaitable_message_and_coroutine_is_closed() -> None:
    coro = _coro()
    with pytest.raises(ConfigurationError) as info:
        check_not_awaitable(coro, "the action", ("action a",))
    assert str(info.value) == err(
        "the action returned an awaitable. async is not supported in version 0.1,"
        " so it must return a plain value",
        "action a",
    )
    assert inspect.getcoroutinestate(coro) == "CORO_CLOSED"  # so no never-awaited warning


def test_check_not_awaitable_other_awaitable() -> None:
    class Aw:
        def __await__(self):  # type: ignore[no-untyped-def]
            yield

    with pytest.raises(ConfigurationError, match="returned an awaitable"):
        check_not_awaitable(Aw(), "the hook", ("before_run()",))


def test_read_limit_values() -> None:
    class Big(_Law):
        def runs(self) -> int:
            return 7

        def max_actions(self) -> int:
            return 10**30

    assert read_limit(Big(), "runs") == 7
    assert read_limit(Big(), "max_actions") == 10**30
    assert read_limit(_Law(), "runs") == 500
    assert read_limit(_Law(), "max_actions") == 20


@pytest.mark.parametrize(
    ("value", "shown"),
    [(0, "0"), (-3, "-3"), (True, "True"), (2.0, "2.0"), ("5", "'5'"), (None, "None")],
)
@pytest.mark.parametrize("method", ["runs", "max_actions"])
def test_read_limit_rejects(method: str, value: object, shown: str) -> None:
    class Bad(_Law):
        def runs(self) -> int:
            return value  # type: ignore[return-value]

        def max_actions(self) -> int:
            return value  # type: ignore[return-value]

    with pytest.raises(ConfigurationError) as info:
        read_limit(Bad(), method)  # type: ignore[arg-type]
    assert str(info.value) == err(f"it must return an int of 1 or more, got {shown}", f"{method}()")


def test_read_limit_a_raise_is_a_configuration_error() -> None:
    class Boom(_Law):
        def runs(self) -> int:
            raise ValueError("no")

    with pytest.raises(ConfigurationError) as info:
        read_limit(Boom(), "runs")
    assert str(info.value) == err("it raised ValueError: no", "runs()")


def test_read_limit_lets_a_configuration_error_through() -> None:
    class Boom(_Law):
        def runs(self) -> int:
            raise ConfigurationError("inner")

    with pytest.raises(ConfigurationError) as info:
        read_limit(Boom(), "runs")
    assert str(info.value) == err("inner")


def test_read_limit_does_not_catch_keyboard_interrupt() -> None:
    class Boom(_Law):
        def runs(self) -> int:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        read_limit(Boom(), "runs")


class _Rej1(Exception):
    pass


class _Rej2(ValueError):
    pass


def test_read_rejections_returns_a_tuple() -> None:
    class L(_Law):
        def rejections(self) -> list[type[Exception]]:
            return [_Rej1, _Rej2]

    assert read_rejections(L()) == (_Rej1, _Rej2)
    assert read_rejections(_Law()) == ()


def test_read_rejections_accepts_a_tuple_and_an_exception_group() -> None:
    class L(_Law):
        def rejections(self) -> tuple[type[Exception], ...]:  # type: ignore[override]
            return (ExceptionGroup, _Rej1)

    assert read_rejections(L()) == (ExceptionGroup, _Rej1)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (_Rej1, "it must return a list of exception classes, got a function"),
        (None, "it must return a list of exception classes, got None"),
        ("ab", "it must return a list of exception classes, got 'ab'"),
        ([_Rej1, 5], "entry 1 must be an exception class, got 5"),
        ([_Rej1()], "entry 0 must be an exception class, got a _Rej1"),
        ([int], "entry 0 must be an exception class, got a function"),
        ([KeyboardInterrupt], "entry 0 must be an exception class, got a function"),
        ([BaseException], "entry 0 must be an exception class, got a function"),
        (
            [Exception],
            "entry 0 is Exception itself, which would accept almost every error. Name a subclass",
        ),
        (
            [_Rej1, Exception],
            "entry 1 is Exception itself, which would accept almost every error. Name a subclass",
        ),
    ],
)
def test_read_rejections_rejects(value: object, message: str) -> None:
    class L(_Law):
        def rejections(self) -> list[type[Exception]]:
            return value  # type: ignore[return-value]

    with pytest.raises(ConfigurationError) as info:
        read_rejections(L())
    assert str(info.value) == err(message, "rejections()")


def test_read_rejections_a_raise() -> None:
    class L(_Law):
        def rejections(self) -> list[type[Exception]]:
            raise KeyError("k")

    with pytest.raises(ConfigurationError) as info:
        read_rejections(L())
    assert str(info.value) == err("it raised KeyError: 'k'", "rejections()")


def test_check_actions_returns_a_list() -> None:
    a, b = action("a", {}, noop), action("b", {}, noop)
    assert check_actions([a, b]) == [a, b]
    assert check_actions((a, b)) == [a, b]


def test_check_actions_errors() -> None:
    a = action("a", {}, noop)
    cases: list[tuple[object, str]] = [
        ([], "it returned no action. A law needs at least one action"),
        ((), "it returned no action. A law needs at least one action"),
        (None, "it must return a list of actions, got None"),
        ({"a": a}, "it must return a list of actions, got a dict"),
        ([a, 5], "entry 1 must come from action(), got 5"),
        ([a, action("b", {}, noop), action("a", {}, noop)], "two actions have the name a"),
        (
            _coro(),
            "it returned an awaitable. async is not supported in version 0.1,"
            " so it must return a list",
        ),
    ]
    for value, message in cases:
        with pytest.raises(ConfigurationError) as info:
            check_actions(value)
        assert str(info.value) == err(message, "actions()")


def test_check_condition() -> None:
    assert check_condition("a", True) is True
    assert check_condition("a", False) is False


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (1, "the condition returned 1. A condition must return True or False"),
        (None, "the condition returned None. A condition must return True or False"),
        ([], "the condition returned a list. A condition must return True or False"),
        (
            _coro(),
            "the condition returned an awaitable. async is not supported in version 0.1,"
            " so it must return a plain value",
        ),
    ],
)
def test_check_condition_rejects(value: object, message: str) -> None:
    with pytest.raises(ConfigurationError) as info:
        check_condition("a", value)
    assert str(info.value) == err(message, "action a")


def test_check_list() -> None:
    assert check_list("a", "x", [1, 2]) == (1, 2)
    assert check_list("a", "x", (3,)) == (3,)
    assert check_list("a", "x", []) == ()


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("ab", "the choice function returned 'ab'. It must return a list or a tuple"),
        ({1, 2}, "the choice function returned a set. It must return a list or a tuple"),
        (None, "the choice function returned None. It must return a list or a tuple"),
        (
            _coro(),
            "the choice function returned an awaitable. async is not supported in version 0.1,"
            " so it must return a plain value",
        ),
    ],
)
def test_check_list_rejects(value: object, message: str) -> None:
    with pytest.raises(ConfigurationError) as info:
        check_list("a", "x", value)
    assert str(info.value) == err(message, "action a", "input x")


def test_declarations_are_text_per_action() -> None:
    d = declarations(
        [
            action(
                "w",
                {
                    "n": Gen.int(-1, 5),
                    "b": Gen.bool(),
                    "s": Gen.string(),
                    "c": Gen.choice([1, 2, 3]),
                    "f": Gen.choice(lambda: [1]),
                },
                noop,
            ),
            action("x", {}, noop).when(lambda: True),
        ]
    )
    assert d == Declarations(
        names=("w", "x"),
        texts=(
            "w(n: int(-1, 5), b: bool, s: string, c: choice of 3 fixed values,"
            " f: choice of a computed list)",
            "x().when(...)",
        ),
    )


def test_check_same_accepts_equal() -> None:
    d = declarations([action("w", {"n": Gen.int(0, 1)}, noop)])
    check_same(d, declarations([action("w", {"n": Gen.int(0, 1)}, noop)]))


def test_check_same_names_differ() -> None:
    first = declarations([action("a", {}, noop), action("b", {}, noop)])
    with pytest.raises(ConfigurationError) as info:
        check_same(first, declarations([action("b", {}, noop), action("a", {}, noop)]))
    assert str(info.value) == err(
        "the actions were [a, b] in the first run, now [b, a]. The declarations must be the same"
        " in every run. A value that changes belongs in Gen.choice(a function)",
        "actions()",
    )


def test_check_same_text_differs() -> None:
    first = declarations([action("a", {"n": Gen.int(0, 1)}, noop)])
    with pytest.raises(ConfigurationError) as info:
        check_same(first, declarations([action("a", {"n": Gen.int(0, 2)}, noop)]))
    assert str(info.value) == err(
        "action a was a(n: int(0, 1)) in the first run, now a(n: int(0, 2)). The declarations"
        " must be the same in every run. A value that changes belongs in Gen.choice(a function)",
        "actions()",
    )
