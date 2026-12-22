import pytest

from lexlegis.errors import ConfigurationError
from lexlegis.gen import Gen, IntSpec
from lexlegis.law import Action, C, Law, action


def noop(**_: object) -> None:
    return None


def test_action_keeps_its_parts_in_input_order() -> None:
    a = action("w", {"b": Gen.int(0, 1), "a": Gen.bool()}, noop)
    assert isinstance(a, Action)
    assert a.name == "w"
    assert a.inputs == (("b", IntSpec(0, 1)), ("a", Gen.bool()))
    assert a.call is noop
    assert a.cond is None


def test_action_without_inputs() -> None:
    assert action("w", {}, noop).inputs == ()


def test_when_sets_the_condition_and_returns_the_action() -> None:
    def cond() -> bool:
        return True

    a = action("w", {}, noop)
    assert a.when(cond) is a
    assert a.cond is cond


def err(what: str, *where: str) -> str:
    return "lexlegis: configuration error: " + (", ".join(where) + ": " if where else "") + what


@pytest.mark.parametrize(
    ("make", "message"),
    [
        (lambda: action("", {}, noop), err("an action name must be a non-empty string, got ''")),
        (lambda: action(5, {}, noop), err("an action name must be a non-empty string, got 5")),  # type: ignore[arg-type]
        (
            lambda: action("w", [], noop),  # type: ignore[arg-type]
            err('inputs must be a dict such as {} or {"n": Gen.int(0, 9)}, got a list', "action w"),
        ),
        (
            lambda: action("w", {1: Gen.bool()}, noop),  # type: ignore[dict-item]
            err("an input name must be a string, got 1", "action w"),
        ),
        (
            lambda: action("w", {"n": 5}, noop),  # type: ignore[dict-item]
            err("an input must be a generator from Gen, got 5", "action w", "input n"),
        ),
        (
            lambda: action("w", {}, 5),  # type: ignore[arg-type]
            err("call must be a function, got 5", "action w"),
        ),
    ],
)
def test_action_configuration_errors(make: object, message: str) -> None:
    assert callable(make)
    with pytest.raises(ConfigurationError) as info:
        make()
    assert str(info.value) == message


def test_when_errors() -> None:
    a = action("w", {}, noop)
    with pytest.raises(ConfigurationError) as info:
        a.when(5)  # type: ignore[arg-type]
    assert str(info.value) == err("when needs a function, got 5", "action w")
    a.when(lambda: True)
    with pytest.raises(ConfigurationError) as info:
        a.when(lambda: False)
    assert str(info.value) == err(
        "when is called twice. Combine the conditions in one function", "action w"
    )


def test_verify_counts_and_keeps_the_first_failure() -> None:
    c = C()
    assert (c.count, c.failed) == (0, None)
    c.verify(True, "a")
    c.verify(False, "first")
    c.verify(False, "second")
    assert (c.count, c.failed) == (3, "first")


def test_verify_failure_without_a_message_still_fails() -> None:
    c = C()
    c.verify(False, "")
    assert c.failed == "check failed"
    d = C()
    d.verify(False, 5)  # type: ignore[arg-type]
    assert d.failed == "5"


@pytest.mark.parametrize("bad", [1, 0, None, "x", [], object()])
def test_verify_accepts_only_bool(bad: object) -> None:
    c = C()
    with pytest.raises(ConfigurationError) as info:
        c.verify(bad, "m")  # type: ignore[arg-type]
    assert str(info.value).startswith(
        err("c.verify needs True or False as its first argument, got ")
    )
    assert c.count == 0
    assert c.wrong is info.value


def test_verify_wrong_call_message_is_exact() -> None:
    with pytest.raises(ConfigurationError) as info:
        C().verify(1, "m")  # type: ignore[arg-type]
    assert str(info.value) == err("c.verify needs True or False as its first argument, got 1")


def test_verify_hints_at_a_missing_await() -> None:
    async def f() -> bool:
        return True

    coro = f()
    with pytest.raises(ConfigurationError) as info:
        C().verify(coro, "m")  # type: ignore[arg-type]
    assert str(info.value) == err(
        "c.verify needs True or False as its first argument, got a coroutine."
        " An awaitable here often means a missing await"
    )


def test_the_first_wrong_call_is_kept() -> None:
    c = C()
    with pytest.raises(ConfigurationError) as first:
        c.verify(1, "m")  # type: ignore[arg-type]
    with pytest.raises(ConfigurationError) as second:
        c.verify(2, "m")  # type: ignore[arg-type]
    assert second.value is first.value


def test_verify_after_close_does_nothing() -> None:
    c = C()
    c.closed = True
    c.verify(False, "late")
    c.verify(1, "late")  # type: ignore[arg-type]
    assert (c.count, c.failed, c.wrong) == (0, None, None)


class _Minimal(Law):
    def given(self) -> None: ...

    def actions(self) -> list[Action]:
        return []

    def check(self, c: C) -> None: ...


def test_law_defaults() -> None:
    law = _Minimal()
    assert law.rejections() == []
    assert law.runs() == 500
    assert law.max_actions() == 20
    law.before_run()
    law.after_run()


def test_law_needs_given_actions_and_check() -> None:
    class Missing(Law):
        def given(self) -> None: ...

    with pytest.raises(TypeError, match="actions"):
        Missing()  # type: ignore[abstract]
