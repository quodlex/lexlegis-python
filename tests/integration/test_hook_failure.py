"""RR-3: a failed hook stops execute with HookFailure, and the behavior case "Failed hook"."""

from collections.abc import Callable
from typing import Any, Literal

import pytest
from hook_laws import with_hooks
from laws import build

from lexlegis import Law, action, execute
from lexlegis.errors import ConfigurationError, HookFailure

Hook = Literal["before_run", "after_run"]

KINDS: list[tuple[Callable[[], BaseException], str]] = [
    (lambda: ValueError("e1"), "ValueError: e1"),
    (lambda: AssertionError("a1"), "AssertionError: a1"),
    (lambda: SystemExit(3), "SystemExit: 3"),
    (lambda: ConfigurationError("c1"), "ConfigurationError: lexlegis: configuration error: c1"),
]


class Probe:
    """A law that fails after three actions, and what its hooks saw."""

    def __init__(self, hook: Hook, at: int, error: Callable[[], BaseException]) -> None:
        self.counts = {"before_run": 0, "after_run": 0}
        state = {"n": 0}

        def act() -> None:
            state["n"] += 1

        def hook_fn(name: Hook) -> Callable[[Any], None]:
            def f(_: Any) -> None:
                self.counts[name] += 1
                if name == "before_run":
                    state["n"] = 0
                if name == hook and self.counts[name] == at:
                    raise error()

            return f

        base = build(
            "Probed",
            runs=4,
            max_actions=6,
            actions=lambda self: [action("go", {}, act)],
            check=lambda self, c: c.verify(state["n"] < 3, "too many"),
        )
        self.law = with_hooks(base, before=hook_fn("before_run"), after=hook_fn("after_run"))


def _failing_search_law() -> type[Law]:
    return build(
        "AlwaysFails",
        runs=4,
        actions=lambda self: [action("go", {}, lambda: None)],
        check=lambda self, c: c.verify(False, "bad"),
    )


@pytest.mark.parametrize("hook", ["before_run", "after_run"])
@pytest.mark.parametrize(("error", "text"), KINDS)
@pytest.mark.parametrize("at", [1, 2, 4], ids=["first-run", "repeat", "shrinking"])
def test_a_failed_hook_stops_execute_in_search_repeat_and_shrinking(
    hook: Hook, error: Callable[[], BaseException], text: str, at: int
) -> None:
    p = Probe(hook, at, error)
    with pytest.raises(HookFailure) as info:
        execute(p.law, seed=9)
    f = info.value
    assert (f.law, f.hook, f.cause_text, f.seed) == ("probed", hook, text, 9)
    assert f.second_text is None
    # It stopped at once: the failed hook is the last call of its kind.
    assert p.counts[hook] == at
    assert str(f).startswith(f"lexlegis: hook failure: law probed, {hook}: {text} (seed 9)")


def test_behavior_case_failed_hook_after_run_ran_and_no_report() -> None:
    ran: list[str] = []

    def before(self: Any) -> None:
        raise RuntimeError("db is down")

    base = build(
        "Broken",
        actions=lambda self: [action("go", {}, lambda: None)],
        check=lambda s, c: c.verify(True, "ok"),
    )
    law = with_hooks(base, before=before, after=lambda self: ran.append("after_run"))
    with pytest.raises(HookFailure) as info:
        execute(law, seed=4)
    assert info.value.cause_text == "RuntimeError: db is down"
    assert ran == ["after_run"]


def test_a_hook_failure_in_the_last_run_is_not_a_pass() -> None:
    calls: list[int] = []

    def after(self: Any) -> None:
        calls.append(1)
        if len(calls) == 7:
            raise ValueError("late")

    base = build(
        "Late",
        runs=7,
        actions=lambda self: [action("go", {}, lambda: None)],
        check=lambda s, c: c.verify(True, "ok"),
    )
    with pytest.raises(HookFailure) as info:
        execute(with_hooks(base, after=after), seed=1)
    assert (info.value.hook, info.value.earlier) == ("after_run", None)


def test_before_run_failure_still_calls_after_run_and_never_given() -> None:
    log: list[str] = []

    def before(self: Any) -> None:
        log.append("before_run")
        raise ValueError("one")

    base = build(
        "Two",
        given=lambda s: log.append("given"),
        actions=lambda self: [action("go", {}, lambda: None)],
        check=lambda s, c: c.verify(True, "ok"),
    )
    law = with_hooks(base, before=before, after=lambda self: log.append("after_run"))
    with pytest.raises(HookFailure):
        execute(law, seed=1)
    assert log == ["before_run", "after_run"]


def test_a_second_failure_in_after_run_is_added_to_the_message() -> None:
    def before(self: Any) -> None:
        raise ValueError("first")

    def after(self: Any) -> None:
        raise KeyError("second")

    base = build(
        "Both",
        actions=lambda self: [action("go", {}, lambda: None)],
        check=lambda s, c: c.verify(True, "ok"),
    )
    with pytest.raises(HookFailure) as info:
        execute(with_hooks(base, before=before, after=after), seed=6)
    f = info.value
    assert (f.hook, f.cause_text, f.second_text) == (
        "before_run",
        "ValueError: first",
        "KeyError: 'second'",
    )
    assert str(f) == (
        "lexlegis: hook failure: law both, before_run: ValueError: first;"
        " after_run failed too: KeyError: 'second' (seed 6)"
    )


@pytest.mark.parametrize("hook", ["before_run", "after_run"])
def test_keyboard_interrupt_in_a_hook_propagates(hook: Hook) -> None:
    def boom(self: Any) -> None:
        raise KeyboardInterrupt

    base = _failing_search_law()
    kw: dict[str, Any] = {"before" if hook == "before_run" else "after": boom}
    with pytest.raises(KeyboardInterrupt):
        execute(with_hooks(base, **kw), seed=1)


class Stop(Exception):
    pass


@pytest.mark.parametrize("hook", ["before_run", "after_run"])
def test_a_propagate_type_in_a_hook_is_not_a_hook_failure(hook: Hook) -> None:
    def boom(self: Any) -> None:
        raise Stop("x")

    kw: dict[str, Any] = {"before" if hook == "before_run" else "after": boom}
    with pytest.raises(Stop):
        execute(with_hooks(_failing_search_law(), **kw), seed=1, propagate=(Stop,))


@pytest.mark.parametrize("hook", ["before_run", "after_run"])
def test_an_awaitable_from_a_hook_is_a_configuration_error(hook: Hook) -> None:
    async def hook_fn(self: Any) -> None:
        return None

    kw: dict[str, Any] = {"before" if hook == "before_run" else "after": hook_fn}
    base = build(
        "Asy",
        actions=lambda self: [action("go", {}, lambda: None)],
        check=lambda s, c: c.verify(True, "ok"),
    )
    with pytest.raises(ConfigurationError) as info:
        execute(with_hooks(base, **kw), seed=1)
    assert not isinstance(info.value, HookFailure)
    assert info.value.where == ("law asy", f"{hook}()")
    assert "returned an awaitable" in info.value.what
