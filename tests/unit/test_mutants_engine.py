"""Tests that kill mutants of engine, execute, render and validate (found by scripts/mutate.sh)."""

import threading
from typing import Any

import pytest
from laws import build

from lexlegis import Gen, Report, Step, action, execute
from lexlegis.draw import random_chooser
from lexlegis.engine import HookError, run_once
from lexlegis.errors import ConfigurationError, InternalError
from lexlegis.law import C, Law
from lexlegis.records import Ctx, Outcome
from lexlegis.render import render_text
from lexlegis.rng import Rng


def ctx_of(law: type[Law], max_actions: int = 3) -> Ctx:
    return Ctx("x", law, max_actions, ())


def run(law: type[Law], max_actions: int = 3, seed: int = 1) -> tuple[Ctx, Outcome]:
    ctx = ctx_of(law, max_actions)
    return ctx, run_once(ctx, random_chooser(Rng(seed)))


def ok(self: Any, c: C) -> None:
    c.verify(True, "ok")


def noop() -> None:
    return None


class BrokenText(AssertionError):
    def __str__(self) -> str:
        raise RuntimeError("no text")


def test_an_assertion_error_whose_text_cannot_be_read_says_check_failed() -> None:
    def check(self: Any, c: C) -> None:
        raise BrokenText

    law = build("BrokenLaw", actions=lambda self: [action("go", {}, noop)], check=check)
    assert execute(law, seed=1).message == "check failed"


def test_a_hook_error_keeps_its_text_and_an_empty_outcome() -> None:
    h = HookError("before_run", "boom")
    assert str(h) == "before_run: boom"
    assert h.outcome == Outcome()


@pytest.mark.parametrize("hook", ["before_run", "after_run"])
def test_an_async_hook_is_a_configuration_error_that_names_the_hook(hook: str) -> None:
    async def co(self: Any) -> None:
        return None

    law = build("AsyncHookLaw", actions=lambda self: [action("go", {}, noop)], check=ok)
    setattr(law, hook, co)
    with pytest.raises(ConfigurationError) as e:
        execute(law, seed=1)
    assert e.value.what == (
        "it returned an awaitable. async is not supported in version 0.1, so"
        " it must return a plain value"
    )
    assert e.value.where == ("law async_hook", f"{hook}()")


def test_a_failure_holds_the_error_type_only_for_an_error() -> None:
    def boom() -> None:
        raise ValueError("x")

    errlaw = build("ErrLaw", actions=lambda self: [action("go", {}, boom)], check=ok)
    _, o = run(errlaw)
    assert o.failure is not None
    assert o.failure.err_type == ("builtins.ValueError",)

    def bad(self: Any, c: C) -> None:
        c.verify(False, "no")

    checklaw = build("CheckLaw", actions=lambda self: [action("go", {}, noop)], check=bad)
    _, o2 = run(checklaw)
    assert o2.failure is not None
    assert (o2.failure.reason, o2.failure.err_type) == ("check", ())


def test_a_check_context_is_closed_when_the_check_ends_in_every_way() -> None:
    stash: list[C] = []

    def raises_assertion(self: Any, c: C) -> None:
        stash.append(c)
        raise AssertionError("a")

    def raises_error(self: Any, c: C) -> None:
        stash.append(c)
        raise ValueError("v")

    def passes(self: Any, c: C) -> None:
        stash.append(c)
        c.verify(True, "ok")

    for check in (raises_assertion, raises_error, passes):
        stash.clear()
        run(build("StashLaw", actions=lambda self: [action("go", {}, noop)], check=check))
        for c in stash:
            c.verify("not a bool", "m")  # type: ignore[arg-type]  # closed: ignored, no raise
            assert c.wrong is None


def test_the_tally_counts_checks_actions_and_selections() -> None:
    ctx, o = run(build("TallyLaw", actions=lambda self: [action("go", {}, noop)], check=ok), 3)
    assert ctx.tally.verified == 4  # the check runs before each of 3 actions, and after the last
    t = ctx.tally.actions[0]
    assert (t.available, t.selected, t.accepted) == (3, 3, 3)
    assert len(o.steps) == 3


def test_a_rejected_action_is_selected_but_not_accepted() -> None:
    class Nope(Exception):
        pass

    def reject() -> None:
        raise Nope

    law = build(
        "RejectLaw", actions=lambda self: [action("go", {}, reject)], check=ok, rejections=(Nope,)
    )
    ctx, _ = run(law, 2)
    t = ctx.tally.actions[0]
    assert (t.available, t.selected, t.accepted) == (2, 2, 0)


def test_the_run_stops_when_no_action_is_available() -> None:
    law = build(
        "NoneOpenLaw",
        actions=lambda self: [action("go", {}, noop).when(lambda: False)],
        check=ok,
    )
    ctx, o = run(law, 5)
    assert ctx.tally.verified == 1
    assert o.steps == []


def test_the_run_stops_when_the_chooser_gives_up() -> None:
    law = build("GiveUpLaw", actions=lambda self: [action("go", {}, noop)], check=ok)
    ctx = ctx_of(law, 5)
    run_once(ctx, lambda avail, actions: None)
    assert ctx.tally.verified == 1


def test_an_action_after_a_closed_one_is_still_available() -> None:
    law = build(
        "SkipLaw",
        actions=lambda self: [
            action("shut", {}, noop).when(lambda: False),
            action("empty", {"v": Gen.choice(lambda: [])}, lambda v: None),
            action("open", {}, noop),
        ],
        check=ok,
    )
    ctx, o = run(law, 2)
    assert [s.action for s in o.steps] == ["open", "open"]
    assert ctx.tally.actions[2].available == 2


def test_a_step_keeps_a_deep_copy_of_a_mutable_input() -> None:
    items = [[[1], [2]]]

    def grow(v: list[list[int]]) -> None:
        v[0].append(3)

    law = build(
        "CopyLaw",
        actions=lambda self: [action("grow", {"v": Gen.choice(items)}, grow)],
        check=ok,
    )
    _, o = run(law, 1)
    assert o.steps[0].input == {"v": [[1], [2]]}


def test_a_step_keeps_an_input_that_cannot_be_copied() -> None:
    lock = threading.Lock()  # a lock cannot be deep-copied
    law = build(
        "LockLaw",
        actions=lambda self: [action("go", {"v": Gen.choice([lock])}, lambda v: None)],
        check=ok,
    )
    _, o = run(law, 1)
    assert o.steps[0].input["v"] is lock


# execute


def test_execute_reads_the_seed_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    law = build("EnvLaw", actions=lambda self: [action("go", {}, noop)], check=ok, runs=1)
    monkeypatch.setenv("LEXLEGIS_SEED", "42")
    assert execute(law).seed == 42


def test_execute_errors_name_the_wrong_value() -> None:
    law = build("ArgsLaw", actions=lambda self: [action("go", {}, noop)], check=ok)
    with pytest.raises(ConfigurationError) as e:
        execute(5)  # type: ignore[arg-type]
    assert e.value.what == "execute needs a subclass of Law, got 5"
    with pytest.raises(ConfigurationError) as e2:
        execute(law, seed="x")  # type: ignore[arg-type]
    assert e2.value.what.endswith("got 'x'")
    with pytest.raises(ConfigurationError) as e3:
        execute(law, seed=1, propagate=[ValueError])  # type: ignore[arg-type]
    assert e3.value.what == "propagate must be a tuple of exception classes, got a list"


def test_a_law_that_cannot_be_created_says_what_it_raised() -> None:
    def init(self: Any) -> None:
        raise ValueError("late")

    law = build("InitLaw", actions=lambda self: [], check=ok)
    law.__init__ = init  # type: ignore[method-assign]
    with pytest.raises(ConfigurationError) as e:
        execute(law, seed=1)
    assert e.value.what == "the law could not be created, it raised ValueError: late"


def test_an_unfinished_law_class_says_how_to_share_code() -> None:
    class HalfLaw(Law):  # no `check`: the class is still abstract, as a shared base is
        def given(self) -> None: ...

        def actions(self) -> list[Any]:
            return []

    with pytest.raises(ConfigurationError) as e:
        execute(HalfLaw, seed=1)  # type: ignore[type-abstract]
    assert "abstract" in e.value.what
    assert "shared base must not subclass Law" in e.value.what


def test_a_vacuous_report_has_the_name_and_the_seed() -> None:
    law = build(
        "VacuousLaw",
        actions=lambda self: [action("go", {}, noop)],
        check=lambda self, c: None,
        runs=2,
    )
    r = execute(law, seed=77)
    assert (r.name, r.seed, r.reason, r.steps) == ("vacuous", 77, "vacuous", [])


# render


def test_a_text_report_lists_every_law_in_order() -> None:
    passed = Report("a", "passed", 1, 5)
    failed = Report("b", "failed", 2, 7, "check", "bad", [Step("go", {}, False)])
    text = render_text([failed, passed, Report("c", "passed", 3, 9)])
    assert text.splitlines()[:2] == ["PASSED a (5 runs, seed 1)", "FAILED b (check)"]
    assert text.splitlines()[-1] == "PASSED c (9 runs, seed 3)"


def test_a_failed_report_missing_a_part_is_an_internal_error() -> None:
    for r in (
        Report("a", "failed", 1, 1, None, "m", []),
        Report("a", "failed", 1, 1, "check", None, []),
        Report("a", "failed", 1, 1, "check", "m", None),
    ):
        with pytest.raises(InternalError) as e:
            render_text([r])
        assert str(e.value) == (
            "lexlegis: internal error: the failed law a has no reason, message or steps"
        )
