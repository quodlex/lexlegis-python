from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from lexlegis.gen import Spec
from lexlegis.law import Action, Law
from lexlegis.report import Reason, Step
from lexlegis.validate import Declarations


@dataclass(frozen=True, slots=True)
class Arg:
    """One drawn input. A choice stores its position in the list."""

    spec: Spec
    v: int | bool | str


@dataclass(frozen=True, slots=True)
class Recorded:
    a: int
    args: tuple[Arg, ...]


@dataclass(frozen=True, slots=True)
class Candidate:
    index: int
    lists: tuple[tuple[object, ...] | None, ...]


@dataclass(frozen=True, slots=True)
class NextStep:
    pick: int
    args: tuple[Arg, ...]


Choose = Callable[[Sequence[Candidate], Sequence[Action]], NextStep | None]


@dataclass(frozen=True, slots=True)
class Failure:
    reason: Reason
    message: str
    # For `error`: the error type of ADR 0002.
    err_type: tuple[str, ...] = ()


@dataclass(slots=True)
class Outcome:
    steps: list[Step] = field(default_factory=list)
    taken: list[Recorded] = field(default_factory=list)
    failure: Failure | None = None


@dataclass(slots=True)
class ActionTally:
    name: str
    available: int = 0
    selected: int = 0
    accepted: int = 0
    rejection: str | None = None


@dataclass(slots=True)
class Tally:
    actions: list[ActionTally] = field(default_factory=list)
    verified: int = 0


@dataclass(slots=True)
class Ctx:
    name: str
    law_class: Callable[[], Law]
    max_actions: int
    propagate: tuple[type[BaseException], ...]
    count: int = 0
    tally: Tally = field(default_factory=Tally)
    earlier: Declarations | None = None
