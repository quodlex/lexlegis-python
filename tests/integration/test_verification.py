"""EN-9: verification and vacuity (ADR 0003)."""

import contextlib
import unittest
from typing import Any

import pytest
from laws import build

from lexlegis import Step, action, execute
from lexlegis.engine import vacuity
from lexlegis.errors import ConfigurationError
from lexlegis.records import ActionTally, Ctx, Tally


def go(self: Any) -> list[Any]:
    return [action("go", {}, lambda: None)]


def run(check: Any, name: str = "VerifyLaw") -> Any:
    return execute(build(name, actions=go, check=check), seed=1)


def test_a_passing_verification_counts() -> None:
    r = run(lambda self, c: c.verify(True, "ok"))
    assert (r.status, r.runs) == ("passed", 500)


def test_a_failed_verification_is_reason_check_with_its_message() -> None:
    r = run(lambda self, c: c.verify(False, "broken"))
    assert (r.status, r.reason, r.message, r.steps) == ("failed", "check", "broken", [])


def test_the_first_failed_message_wins_and_the_check_continues() -> None:
    reached: list[str] = []

    def check(self: Any, c: Any) -> None:
        c.verify(False, "first")
        c.verify(False, "second")
        reached.append("end")

    r = run(check)
    assert r.message == "first"
    assert reached == ["end"] * 2  # the search run and the repeat: no step to remove


def test_an_empty_message_still_fails_with_a_text() -> None:
    assert run(lambda self, c: c.verify(False, "")).message == "check failed"


def test_an_assertion_error_is_reason_check_with_its_message() -> None:
    def check(self: Any, c: Any) -> None:
        raise AssertionError("not equal")

    r = run(check)
    assert (r.reason, r.message) == ("check", "not equal")


def test_a_subclass_of_assertion_error_is_reason_check() -> None:
    class MyFailure(AssertionError):
        pass

    def check(self: Any, c: Any) -> None:
        raise MyFailure("mine")

    assert (run(check).reason, run(check).message) == ("check", "mine")


def test_a_unittest_failure_is_reason_check() -> None:
    def check(self: Any, c: Any) -> None:
        unittest.TestCase().assertEqual(1, 2)  # noqa: PT009

    r = run(check)
    assert (r.reason, r.message) == ("check", "1 != 2")


def test_an_assertion_error_without_text_gets_a_text() -> None:
    def check(self: Any, c: Any) -> None:
        raise AssertionError

    assert run(check).message == "check failed"


def test_a_failed_verification_message_wins_over_a_later_assertion_error() -> None:
    def check(self: Any, c: Any) -> None:
        c.verify(False, "verify")
        raise AssertionError("assert")

    assert run(check).message == "verify"


def test_a_bare_assert_that_passes_is_not_a_verification() -> None:
    def check(self: Any, c: Any) -> None:
        assert True

    r = run(check)
    assert (r.status, r.reason, r.steps) == ("failed", "vacuous", [])


@pytest.mark.parametrize("bad", [1, 0, None, "yes", [], object()])
def test_a_non_bool_is_a_configuration_error(bad: Any) -> None:
    with pytest.raises(ConfigurationError) as info:
        run(lambda self, c: c.verify(bad, "m"), "NonBoolLaw")
    text = str(info.value)
    assert text.startswith(
        "lexlegis: configuration error: law non_bool, check: "
        "c.verify needs True or False as its first argument, got "
    )


def test_a_non_bool_cannot_be_hidden_by_catching_it() -> None:
    def check(self: Any, c: Any) -> None:
        with contextlib.suppress(Exception):
            c.verify(1, "m")

    with pytest.raises(ConfigurationError, match=r"c\.verify needs True or False"):
        run(check)


def test_a_wrong_verify_wins_over_a_later_exception_of_the_check() -> None:
    def check(self: Any, c: Any) -> None:
        with contextlib.suppress(Exception):
            c.verify(None, "m")
        raise ValueError("later")

    with pytest.raises(ConfigurationError, match=r"c\.verify needs True or False"):
        run(check)


def test_an_action_that_is_never_accepted_is_vacuous() -> None:
    def actions(self: Any) -> list[Any]:
        return [
            action("go", {}, lambda: None),
            action("hidden", {}, lambda: None).when(lambda: False),
        ]

    r = execute(
        build("HiddenLaw", actions=actions, check=lambda self, c: c.verify(True, "ok")), seed=1
    )
    assert (r.reason, r.steps) == ("vacuous", [])
    assert r.message == (
        "no failure was found, but the search tested too little:\n"
        "action hidden: never available. Check its condition and its choice functions."
    )


def test_a_run_in_which_the_check_verifies_nothing_is_allowed() -> None:
    def given(self: Any) -> None:
        self.n = 0

    def actions(self: Any) -> list[Any]:
        return [action("add", {}, lambda: setattr(self, "n", self.n + 1))]

    def check(self: Any, c: Any) -> None:
        if self.n == 3:
            c.verify(True, "ok")

    r = execute(build("SomeRunsLaw", given=given, actions=actions, check=check), seed=1)
    assert r.status == "passed"


def test_a_failure_is_reported_instead_of_vacuity() -> None:
    def actions(self: Any) -> list[Any]:
        return [action("go", {}, lambda: 1 / 0)]

    r = execute(build("FailInsteadLaw", actions=actions, check=lambda self, c: None), seed=1)
    assert (r.reason, r.steps) == ("error", [Step("go", {}, False)])


def test_vacuity_lists_each_untested_action_and_the_missing_verification() -> None:
    ctx = Ctx("x", lambda: None, 1, ())  # type: ignore[arg-type,return-value]
    ctx.tally = Tally(
        [
            ActionTally("a", available=0),
            ActionTally("b", available=5, selected=0),
            ActionTally("c", available=5, selected=3, rejection="Reject: no"),
            ActionTally("d", available=5, selected=3, accepted=1),
        ],
        verified=0,
    )
    assert vacuity(ctx) == (
        "no failure was found, but the search tested too little:\n"
        "action a: never available. Check its condition and its choice functions.\n"
        "action b: never selected. Raise runs() or max_actions().\n"
        "action c: always rejected (Reject: no)."
        " Check its inputs, its condition and rejections().\n"
        "no check verified anything in any run. Call c.verify in check."
        " A passing assert statement is not a verification."
    )
    ctx.tally = Tally([ActionTally("d", available=5, selected=3, accepted=1)], verified=1)
    assert vacuity(ctx) is None
