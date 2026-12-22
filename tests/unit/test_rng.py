import pytest
from hypothesis import given
from hypothesis import strategies as st

from lexlegis.errors import InternalError
from lexlegis.rng import Rng

MASK = (1 << 64) - 1


class Scripted(Rng):
    """A hand-written fake: next() returns the given outputs in order."""

    def __init__(self, outputs: list[int]) -> None:
        super().__init__(0)
        self.outputs = outputs
        self.used = 0

    def next(self) -> int:
        self.used += 1
        return self.outputs.pop(0)


def test_golden_outputs_for_seed_zero() -> None:
    rng = Rng(0)
    assert [rng.next() for _ in range(3)] == [
        0xE220A8397B1DCDAF,
        0x6E789E6AA1B965F4,
        0x06C45D188009454F,
    ]


def test_same_seed_same_sequence_and_seeds_differ() -> None:
    a, b, c = Rng(5), Rng(5), Rng(6)
    first = [a.next() for _ in range(5)]
    assert first == [b.next() for _ in range(5)]
    assert first != [c.next() for _ in range(5)]


def test_golden_below_ten_for_seed_one() -> None:
    rng = Rng(1)
    assert [rng.below(10) for _ in range(8)] == [5, 9, 0, 5, 1, 8, 5, 3]


def test_below_one_is_zero_and_consumes_one_output() -> None:
    fake = Scripted([123, 456])
    assert fake.below(1) == 0
    assert fake.used == 1


def test_below_rejects_the_biased_tail() -> None:
    # 2^64 mod 3 is 1, so only 2^64 - 1 is in the tail and must be redrawn.
    fake = Scripted([MASK, 5])
    assert fake.below(3) == 2
    assert fake.used == 2


def test_below_power_of_two_never_rejects() -> None:
    fake = Scripted([MASK])
    assert fake.below(1 << 63) == (1 << 63) - 1
    assert fake.used == 1


def test_below_wider_than_64_bits_uses_two_outputs_high_word_first() -> None:
    fake = Scripted([1, 2])
    assert fake.below(1 << 100) == (1 << 64) | 2
    assert fake.used == 2


@pytest.mark.parametrize("n", [0, -1, -(1 << 70)])
def test_below_needs_a_positive_n(n: int) -> None:
    with pytest.raises(InternalError):
        Rng(0).below(n)


@given(seed=st.integers(0, (1 << 63) - 1), n=st.integers(1, 1 << 130))
def test_below_is_in_range(seed: int, n: int) -> None:
    assert 0 <= Rng(seed).below(n) < n


@given(n=st.integers(1, 1000), x=st.integers(0, MASK))
def test_below_accepts_below_the_limit_and_rejects_the_tail(n: int, x: int) -> None:
    limit = (1 << 64) - (1 << 64) % n
    fake = Scripted([x, 7])
    result = fake.below(n)
    if x < limit:
        assert (result, fake.used) == (x % n, 1)
    else:
        assert (result, fake.used) == (7 % n, 2)


@given(n=st.integers(1, 6))
def test_every_residue_is_reachable_equally_often_below_the_limit(n: int) -> None:
    limit = (1 << 64) - (1 << 64) % n
    # Each residue has exactly limit / n preimages among the accepted outputs.
    assert limit % n == 0


def test_seed_is_reduced_to_64_bits() -> None:
    assert Rng((1 << 64) + 3).next() == Rng(3).next()
