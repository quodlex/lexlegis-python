import pytest
from hypothesis import given
from hypothesis import strategies as st

from lexlegis.errors import ConfigurationError
from lexlegis.seed import MAX_SEED, fresh_seed, parse_seed, read_seed

BAD = [
    "",
    "٣٤",
    "\uff11\uff12",
    "²",
    "1_0",
    " 12",
    "12 ",
    "+5",
    "-1",
    "12\n",
    "\n12",
    "1.5",
    "0x10",
    "9223372036854775808",
    "99999999999999999999",
    "1" * 5000,
    "0" * 1001,
]


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("0", 0),
        ("7", 7),
        ("000", 0),
        ("0007", 7),
        ("9223372036854775807", MAX_SEED),
        ("0009223372036854775807", MAX_SEED),
        ("0" * 1000, 0),
        ("0" * 981 + "9223372036854775807", MAX_SEED),
    ],
)
def test_valid_seed(text: str, value: int) -> None:
    assert parse_seed(text) == value


@pytest.mark.parametrize("text", BAD)
def test_bad_seed_is_a_configuration_error_naming_the_variable(text: str) -> None:
    with pytest.raises(ConfigurationError, match="LEXLEGIS_SEED"):
        parse_seed(text)


def test_error_message_is_short_for_a_huge_value() -> None:
    with pytest.raises(ConfigurationError) as info:
        parse_seed("1" * 5000)
    assert len(str(info.value)) < 300


def test_set_variable_wins_over_fresh() -> None:
    assert read_seed({"LEXLEGIS_SEED": "42"}, lambda: 99) == 42


def test_unset_variable_takes_fresh_seed() -> None:
    assert read_seed({"OTHER": "1"}, lambda: 99) == 99


def test_fresh_value_is_limited_to_63_bits() -> None:
    assert read_seed({}, lambda: (1 << 64) + 5) == 5


def test_empty_variable_is_an_error_not_unset() -> None:
    with pytest.raises(ConfigurationError, match="LEXLEGIS_SEED"):
        read_seed({"LEXLEGIS_SEED": ""}, lambda: 99)


def test_fresh_seed_is_in_range() -> None:
    assert all(0 <= fresh_seed() <= MAX_SEED for _ in range(50))


@given(value=st.integers(0, MAX_SEED), zeros=st.integers(0, 1000))
def test_any_valid_decimal_with_leading_zeros_is_accepted(value: int, zeros: int) -> None:
    text = "0" * zeros + str(value)
    if len(text) > 1000:
        with pytest.raises(ConfigurationError):
            parse_seed(text)
    else:
        assert parse_seed(text) == value


@given(text=st.text().filter(lambda t: not (t.isascii() and t.isdigit())))
def test_any_string_that_is_not_ascii_digits_is_rejected(text: str) -> None:
    with pytest.raises(ConfigurationError):
        parse_seed(text)


@given(value=st.integers(MAX_SEED + 1, 10**40), zeros=st.integers(0, 50))
def test_any_number_above_the_maximum_is_rejected(value: int, zeros: int) -> None:
    text = "0" * zeros + str(value)
    with pytest.raises(ConfigurationError):
        parse_seed(text)
