"""RR-6: encode_value gives a JSON-safe, bounded, deterministic value and never raises."""

import json
import math
import re
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from lexlegis.encode import JsonValue, encode_value, json_text

SURROGATE = re.compile("[\ud800-\udfff]")


def nest(n: int) -> list[Any]:
    v: list[Any] = []
    for _ in range(n - 1):
        v = [v]
    return v


@pytest.mark.parametrize(
    "value", [None, True, False, 0, -7, 2**70, "", "héllo\n😀", 1.5, -0.0, 1e300]
)
def test_plain_values_stay_as_they_are(value: object) -> None:
    out = encode_value(value)
    assert out == value
    assert type(out) is type(value)


def test_an_int_of_any_size_stays_an_int() -> None:
    assert encode_value(10**5000) == 10**5000


def test_a_str_is_kept_whole() -> None:
    s = "x" * 100_000
    assert encode_value(s) == s


def test_a_lone_surrogate_is_escaped_as_text() -> None:
    assert encode_value("a\ud800b\udfffc") == "a\\ud800b\\udfffc"
    assert encode_value(["\udc80"]) == ["\\udc80"]
    assert encode_value({"\ud800": 1}) == {"\\ud800": 1}


def test_a_valid_surrogate_pair_is_one_character_not_two_surrogates() -> None:
    assert encode_value("\U0001f600") == "\U0001f600"


@pytest.mark.parametrize(
    ("value", "text"),
    [(math.nan, "nan"), (math.inf, "inf"), (-math.inf, "-inf")],
)
def test_non_finite_floats_become_strings(value: float, text: str) -> None:
    assert encode_value(value) == text
    assert encode_value([value]) == [text]


def test_subclasses_of_builtins_are_plain_values() -> None:
    import enum

    class N(enum.IntEnum):
        A = 5

    class S(enum.StrEnum):
        X = "x"

    out_n, out_s = encode_value(N.A), encode_value(S.X)
    assert out_n == 5
    assert type(out_n) is int
    assert out_s == "x"
    assert type(out_s) is str


def test_a_list_and_a_tuple_are_a_list() -> None:
    assert encode_value([1, "a", None]) == [1, "a", None]
    assert encode_value((1, (2, 3))) == [1, [2, 3]]
    assert encode_value([]) == []


def test_a_list_has_at_most_100_entries() -> None:
    assert encode_value(list(range(100))) == list(range(100))
    assert encode_value(list(range(105))) == [*range(100), "[5 more]"]
    assert encode_value(tuple(range(101))) == [*range(100), "[1 more]"]


def test_a_dict_has_at_most_100_entries() -> None:
    d = {f"k{i}": i for i in range(105)}
    out = encode_value(d)
    assert isinstance(out, dict)
    assert list(out) == [*(f"k{i}" for i in range(100)), "[more]"]
    assert out["[more]"] == "[5 more]"
    assert out["k99"] == 99
    assert encode_value({f"k{i}": i for i in range(100)}) == {f"k{i}": i for i in range(100)}


def test_a_key_that_is_not_a_str_is_its_encoded_form_as_text() -> None:
    d = {1: "a", None: "b", 1.5: "c", (1, 2): "d", math.nan: "f", b"k": "g"}
    assert encode_value(d) == {
        "1": "a",
        "null": "b",
        "1.5": "c",
        "[1,2]": "d",
        '"nan"': "f",
        "\"b'k'\"": "g",
    }


def test_two_keys_with_the_same_text_keep_the_later_value() -> None:
    assert encode_value({1: "a", "1": "b"}) == {"1": "b"}


def test_a_set_is_a_list_sorted_by_the_json_text_of_its_entries() -> None:
    assert encode_value({3, 1, 2}) == [1, 2, 3]
    assert encode_value({10, 9}) == [10, 9]  # "10" sorts before "9"
    assert encode_value(frozenset({"b", "a"})) == ["a", "b"]
    assert encode_value({1, "a", None, 2.5, (1, 2)}) == ["a", 1, 2.5, [1, 2], None]
    assert encode_value(set()) == []


def test_a_large_set_keeps_the_first_100_by_text_and_counts_the_rest() -> None:
    texts = sorted(str(i) for i in range(150))
    expected: list[JsonValue] = [int(t) for t in texts[:100]]
    expected.append("[50 more]")
    assert encode_value(set(range(150))) == expected


def test_depth_above_10_gives_a_marker() -> None:
    assert encode_value(nest(11)) == nest(11)
    deep = encode_value(nest(12))
    assert deep == [[[[[[[[[[["<depth>"]]]]]]]]]]]
    assert encode_value(nest(40)) == [[[[[[[[[[["<depth>"]]]]]]]]]]]


def test_a_value_that_contains_itself_gives_a_cycle_marker_at_the_repeat() -> None:
    a: list[Any] = [1]
    a.append(a)
    assert encode_value(a) == [1, "<cycle>"]
    d: dict[str, Any] = {}
    d["me"] = d
    d["list"] = [d]
    assert encode_value(d) == {"me": "<cycle>", "list": ["<cycle>"]}
    b: list[Any] = []
    c = [b]
    b.append(c)
    assert encode_value(b) == [["<cycle>"]]


def test_the_same_part_twice_is_not_a_cycle() -> None:
    shared = [1, 2]
    assert encode_value([shared, shared, {"a": shared}]) == [[1, 2], [1, 2], {"a": [1, 2]}]


def test_at_most_10000_nodes_are_encoded() -> None:
    shared = [0] * 100
    out = encode_value([shared] * 100)
    assert isinstance(out, list)
    assert len(out) == 100
    assert out[:99] == [[0] * 100] * 99
    assert out[99] == "<truncated>"


def test_a_value_of_exactly_10000_nodes_is_not_truncated() -> None:
    shared = [0] * 99  # a list of 99 ints is 100 nodes; 99 of them and the root are 9901
    out = encode_value([shared] * 99 + [[0] * 98])  # 1 + 99*100 + 99 = 10000
    assert out == [*([[0] * 99] * 99), [0] * 98]


def test_any_other_object_is_its_repr() -> None:
    class Thing:
        def __repr__(self) -> str:
            return "Thing(1)"

    assert encode_value(Thing()) == "Thing(1)"
    assert encode_value(b"ab") == "b'ab'"
    assert encode_value(range(3)) == "range(0, 3)"
    assert encode_value(len) == "<built-in function len>"


def test_a_long_repr_is_cut_at_200_characters_then_an_ellipsis() -> None:
    class Big:
        def __repr__(self) -> str:
            return "a" * 1000

    class Exact:
        def __repr__(self) -> str:
            return "b" * 200

    assert encode_value(Big()) == "a" * 200 + "…"
    assert encode_value(Exact()) == "b" * 200


def test_a_repr_with_a_lone_surrogate_is_escaped() -> None:
    class Odd:
        def __repr__(self) -> str:
            return "x\ud800"

    assert encode_value(Odd()) == "x\\ud800"


def test_a_raising_repr_gives_the_unprintable_marker_with_the_class_name() -> None:
    class Boom:
        def __repr__(self) -> str:
            raise RuntimeError("no")

    class Exit:
        def __repr__(self) -> str:
            raise SystemExit(3)

    assert encode_value(Boom()) == "<unprintable Boom>"
    assert encode_value([Boom(), 1]) == ["<unprintable Boom>", 1]
    assert encode_value(Exit()) == "<unprintable Exit>"


def test_a_repr_that_is_not_a_str_gives_the_unprintable_marker() -> None:
    class Wrong:
        def __repr__(self) -> Any:
            return 5

    assert encode_value(Wrong()) == "<unprintable Wrong>"


def test_an_unreadable_class_name_gives_the_bare_marker() -> None:
    class Meta(type):
        @property
        def __name__(cls) -> str:  # type: ignore[override]
            raise RuntimeError("no name")

    class Nameless(metaclass=Meta):
        def __repr__(self) -> str:
            raise RuntimeError("no")

    assert encode_value(Nameless()) == "<unprintable>"


def test_a_lying_or_raising_class_attribute_is_never_read() -> None:
    class Liar:
        @property  # type: ignore[misc]
        def __class__(self) -> type:
            raise RuntimeError("no class")

        def __repr__(self) -> str:
            return "Liar()"

    class IntLiar:
        __class__ = int  # type: ignore[assignment]

        def __repr__(self) -> str:
            return "IntLiar()"

    assert encode_value(Liar()) == "Liar()"
    assert encode_value(IntLiar()) == "IntLiar()"
    assert encode_value([Liar()]) == ["Liar()"]


def test_container_subclasses_are_read_without_calling_their_methods() -> None:
    class L(list[Any]):
        def __iter__(self) -> Any:
            raise RuntimeError("iter")

        def __len__(self) -> int:
            raise RuntimeError("len")

        def __getitem__(self, i: Any) -> Any:
            raise RuntimeError("getitem")

        def __repr__(self) -> str:
            raise RuntimeError("repr")

    class D(dict[Any, Any]):
        def __iter__(self) -> Any:
            raise RuntimeError("iter")

        def keys(self) -> Any:
            raise RuntimeError("keys")

        def items(self) -> Any:
            raise RuntimeError("items")

        def __len__(self) -> int:
            raise RuntimeError("len")

        def __getitem__(self, k: Any) -> Any:
            raise RuntimeError("getitem")

    class S(set[Any]):
        def __iter__(self) -> Any:
            raise RuntimeError("iter")

        def __len__(self) -> int:
            raise RuntimeError("len")

    class T(tuple[Any, ...]):
        def __iter__(self) -> Any:
            raise RuntimeError("iter")

    assert encode_value(L([1, 2])) == [1, 2]
    assert encode_value(D({"a": 1})) == {"a": 1}
    assert encode_value(S({2, 1})) == [1, 2]
    assert encode_value(T((1, 2))) == [1, 2]


def test_a_mapping_that_is_not_a_dict_is_its_repr() -> None:
    from collections import OrderedDict, deque

    class Raising:
        def __iter__(self) -> Any:
            raise RuntimeError("iter")

        def __repr__(self) -> str:
            return "Raising()"

    assert encode_value(Raising()) == "Raising()"
    assert encode_value(OrderedDict(a=1)) == {"a": 1}  # a dict subclass
    assert encode_value(deque([1])) == "deque([1])"


def test_a_set_with_a_hostile_member_is_still_encoded() -> None:
    class Boom:
        def __repr__(self) -> str:
            raise RuntimeError("no")

    out = encode_value({Boom(), 1, "a"})
    assert out == ["<unprintable Boom>", "a", 1] or out == ["a", 1, "<unprintable Boom>"]
    assert out == sorted(out, key=json_text)


def test_a_dict_that_changes_while_it_is_read_does_not_raise() -> None:
    class Grow:
        def __init__(self, d: dict[Any, Any]) -> None:
            self.d = d

        def __repr__(self) -> str:
            self.d["new"] = 1
            return "Grow()"

    d: dict[Any, Any] = {}
    d["g"] = Grow(d)
    d["tail"] = 1
    out = encode_value(d)
    assert out == "<unprintable dict>"


def test_json_text_is_compact_and_exact() -> None:
    v: JsonValue = {"a": [1, 2.5, None, True, 'x"\\\n\x7f\u2028'], "b": {}, "c": []}
    assert json_text(v) == '{"a":[1,2.5,null,true,"x\\"\\\\\\n\\u007f\\u2028"],"b":{},"c":[]}'
    assert json.loads(json_text(v)) == v


def test_json_text_writes_an_int_of_any_size() -> None:
    assert json_text(10**5000) == "1" + "0" * 5000
    assert json_text(-(10**5000)) == "-1" + "0" * 5000
    assert json_text([2**64]) == "[18446744073709551616]"


def test_json_text_indent() -> None:
    assert json_text({"a": [1, {}], "b": []}, indent=2) == (
        '{\n  "a": [\n    1,\n    {}\n  ],\n  "b": []\n}'
    )


# --- properties -----------------------------------------------------------------------------

scalars = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(-(2**200), 2**200),
    st.floats(allow_nan=True, allow_infinity=True),
    st.text(st.characters(exclude_categories=())),
    st.binary(max_size=5),
    st.builds(object),
)
hashables = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(),
    st.floats(),
    st.text(st.characters(exclude_categories=()), max_size=6),
    st.tuples(st.integers(), st.text(max_size=3)),
)


def _values() -> st.SearchStrategy[Any]:
    return st.recursive(
        scalars,
        lambda kids: st.one_of(
            st.lists(kids, max_size=8),
            st.tuples(kids, kids),
            st.dictionaries(hashables, kids, max_size=8),
            st.sets(hashables, max_size=8),
            st.frozensets(hashables, max_size=8),
        ),
        max_leaves=40,
    )


def is_json_safe(v: object) -> bool:
    if v is None or type(v) in (bool, int):
        return True
    if type(v) is float:
        return math.isfinite(v)
    if type(v) is str:
        return SURROGATE.search(v) is None
    if type(v) is list:
        return all(is_json_safe(x) for x in v)
    if type(v) is dict:
        return all(type(k) is str and is_json_safe(k) and is_json_safe(x) for k, x in v.items())
    return False


def count_nodes(v: object) -> int:
    if isinstance(v, list):
        return 1 + sum(count_nodes(x) for x in v)
    if isinstance(v, dict):
        return 1 + sum(count_nodes(x) for x in v.values())
    return 1


@settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(_values())
def test_property_the_result_is_json_safe_and_deterministic(value: Any) -> None:
    out = encode_value(value)
    assert is_json_safe(out)
    assert encode_value(value) == out
    assert json.loads(json_text(out)) == out
    assert json.loads(json.dumps(out)) == out


@settings(max_examples=100, deadline=None)
@given(st.lists(st.tuples(st.integers(0, 130), st.booleans()), min_size=1, max_size=7))
def test_property_the_result_is_bounded(levels: list[tuple[int, bool]]) -> None:
    # Parts are shared, so a value of 130**7 nodes is cheap to build and still has to be cut.
    value: Any = 0
    for width, as_dict in levels:
        value = {f"k{i}": value for i in range(width)} if as_dict else [value] * width
    out = encode_value(value)
    assert is_json_safe(out)
    # 10 000 nodes, plus one "[n more]" entry for each list that was cut
    assert count_nodes(out) <= 20_000


@settings(max_examples=200, deadline=None)
@given(
    st.recursive(
        st.one_of(
            st.none(),
            st.booleans(),
            st.integers(),
            st.floats(allow_nan=False, allow_infinity=False),
            st.text(),
        ),
        lambda kids: st.one_of(
            st.lists(kids, max_size=5), st.dictionaries(st.text(max_size=5), kids, max_size=5)
        ),
        max_leaves=20,
    )
)
def test_property_a_json_value_within_the_limits_is_unchanged(value: Any) -> None:
    assert encode_value(value) == value


def _nested(depth: int, tag: tuple[int, ...]) -> frozenset[Any]:
    if depth == 0:
        return frozenset({tag})
    return frozenset(_nested(depth - 1, (*tag, i)) for i in range(20))


def test_nested_sets_of_width_20_and_depth_4_are_encoded_fast_and_the_same_every_time() -> None:
    import time

    level = _nested(4, ())
    start = time.perf_counter()
    first = encode_value(level)
    assert time.perf_counter() - start < 8
    assert encode_value(level) == first


def test_a_large_int_is_written_in_full_and_json_loads_needs_parse_int() -> None:
    text = json_text(encode_value(10**4400))
    assert text == "1" + "0" * 4400
    # json.loads refuses over 4300 digits unless the caller sets parse_int or raises the limit.
    assert json.loads(text, parse_int=str) == text
