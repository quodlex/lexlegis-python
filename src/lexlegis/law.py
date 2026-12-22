from __future__ import annotations

import inspect
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping

from lexlegis.errors import ConfigurationError
from lexlegis.gen import BoolSpec, ChoiceSpec, IntSpec, Spec, StringSpec
from lexlegis.thrown import show

_SPECS = (IntSpec, BoolSpec, StringSpec, ChoiceSpec)


class Action:
    """One action of a law. `action` creates it and checks its parts (EN-4)."""

    __slots__ = ("call", "cond", "inputs", "name")

    def __init__(self, name: str, inputs: Mapping[str, Spec], call: Callable[..., object]) -> None:
        if not isinstance(name, str) or name == "":
            raise ConfigurationError(f"an action name must be a non-empty string, got {show(name)}")
        at = (f"action {name}",)
        if not isinstance(inputs, dict):
            raise ConfigurationError(
                f'inputs must be a dict such as {{}} or {{"n": Gen.int(0, 9)}}, got {show(inputs)}',
                at,
            )
        for key, spec in inputs.items():
            if not isinstance(key, str):
                raise ConfigurationError(f"an input name must be a string, got {show(key)}", at)
            if not isinstance(spec, _SPECS):
                raise ConfigurationError(
                    f"an input must be a generator from Gen, got {show(spec)}",
                    (*at, f"input {key}"),
                )
        if not callable(call):
            raise ConfigurationError(f"call must be a function, got {show(call)}", at)
        self.name = name
        # A tuple keeps the order that the law gave (ADR 0002).
        self.inputs: tuple[tuple[str, Spec], ...] = tuple(inputs.items())
        self.call = call
        self.cond: Callable[[], object] | None = None

    def when(self, cond: Callable[[], bool]) -> Action:
        """The action is available only while `cond` returns True. Call it once."""
        at = (f"action {self.name}",)
        if not callable(cond):
            raise ConfigurationError(f"when needs a function, got {show(cond)}", at)
        if self.cond is not None:
            raise ConfigurationError(
                "when is called twice. Combine the conditions in one function", at
            )
        self.cond = cond
        return self


def action(name: str, inputs: Mapping[str, Spec], call: Callable[..., object]) -> Action:
    return Action(name, inputs, call)


class C:
    """Passed to `check`. A check that never calls `verify` verifies nothing (ADR 0003).

    The attributes are for the engine.
    """

    def __init__(self) -> None:
        self.count = 0
        self.failed: str | None = None
        self.closed = False
        self.wrong: ConfigurationError | None = None

    def verify(self, ok: bool, message: str) -> None:
        if self.closed:
            return
        if not isinstance(ok, bool):
            if self.wrong is None:
                hint = (
                    ". An awaitable here often means a missing await"
                    if inspect.isawaitable(ok)
                    else ""
                )
                if inspect.iscoroutine(ok):
                    ok.close()  # no "never awaited" warning
                self.wrong = ConfigurationError(
                    f"c.verify needs True or False as its first argument, got {show(ok)}{hint}"
                )
            raise self.wrong
        self.count += 1
        if not ok and self.failed is None:
            self.failed = _message(message)


def _message(message: object) -> str:
    # A caller can leave the message empty or pass a non-string; the failure must still count.
    if isinstance(message, str):
        return message or "check failed"
    return show(message)


class Law(ABC):
    """The law that the developer writes. Override `given`, `actions` and `check`."""

    @abstractmethod
    def given(self) -> None: ...

    @abstractmethod
    def actions(self) -> list[Action]: ...

    @abstractmethod
    def check(self, c: C) -> None: ...

    def rejections(self) -> list[type[Exception]]:
        return []

    def runs(self) -> int:
        return 500

    def max_actions(self) -> int:
        return 20

    def before_run(self) -> None:  # noqa: B027 - a no-op default, not abstract
        """A law overrides this hook only when it needs setup before each run."""

    def after_run(self) -> None:  # noqa: B027 - a no-op default, not abstract
        """A law overrides this hook only when it needs cleanup after each run."""
