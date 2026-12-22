"""A short way to write the small laws that the engine tests need."""

from collections.abc import Callable
from typing import Any, cast

from lexlegis import Action, C, Law

Self = Any


def build(
    class_name: str,
    *,
    actions: Callable[[Self], list[Action]],
    check: Callable[[Self, C], None],
    given: Callable[[Self], object] | None = None,
    rejections: tuple[type[Exception], ...] = (),
    runs: int | None = None,
    max_actions: int | None = None,
) -> type[Law]:
    """A Law subclass. Every function gets the law object as `self`."""
    ns: dict[str, Any] = {
        "given": (lambda self: given(self)) if given else (lambda self: None),
        "actions": lambda self: actions(self),
        "check": lambda self, c: check(self, c),
        "rejections": lambda self: list(rejections),
    }
    if runs is not None:
        ns["runs"] = lambda self: runs
    if max_actions is not None:
        ns["max_actions"] = lambda self: max_actions
    return cast("type[Law]", type(class_name, (Law,), ns))
