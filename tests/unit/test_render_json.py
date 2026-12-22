"""RR-8: the JSON document."""

import json
import unicodedata

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from lexlegis.errors import InternalError
from lexlegis.render import render_json
from lexlegis.report import Report, Step

SPEC_EXAMPLE = {
    "spec": "0.1",
    "laws": [
        {
            "name": "balance_never_negative",
            "status": "failed",
            "reason": "check",
            "message": "balance is -1",
            "seed": 48213,
            "runs": 17,
            "steps": [{"action": "withdraw", "input": {"amount": 101}, "rejected": False}],
        }
    ],
}

SPEC_REPORT = Report(
    "balance_never_negative",
    "failed",
    48213,
    17,
    "check",
    "balance is -1",
    [Step("withdraw", {"amount": 101}, False)],
)

SPEC_TEXT = """\
{
  "spec": "0.1",
  "laws": [
    {
      "name": "balance_never_negative",
      "status": "failed",
      "reason": "check",
      "message": "balance is -1",
      "seed": 48213,
      "runs": 17,
      "steps": [
        {
          "action": "withdraw",
          "input": {
            "amount": 101
          },
          "rejected": false
        }
      ]
    }
  ]
}
"""


def test_the_specification_example_is_the_exact_text() -> None:
    assert render_json([SPEC_REPORT]) == SPEC_TEXT
    assert json.loads(SPEC_TEXT) == SPEC_EXAMPLE


def test_a_passed_law_has_no_reason_message_or_steps() -> None:
    out = json.loads(render_json([Report("ok", "passed", 7, 500)]))
    assert out == {
        "spec": "0.1",
        "laws": [{"name": "ok", "status": "passed", "seed": 7, "runs": 500}],
    }


def test_a_vacuous_law_has_an_empty_list_of_steps() -> None:
    text = render_json([Report("v", "failed", 5, 3, "vacuous", "no check ran", [])])
    assert json.loads(text)["laws"] == [
        {
            "name": "v",
            "status": "failed",
            "reason": "vacuous",
            "message": "no check ran",
            "seed": 5,
            "runs": 3,
            "steps": [],
        }
    ]
    assert '"steps": []' in text


def test_an_action_without_input_has_an_empty_object_and_a_rejected_step_says_so() -> None:
    steps = [Step("reset", {}, False), Step("put", {"b": True, "s": "x", "n": None}, True)]
    law = json.loads(render_json([Report("l", "failed", 1, 1, "error", "m", steps)]))["laws"][0]
    assert law["steps"] == [
        {"action": "reset", "input": {}, "rejected": False},
        {"action": "put", "input": {"b": True, "s": "x", "n": None}, "rejected": True},
    ]
    assert list(law["steps"][1]["input"]) == ["b", "s", "n"]


def test_the_keys_of_a_law_are_in_the_order_of_the_specification() -> None:
    law = json.loads(render_json([SPEC_REPORT]))["laws"][0]
    assert list(law) == ["name", "status", "reason", "message", "seed", "runs", "steps"]
    law = json.loads(render_json([Report("ok", "passed", 7, 500)]))["laws"][0]
    assert list(law) == ["name", "status", "seed", "runs"]


def test_no_report_is_an_empty_list_of_laws() -> None:
    assert render_json([]) == '{\n  "spec": "0.1",\n  "laws": []\n}\n'


def test_laws_are_in_order_of_name() -> None:
    reports = [Report(n, "passed", 1, 1) for n in ["b", "a", "B", "a_", "_"]]
    names = [law["name"] for law in json.loads(render_json(reports))["laws"]]
    assert names == ["B", "_", "a", "a_", "b"]


def test_a_duplicate_law_name_is_an_internal_error() -> None:
    with pytest.raises(InternalError, match="duplicate law name"):
        render_json(
            [Report("a", "passed", 1, 1), Report("b", "passed", 1, 1), Report("a", "passed", 2, 2)]
        )


def test_a_failed_report_without_its_parts_is_an_internal_error() -> None:
    with pytest.raises(InternalError):
        render_json([Report("l", "failed", 1, 1, "check", "m", None)])


@pytest.mark.parametrize("seed", [0, 2**53, 2**53 + 1, 2**63, 2**64 - 1, 2**100])
def test_a_seed_above_2_to_the_53_is_exact(seed: int) -> None:
    text = render_json([Report("l", "passed", seed, 1)])
    assert f'"seed": {seed},' in text
    assert json.loads(text)["laws"][0]["seed"] == seed


def test_the_text_is_not_ascii_only_and_ends_with_one_newline() -> None:
    text = render_json([Report("l", "failed", 1, 1, "check", "é😀 日本", [])])
    assert "é😀 日本" in text
    assert text.endswith("}\n")
    assert not text.endswith("\n\n")


def test_controls_and_lone_surrogates_are_escaped_and_survive_the_round_trip() -> None:
    message = 'a\x00b\x1fc\x7fd\x85e\u2028f\u2029g\ud800h\udfffi\n\t"\\'
    steps = [Step("a\x01", {"k\x7f\ud800": "v\x9f\ud83d"}, False)]
    text = render_json([Report("n\x00", "failed", 1, 1, "check", message, steps)])
    assert [
        c for c in text if c != "\n" and unicodedata.category(c) in {"Cc", "Cs", "Zl", "Zp"}
    ] == []
    law = json.loads(text)["laws"][0]
    assert law["message"] == message
    assert law["name"] == "n\x00"
    assert law["steps"][0]["action"] == "a\x01"
    # inside an input value the encoder has already turned a lone surrogate into text
    assert law["steps"][0]["input"] == {"k\x7f\ud800": "v\x9f\\ud83d"}


def test_input_values_are_encoded_by_the_rules_of_rr6() -> None:
    inputs = {"s": {3, 1, 2}, "f": float("inf"), "big": 2**70, "o": object, "l": list(range(101))}
    text = render_json([Report("l", "failed", 1, 1, "check", "m", [Step("a", inputs, False)])])
    got = json.loads(text)["laws"][0]["steps"][0]["input"]
    assert got["s"] == [1, 2, 3]
    assert got["f"] == "inf"
    assert got["big"] == 2**70
    assert got["o"] == "<class 'object'>"
    assert got["l"] == [*range(100), "[1 more]"]


def test_an_int_above_the_str_digit_limit_is_written_in_full() -> None:
    steps = [Step("a", {"n": 10**5000}, False)]
    text = render_json([Report("l", "failed", 1, 1, "check", "m", steps)])
    assert '"n": 1' + "0" * 5000 + "\n" in text


def test_the_same_reports_give_the_same_text() -> None:
    reports = [SPEC_REPORT, Report("z", "passed", 1, 1)]
    assert render_json(reports) == render_json(list(reversed(reports)))


text = st.text(st.characters(exclude_categories=()), max_size=20)
values = st.recursive(
    st.one_of(
        st.none(),
        st.booleans(),
        st.integers(-(2**200), 2**200),
        st.floats(),
        text,
    ),
    lambda kids: st.one_of(st.lists(kids, max_size=4), st.dictionaries(text, kids, max_size=4)),
    max_leaves=12,
)


@settings(max_examples=300, deadline=None)
@given(
    name=text,
    message=text,
    action=text,
    inputs=st.dictionaries(text, values, max_size=4),
    seed=st.integers(0, 2**64 - 1),
    rejected=st.booleans(),
)
def test_property_the_document_is_valid_json_for_every_report(
    name: str, message: str, action: str, inputs: dict[str, object], seed: int, rejected: bool
) -> None:
    reports = [
        Report(name, "failed", seed, 3, "error", message, [Step(action, inputs, rejected)]),
        Report(name + "-", "passed", seed, 1),
    ]
    out = render_json(reports)
    doc = json.loads(out)
    assert out.endswith("\n")
    assert [
        c for c in out if c != "\n" and unicodedata.category(c) in {"Cc", "Cs", "Zl", "Zp"}
    ] == []
    assert doc["laws"][0]["name"] == name
    assert doc["laws"][0]["message"] == message
    assert doc["laws"][0]["seed"] == seed
    assert render_json(reports) == out
