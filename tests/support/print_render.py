"""Prints the text report and the JSON document of fixed reports. test_render_hashseed runs it.

The inputs hold sets of strings, of mixed types and of more than 100 members, whose iteration
order depends on PYTHONHASHSEED, and a real execution.
"""

from wallet_law import make_law

from lexlegis import Report, Step, execute
from lexlegis.render import render_json, render_text

words = {f"w{i}-{'é' * (i % 3)}" for i in range(250)}
mixed = {1, "1", None, 2.5, (1, "a"), frozenset({"x", "y", "z"}), b"b", True is not False}
inputs: dict[str, object] = {
    "words": words,
    "mixed": mixed,
    "frozen": frozenset(words),
    "nested": {"k": {frozenset({"p", "q"}), frozenset({"r"})}, "other": [words]},
}
reports = [
    Report("sets", "failed", 2**60 + 1, 9, "check", "boom", [Step("put", inputs, True)]),
    execute(make_law(True), seed=1),
    Report("ok", "passed", 3, 500),
]
print(render_text(reports))
print(render_json(reports))
