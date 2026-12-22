"""RR-1: order and count of the hooks, and the behavior case "Hooks"."""

from typing import Any

from hook_laws import with_hooks
from laws import build

from lexlegis import C, action, execute


def ok(self: Any, c: C) -> None:
    c.verify(True, "ok")


def test_each_run_is_new_object_before_given_steps_with_checks_after() -> None:
    log: list[str] = []

    def check(self: Any, c: C) -> None:
        log.append("check")
        c.verify(True, "ok")

    base = build(
        "OrderLaw",
        runs=2,
        max_actions=2,
        given=lambda self: log.append("given"),
        actions=lambda self: [action("go", {}, lambda: log.append("act"))],
        check=check,
    )
    law = with_hooks(
        base,
        init=lambda self: log.append("new"),
        before=lambda self: log.append("before"),
        after=lambda self: log.append("after"),
    )
    r = execute(law, seed=1)
    run = ["new", "before", "given", "check", "act", "check", "act", "check", "after"]
    # The first object only reads the limits: it is not a run and calls no hook.
    assert (r.status, r.runs) == ("passed", 2)
    assert log == ["new", *run, *run]


def test_behavior_case_hooks_counts_are_equal_and_not_less_than_runs() -> None:
    counts = {"before": 0, "after": 0}

    def bump(key: str) -> None:
        counts[key] += 1

    base = build(
        "CountingHooks",
        runs=37,
        actions=lambda self: [action("go", {}, lambda: None)],
        check=ok,
    )
    law = with_hooks(base, before=lambda s: bump("before"), after=lambda s: bump("after"))
    r = execute(law, seed=5)
    assert r.status == "passed"
    assert counts["before"] == counts["after"] == r.runs == 37


def test_repeat_and_shrinking_runs_call_both_hooks() -> None:
    counts = {"before": 0, "after": 0, "given": 0}

    def bump(key: str) -> None:
        counts[key] += 1

    state: dict[str, int] = {}

    def check(self: Any, c: C) -> None:
        c.verify(state.get("n", 0) < 3, "too many")

    def act() -> None:
        state["n"] = state.get("n", 0) + 1

    base = build(
        "FailsAfterThree",
        runs=5,
        max_actions=6,
        given=lambda self: bump("given"),
        actions=lambda self: [action("go", {}, act)],
        check=check,
    )

    def before(self: Any) -> None:
        bump("before")
        state.clear()

    law = with_hooks(
        base,
        before=before,
        after=lambda s: bump("after"),
    )
    r = execute(law, seed=2)
    assert (r.status, r.reason) == ("failed", "check")
    assert r.steps is not None
    assert len(r.steps) == 3
    # Search run, repeat and every shrinking candidate: one full run each.
    assert r.runs > 2
    assert counts == {"before": r.runs, "after": r.runs, "given": r.runs}


def test_next_run_starts_only_after_after_run_returned() -> None:
    open_runs: list[int] = []
    overlaps: list[int] = []

    def before(self: Any) -> None:
        overlaps.append(len(open_runs))
        open_runs.append(1)

    def after(self: Any) -> None:
        open_runs.pop()

    base = build(
        "Sequential", runs=8, actions=lambda self: [action("go", {}, lambda: None)], check=ok
    )
    execute(with_hooks(base, before=before, after=after), seed=3)
    assert overlaps == [0] * 8
    assert open_runs == []
