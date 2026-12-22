"""The value that `execute` returns (EN-12).

A passed law has `reason`, `message` and `steps` set to None. A failed law has all three, and
`steps` is empty for a vacuous law. `Step.input` holds a copy of each input value as it was before
the action ran (a choice input holds the entry);
phase 2 encodes the values for the text and JSON report.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Reason = Literal["check", "error", "vacuous"]


@dataclass(frozen=True, slots=True)
class Step:
    action: str
    input: dict[str, object]
    rejected: bool


@dataclass(frozen=True, slots=True)
class Report:
    name: str
    status: Literal["passed", "failed"]
    seed: int
    runs: int
    reason: Reason | None = None
    message: str | None = None
    steps: list[Step] | None = None
