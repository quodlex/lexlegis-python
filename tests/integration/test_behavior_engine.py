"""The behavior cases of doc/conformance/behavior.md that need no hooks and no command."""

from collections.abc import Callable
from typing import Any

from laws import build

from lexlegis import Action, C, Report, Step, action, execute


class Rejection(Exception):
    pass


def test_rejected_action() -> None:
    def actions(self: Any) -> list[Action]:
        return [action("open", {}, lambda: None), action("close", {}, _raise(Rejection()))]

    law = build(
        "RejectedActionLaw",
        actions=actions,
        check=lambda self, c: c.verify(True, "ok"),
        rejections=(Rejection,),
    )
    r = execute(law, seed=1)
    assert (r.status, r.reason, r.steps) == ("failed", "vacuous", [])
    assert r.message == (
        "no failure was found, but the search tested too little:\n"
        "action close: always rejected (Rejection: )."
        " Check its inputs, its condition and rejections()."
    )


def test_no_verification() -> None:
    law = build(
        "NoVerificationLaw",
        actions=lambda self: [action("go", {}, lambda: None)],
        check=lambda self, c: None,
    )
    r = execute(law, seed=1)
    assert (r.status, r.reason, r.steps) == ("failed", "vacuous", [])
    assert r.message == (
        "no failure was found, but the search tested too little:\n"
        "no check verified anything in any run. Call c.verify in check."
        " A passing assert statement is not a verification."
    )


def test_late_verification() -> None:
    def given(self: Any) -> None:
        self.n = 0

    def add(self: Any) -> None:
        self.n += 1

    def check(self: Any, c: C) -> None:
        if self.n > 0:
            c.verify(True, "ok")

    law = build(
        "LateVerificationLaw",
        given=given,
        actions=lambda self: [action("add", {}, lambda: add(self))],
        check=check,
    )
    assert execute(law, seed=1) == Report("late_verification", "passed", 1, 500)


def test_unexpected_error() -> None:
    law = build(
        "UnexpectedErrorLaw",
        actions=lambda self: [action("explode", {}, _raise(ValueError("boom")))],
        check=lambda self, c: c.verify(True, "ok"),
    )
    r = execute(law, seed=1)
    assert (r.status, r.reason) == ("failed", "error")
    assert r.message == 'action "explode": ValueError: boom'
    assert r.steps == [Step("explode", {}, False)]


def test_check_after_rejection() -> None:
    def given(self: Any) -> None:
        self.flag = False

    def brk(self: Any) -> None:
        self.flag = True
        raise Rejection

    law = build(
        "CheckAfterRejectionLaw",
        given=given,
        actions=lambda self: [action("break", {}, lambda: brk(self))],
        check=lambda self, c: c.verify(not self.flag, "the flag is set"),
        rejections=(Rejection,),
    )
    r = execute(law, seed=1)
    assert (r.status, r.reason, r.message) == ("failed", "check", "the flag is set")
    assert r.steps == [Step("break", {}, True)]


def test_condition() -> None:
    def given(self: Any) -> None:
        self.is_open = False

    def flip(self: Any, now: bool) -> None:
        if self.is_open == now:
            raise RuntimeError("wrong state")
        self.is_open = now

    def actions(self: Any) -> list[Action]:
        return [
            action("open", {}, lambda: flip(self, True)).when(lambda: not self.is_open),
            action("close", {}, lambda: flip(self, False)).when(lambda: self.is_open),
        ]

    law = build(
        "ConditionLaw",
        given=given,
        actions=actions,
        check=lambda self, c: c.verify(True, "ok"),
    )
    assert execute(law, seed=1) == Report("condition", "passed", 1, 500)


def _raise(e: Exception) -> Callable[[], None]:
    def call() -> None:
        raise e

    return call
