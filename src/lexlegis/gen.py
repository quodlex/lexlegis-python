from __future__ import annotations

import builtins
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from lexlegis.errors import ConfigurationError
from lexlegis.thrown import show


@dataclass(frozen=True, slots=True)
class IntSpec:
    lo: int
    hi: int


@dataclass(frozen=True, slots=True)
class BoolSpec:
    pass


@dataclass(frozen=True, slots=True)
class StringSpec:
    pass


@dataclass(frozen=True, slots=True)
class ChoiceSpec:
    """`source` is a fixed tuple, or a function that returns a list or tuple during the run."""

    source: tuple[object, ...] | Callable[[], Sequence[object]]


Spec = IntSpec | BoolSpec | StringSpec | ChoiceSpec


def _is_int(v: object) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


class Gen:
    """The generators. Here `int` and `bool` are the methods, so annotate with `builtins`."""

    @staticmethod
    def int(lo: builtins.int, hi: builtins.int) -> IntSpec:
        if not _is_int(lo) or not _is_int(hi) or lo > hi:
            raise ConfigurationError(
                f"Gen.int({show(lo)}, {show(hi)}) needs two int values (not bool) with lo <= hi"
            )
        # int.__int__ turns an int subclass, such as an IntEnum, into a plain int.
        return IntSpec(builtins.int.__int__(lo), builtins.int.__int__(hi))

    @staticmethod
    def bool() -> BoolSpec:
        return BoolSpec()

    @staticmethod
    def string() -> StringSpec:
        return StringSpec()

    @staticmethod
    def choice(values: Sequence[object] | Callable[[], Sequence[object]]) -> ChoiceSpec:
        """One entry of a list or tuple, or of one that a function computes during a run."""
        if isinstance(values, (list, tuple)):
            if not values:
                raise ConfigurationError("Gen.choice([]) needs at least one value")
            return ChoiceSpec(tuple(values))
        if callable(values) and not isinstance(values, type):
            return ChoiceSpec(values)
        raise ConfigurationError(
            f"Gen.choice({show(values)}) needs a list, a tuple or a function that returns one"
            + (" (for an enum class, use list(MyEnum))" if isinstance(values, type) else "")
        )
