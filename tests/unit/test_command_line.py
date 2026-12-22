"""CM-2: the command line. Only `--json=<file>` and `--law=<name>` are valid."""

import pytest

from lexlegis.cli.args import USAGE, Options, UsageError, parse_args


def test_no_argument_is_valid() -> None:
    assert parse_args([]) == Options(None, None)


def test_both_options_in_any_order() -> None:
    assert parse_args(["--json=out.json", "--law=a_b"]) == Options("out.json", "a_b")
    assert parse_args(["--law=a_b", "--json=out.json"]) == Options("out.json", "a_b")


def test_a_json_value_may_hold_an_equals_sign_and_spaces() -> None:
    assert parse_args(["--json=a b=c.json"]).json == "a b=c.json"


@pytest.mark.parametrize(
    "argv",
    [
        ["--help"],
        ["-h"],
        ["--unknown=1"],
        ["--json"],
        ["--json", "out.json"],
        ["--law", "a"],
        ["--json="],
        ["--law="],
        ["--json=a", "--json=b"],
        ["--law=a", "--law=a"],
        ["laws"],
        ["--JSON=x"],
        ["--json=a", "extra"],
        [""],
        ["--"],
        ["-j=x"],
    ],
)
def test_a_wrong_command_line_is_a_usage_error(argv: list[str]) -> None:
    with pytest.raises(UsageError):
        parse_args(argv)


@pytest.mark.parametrize("name", ["a b", "a-b", "über", "a\n", "a.b", "a/b", "٣", "a\u200b"])
def test_a_law_name_with_a_character_other_than_ascii_letter_digit_or_underscore_is_refused(
    name: str,
) -> None:
    with pytest.raises(UsageError):
        parse_args([f"--law={name}"])


def test_a_usage_error_names_the_argument_and_the_usage_names_both_options() -> None:
    with pytest.raises(UsageError) as e:
        parse_args(["--bogus=1"])
    assert "--bogus=1" in str(e.value)
    assert "--json=<file>" in USAGE
    assert "--law=<name>" in USAGE
