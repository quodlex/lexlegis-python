"""EN-8: errors, SystemExit, propagation and wrong uses."""

from typing import Any

import pytest
from laws import build

from lexlegis import Gen, Law, Step, action, execute
from lexlegis.errors import ConfigurationError


class FakeExit(Exception):
    """Stands for pytest.exit(): the core must not import pytest."""


class FakeSkipped(BaseException):
    pass


def ok(self: Any, c: Any) -> None:
    c.verify(True, "ok")


def go(call: Any = lambda: None) -> Any:
    return lambda self: [action("go", {}, call)]


class Bad(Exception):
    def __str__(self) -> str:
        raise RuntimeError("no text")


def boom() -> None:
    raise ValueError("boom")


def test_given_that_raises_is_reason_error() -> None:
    def given(self: Any) -> None:
        raise ValueError("boom")

    r = execute(build("GivenLaw", given=given, actions=go(), check=ok), seed=1)
    assert (r.status, r.reason, r.message, r.steps) == (
        "failed",
        "error",
        "given: ValueError: boom",
        [],
    )


def test_actions_that_raises_is_reason_error() -> None:
    def actions(self: Any) -> list[Any]:
        raise KeyError("k")

    r = execute(build("ActionsLaw", actions=actions, check=ok), seed=1)
    assert (r.reason, r.message) == ("error", "actions: KeyError: 'k'")


def test_a_condition_that_raises_is_reason_error() -> None:
    def actions(self: Any) -> list[Any]:
        return [action("go", {}, lambda: None).when(boom)]  # type: ignore[arg-type]

    r = execute(build("CondLaw", actions=actions, check=ok), seed=1)
    assert (r.reason, r.message) == ("error", 'condition "go": ValueError: boom')


def test_a_choice_function_that_raises_is_reason_error() -> None:
    def actions(self: Any) -> list[Any]:
        spec = Gen.choice(boom)  # type: ignore[arg-type]
        return [action("go", {"x": spec}, lambda x: None)]

    r = execute(build("ChoiceFnLaw", actions=actions, check=ok), seed=1)
    assert (r.reason, r.message) == ("error", 'choice "go": ValueError: boom')


def test_an_action_that_raises_is_reason_error_with_its_step() -> None:
    def actions(self: Any) -> list[Any]:
        return [action("go", {"n": Gen.int(5, 5)}, lambda n: boom())]

    r = execute(build("ActionLaw", actions=actions, check=ok), seed=1)
    assert (r.reason, r.message) == ("error", 'action "go": ValueError: boom')
    assert r.steps == [Step("go", {"n": 5}, False)]


def test_a_check_that_raises_is_reason_error() -> None:
    def check(self: Any, c: Any) -> None:
        raise ValueError("boom")

    r = execute(build("CheckLaw", actions=go(), check=check), seed=1)
    assert (r.reason, r.message) == ("error", "check: ValueError: boom")


def test_an_error_after_a_failed_verification_is_reason_error() -> None:
    def check(self: Any, c: Any) -> None:
        c.verify(False, "first")
        raise ValueError("boom")

    r = execute(build("BothLaw", actions=go(), check=check), seed=1)
    assert (r.reason, r.message) == ("error", "check: ValueError: boom")


def test_an_exception_whose_text_cannot_be_read_is_still_reason_error() -> None:
    def call() -> None:
        raise Bad

    r = execute(build("BadTextLaw", actions=go(call), check=ok), seed=1)
    assert (r.reason, r.message) == ("error", 'action "go": Bad: (value cannot be shown)')


def test_system_exit_is_reason_error() -> None:
    def call() -> None:
        raise SystemExit(3)

    r = execute(build("ExitLaw", actions=go(call), check=ok), seed=1)
    assert (r.reason, r.message) == ("error", 'action "go": SystemExit: 3')
    assert r.steps == [Step("go", {}, False)]


@pytest.mark.parametrize("where", ["given", "action", "check", "condition", "choice"])
def test_keyboard_interrupt_and_other_base_exceptions_propagate(where: str) -> None:
    for exc in (KeyboardInterrupt, FakeSkipped):
        with pytest.raises(exc):
            execute(_raising(where, exc()), seed=1)


@pytest.mark.parametrize("where", ["given", "action", "check", "condition", "choice"])
def test_an_exception_in_propagate_stops_the_run(where: str) -> None:
    with pytest.raises(FakeExit):
        execute(_raising(where, FakeExit()), seed=1, propagate=(FakeExit,))


def test_without_propagate_the_same_exception_is_reason_error() -> None:
    r = execute(_raising("action", FakeExit("stop")), seed=1)
    assert (r.reason, r.message) == ("error", 'action "go": FakeExit: stop')


def test_propagate_wins_over_a_declared_rejection() -> None:
    law = build(
        "PropRejectLaw",
        actions=go(lambda: (_ for _ in ()).throw(FakeExit())),
        check=ok,
        rejections=(FakeExit,),
    )
    with pytest.raises(FakeExit):
        execute(law, seed=1, propagate=(FakeExit,))


def test_propagate_matches_subclasses() -> None:
    class Sub(FakeExit):
        pass

    with pytest.raises(Sub):
        execute(_raising("action", Sub()), seed=1, propagate=(FakeExit,))


def test_propagate_must_be_a_tuple_of_exception_classes() -> None:
    law = build("PropBadLaw", actions=go(), check=ok)
    for bad in ([FakeExit], (FakeExit(),), (int,), FakeExit):
        with pytest.raises(ConfigurationError, match="propagate must be a tuple"):
            execute(law, seed=1, propagate=bad)  # type: ignore[arg-type]


def _raising(where: str, exc: BaseException) -> Any:
    def raise_() -> Any:
        raise exc

    def given(self: Any) -> None:
        if where == "given":
            raise exc

    def check(self: Any, c: Any) -> None:
        if where == "check":
            raise exc
        c.verify(True, "ok")

    def actions(self: Any) -> list[Any]:
        a = action(
            "go",
            {"x": Gen.choice(raise_)} if where == "choice" else {},
            (lambda x: None)
            if where == "choice"
            else (raise_ if where == "action" else lambda: None),
        )
        return [a.when(raise_)] if where == "condition" else [a]

    return build("RaisingLaw", given=given, actions=actions, check=check)


# --- wrong uses are configuration errors ---------------------------------------------------------

PREFIX = "lexlegis: configuration error: law "


def config(law: Any) -> str:
    with pytest.raises(ConfigurationError) as info:
        execute(law, seed=1)
    return str(info.value)


def test_a_condition_that_returns_a_non_bool() -> None:
    def actions(self: Any) -> list[Any]:
        return [action("go", {}, lambda: None).when(lambda: 1)]  # type: ignore[arg-type,return-value]

    assert config(build("CondBadLaw", actions=actions, check=ok)) == (
        PREFIX
        + "cond_bad, action go: the condition returned 1. A condition must return True or False"
    )


def test_a_choice_function_that_returns_a_non_list() -> None:
    def actions(self: Any) -> list[Any]:
        return [action("go", {"n": Gen.choice(lambda: {1, 2})}, lambda n: None)]  # type: ignore[arg-type,return-value]

    assert config(build("ChoiceBadLaw", actions=actions, check=ok)) == (
        PREFIX + "choice_bad, action go, input n: the choice function returned a set."
        " It must return a list or a tuple"
    )


def test_an_async_action_is_a_configuration_error() -> None:
    async def call() -> None:
        return None

    msg = config(build("AsyncActionLaw", actions=go(call), check=ok))
    assert msg == (
        PREFIX + "async_action, action go: the action returned an awaitable."
        " async is not supported in version 0.1, so it must return a plain value"
    )


def test_an_async_given_is_a_configuration_error() -> None:
    async def given(self: Any) -> None:
        return None

    msg = config(build("AsyncGivenLaw", given=given, actions=go(), check=ok))
    assert msg == (
        PREFIX + "async_given, given(): it returned an awaitable."
        " async is not supported in version 0.1, so it must return a plain value"
    )


def test_an_async_check_is_a_configuration_error() -> None:
    async def check(self: Any, c: Any) -> None:
        c.verify(True, "never runs")

    msg = config(build("AsyncCheckLaw", actions=go(), check=check))  # type: ignore[arg-type]
    assert msg == (
        PREFIX + "async_check, check(): it returned an awaitable."
        " async is not supported in version 0.1, so it must return a plain value"
    )


def test_an_async_condition_is_a_configuration_error() -> None:
    async def cond() -> bool:
        return True

    def actions(self: Any) -> list[Any]:
        return [action("go", {}, lambda: None).when(cond)]  # type: ignore[arg-type]

    msg = config(build("AsyncCondLaw", actions=actions, check=ok))
    assert msg == (
        PREFIX + "async_cond, action go: the condition returned an awaitable."
        " async is not supported in version 0.1, so it must return a plain value"
    )


def test_a_configuration_error_is_not_a_failure_even_in_an_action() -> None:
    def call() -> None:
        raise ConfigurationError("inner")

    msg = config(build("InnerLaw", actions=go(call), check=ok, rejections=(ConfigurationError,)))
    assert msg == PREFIX + 'inner, action "go": inner'


def _assertion_law(where: str) -> type[Law]:
    def boom() -> None:
        raise AssertionError("boom")

    if where == "check":
        return build("AssertCheckLaw", actions=go(), check=lambda self, c: boom())
    if where == "action":
        return build("AssertActionLaw", actions=go(boom), check=ok)
    return build("AssertGivenLaw", given=lambda self: boom(), actions=go(), check=ok)


def test_an_assertion_error_in_check_is_reason_check() -> None:
    r = execute(_assertion_law("check"), seed=1)
    assert (r.reason, r.message) == ("check", "boom")


@pytest.mark.parametrize(("where", "text"), [("action", 'action "go"'), ("given", "given")])
def test_an_assertion_error_outside_check_is_reason_error(where: str, text: str) -> None:
    r = execute(_assertion_law(where), seed=1)
    assert (r.reason, r.message) == ("error", f"{text}: AssertionError: boom")


@pytest.mark.parametrize("where", ["check", "action", "given"])
def test_propagate_wins_over_an_assertion_error_everywhere(where: str) -> None:
    with pytest.raises(AssertionError, match="boom"):
        execute(_assertion_law(where), seed=1, propagate=(AssertionError,))
