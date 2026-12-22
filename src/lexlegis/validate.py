from __future__ import annotations

import inspect
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from lexlegis.errors import ConfigurationError
from lexlegis.gen import BoolSpec, ChoiceSpec, IntSpec, Spec, StringSpec
from lexlegis.law import Action, Law
from lexlegis.thrown import describe_thrown, show

_ASYNC = "async is not supported in version 0.1, so"


def check_not_awaitable(
    v: object, what: str, where: Sequence[str], must: str = "a plain value"
) -> None:
    """EN-8: a result that is awaitable is a configuration error."""
    if inspect.isawaitable(v):
        if inspect.iscoroutine(v):
            v.close()  # no "never awaited" warning
        raise ConfigurationError(
            f"{what} returned an awaitable. {_ASYNC} it must return {must}", where
        )


def _call(fn: object, where: tuple[str, ...]) -> object:
    assert callable(fn)
    try:
        return fn()
    except ConfigurationError:
        raise
    except Exception as e:
        raise ConfigurationError(f"it raised {describe_thrown(e)}", where) from None


def read_limit(law: Law, method: Literal["runs", "max_actions"]) -> int:
    """`runs()` or `max_actions()`: an int of 1 or more (EN-4)."""
    where = (f"{method}()",)
    v = _call(getattr(law, method), where)
    if not isinstance(v, int) or isinstance(v, bool) or v < 1:
        raise ConfigurationError(f"it must return an int of 1 or more, got {show(v)}", where)
    return v


def read_rejections(law: Law) -> tuple[type[Exception], ...]:
    """`rejections()`: a list of exception classes, not `Exception` itself (EN-4)."""
    where = ("rejections()",)
    v = _call(law.rejections, where)
    if not isinstance(v, (list, tuple)):
        raise ConfigurationError(
            f"it must return a list of exception classes, got {show(v)}", where
        )
    for i, entry in enumerate(v):
        if not (isinstance(entry, type) and issubclass(entry, Exception)):
            raise ConfigurationError(
                f"entry {i} must be an exception class, got {show(entry)}", where
            )
        if entry is Exception:
            raise ConfigurationError(
                f"entry {i} is Exception itself, which would accept almost every error."
                " Name a subclass",
                where,
            )
    return tuple(v)


def check_actions(v: object) -> list[Action]:
    """The result of `actions()` (EN-4)."""
    where = ("actions()",)
    check_not_awaitable(v, "it", where, "a list")
    if not isinstance(v, (list, tuple)):
        raise ConfigurationError(f"it must return a list of actions, got {show(v)}", where)
    if len(v) == 0:
        raise ConfigurationError("it returned no action. A law needs at least one action", where)
    names: list[str] = []
    for i, a in enumerate(v):
        if not isinstance(a, Action):
            raise ConfigurationError(f"entry {i} must come from action(), got {show(a)}", where)
        if a.name in names:
            raise ConfigurationError(f"two actions have the name {a.name}", where)
        names.append(a.name)
    return list(v)


@dataclass(frozen=True, slots=True)
class Declarations:
    """What the law declares: compare it with the first run (EN-5)."""

    names: tuple[str, ...]
    texts: tuple[str, ...]


def _spec_text(spec: Spec) -> str:
    if isinstance(spec, IntSpec):
        return f"int({spec.lo}, {spec.hi})"
    if isinstance(spec, BoolSpec):
        return "bool"
    if isinstance(spec, StringSpec):
        return "string"
    assert isinstance(spec, ChoiceSpec)
    if callable(spec.source):
        return "choice of a computed list"
    return f"choice of {len(spec.source)} fixed values"


def declarations(actions: Sequence[Action]) -> Declarations:
    return Declarations(
        names=tuple(a.name for a in actions),
        texts=tuple(
            f"{a.name}({', '.join(f'{k}: {_spec_text(s)}' for k, s in a.inputs)})"
            + (".when(...)" if a.cond is not None else "")
            for a in actions
        ),
    )


def check_same(first: Declarations, now: Declarations) -> None:
    """EN-5: the declarations must be the same in every run."""
    where = ("actions()",)
    why = (
        "The declarations must be the same in every run."
        " A value that changes belongs in Gen.choice(a function)"
    )
    if first.names != now.names:
        raise ConfigurationError(
            f"the actions were [{', '.join(first.names)}] in the first run,"
            f" now [{', '.join(now.names)}]. {why}",
            where,
        )
    for name, was, is_now in zip(first.names, first.texts, now.texts, strict=True):
        if was != is_now:
            raise ConfigurationError(
                f"action {name} was {was} in the first run, now {is_now}. {why}", where
            )
    # The names are equal, so each text starts with its name, and the lists have one length.


def check_condition(name: str, v: object) -> bool:
    """The result of a condition must be True or False (EN-8)."""
    where = (f"action {name}",)
    check_not_awaitable(v, "the condition", where)
    if not isinstance(v, bool):
        raise ConfigurationError(
            f"the condition returned {show(v)}. A condition must return True or False", where
        )
    return v


def check_list(name: str, input_name: str, v: object) -> tuple[object, ...]:
    """The result of a choice function must be a list or a tuple (EN-8)."""
    where = (f"action {name}", f"input {input_name}")
    check_not_awaitable(v, "the choice function", where)
    if not isinstance(v, (list, tuple)):
        raise ConfigurationError(
            f"the choice function returned {show(v)}. It must return a list or a tuple", where
        )
    return tuple(v)
