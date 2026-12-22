"""RR-4: a hook failure keeps the original, unshrunk failure in `earlier`."""

from collections.abc import Callable
from typing import Any, Literal

import pytest
from hook_laws import with_hooks
from laws import build

from lexlegis import Gen, Report, Step, action, execute
from lexlegis.errors import HookFailure

Hook = Literal["before_run", "after_run"]


def _run(hook: Hook | None, fail_after_run_number: int | None) -> tuple[Any, list[list[Step]]]:
    """A law that fails when the inputs add up to 50. Returns the law and the steps of each run."""
    runs_log: list[list[Step]] = []
    total = {"v": 0}
    nth = {"before_run": 0, "after_run": 0}

    def act(x: int) -> None:
        total["v"] += x
        runs_log[-1].append(Step("add", {"x": x}, False))

    def hook_fn(name: Hook) -> Callable[[Any], None]:
        def f(self: Any) -> None:
            nth[name] += 1
            if name == "before_run":
                total["v"] = 0
                runs_log.append([])
            if name == hook and nth[name] == fail_after_run_number:
                raise ValueError("hook down")

        return f

    base = build(
        "Adds",
        runs=200,
        max_actions=10,
        actions=lambda self: [action("add", {"x": Gen.int(0, 100)}, act)],
        check=lambda self, c: c.verify(total["v"] < 50, "total reached 50"),
    )
    return with_hooks(base, before=hook_fn("before_run"), after=hook_fn("after_run")), runs_log


def _original_run_number() -> int:
    """The run in which this seed first fails (a run of the same law with no hook failure)."""
    law, log = _run(None, None)
    r = execute(law, seed=11)
    assert r.status == "failed"
    # Runs: search runs up to the failure, then the repeat and the shrinking candidates.
    first = next(
        i for i, steps in enumerate(log) if sum(int(str(s.input["x"])) for s in steps) >= 50
    )
    return first + 1


def test_failure_in_after_run_of_the_failed_run_keeps_that_failure() -> None:
    n = _original_run_number()
    law, log = _run("after_run", n)
    with pytest.raises(HookFailure) as info:
        execute(law, seed=11)
    e = info.value.earlier
    assert isinstance(e, Report)
    assert (e.name, e.status, e.reason, e.message, e.seed, e.runs) == (
        "adds", "failed", "check", "total reached 50", 11, n,
    )  # fmt: skip
    assert e.steps == log[n - 1]
    assert len(log) == n
    assert info.value.hook == "after_run"


@pytest.mark.parametrize("hook", ["before_run", "after_run"])
@pytest.mark.parametrize("offset", [1, 2, 3, 5], ids=["repeat", "shrink-1", "shrink-2", "shrink-4"])
def test_failure_in_repeat_or_a_shrinking_candidate_keeps_the_original_failure(
    hook: Hook, offset: int
) -> None:
    n = _original_run_number()
    law, log = _run(hook, n + offset)
    with pytest.raises(HookFailure) as info:
        execute(law, seed=11)
    e = info.value.earlier
    assert e is not None
    assert (e.status, e.reason, e.message, e.seed, e.runs) == (
        "failed", "check", "total reached 50", 11, n,
    )  # fmt: skip
    # The unshrunk steps of the run in which the failure was found, not a shrunk candidate.
    assert e.steps == log[n - 1]
    assert len(log) == n + offset
    assert "a failure was found" in str(info.value)
    assert "reason check" in str(info.value)


def test_a_hook_failure_before_any_law_failure_has_no_earlier() -> None:
    law, _ = _run("before_run", 1)
    with pytest.raises(HookFailure) as info:
        execute(law, seed=11)
    assert info.value.earlier is None
    assert "a failure was found" not in str(info.value)


def test_failure_in_before_run_of_the_failed_runs_own_slot_has_no_earlier() -> None:
    n = _original_run_number()
    law, log = _run("before_run", n)
    with pytest.raises(HookFailure) as info:
        execute(law, seed=11)
    assert info.value.earlier is None
    assert info.value.cause_text == "ValueError: hook down"
    assert log[-1] == []
