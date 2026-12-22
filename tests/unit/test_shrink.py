"""EN-11: the shrinking passes, with a hand-written fake for the run function."""

from collections.abc import Callable, Sequence

import pytest

from lexlegis.gen import BoolSpec, ChoiceSpec, IntSpec, StringSpec
from lexlegis.records import Arg, Failure, Outcome, Recorded
from lexlegis.shrink import LIMIT, distance, measure, same, shrink

CHECK = Failure("check", "m")
Predicate = Callable[[Sequence[Recorded]], Failure | None]


def ints(lo: int, hi: int, *vs: int) -> Recorded:
    return Recorded(0, tuple(Arg(IntSpec(lo, hi), v) for v in vs))


class Fake:
    """A run function that fails according to a predicate, and records every candidate."""

    def __init__(self, predicate: Predicate) -> None:
        self.predicate = predicate
        self.calls: list[list[Recorded]] = []

    def __call__(self, steps: list[Recorded]) -> Outcome:
        self.calls.append(list(steps))
        return Outcome(taken=list(steps), failure=self.predicate(steps))


def run(predicate: Predicate, start: list[Recorded]) -> tuple[Outcome, Fake]:
    # An empty sequence never fails here: the cases are about values and blocks.
    fake = Fake(lambda st: predicate(st) if st else None)
    repeat = fake(start)
    assert repeat.failure is not None
    return shrink(fake, start, repeat), fake


def values(o: Outcome) -> list[list[int | bool | str]]:
    return [[a.v for a in s.args] for s in o.taken]


def test_same_compares_the_reason_and_for_error_the_type() -> None:
    err = Failure("error", "a", ("x.E",))
    assert same(Failure("check", "other text"), CHECK)
    assert not same(None, CHECK)
    assert not same(Failure("error", "m"), CHECK)
    assert same(Failure("error", "b", ("x.E",)), err)
    assert not same(Failure("error", "a", ("x.F",)), err)
    assert not same(Failure("error", "a", ("x.E", "x.C")), err)


def test_distance_and_measure() -> None:
    assert distance(Arg(IntSpec(-10, 200), -7)) == 7
    assert distance(Arg(IntSpec(5, 9), 8)) == 3
    assert distance(Arg(BoolSpec(), True)) == 1
    assert distance(Arg(BoolSpec(), False)) == 0
    assert distance(Arg(StringSpec(), "ab")) == 2
    assert distance(Arg(ChoiceSpec((1, 2, 3)), 2)) == 2
    assert measure([ints(0, 9, 3, 4), ints(0, 9, 5)]) == 12


def test_blocks_of_steps_are_removed() -> None:
    start = [Recorded(0 if i != 6 else 1, ()) for i in range(10)]
    o, _ = run(lambda st: CHECK if any(s.a == 1 for s in st) else None, start)
    assert o.taken == [Recorded(1, ())]


def test_an_int_moves_towards_zero_to_the_boundary_of_the_failure() -> None:
    o, _ = run(lambda st: CHECK if int(st[0].args[0].v) >= 37 else None, [ints(0, 1000, 900)])
    assert values(o) == [[37]]


def test_a_negative_int_moves_up_towards_zero() -> None:
    o, _ = run(lambda st: CHECK if int(st[0].args[0].v) <= -37 else None, [ints(-1000, 0, -900)])
    assert values(o) == [[-37]]


def test_an_int_moves_towards_the_bound_nearest_to_zero() -> None:
    o, _ = run(lambda st: CHECK, [ints(5, 100, 80)])
    assert values(o) == [[5]]
    o, _ = run(lambda st: CHECK if int(st[0].args[0].v) >= 20 else None, [ints(5, 100, 80)])
    assert values(o) == [[20]]


def test_a_bool_becomes_false_if_it_still_fails() -> None:
    step = Recorded(0, (Arg(BoolSpec(), True),))
    o, _ = run(lambda st: CHECK, [step])
    assert values(o) == [[False]]
    o, _ = run(lambda st: CHECK if st[0].args[0].v is True else None, [step])
    assert values(o) == [[True]]


def test_a_choice_moves_towards_position_zero() -> None:
    step = Recorded(0, (Arg(ChoiceSpec((1, 2, 3, 4)), 3),))
    o, _ = run(lambda st: CHECK, [step])
    assert values(o) == [[0]]
    o, _ = run(lambda st: CHECK if int(st[0].args[0].v) >= 2 else None, [step])
    assert values(o) == [[2]]


def test_a_string_shrinks_to_empty_or_to_the_code_points_that_matter() -> None:
    step = Recorded(0, (Arg(StringSpec(), "abcxdef"),))
    o, _ = run(lambda st: CHECK, [step])
    assert values(o) == [[""]]
    o, _ = run(lambda st: CHECK if "x" in str(st[0].args[0].v) else None, [step])
    assert values(o) == [["x"]]


def test_a_string_is_cut_by_code_points_not_by_utf16_units() -> None:
    step = Recorded(0, (Arg(StringSpec(), "a😀b😀"),))
    o, fake = run(lambda st: CHECK if "😀" in str(st[0].args[0].v) else None, [step])
    assert values(o) == [["😀"]]
    assert all(
        not any(0xD800 <= ord(ch) <= 0xDFFF for ch in str(a.v))
        for c in fake.calls
        for s in c
        for a in s.args
    )


def test_two_integers_are_lowered_together() -> None:
    # One value alone cannot move: a == b is needed. Together they reach (7, 7).
    start = [ints(0, 100, 50, 50)]
    o, _ = run(
        lambda st: (
            CHECK if st[0].args[0].v == st[0].args[1].v and int(st[0].args[0].v) >= 7 else None
        ),
        start,
    )
    assert values(o) == [[7, 7]]


def test_a_candidate_with_another_reason_is_not_accepted() -> None:
    err_a = Failure("error", "m", ("x.A",))
    err_b = Failure("error", "m", ("x.B",))

    def predicate(st: Sequence[Recorded]) -> Failure | None:
        if len(st) == 2:
            return err_a
        return err_b if len(st) == 1 else None

    o, _ = run(predicate, [Recorded(0, ()), Recorded(0, ())])
    assert len(o.taken) == 2
    assert o.failure == err_a


def test_a_candidate_must_be_smaller() -> None:
    # Every candidate fails, but a value that moves away from the target is never tried.
    o, fake = run(lambda st: CHECK, [ints(0, 100, 0)])
    assert values(o) == [[0]]
    assert fake.calls == [[ints(0, 100, 0)], []]


def test_a_candidate_is_never_run_twice() -> None:
    start = [ints(0, 9, 3, 3), ints(0, 9, 3, 3), ints(0, 9, 3, 3)]
    _, fake = run(lambda st: CHECK if len(st) >= 2 and st[0].args[0].v == 3 else None, start)
    keys = [tuple((s.a, *(a.v for a in s.args)) for s in c) for c in fake.calls]
    assert len(keys) == len(set(keys))
    assert keys[0] == tuple((s.a, *(a.v for a in s.args)) for s in start)


def test_at_most_1000_candidates_run_after_the_repeat() -> None:
    # Fails only with 400 odd values: no block can go, and each value needs many tries.
    start = [ints(0, 10**9, *(10**9 - 1,)) for _ in range(400)]

    def predicate(st: Sequence[Recorded]) -> Failure | None:
        odd = all(int(s.args[0].v) % 2 == 1 for s in st)
        return CHECK if len(st) == 400 and odd else None

    o, fake = run(predicate, start)
    assert LIMIT == 1000
    assert len(fake.calls) == 1001  # the repeat and exactly 1000 candidates
    assert o.failure == CHECK
    assert len(o.taken) == 400


def test_a_candidate_that_raises_ends_the_shrinking_by_raising() -> None:
    class Stop(Exception):
        pass

    start = [Recorded(0, ()), Recorded(0, ())]

    def bad(steps: list[Recorded]) -> Outcome:
        raise Stop

    with pytest.raises(Stop):
        shrink(bad, start, Outcome(taken=start, failure=CHECK))


def _fixed(taken: list[Recorded]) -> Callable[[list[Recorded]], Outcome]:
    """A run function that gives the same failure with the same `taken` for any candidate."""
    return lambda steps: Outcome(taken=list(taken), failure=CHECK)


def test_a_candidate_with_an_equal_size_is_not_accepted() -> None:
    start = [ints(0, 9, 5)]
    repeat = Outcome(taken=start, failure=CHECK)
    assert shrink(_fixed(start), start, repeat) is repeat


def test_a_candidate_with_more_steps_is_not_accepted() -> None:
    start = [ints(0, 9, 5)]
    repeat = Outcome(taken=start, failure=CHECK)
    longer = [ints(0, 9, 5), ints(0, 9, 5)]
    assert shrink(_fixed(longer), start, repeat) is repeat


def test_a_candidate_with_equal_steps_and_a_larger_measure_is_not_accepted() -> None:
    start = [ints(0, 9, 5)]
    repeat = Outcome(taken=start, failure=CHECK)
    assert shrink(_fixed([ints(0, 9, 7)]), start, repeat) is repeat


def test_a_pair_step_that_shortens_the_sequence_ends_the_pair() -> None:
    def run_fn(steps: list[Recorded]) -> Outcome:
        v = int(steps[0].args[0].v) if steps else 0
        if len(steps) == 2 and steps[0].args[0].v == steps[1].args[0].v and v >= 1:
            return Outcome(taken=steps[:1] if v <= 10 else list(steps), failure=CHECK)
        return Outcome(taken=list(steps), failure=None)

    start = [ints(0, 100, 50), ints(0, 100, 50)]
    result = shrink(run_fn, start, Outcome(taken=start, failure=CHECK))
    assert len(result.taken) == 1
    assert values(result) == [[7]]


def strings(*vs: str) -> Recorded:
    return Recorded(0, tuple(Arg(StringSpec(), v) for v in vs))


def test_a_string_that_that_can_be_empty_is_tried_empty_by_the_first_candidate() -> None:
    result, fake = run(
        lambda st: CHECK if st[0].args[0].v in ("", "ab", "a") else None, [strings("ab")]
    )
    assert values(result) == [[""]]
    assert [c[0].args[0].v for c in fake.calls if c] == ["ab", ""]


def test_string_blocks_are_tried_in_the_documented_order() -> None:
    result, fake = run(lambda st: CHECK if "d" in str(st[0].args[0].v) else None, [strings("abcd")])
    assert values(result) == [["d"]]
    assert [c[0].args[0].v for c in fake.calls if c] == [
        "abcd",
        "",
        "cd",
        "d",
    ]


# Golden candidate sequences: a change to a pass shows up here (found by scripts/mutate.sh).


def calls(fake: Fake) -> list[list[tuple[int, list[object]]]]:
    return [[(s.a, [a.v for a in s.args]) for s in c] for c in fake.calls]


def test_equal_values_are_lowered_together_in_the_documented_order() -> None:
    def pred(st: Sequence[Recorded]) -> Failure | None:
        ok = len(st) >= 2 and st[0].args[0].v == st[1].args[0].v and int(st[0].args[0].v) >= 3
        return CHECK if ok else None

    o, fake = run(pred, [ints(0, 20, 9), ints(0, 20, 9), ints(0, 20, 4)])
    assert values(o) == [[3], [3]]
    assert [[v for _, v in c] for c in calls(fake)] == [
        [[9], [9], [4]], [], [[9], [4]], [[9], [9]],
        [[0], [9]], [[4], [9]], [[6], [9]], [[7], [9]], [[8], [9]],
        [[9], [0]], [[9], [6]], [[9], [7]], [[9], [8]],
        [[0], [0]], [[5], [5]], [[3], [3]], [[2], [2]],
        [[3]], [[0], [3]], [[1], [3]], [[2], [3]],
        [[3], [0]], [[3], [1]], [[3], [2]],
    ]  # fmt: skip


def test_two_values_on_opposite_sides_of_the_target_are_not_lowered_together() -> None:
    # a - b == 10 survives lowering both by the same amount, so a wrong pair step would run it.
    def pred(st: Sequence[Recorded]) -> Failure | None:
        ok = len(st) >= 1 and st[0].args[0].v - st[0].args[1].v == 10  # type: ignore[operator]
        return CHECK if ok else None

    o, fake = run(pred, [ints(-9, 9, 5, -5)])
    assert values(o) == [[5, -5]]
    assert [c[0].args[0].v for c in fake.calls if c] == [5, 0, 2, 3, 4, 5, 5, 5, 5]
    assert len(fake.calls) == 10


def test_a_value_one_step_from_its_target_is_lowered_with_its_pair() -> None:
    o, fake = run(
        lambda st: CHECK if st[0].args[0].v == st[0].args[1].v else None, [ints(-9, 9, 1, 1)]
    )
    assert values(o) == [[0, 0]]
    assert len(fake.calls) == 5


def test_a_string_is_cut_in_the_documented_order() -> None:
    start = [Recorded(0, (Arg(StringSpec(), "abcqdefgh"),))]
    o, fake = run(lambda st: CHECK if "q" in str(st[0].args[0].v) else None, start)
    assert values(o) == [["q"]]
    assert [c[0].args[0].v for c in fake.calls if c] == [
        "abcqdefgh", "", "defgh", "abcqh", "abcq", "cq", "q",
    ]  # fmt: skip


def test_blocks_of_steps_are_removed_in_the_documented_order() -> None:
    o, fake = run(lambda st: CHECK if len(st) >= 3 else None, [ints(0, 9, 1)] * 5)
    assert values(o) == [[0], [0], [0]]
    assert [len(c) for c in fake.calls] == [5, 0, 3, 1, 2, 3, 3, 3, 2]


def test_a_candidate_that_is_not_smaller_does_not_stop_the_search_for_a_value() -> None:
    # The candidate at the target fails the same way, but its run took one more step: it is not
    # smaller, so the shrinker goes on to the binary search.
    def run_fn(steps: list[Recorded]) -> Outcome:
        v = int(steps[0].args[0].v) if steps else 0
        if steps and v == 0:
            return Outcome(taken=[*steps, *steps], failure=CHECK)
        return Outcome(taken=list(steps), failure=CHECK if steps and v >= 7 else None)

    start = [ints(0, 100, 50)]
    result = shrink(run_fn, start, Outcome(taken=start, failure=CHECK))
    assert values(result) == [[7]]


def test_a_pair_lowers_only_the_chosen_value_of_a_step_with_several_values() -> None:
    def pred(st: Sequence[Recorded]) -> Failure | None:
        ok = (
            len(st) == 2
            and st[0].args[0].v == st[1].args[1].v
            and st[1].args[0].v == 5
            and int(st[0].args[0].v) >= 3
        )
        return CHECK if ok else None

    o, _ = run(pred, [ints(0, 20, 9), ints(0, 20, 5, 9)])
    assert values(o) == [[3], [5, 3]]


def test_a_string_is_cut_by_every_block_size_down_to_one() -> None:
    start = [Recorded(0, (Arg(StringSpec(), "zzaazzba"),))]
    o, fake = run(lambda st: CHECK if "az" in str(st[0].args[0].v) else None, start)
    assert values(o) == [["az"]]
    assert [c[0].args[0].v for c in fake.calls if c] == [
        "zzaazzba", "", "zzba", "zzaa", "aazzba", "aaba", "aazz", "azz", "zz", "az", "a", "z",
    ]  # fmt: skip


def test_a_pair_that_shortens_the_sequence_does_not_use_the_old_positions() -> None:
    # Three steps are needed until the first two are low enough, then only two are kept.
    def run_fn(steps: list[Recorded]) -> Outcome:
        if (
            len(steps) == 3
            and steps[0].args[0].v == steps[1].args[0].v
            and int(steps[0].args[0].v) >= 1
        ):
            v = int(steps[0].args[0].v)
            return Outcome(taken=list(steps[:2]) if v <= 10 else list(steps), failure=CHECK)
        return Outcome(taken=list(steps), failure=None)

    start = [ints(0, 100, 50), ints(0, 100, 50), ints(0, 100, 50)]
    result = shrink(run_fn, start, Outcome(taken=start, failure=CHECK))
    assert values(result) == [[7], [7]]
