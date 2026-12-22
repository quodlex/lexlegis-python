"""EN-10: the repeat of a failure."""

from typing import Any

from laws import build

from lexlegis import Step, action, execute
from lexlegis.execute import NO_REPEAT


def test_a_failure_that_does_not_repeat_reports_the_original_steps() -> None:
    calls = {"n": 0}

    def given(self: Any) -> None:
        self.bad = False

    def go(self: Any) -> None:
        calls["n"] += 1
        self.bad = calls["n"] == 1  # only the first call of the whole execution is wrong

    law = build(
        "FlakyLaw",
        given=given,
        actions=lambda self: [action("go", {}, lambda: go(self))],
        check=lambda self, c: c.verify(not self.bad, "first call"),
    )
    r = execute(law, seed=1)
    assert (r.status, r.reason) == ("failed", "check")
    assert r.message == "first call; the failure did not repeat, so these are the original steps"
    assert r.message == f"first call; {NO_REPEAT}"
    assert r.steps == [Step("go", {}, False)]
    assert r.runs == 2  # the search run and the repeat


def test_a_failure_that_repeats_is_reported_without_a_note() -> None:
    def given(self: Any) -> None:
        self.bad = False

    law = build(
        "SteadyLaw",
        given=given,
        actions=lambda self: [action("go", {}, lambda: setattr(self, "bad", True))],
        check=lambda self, c: c.verify(not self.bad, "steady"),
    )
    r = execute(law, seed=1)
    assert r.message == "steady"
    # search run, repeat, and one candidate: the step removed, which does not fail
    assert r.runs == 3


def test_a_repeat_with_another_reason_is_not_a_repeat() -> None:
    calls = {"n": 0}

    def given(self: Any) -> None:
        self.bad = False

    def go(self: Any) -> None:
        calls["n"] += 1
        if calls["n"] > 1:
            raise ValueError("second time")
        self.bad = True

    law = build(
        "OtherReasonLaw",
        given=given,
        actions=lambda self: [action("go", {}, lambda: go(self))],
        check=lambda self, c: c.verify(not self.bad, "first time"),
    )
    r = execute(law, seed=1)
    assert r.reason == "check"
    assert r.message == f"first time; {NO_REPEAT}"
    assert r.steps == [Step("go", {}, False)]
