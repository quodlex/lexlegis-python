import dataclasses
import enum

import pytest

from lexlegis.errors import ConfigurationError
from lexlegis.gen import BoolSpec, ChoiceSpec, Gen, IntSpec, StringSpec


def test_int_spec() -> None:
    assert Gen.int(-10, 200) == IntSpec(-10, 200)
    assert Gen.int(3, 3) == IntSpec(3, 3)


def test_int_beyond_64_bits_is_allowed() -> None:
    assert Gen.int(-(10**30), 10**30) == IntSpec(-(10**30), 10**30)


@pytest.mark.parametrize(
    ("lo", "hi"),
    [(5, 4), (True, 5), (0, True), (False, True), (0.0, 5), (0, 5.5), ("0", 5), (None, 5)],
)
def test_int_rejects_wrong_bounds(lo: object, hi: object) -> None:
    with pytest.raises(ConfigurationError, match=r"Gen\.int"):
        Gen.int(lo, hi)  # type: ignore[arg-type]


def test_int_message_shows_the_values() -> None:
    with pytest.raises(ConfigurationError) as info:
        Gen.int(5, 4)
    assert str(info.value) == (
        "lexlegis: configuration error: Gen.int(5, 4) needs two int values (not bool) with lo <= hi"
    )


def test_int_enum_bounds_become_plain_ints() -> None:
    class Level(enum.IntEnum):
        LOW = 1
        HIGH = 9

    spec = Gen.int(Level.LOW, Level.HIGH)
    assert spec == IntSpec(1, 9)
    assert type(spec.lo) is int
    assert type(spec.hi) is int


def test_bool_and_string() -> None:
    assert Gen.bool() == BoolSpec()
    assert Gen.string() == StringSpec()


def test_choice_copies_a_list_into_a_tuple() -> None:
    values = [1, "a", None]
    spec = Gen.choice(values)
    values.append(2)
    assert spec == ChoiceSpec((1, "a", None))


def test_choice_takes_a_tuple() -> None:
    assert Gen.choice((1, 2)) == ChoiceSpec((1, 2))


def test_choice_takes_a_function() -> None:
    def fn() -> list[int]:
        return [1]

    spec = Gen.choice(fn)
    assert spec.source is fn


@pytest.mark.parametrize("bad", [{1, 2}, {1: 2}, "abc", 5, None, range(3), iter([1])])
def test_choice_rejects_other_values(bad: object) -> None:
    with pytest.raises(ConfigurationError, match=r"Gen\.choice"):
        Gen.choice(bad)  # type: ignore[arg-type]


def test_specs_are_immutable() -> None:
    spec = Gen.int(0, 1)
    with pytest.raises(dataclasses.FrozenInstanceError):
        spec.lo = 5  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        Gen.choice([1]).source = ()  # type: ignore[misc]


def test_specs_compare_by_value() -> None:
    assert Gen.int(0, 1) == Gen.int(0, 1)
    assert Gen.int(0, 1) != Gen.int(0, 2)
    assert Gen.bool() != Gen.string()  # type: ignore[comparison-overlap]


def test_choice_rejects_a_class_and_suggests_list() -> None:
    import enum

    class Color(enum.Enum):
        RED = 1

    with pytest.raises(ConfigurationError, match=r"use list\(MyEnum\)"):
        Gen.choice(Color)  # type: ignore[arg-type]
    with pytest.raises(ConfigurationError, match=r"Gen\.choice"):
        Gen.choice(list)
