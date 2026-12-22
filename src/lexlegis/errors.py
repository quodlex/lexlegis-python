from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from lexlegis.report import Report


class ConfigurationError(Exception):
    """A wrong declaration or a wrong use of the library. The law did not run (spec exit code 2).

    `where` names the place, outer first, for example `law wallet` and `action withdraw`.
    """

    def __init__(self, what: str, where: Sequence[str] = ()) -> None:
        prefix = ", ".join(where) + ": " if where else ""
        super().__init__(f"lexlegis: configuration error: {prefix}{what}")
        self.what = what
        self.where: tuple[str, ...] = tuple(where)

    def within(self, place: str) -> ConfigurationError:
        """The same error with `place` before the places it already names."""
        return ConfigurationError(self.what, (place, *self.where))


class InternalError(Exception):
    """A bug in the library, never a mistake of the law."""

    def __init__(self, what: str) -> None:
        super().__init__(f"lexlegis: internal error: {what}")


class HookFailure(Exception):
    """A reset hook raised, so the law never counts as passed (spec exit code 2).

    `hook` is the one that failed first. `earlier` is the report of a failure that the law found
    before the hook failed, as it was before shrinking, or None. `second_text` is set when
    `after_run` failed too after a failed `before_run`.
    """

    def __init__(
        self,
        law: str,
        hook: Literal["before_run", "after_run"],
        cause_text: str,
        seed: int,
        earlier: Report | None = None,
        second_text: str | None = None,
    ) -> None:
        text = f"lexlegis: hook failure: law {law}, {hook}: {cause_text}"
        if second_text is not None:
            text += f"; after_run failed too: {second_text}"
        text += f" (seed {seed})"
        if earlier is not None:
            text += f"; a failure was found before the hook failed (reason {earlier.reason})"
        super().__init__(text)
        self.law = law
        self.hook = hook
        self.cause_text = cause_text
        self.seed = seed
        self.earlier = earlier
        self.second_text = second_text
