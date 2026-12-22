"""RR-2: after_run runs once for every run, whatever went wrong in it."""

from collections.abc import Callable
from typing import Any

import pytest
from hook_laws import with_hooks
from laws import build

from lexlegis import C, Law, action, execute


class Boom(Exception):
    pass


def _go() -> None:
    return None


def _make(where: str, error: Callable[[], BaseException]) -> tuple[type[Law], list[str]]:
    """A law that raises `error()` at `where`, and the log of what it called."""
    log: list[str] = []

    def at(name: str, extra: Callable[[], object] = lambda: None) -> Callable[..., Any]:
        def f(*_: Any) -> Any:
            log.append(name)
            if where == name:
                raise error()
            return extra()

        return f

    def actions(self: Any) -> list[Any]:
        a = action("go", {}, at("action"))
        if where == "condition":
            a.when(at("condition", lambda: True))
        return [a]

    def check(self: Any, c: C) -> None:
        at("check")()
        c.verify(True, "ok")

    base = build("Raiser", runs=3, given=at("given"), actions=actions, check=check)
    law = with_hooks(
        base,
        before=at("before_run"),
        after=lambda self: log.append("after_run"),
    )
    return law, log


@pytest.mark.parametrize("where", ["given", "action", "condition", "check"])
def test_after_run_runs_once_per_run_when_a_run_raises(where: str) -> None:
    law, log = _make(where, lambda: ValueError("x"))
    r = execute(law, seed=1)
    assert (r.status, r.reason) == ("failed", "error")
    assert log.count("after_run") == r.runs
    # after_run is the last call of every run.
    runs = " ".join(log).split("after_run")
    assert runs.pop().strip() == ""
    assert all(chunk.split()[0] == "before_run" for chunk in (c for c in runs if c.strip()))


def test_after_run_runs_when_a_choice_function_raises() -> None:
    log: list[str] = []

    def bad() -> list[int]:
        raise ValueError("no list")

    from lexlegis import Gen

    base = build(
        "ChoiceRaiser",
        actions=lambda self: [action("go", {"x": Gen.choice(bad)}, lambda x: None)],
        check=lambda self, c: c.verify(True, "ok"),
    )
    law = with_hooks(base, after=lambda self: log.append("after_run"))
    r = execute(law, seed=1)
    assert (r.status, r.reason) == ("failed", "error")
    assert log == ["after_run"] * r.runs


def test_after_run_runs_when_the_check_fails() -> None:
    log: list[str] = []
    base = build(
        "Fails",
        actions=lambda self: [action("go", {}, _go)],
        check=lambda self, c: c.verify(False, "bad"),
    )
    law = with_hooks(base, after=lambda self: log.append("after_run"))
    r = execute(law, seed=1)
    assert (r.status, r.reason, r.message) == ("failed", "check", "bad")
    assert len(log) == r.runs


def test_after_run_runs_when_the_check_raises_assertion_error() -> None:
    log: list[str] = []

    def check(self: Any, c: C) -> None:
        raise AssertionError("boom")

    base = build("AssertLaw", actions=lambda self: [action("go", {}, _go)], check=check)
    r = execute(with_hooks(base, after=lambda self: log.append("a")), seed=1)
    assert (r.reason, r.message) == ("check", "boom")
    assert len(log) == r.runs


def test_before_run_raising_skips_given_and_actions_but_not_after_run() -> None:
    law, log = _make("before_run", lambda: ValueError("x"))
    from lexlegis.errors import HookFailure

    with pytest.raises(HookFailure):
        execute(law, seed=1)
    assert log == ["before_run", "after_run"]


@pytest.mark.parametrize("where", ["before_run", "given", "action", "condition", "check"])
def test_a_propagate_type_lets_after_run_run_then_propagates(where: str) -> None:
    law, log = _make(where, lambda: Boom("stop"))
    with pytest.raises(Boom, match="stop"):
        execute(law, seed=1, propagate=(Boom,))
    assert log.count("after_run") == 1
    assert log[-1] == "after_run"
    if where == "before_run":
        assert log == ["before_run", "after_run"]


def test_a_propagate_type_raised_in_after_run_propagates() -> None:
    base = build(
        "AfterBoom",
        actions=lambda self: [action("go", {}, _go)],
        check=lambda s, c: c.verify(True, "ok"),
    )

    def after(self: Any) -> None:
        raise Boom("late")

    with pytest.raises(Boom, match="late"):
        execute(with_hooks(base, after=after), seed=1, propagate=(Boom,))


@pytest.mark.parametrize("where", ["given", "check"])
def test_a_propagated_error_wins_over_a_failed_after_run(where: str) -> None:
    # The PRD does not say which wins. This pins the build: the propagated error wins.
    law, _ = _make(where, lambda: Boom("stop"))

    def after(self: Any) -> None:
        raise ValueError("two")

    with pytest.raises(Boom, match="stop") as info:
        execute(with_hooks(law, after=after), seed=1, propagate=(Boom,))
    assert type(info.value) is Boom


def test_keyboard_interrupt_wins_over_a_failed_after_run() -> None:
    law, _ = _make("check", lambda: KeyboardInterrupt())

    def after(self: Any) -> None:
        raise ValueError("two")

    with pytest.raises(KeyboardInterrupt):
        execute(with_hooks(law, after=after), seed=1)


def test_a_failed_after_run_is_noted_on_a_propagating_exception() -> None:
    """PEP 678: the hook failure is not lost when the caller's exception wins."""

    class Stop(Exception):
        pass

    def actions(self: Any) -> list[Any]:
        def go() -> None:
            raise Stop("stop")

        return [action("go", {}, go)]

    def after_run(self: Any) -> None:
        raise Boom("cleanup broke")

    base = build("NoteLaw", actions=actions, check=lambda self, c: None)
    law = with_hooks(base, after=after_run)
    with pytest.raises(Stop) as info:
        execute(law, seed=1, propagate=(Stop,))
    notes = getattr(info.value, "__notes__", [])
    assert len(notes) == 1
    assert "after_run" in notes[0]
    assert "cleanup broke" in notes[0]
