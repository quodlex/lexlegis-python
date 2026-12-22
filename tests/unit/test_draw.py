"""EN-3: what the engine draws for each generator."""

from lexlegis.draw import draw, random_chooser, replay_chooser, target
from lexlegis.gen import BoolSpec, ChoiceSpec, Gen, IntSpec, StringSpec
from lexlegis.law import action
from lexlegis.records import Arg, Candidate, NextStep, Recorded
from lexlegis.rng import Rng


def values(spec: IntSpec | BoolSpec | StringSpec, n: int, seed: int = 1) -> list[int | bool | str]:
    rng = Rng(seed)
    return [draw(rng, spec, None).v for _ in range(n)]


def test_ints_stay_in_range_and_the_special_values_are_frequent() -> None:
    vs = values(Gen.int(-10, 200), 5000)
    assert all(isinstance(v, int) and -10 <= v <= 200 for v in vs)
    special = sum(v in (-10, 200, 0) for v in vs)
    # 1 in 5 draws is special, plus chance: far above the 3/211 that chance alone gives.
    assert 900 <= special <= 1200


def test_a_range_without_zero_has_only_its_bounds_as_special_values() -> None:
    vs = values(Gen.int(5, 9), 2000)
    assert set(vs) == {5, 6, 7, 8, 9}
    assert vs.count(5) > 2000 * 0.2


def test_a_range_of_one_value_gives_that_value() -> None:
    assert set(values(Gen.int(3, 3), 100)) == {3}


def test_huge_ranges_work() -> None:
    lo, hi = -(2**100), 2**100
    vs = values(Gen.int(lo, hi), 200)
    assert all(lo <= v <= hi for v in vs)  # type: ignore[operator]
    assert any(abs(v) > 2**64 for v in vs)  # type: ignore[arg-type]


def test_a_bool_gives_both_values() -> None:
    assert set(values(Gen.bool(), 100)) == {True, False}


def test_a_string_has_0_to_32_code_points_and_no_surrogate() -> None:
    vs = values(Gen.string(), 3000)
    assert all(isinstance(v, str) and len(v) <= 32 for v in vs)
    assert all(not 0xD800 <= ord(ch) <= 0xDFFF for v in vs for ch in str(v))
    empties = sum(v == "" for v in vs)
    assert 500 <= empties <= 750
    assert max(len(str(v)) for v in vs) == 32
    assert any("😀" in str(v) for v in vs)


def test_a_choice_draws_a_position() -> None:
    rng = Rng(1)
    spec = ChoiceSpec((1, 2, 3))
    positions = {draw(rng, spec, (1, 2, 3)).v for _ in range(100)}
    assert positions == {0, 1, 2}


def test_the_same_seed_gives_the_same_draws() -> None:
    assert values(Gen.string(), 50, seed=9) == values(Gen.string(), 50, seed=9)
    assert values(Gen.string(), 50, seed=9) != values(Gen.string(), 50, seed=10)


def test_golden_draws_for_seed_1() -> None:
    # A change here changes what every seed gives: it needs a release note (ADR 0002).
    rng = Rng(1)
    assert [draw(rng, Gen.int(-10, 200), None).v for _ in range(8)] == GOLDEN_INTS
    rng = Rng(1)
    assert [draw(rng, Gen.string(), None).v for _ in range(3)] == GOLDEN_STRINGS


GOLDEN_INTS: list[object] = [200, 0, 175, -10, 200, -4, 54, 106]
GOLDEN_STRINGS: list[object] = [
    "",
    "gHaßé{ujq\\n$&?dk\t(YR0s8rdX_#Cz(",
    "%<9#|i[=3F)é€H>aAfP=",
]


def test_target_is_the_value_nearest_to_zero() -> None:
    assert target(IntSpec(-10, 200)) == 0
    assert target(IntSpec(5, 9)) == 5
    assert target(IntSpec(-9, -5)) == -5


def test_the_random_chooser_picks_an_action_then_draws_inputs_in_order() -> None:
    actions = [
        action("a", {"n": Gen.int(0, 9)}, lambda n: None),
        action("b", {"x": Gen.bool(), "c": Gen.choice([7, 8])}, lambda x, c: None),
    ]
    avail = [Candidate(0, (None,)), Candidate(1, (None, (7, 8)))]
    choose = random_chooser(Rng(3))
    steps = [choose(avail, actions) for _ in range(40)]
    assert all(s is not None for s in steps)
    picks = {s.pick for s in steps if s}
    assert picks == {0, 1}
    for s in steps:
        assert s is not None
        assert len(s.args) == (1 if s.pick == 0 else 2)
        if s.pick == 1:
            assert isinstance(s.args[0].spec, BoolSpec)
            assert isinstance(s.args[1].spec, ChoiceSpec)
            assert s.args[1].v in (0, 1)


def test_the_replay_chooser_skips_unavailable_actions_and_out_of_range_choices() -> None:
    n = IntSpec(0, 9)
    c = ChoiceSpec((1, 2, 3))
    steps = [
        Recorded(0, (Arg(n, 4),)),
        Recorded(2, ()),  # not available
        Recorded(1, (Arg(c, 2),)),  # out of range for a list of 2
        Recorded(1, (Arg(c, 1),)),
    ]
    avail = [Candidate(0, (None,)), Candidate(1, ((10, 20),))]
    choose = replay_chooser(steps)
    assert choose(avail, []) == NextStep(0, (Arg(n, 4),))
    assert choose(avail, []) == NextStep(1, (Arg(c, 1),))
    assert choose(avail, []) is None
