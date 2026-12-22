"""Tests that kill mutants of encode (found by scripts/mutate.sh)."""

from typing import Any

from lexlegis.encode import MAX_ITEMS, encode_value


def test_a_container_of_exactly_the_limit_has_no_more_marker() -> None:
    exact = {
        "list": list(range(MAX_ITEMS)),
        "tuple": tuple(range(MAX_ITEMS)),
        "set": set(range(MAX_ITEMS)),
        "frozenset": frozenset(range(MAX_ITEMS)),
        "dict": {i: i for i in range(MAX_ITEMS)},
    }
    for kind, value in exact.items():
        out: Any = encode_value(value)
        assert len(out) == MAX_ITEMS, kind
        assert "[more]" not in out, kind
        assert not any(isinstance(x, str) and x.endswith(" more]") for x in out), kind
    over: Any = encode_value(set(range(MAX_ITEMS + 1)))
    assert over[-1] == "[1 more]"


class Same:
    def __repr__(self) -> str:
        return "Same()"


def test_set_members_with_the_same_text_do_not_need_to_be_comparable() -> None:
    assert encode_value({Same(), Same(), Same()}) == ["Same()", "Same()", "Same()"]


def test_a_set_spends_the_node_budget_of_its_members() -> None:
    # 100 sets of 100 ints are 10 100 nodes: more than the budget of 10 000.
    big: Any = [frozenset(range(i * 1000, i * 1000 + 100)) for i in range(100)]
    text = repr(encode_value(big))
    assert "<truncated>" in text
    assert text.count("<truncated>") < 100


def test_a_set_cut_by_the_budget_keeps_what_fits_and_truncates_the_rest() -> None:
    # 9 899 nodes come first, so 101 are left for the last set: 50 members of 2 nodes fit,
    # one half fits (its tuple but not its int), and 49 are cut.
    big: Any = [list(range(100)) for _ in range(97)]
    big += [list(range(99)), frozenset((i,) for i in range(100))]
    encoded: Any = encode_value(big)
    last = encoded[-1]
    assert len(last) == 100
    assert sum(1 for x in last if isinstance(x, list) and x and isinstance(x[0], int)) == 50
    assert last.count(["<truncated>"]) == 1
    assert last.count("<truncated>") == 49
