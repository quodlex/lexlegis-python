"""CM-6: the exit code comes only from the end state of the child and the records."""

import pytest

from lexlegis.cli.decide import decide
from lexlegis.report import Report, Step
from lexlegis.reportdir import BadRecord, Record

PASSED = Report("a", "passed", 1, 5)
FAILED = Report("b", "failed", 2, 7, "check", "bad", [Step("tick", {}, False)])


def rec(state: str, name: str = "a", **kw: object) -> Record:
    return Record(state, name, f"/p/laws/{name}.py", **kw)  # type: ignore[arg-type]


def passed(name: str = "a") -> Record:
    return rec("passed", name, report=Report(name, "passed", 1, 5))


def failed(name: str = "b") -> Record:
    return rec("failed", name, report=Report(name, "failed", 2, 7, "check", "bad", []))


def test_all_passed_and_the_child_ended_with_0_is_exit_0() -> None:
    d = decide([passed("a"), passed("b")], 0, None, False)
    assert (d.code, d.causes) == (0, [])
    assert [r.name for r in d.laws] == ["a", "b"]


def test_a_failed_law_and_the_child_code_1_is_exit_1() -> None:
    d = decide([passed("a"), failed("b")], 1, None, False)
    assert (d.code, d.causes) == (1, [])
    assert [r.status for r in d.laws] == ["passed", "failed"]


def test_no_record_at_all_is_exit_2() -> None:
    d = decide([], 5, None, False)
    assert d.code == 2
    assert any("no law" in c for c in d.causes)


def test_only_filtered_records_without_a_selected_law_are_exit_2() -> None:
    assert decide([rec("filtered", "a")], 0, None, False).code == 2


def test_a_law_option_that_matches_no_law_names_the_known_laws() -> None:
    d = decide([rec("filtered", "a"), rec("filtered", "b")], 0, "zzz", False)
    assert d.code == 2
    assert "--law=zzz matches no law" in d.causes[0]
    assert "a, b" in d.causes[0]


def test_a_selected_law_is_the_only_one_in_the_report() -> None:
    d = decide([passed("a"), rec("filtered", "b")], 0, "a", False)
    assert (d.code, [r.name for r in d.laws]) == (0, ["a"])


@pytest.mark.parametrize("state", ["found", "started", "did not run", "collection error"])
def test_a_record_in_an_unfinished_state_is_exit_2(state: str) -> None:
    d = decide([passed("a"), rec(state, "b", cause="why")], 1, None, False)
    assert d.code == 2
    assert any("b" in c for c in d.causes)


def test_a_found_law_that_never_started_says_so() -> None:
    d = decide([passed("a"), rec("found", "b")], 0, None, False)
    assert any("never started" in c and "b" in c for c in d.causes)


def test_a_did_not_run_record_shows_its_cause_and_keeps_an_earlier_failure() -> None:
    earlier = Report("b", "failed", 9, 3, "check", "kept", [])
    d = decide([rec("did not run", "b", cause="hook broke", earlier=earlier)], 1, None, False)
    assert d.code == 2
    assert any("hook broke" in c for c in d.causes)
    assert d.shown == [earlier]
    assert d.laws == []


def test_a_failure_and_a_law_that_did_not_run_is_exit_2_and_keeps_the_failure() -> None:
    d = decide(
        [failed("a_fails"), rec("did not run", "b_broken", cause="no actions")], 1, None, False
    )
    assert d.code == 2
    assert [r.name for r in d.shown] == ["a_fails"]


@pytest.mark.parametrize("code", [2, 3, 4, 5, 6, 255])
def test_a_child_code_other_than_0_and_1_is_exit_2(code: int) -> None:
    d = decide([passed("a")], code, None, False)
    assert d.code == 2
    assert any(f"code {code}" in c for c in d.causes)


def test_a_child_that_ended_by_a_signal_is_exit_2() -> None:
    d = decide([passed("a")], -9, None, False)
    assert d.code == 2
    assert any("signal 9" in c for c in d.causes)


def test_a_child_that_did_not_end_is_exit_2() -> None:
    assert decide([passed("a")], None, None, False).code == 2


def test_child_code_1_without_a_failed_record_is_exit_2() -> None:
    d = decide([passed("a")], 1, None, False)
    assert d.code == 2
    assert any("no failed law record" in c for c in d.causes)


def test_child_code_0_with_a_failed_record_is_exit_2() -> None:
    d = decide([failed("b")], 0, None, False)
    assert d.code == 2
    assert any("reported success" in c for c in d.causes)


def test_a_record_that_cannot_be_read_is_exit_2() -> None:
    d = decide([passed("a"), BadRecord("x.json", "ValueError: no")], 0, None, False)
    assert d.code == 2
    assert any("x.json" in c and "ValueError" in c for c in d.causes)


def test_two_records_with_one_name_are_exit_2_and_neither_is_listed() -> None:
    d = decide([passed("a"), passed("a"), passed("c")], 0, None, False)
    assert d.code == 2
    assert [r.name for r in d.laws] == ["c"]
    assert any("two laws are named a" in c for c in d.causes)


def test_a_duplicate_name_is_exit_2_even_with_a_law_option() -> None:
    d = decide([rec("filtered", "a"), rec("filtered", "a"), passed("c")], 0, "c", False)
    assert d.code == 2


def test_an_interrupt_is_exit_2_and_hides_the_unfinished_records() -> None:
    d = decide([passed("a"), rec("started", "b")], -15, None, True)
    assert d.code == 2
    assert d.causes == ["the command was interrupted"]


def test_the_laws_are_in_order_of_name() -> None:
    d = decide([passed("b"), passed("a"), passed("c")], 0, None, False)
    assert [r.name for r in d.laws] == ["a", "b", "c"]


def test_the_same_cause_is_not_listed_twice() -> None:
    d = decide(
        [rec("collection error", "x", cause="same"), rec("collection error", "x", cause="same")],
        2,
        None,
        False,
    )
    assert len(d.causes) == len(set(d.causes))


# --- review findings ------------------------------------------------------------------------------


def test_two_laws_with_one_name_name_their_files_in_order_and_once() -> None:
    a = Record("found", "d", "/p/laws/b.py")
    b = Record("found", "d", "/p/laws/a.py")
    d = decide([a, b], 1, None, False)
    assert d.code == 2
    assert d.causes.count("two laws are named d: /p/laws/a.py and /p/laws/b.py") == 1
    assert not any("never started" in c for c in d.causes)


def test_reports_kept_by_a_hook_failure_are_shown_in_order_of_name() -> None:
    def earlier(n: str) -> Report:
        return Report(n, "failed", 1, 1, "check", "m", [])

    recs = [
        rec("did not run", "z", cause="x", earlier=earlier("z")),
        rec("did not run", "m", cause="x", earlier=earlier("m")),
        rec("did not run", "a", cause="x", earlier=earlier("a")),
    ]
    d = decide(recs, 1, None, False)
    assert [r.name for r in d.shown] == ["a", "m", "z"]


def test_a_failed_law_that_is_not_selected_does_not_fail_the_run() -> None:
    recs = [passed("a"), rec("failed", "b", report=Report("b", "failed", 1, 1, "check", "m", []))]
    d = decide(recs, 0, "a", False)
    assert (d.code, d.causes) == (0, [])


@pytest.mark.parametrize("state", ["did not run", "collection error"])
def test_a_law_that_did_not_run_explains_the_pytest_failure(state: str) -> None:
    d = decide([rec(state, "a", cause="why")], 1, None, False)
    assert d.code == 2
    assert not any("no failed law record explains" in c for c in d.causes)
