"""RR-7: the text report."""

import unicodedata

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from lexlegis.errors import InternalError
from lexlegis.render import escape_text, render_text
from lexlegis.report import Report, Step

FORBIDDEN = {"Cc", "Cf", "Cs", "Zl", "Zp"}

EXAMPLE_FAILED = Report(
    name="balance_never_negative",
    status="failed",
    seed=48213,
    runs=17,
    reason="check",
    message="balance is -1",
    steps=[
        Step("withdraw", {"amount": 101}, False),
        Step("deposit", {"amount": -3}, True),
    ],
)
EXAMPLE_PASSED = Report(name="wallet_ok", status="passed", seed=7, runs=500)

EXAMPLE_TEXT = """\
FAILED balance_never_negative (check)
  balance is -1
  seed 48213, 17 runs
  steps:
    1. withdraw amount=101
    2. deposit amount=-3 (rejected)
  replay: LEXLEGIS_SEED=48213 lexlegis --law=balance_never_negative
PASSED wallet_ok (500 runs, seed 7)
"""


def test_the_example_of_the_prd_is_rendered_exactly_in_order_of_name() -> None:
    assert render_text([EXAMPLE_PASSED, EXAMPLE_FAILED]) == EXAMPLE_TEXT
    assert render_text([EXAMPLE_FAILED, EXAMPLE_PASSED]) == EXAMPLE_TEXT


def test_no_report_is_no_text() -> None:
    assert render_text([]) == ""


def test_a_passed_law_is_one_line() -> None:
    assert render_text([EXAMPLE_PASSED]) == "PASSED wallet_ok (500 runs, seed 7)\n"


def test_a_vacuous_law_has_no_steps_line() -> None:
    r = Report("v", "failed", 5, 3, "vacuous", "no check ran", [])
    assert render_text([r]) == (
        "FAILED v (vacuous)\n  no check ran\n  seed 5, 3 runs\n"
        "  replay: LEXLEGIS_SEED=5 lexlegis --law=v\n"
    )


def test_an_action_without_input_and_inputs_in_order_with_json_values() -> None:
    steps = [
        Step("reset", {}, False),
        Step("put", {"s": 'a "b"\n', "k": None, "b": True, "n": 2**70, "f": float("nan")}, False),
        Step("add", {"xs": [1, "a"], "m": {"k": 1.5}, "t": {3, 1, 2}}, True),
    ]
    r = Report("l", "failed", 1, 1, "error", "boom", steps)
    lines = render_text([r]).split("\n")
    assert lines[4:7] == [
        "    1. reset",
        '    2. put s="a \\"b\\"\\n" k=null b=true n=1180591620717411303424 f="nan"',
        '    3. add xs=[1,"a"] m={"k":1.5} t=[1,2,3] (rejected)',
    ]


def test_a_value_the_text_cannot_show_is_encoded_not_raised() -> None:
    class Boom:
        def __repr__(self) -> str:
            raise RuntimeError

    r = Report("l", "failed", 1, 1, "check", "m", [Step("a", {"x": Boom()}, False)])
    assert '    1. a x="<unprintable Boom>"\n' in render_text([r])


@pytest.mark.parametrize(
    ("raw", "escaped"),
    [
        ("\x00", "\\x00"),
        ("\x1b", "\\x1b"),
        ("\t", "\\x09"),
        ("\r", "\\x0d"),
        ("\x7f", "\\x7f"),
        ("\x85", "\\x85"),
        ("\xad", "\\xad"),
        ("\u200b", "\\u200b"),
        ("\u202e", "\\u202e"),
        ("\u2066", "\\u2066"),
        ("\ufeff", "\\ufeff"),
        ("\u2028", "\\u2028"),
        ("\u2029", "\\u2029"),
        ("\ud800", "\\ud800"),
        ("\udfff", "\\udfff"),
        ("\U000e0001", "\\U000e0001"),
        ("\n", "\\n"),
        ("a\nb", "a\\nb"),
    ],
)
def test_escape_text_escapes_each_forbidden_category(raw: str, escaped: str) -> None:
    assert escape_text(raw) == escaped


@pytest.mark.parametrize(
    "plain", ["", "abc", "a\\b", "\\x41", "\\n", "é😀", "\xa0", " ", "日本語", "a\\", "\u2026"]
)
def test_escape_text_keeps_other_text_and_backslashes(plain: str) -> None:
    assert escape_text(plain) == plain


def test_every_piece_of_text_from_the_law_is_escaped() -> None:
    r = Report(
        "n\x1b[2Jame",
        "failed",
        1,
        1,
        "check",
        "m\u202esg\nline two",
        [Step("a\x00ct", {"in\x07put": "v\x1b[31m"}, False)],
    )
    out = render_text([r])
    assert out == (
        "FAILED n\\x1b[2Jame (check)\n"
        "  m\\u202esg\\nline two\n"
        "  seed 1, 1 runs\n"
        "  steps:\n"
        '    1. a\\x00ct in\\x07put="v\\u001b[31m"\n'
        "  replay: LEXLEGIS_SEED=1 lexlegis --law=n\\x1b[2Jame\n"
    )


def test_a_message_longer_than_2000_characters_is_cut() -> None:
    r = Report("l", "failed", 1, 1, "check", "x" * 2000, [])
    assert "  " + "x" * 2000 + "\n" in render_text([r])
    r = Report("l", "failed", 1, 1, "check", "x" * 2001, [])
    out = render_text([r])
    assert "  " + "x" * 2000 + "…\n" in out
    assert "x" * 2001 not in out


def test_a_failed_report_without_its_parts_is_an_internal_error() -> None:
    with pytest.raises(InternalError):
        render_text([Report("l", "failed", 1, 1)])


text = st.text(st.characters(exclude_categories=()), max_size=30)


@settings(max_examples=300, deadline=None)
@given(
    name=text,
    message=text,
    action=text,
    key=text,
    value=st.one_of(text, st.lists(text, max_size=3), st.dictionaries(text, text, max_size=3)),
)
def test_property_no_forbidden_character_reaches_the_text(
    name: str, message: str, action: str, key: str, value: object
) -> None:
    r = Report(name, "failed", 1, 1, "error", message, [Step(action, {key: value}, True)])
    out = render_text([r, Report(name + "x", "passed", 2, 3)])
    assert [c for c in out if c != "\n" and unicodedata.category(c) in FORBIDDEN] == []
    assert "\x7f" not in out
    # the law cannot add a line: a failed block is 6 lines, a passed block 1
    assert out.count("\n") == 7


def test_invisible_characters_in_a_step_value_are_escaped() -> None:
    value = {"k\u202e": ["a\u202eb", {"x": "\u200b\ufeff\u2066"}]}
    report = Report(
        "l", "failed", 1, 1, "check", "m", [Step("a", {"v": value, "w": "\u200b"}, False)]
    )
    text = render_text([report])
    assert (
        '    1. a v={"k\\u202e":["a\\u202eb",{"x":"\\u200b\\ufeff\\u2066"}]} w="\\u200b"\n' in text
    )
    assert not any(unicodedata.category(c) in FORBIDDEN for c in text.replace("\n", ""))
