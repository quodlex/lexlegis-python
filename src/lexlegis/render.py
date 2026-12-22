"""The text report (RR-7) and the JSON document (RR-8). Pure functions: no file, no output."""

from __future__ import annotations

import unicodedata
from collections.abc import Sequence
from itertools import pairwise

from lexlegis.encode import JsonValue, encode_value, json_text
from lexlegis.errors import InternalError
from lexlegis.report import Report, Step

SPEC_VERSION = "0.1"
MAX_MESSAGE = 2000
_UNSAFE = ("Cc", "Cf", "Cs", "Zl", "Zp")


def escape_text(text: str) -> str:
    """Escape each character that could act on a terminal or hide text (RR-7).

    A character of category Cc, Cf, Cs, Zl or Zp becomes `\\xNN`, `\\uNNNN` or `\\UNNNNNNNN` in
    lower-case hex, and a line feed becomes `\\n`. Other text, backslashes included, stays.
    """
    text = str.__str__(text)
    if text.isprintable():
        return text
    out: list[str] = []
    for ch in text:
        if ch == "\n":
            out.append("\\n")
        elif unicodedata.category(ch) in _UNSAFE:
            n = ord(ch)
            out.append(
                f"\\x{n:02x}" if n < 0x100 else f"\\u{n:04x}" if n < 0x10000 else f"\\U{n:08x}"
            )
        else:
            out.append(ch)
    return "".join(out)


def _failed(r: Report) -> tuple[str, str, list[Step]]:
    if r.reason is None or r.message is None or r.steps is None:
        raise InternalError(f"the failed law {escape_text(r.name)} has no reason, message or steps")
    return r.reason, r.message, r.steps


def _step_line(n: int, s: Step) -> str:
    parts = [f"    {n}. {escape_text(s.action)}"]
    parts += [
        f"{escape_text(k)}={escape_text(json_text(encode_value(v)))}" for k, v in s.input.items()
    ]
    line = " ".join(parts)
    return line + " (rejected)" if s.rejected else line


def render_text(reports: Sequence[Report]) -> str:
    """One block per law, in order of name. Every line ends with a line feed."""
    lines: list[str] = []
    for r in sorted(reports, key=lambda r: r.name):
        name = escape_text(r.name)
        if r.status == "passed":
            lines.append(f"PASSED {name} ({r.runs} runs, seed {r.seed})")
            continue
        reason, message, steps = _failed(r)
        if len(message) > MAX_MESSAGE:
            message = message[:MAX_MESSAGE] + "…"
        lines += [f"FAILED {name} ({reason})", f"  {escape_text(message)}"]
        lines.append(f"  seed {r.seed}, {r.runs} runs")
        if steps:
            lines.append("  steps:")
            lines += [_step_line(i, s) for i, s in enumerate(steps, 1)]
        lines.append(f"  replay: LEXLEGIS_SEED={r.seed} lexlegis --law={name}")
    return "".join(line + "\n" for line in lines)


def law_json(r: Report) -> dict[str, JsonValue]:
    """One law of the JSON document: the form that a record also holds."""
    law: dict[str, JsonValue] = {"name": r.name, "status": r.status}
    if r.status == "passed":
        return {**law, "seed": r.seed, "runs": r.runs}
    reason, message, steps = _failed(r)
    law |= {"reason": reason, "message": message, "seed": r.seed, "runs": r.runs}
    law["steps"] = [
        {
            "action": s.action,
            "input": {k: encode_value(v) for k, v in s.input.items()},
            "rejected": s.rejected,
        }
        for s in steps
    ]
    return law


def render_json(reports: Sequence[Report]) -> str:
    """The JSON document of the specification, laws in order of name, ending with a line feed."""
    ordered = sorted(reports, key=lambda r: r.name)
    for a, b in pairwise(ordered):
        if a.name == b.name:
            raise InternalError(f"duplicate law name {escape_text(a.name)}")
    doc: dict[str, JsonValue] = {"spec": SPEC_VERSION, "laws": [law_json(r) for r in ordered]}
    return json_text(doc, indent=2) + "\n"
