"""Laws with reset hooks for the RR tests."""

from collections.abc import Callable
from typing import Any, cast

from lexlegis import Law


def with_hooks(
    base: type[Law],
    *,
    before: Callable[[Any], object] | None = None,
    after: Callable[[Any], object] | None = None,
    init: Callable[[Any], None] | None = None,
) -> type[Law]:
    """A subclass of `base` (same name) with hooks. Every function gets the law object."""
    ns: dict[str, Any] = {}
    if before is not None:
        ns["before_run"] = lambda self: before(self)
    if after is not None:
        ns["after_run"] = lambda self: after(self)
    if init is not None:
        ns["__init__"] = lambda self: init(self)
    return cast("type[Law]", type(base.__name__, (base,), ns))
