"""EN-7: rejections."""

from typing import Any

from laws import build

from lexlegis import Gen, Step, action, execute


class Reject(Exception):
    pass


class SubReject(Reject):
    pass


class Other(Exception):
    pass


def raise_(e: BaseException) -> Any:
    def call() -> None:
        raise e

    return call


def maybe(e: BaseException) -> Any:
    def call(x: bool) -> None:
        if x:
            raise e

    return call


def ok_action() -> Any:
    return action("ok", {}, lambda: None)


def test_a_rejected_step_is_recorded_and_the_run_continues() -> None:
    def given(self: Any) -> None:
        self.n = 0

    def call(self: Any, n: int) -> None:
        self.n += 1
        raise Reject

    law = build(
        "RejectedStepLaw",
        given=given,
        actions=lambda self: [action("a", {"n": Gen.int(0, 0)}, lambda n: call(self, n))],
        check=lambda self, c: c.verify(self.n < 4, "four steps ran"),
        rejections=(Reject,),
    )
    r = execute(law, seed=1)
    assert (r.reason, r.message) == ("check", "four steps ran")
    assert r.steps == [Step("a", {"n": 0}, True)] * 4


def test_the_checks_still_run_after_a_rejection() -> None:
    log: list[str] = []

    def check(self: Any, c: Any) -> None:
        log.append("check")
        c.verify(True, "ok")

    law = build(
        "AfterRejectionLaw",
        max_actions=2,
        actions=lambda self: [action("a", {"x": Gen.bool()}, maybe(Reject())), ok_action()],
        check=check,
        rejections=(Reject,),
    )
    assert execute(law, seed=1).status == "passed"
    assert log == ["check"] * 1500


def test_a_subclass_of_a_rejection_is_a_rejection() -> None:
    law = build(
        "SubLaw",
        actions=lambda self: [action("a", {"x": Gen.bool()}, maybe(SubReject())), ok_action()],
        check=lambda self, c: c.verify(True, "ok"),
        rejections=(Reject,),
    )
    assert execute(law, seed=1).status == "passed"


def test_an_error_that_is_not_listed_is_reason_error() -> None:
    law = build(
        "UnlistedLaw",
        actions=lambda self: [action("a", {}, raise_(Other("x")))],
        check=lambda self, c: c.verify(True, "ok"),
        rejections=(Reject,),
    )
    r = execute(law, seed=1)
    assert (r.reason, r.message) == ("error", 'action "a": Other: x')
    assert r.steps == [Step("a", {}, False)]


def test_the_same_exception_from_given_is_reason_error() -> None:
    def given(self: Any) -> None:
        raise Reject("setup")

    law = build(
        "GivenRejectLaw",
        given=given,
        actions=lambda self: [action("a", {}, lambda: None)],
        check=lambda self, c: c.verify(True, "ok"),
        rejections=(Reject,),
    )
    r = execute(law, seed=1)
    assert (r.reason, r.message, r.steps) == ("error", "given: Reject: setup", [])


def test_the_same_exception_from_check_is_reason_error() -> None:
    def check(self: Any, c: Any) -> None:
        raise Reject("in check")

    law = build(
        "CheckRejectLaw",
        actions=lambda self: [action("a", {}, lambda: None)],
        check=check,
        rejections=(Reject,),
    )
    r = execute(law, seed=1)
    assert (r.reason, r.message) == ("error", "check: Reject: in check")


def test_a_bad_rejections_is_found_before_any_run_starts() -> None:
    import pytest

    from lexlegis.errors import ConfigurationError

    calls: list[str] = []
    law = build(
        "BadRejectionsLaw",
        given=lambda self: calls.append("given"),
        actions=lambda self: [action("go", {}, lambda: calls.append("go"))],
        check=lambda self, c: c.verify(True, "ok"),
    )
    law.rejections = lambda self: [int]  # type: ignore[method-assign]
    with pytest.raises(ConfigurationError, match="entry 0 must be an exception class"):
        execute(law, seed=1)
    assert calls == []
