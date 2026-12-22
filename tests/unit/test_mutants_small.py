"""Tests that kill mutants of the small core modules (found by scripts/mutate.sh)."""

import inspect
from collections.abc import Sequence

import pytest

from lexlegis.draw import draw, replay_chooser
from lexlegis.errors import ConfigurationError, InternalError
from lexlegis.gen import BoolSpec, ChoiceSpec, Gen, IntSpec
from lexlegis.law import C
from lexlegis.name import law_name
from lexlegis.records import Arg, Candidate, Recorded
from lexlegis.rng import Rng
from lexlegis.seed import MAX_SEED, parse_seed
from lexlegis.thrown import show

# seed


@pytest.mark.parametrize("text", ["abc", "9" * 20, str(MAX_SEED + 1)])
def test_a_bad_seed_error_names_the_text_in_every_branch(text: str) -> None:
    with pytest.raises(ConfigurationError) as e:
        parse_seed(text)
    assert f"LEXLEGIS_SEED is '{text}', want ASCII digits only" in str(e.value)


# name


def test_law_name_errors_say_what_is_wrong() -> None:
    with pytest.raises(ConfigurationError, match="the law class name must be a string, got 5"):
        law_name(5)  # type: ignore[arg-type]
    with pytest.raises(ConfigurationError) as e:
        law_name("")
    assert e.value.what == "the law class has no name"


# thrown


def test_show_cuts_a_text_only_above_the_limit() -> None:
    exact = "a" * 78  # repr adds two quotes: 80 characters
    assert show(exact) == repr(exact)
    assert show(exact + "a").endswith("...")


# gen


def test_choice_errors_say_what_is_wrong() -> None:
    with pytest.raises(ConfigurationError) as e:
        Gen.choice([])
    assert e.value.what == "Gen.choice([]) needs at least one value"
    with pytest.raises(ConfigurationError) as e2:
        Gen.choice(3)  # type: ignore[arg-type]
    assert e2.value.what == "Gen.choice(3) needs a list, a tuple or a function that returns one"
    with pytest.raises(ConfigurationError) as e3:
        Gen.choice(int)  # type: ignore[arg-type]
    assert e3.value.what.endswith("returns one (for an enum class, use list(MyEnum))")


# rng


def test_below_a_non_positive_bound_is_an_internal_error() -> None:
    with pytest.raises(InternalError, match=r"below\(0\): n must be at least 1"):
        Rng(1).below(0)


def test_below_uses_one_word_up_to_2_pow_64_and_two_above() -> None:
    # Golden values: a wrong word count changes how many outputs are used.
    first = Rng(7).next()
    assert Rng(7).below(1 << 64) == first  # one word, no rejection
    r4, r5 = Rng(7), Rng(7)
    r4.below(2)
    r5.below(1 << 64)
    assert r4.next() == r5.next()  # both used exactly one output
    r6, r7 = Rng(7), Rng(7)
    r6.below(3)
    r7.below(1 << 63)
    assert r6.next() == r7.next()


def test_below_two_words_consumes_two_outputs() -> None:
    a, b = Rng(11), Rng(11)
    a.below((1 << 64) + 5)
    b.next()
    b.next()
    assert a.next() == b.next()


# draw


def test_a_bool_is_one_bit_of_below_2() -> None:
    for seed in range(60):
        assert draw(Rng(seed), BoolSpec(), None).v == (Rng(seed).below(2) == 1)


def test_a_choice_without_a_list_is_an_internal_error() -> None:
    with pytest.raises(InternalError) as e:
        draw(Rng(1), ChoiceSpec((1,)), None)
    assert str(e.value) == "lexlegis: internal error: a choice draw has no list"


def test_zero_is_never_special_outside_the_range() -> None:
    spec = IntSpec(1, 5)
    assert all(1 <= draw(Rng(s), spec, None).v <= 5 for s in range(500))  # type: ignore[operator]


def _cand(index: int, *lists: tuple[object, ...] | None) -> Candidate:
    return Candidate(index, tuple(lists))


def test_replay_goes_through_the_steps_in_order() -> None:
    spec = IntSpec(0, 9)
    steps = [Recorded(0, (Arg(spec, v),)) for v in (1, 2, 3)]
    choose = replay_chooser(steps)
    got = []
    for _ in range(3):
        nxt = choose([_cand(0, None)], ())
        assert nxt is not None
        got.append(nxt.args[0].v)
    assert got == [1, 2, 3]
    assert choose([_cand(0, None)], ()) is None


def test_replay_skips_a_step_whose_action_is_not_available() -> None:
    spec = IntSpec(0, 9)
    choose = replay_chooser([Recorded(5, (Arg(spec, 1),)), Recorded(0, (Arg(spec, 2),))])
    nxt = choose([_cand(0, None)], ())
    assert nxt is not None
    assert nxt.args[0].v == 2


def test_replay_checks_a_choice_against_the_size_of_its_list() -> None:
    spec = ChoiceSpec((1, 2))
    ok = Recorded(0, (Arg(spec, 1),))

    def first(lists: Sequence[tuple[object, ...] | None], v: int) -> int | None:
        choose = replay_chooser([Recorded(0, (Arg(spec, v),)), ok])
        nxt = choose([Candidate(0, tuple(lists))], ())
        return None if nxt is None else int(nxt.args[0].v)

    assert first([(7, 8)], 1) == 1  # in range: used
    assert first([(7, 8)], 2) == 1  # past the end: skipped, the next step is used
    assert first([None], 0) is None  # no list: size 0, every step skipped
    assert first([], 0) is None  # no entry for the input: size 0, skipped


# law


def test_verify_closes_a_coroutine_that_it_rejects() -> None:
    async def co() -> bool:
        return True

    coro = co()
    c = C()
    with pytest.raises(ConfigurationError):
        c.verify(coro, "m")  # type: ignore[arg-type]
    assert inspect.getcoroutinestate(coro) == inspect.CORO_CLOSED


def test_below_just_above_2_pow_64_uses_two_words() -> None:
    a, b = Rng(11), Rng(11)
    a.below((1 << 64) + 1)
    b.next()
    b.next()
    assert a.next() == b.next()
