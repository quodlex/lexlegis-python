"""EN-11: properties of the shrinker, with Hypothesis, and shrinking through real laws."""

from collections.abc import Sequence
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st
from laws import build

from lexlegis import Gen, action, execute
from lexlegis.gen import BoolSpec, ChoiceSpec, IntSpec, StringSpec
from lexlegis.records import Arg, Failure, Outcome, Recorded
from lexlegis.shrink import LIMIT, measure, same, shrink

INT = IntSpec(-50, 50)
CHOICE = ChoiceSpec(("a", "b", "c"))

arg_lists = {
    0: st.tuples(st.integers(-50, 50).map(lambda v: Arg(INT, v))),
    1: st.tuples(
        st.booleans().map(lambda v: Arg(BoolSpec(), v)),
        st.text(max_size=6).map(lambda v: Arg(StringSpec(), v)),
    ),
    2: st.tuples(
        st.integers(0, 2).map(lambda v: Arg(CHOICE, v)),
        st.integers(0, 1000).map(lambda v: Arg(IntSpec(0, 1000), v)),
    ),
}
steps_st = st.lists(
    st.integers(0, 2).flatmap(lambda a: arg_lists[a].map(lambda args: Recorded(a, args))),
    min_size=1,
    max_size=30,
)


def predicate(need: int, total: int) -> Any:
    """Fails if at least `need` steps of action 0 exist and their values add up to `total`.

    The error type depends on whether a True bool is present, so a candidate can change it.
    """

    def run(steps: Sequence[Recorded]) -> Failure | None:
        zeros = [s for s in steps if s.a == 0]
        if len(zeros) < need or sum(abs(int(s.args[0].v)) for s in zeros) < total:
            return None
        has_true = any(s.a == 1 and s.args[0].v is True for s in steps)
        return Failure("error", "m", ("x.A",) if has_true else ("x.B",))

    return run


def size(steps: Sequence[Recorded]) -> tuple[int, int]:
    return (len(steps), measure(steps))


@settings(max_examples=300, deadline=None)
@given(steps=steps_st, need=st.integers(0, 3), total=st.integers(0, 120))
def test_the_result_fails_the_same_way_is_never_larger_and_uses_at_most_1000_runs(
    steps: list[Recorded], need: int, total: int
) -> None:
    pred = predicate(need, total)
    calls: list[list[Recorded]] = []

    def run(candidate: list[Recorded]) -> Outcome:
        calls.append(candidate)
        return Outcome(taken=list(candidate), failure=pred(candidate))

    repeat = run(steps)
    if repeat.failure is None:
        return  # the input has to fail, as a repeated failure does
    calls.clear()
    result = shrink(run, steps, repeat)
    assert result.failure is not None
    assert same(result.failure, repeat.failure)
    assert same(pred(result.taken), repeat.failure)
    assert size(result.taken) <= size(steps)
    assert len(calls) <= LIMIT
    for s in result.taken:
        for a in s.args:
            if isinstance(a.spec, IntSpec):
                assert a.spec.lo <= int(a.v) <= a.spec.hi
            if isinstance(a.spec, ChoiceSpec):
                assert 0 <= int(a.v) < 3
    again = shrink(run, steps, repeat)
    assert again.taken == result.taken  # no random choice


@settings(max_examples=40, deadline=None)
@given(seed=st.integers(0, 2**63 - 1), threshold=st.integers(1, 400))
def test_a_real_law_shrinks_to_the_boundary_and_stays_within_1000_runs(
    seed: int, threshold: int
) -> None:
    givens: list[int] = []
    first_failure: list[int] = []

    def given_(self: Any) -> None:
        givens.append(1)
        self.total = 0

    def check(self: Any, c: Any) -> None:
        ok = self.total < threshold
        if not ok and not first_failure:
            first_failure.append(len(givens))
        c.verify(ok, "total reached the threshold")

    law = build(
        "SumLaw",
        given=given_,
        actions=lambda self: [
            action("add", {"n": Gen.int(0, 100)}, lambda n: setattr(self, "total", self.total + n))
        ],
        check=check,
        max_actions=50,
        runs=2000,
    )
    r = execute(law, seed=seed)
    if r.status == "passed":
        return  # 50 actions of at most 100 can miss a high threshold
    assert (r.reason, r.message) == ("check", "total reached the threshold")
    assert r.steps is not None
    total = sum(int(s.input["n"]) for s in r.steps)  # type: ignore[call-overload]
    assert total >= threshold
    # No step can go: without any one, the total is below the threshold.
    assert all(total - int(s.input["n"]) < threshold for s in r.steps)  # type: ignore[call-overload]
    assert len(givens) - first_failure[0] <= 1 + LIMIT


def test_a_different_error_type_is_not_accepted_while_shrinking() -> None:
    def call(n: int) -> None:
        if n >= 50:
            raise ValueError("high")
        if n >= 10:
            raise KeyError("low")

    for seed in (1, 2, 3, 4, 5):
        law = build(
            "TypeLaw",
            actions=lambda self: [action("go", {"n": Gen.int(0, 100)}, call)],
            check=lambda self, c: c.verify(True, "ok"),
        )
        r = execute(law, seed=seed)
        assert r.reason == "error"
        assert r.steps is not None
        assert len(r.steps) == 1
        n = r.steps[0].input["n"]
        assert (r.message, n) in (
            ('action "go": ValueError: high', 50),
            ("action \"go\": KeyError: 'low'", 10),
        )


def test_the_cause_chain_is_part_of_the_error_type() -> None:
    def call(n: int) -> None:
        if n >= 50:
            raise RuntimeError("same text") from ValueError()
        if n >= 10:
            raise RuntimeError("same text") from KeyError()

    outcomes = set()
    for seed in range(1, 8):
        law = build(
            "CauseLaw",
            actions=lambda self: [action("go", {"n": Gen.int(0, 100)}, call)],
            check=lambda self, c: c.verify(True, "ok"),
        )
        r = execute(law, seed=seed)
        assert r.steps is not None
        outcomes.add(r.steps[0].input["n"])
    assert outcomes <= {50, 10}
