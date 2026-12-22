"""Encode the input values of a step as JSON-safe values (RR-6), and write JSON text.

`encode_value` never raises an `Exception`. It calls no method of the value except `repr` of an
object that is not a plain container or scalar. It reads the true type with `type()` (not
`__class__`) and reads containers with the methods of the builtin type, not the overrides of a
subclass.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from itertools import islice
from typing import Any, TypeAlias, TypeGuard, TypeVar, cast

JsonValue: TypeAlias = "bool | int | float | str | list[JsonValue] | dict[str, JsonValue] | None"

MAX_ITEMS = 100
MAX_DEPTH = 10
MAX_NODES = 10_000
MAX_REPR = 200

_T = TypeVar("_T")
_SURROGATE = re.compile("[\ud800-\udfff]")
# Characters that json.dumps leaves raw with ensure_ascii=False and that must not stay raw (RR-8).
# Also the bidirectional controls (Trojan Source, CVE-2021-42574): `\uNNNN` is the same JSON string.
_RAW = re.compile(
    "[\x7f-\x9f\u061c\u200e\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069\ud800-\udfff]"
)


def _isa(v: object, cls: type[_T]) -> TypeGuard[_T]:
    # `isinstance` reads `v.__class__`, which a value can fake or make raise.
    return issubclass(type(v), cls)


def _u(m: re.Match[str]) -> str:
    return f"\\u{ord(m.group()):04x}"


class _Budget:
    __slots__ = ("left",)

    def __init__(self, left: int) -> None:
        self.left = left


def escape_surrogates(s: str) -> str:
    s = str.__str__(s)
    return _SURROGATE.sub(_u, s)


def _unprintable(v: object) -> str:
    try:
        return escape_surrogates(f"<unprintable {type(v).__name__}>")
    except Exception:
        return "<unprintable>"


@dataclass(frozen=True, slots=True)
class Encoded:
    """A value that `encode_value` already encoded, read back from a record. Never encoded again."""

    json: JsonValue


def encode_value(value: object) -> JsonValue:
    """The JSON-safe form of `value` (RR-6)."""
    if type(value) is Encoded:
        return value.json
    return _enc(value, [], 0, _Budget(MAX_NODES))


def _enc(v: object, path: list[object], depth: int, b: _Budget) -> JsonValue:
    if b.left <= 0:
        return "<truncated>"
    b.left -= 1
    try:
        return _enc_node(v, path, depth, b)
    except Exception:
        return _unprintable(v)


def _enc_node(v: object, path: list[object], depth: int, b: _Budget) -> JsonValue:
    if v is None or v is True or v is False:
        return v
    if _isa(v, int):
        return int.__pos__(v)
    if _isa(v, float):
        x = float.__float__(v)
        if math.isnan(x):
            return "nan"
        if math.isinf(x):
            return "inf" if x > 0 else "-inf"
        return x
    if _isa(v, str):
        return escape_surrogates(v)
    if issubclass(type(v), (list, tuple, dict, set, frozenset)):
        return _enc_container(v, path, depth, b)
    return _enc_repr(v)


def _enc_repr(v: object) -> str:
    try:
        text = str.__str__(repr(v))
    except (Exception, SystemExit):
        return _unprintable(v)
    if len(text) > MAX_REPR:
        text = text[:MAX_REPR] + "…"
    return escape_surrogates(text)


def _enc_container(v: object, path: list[object], depth: int, b: _Budget) -> JsonValue:
    if any(p is v for p in path):
        return "<cycle>"
    if depth > MAX_DEPTH:
        return "<depth>"
    inner = [*path, v]
    d = depth + 1
    if _isa(v, dict):
        out: dict[str, JsonValue] = {}
        for k, x in islice(dict.items(v), MAX_ITEMS):
            key = _enc(k, inner, d, b)
            out[key if isinstance(key, str) and _isa(k, str) else json_text(key)] = _enc(
                x, inner, d, b
            )
        if (n := dict.__len__(v)) > MAX_ITEMS:
            out["[more]"] = f"[{n - MAX_ITEMS} more]"
        return out
    if _isa(v, list):
        members: list[object] = list(islice(list.__iter__(v), MAX_ITEMS))
        n = list.__len__(v)
    elif _isa(v, tuple):
        members = list(islice(tuple.__iter__(v), MAX_ITEMS))
        n = tuple.__len__(v)
    else:
        items, n = _sorted_items(v, inner, d, b)
        if n > MAX_ITEMS:
            items.append(f"[{n - MAX_ITEMS} more]")
        return items
    items = [_enc(x, inner, d, b) for x in members]
    if n > MAX_ITEMS:
        items.append(f"[{n - MAX_ITEMS} more]")
    return items


def _sorted_items(
    v: object, inner: list[object], d: int, b: _Budget
) -> tuple[list[JsonValue], int]:
    # Iteration order of a set depends on PYTHONHASHSEED. Each member is encoded alone with a fresh
    # budget, so its text does not depend on the order, and the sort by that text fixes the order.
    # The first MAX_ITEMS results are kept, not encoded again (that would double the work at every
    # level of nesting). A kept result is used as is when the real budget covers it.
    members = list(
        set.__iter__(v) if _isa(v, set) else frozenset.__iter__(cast("frozenset[Any]", v))
    )
    keyed: list[tuple[str, int, JsonValue, object]] = []
    for x in members:
        trial = _Budget(MAX_NODES)
        e = _enc(x, inner, d, trial)
        keyed.append((json_text(e), MAX_NODES - trial.left, e, x))
    keyed.sort(key=lambda k: k[0])
    items: list[JsonValue] = []
    for _, used, e, x in keyed[:MAX_ITEMS]:
        if b.left >= used:
            b.left -= used
            items.append(e)
        else:
            items.append(_enc(x, inner, d, b))
    return items, len(keyed)


def _int_text(n: int) -> str:
    try:
        return int.__repr__(n)
    except ValueError:  # above the limit of digits that str(int) allows
        import decimal

        return str(decimal.Decimal(n))


def _quote(s: str) -> str:
    import json

    return _RAW.sub(_u, json.dumps(s, ensure_ascii=False))


def json_text(v: JsonValue, indent: int | None = None) -> str:
    """The JSON text of an encoded value, with no raw control character and no ASCII-only escape.

    Compact without `indent`, else nested lines like `json.dumps(indent=...)`. An int of any size
    is written in full.
    """
    out: list[str] = []
    _write(v, out, indent, 0)
    return "".join(out)


def _write(v: JsonValue, out: list[str], indent: int | None, level: int) -> None:
    if v is None:
        out.append("null")
    elif v is True or v is False:
        out.append("true" if v else "false")
    elif isinstance(v, int):
        out.append(_int_text(v))
    elif isinstance(v, float):
        out.append(float.__repr__(v))
    elif isinstance(v, str):
        out.append(_quote(v))
    else:
        is_list = isinstance(v, list)
        entries = v if isinstance(v, list) else list(v.items())
        open_, close = ("[", "]") if is_list else ("{", "}")
        if not entries:
            out.append(open_ + close)
            return
        pad = "" if indent is None else "\n" + " " * (indent * (level + 1))
        out.append(open_)
        for i, e in enumerate(entries):
            out.append(("," if i else "") + pad)
            if isinstance(e, tuple):
                out.append(_quote(e[0]) + (":" if indent is None else ": "))
                _write(e[1], out, indent, level + 1)
            else:
                _write(e, out, indent, level + 1)
        out.append("" if indent is None else "\n" + " " * (indent * level))
        out.append(close)
