"""`execute`: the search for one law, then repeat and shrinking (EN-6, EN-10, EN-11, EN-12)."""

from __future__ import annotations

import inspect
import os
from collections.abc import Callable, Mapping

from lexlegis.draw import random_chooser, replay_chooser
from lexlegis.engine import HookError, run_once, vacuity
from lexlegis.errors import ConfigurationError, HookFailure
from lexlegis.law import Law
from lexlegis.name import law_name
from lexlegis.records import Ctx, Outcome, Recorded
from lexlegis.report import Report
from lexlegis.rng import Rng
from lexlegis.seed import MAX_SEED, read_seed
from lexlegis.shrink import same, shrink
from lexlegis.thrown import describe_thrown, show
from lexlegis.validate import read_limit, read_rejections

_Fail = Callable[..., Report]

NO_REPEAT = "the failure did not repeat, so these are the original steps"


def execute(
    law_class: type[Law],
    *,
    seed: int | None = None,
    propagate: tuple[type[BaseException], ...] = (),
) -> Report:
    """Runs one law in process. Without `seed`, `LEXLEGIS_SEED` or else a new seed is used.

    An exception that is an instance of a type in `propagate` ends the run and is raised.
    """
    return execute_with(os.environ, law_class, seed, propagate)


def execute_with(
    env: Mapping[str, str],
    law_class: type[Law],
    seed: int | None,
    propagate: tuple[type[BaseException], ...],
) -> Report:
    if not (isinstance(law_class, type) and issubclass(law_class, Law)):
        raise ConfigurationError(f"execute needs a subclass of Law, got {show(law_class)}")
    name = law_name(law_class.__name__)
    try:
        return _search(env, law_class, name, seed, propagate)
    except ConfigurationError as e:
        raise e.within(f"law {name}") from None


def _search(
    env: Mapping[str, str],
    law_class: type[Law],
    name: str,
    seed: int | None,
    propagate: tuple[type[BaseException], ...],
) -> Report:
    if seed is None:
        seed = read_seed(env)
    elif not isinstance(seed, int) or isinstance(seed, bool) or not 0 <= seed <= MAX_SEED:
        raise ConfigurationError(f"seed must be an int from 0 to {MAX_SEED}, got {show(seed)}")
    if not isinstance(propagate, tuple) or not all(
        isinstance(t, type) and issubclass(t, BaseException) for t in propagate
    ):
        raise ConfigurationError(
            f"propagate must be a tuple of exception classes, got {show(propagate)}"
        )
    # The first object is not a run. It reads the limits and the rejections.
    try:
        probe = law_class()
    except Exception as e:
        hint = (
            ". A law that is still abstract lacks given, actions or check. "
            "A shared base must not subclass Law: write it as a plain mixin class "
            "and list it before Law, for example class MyLaw(Shared, Law)"
            if inspect.isabstract(law_class)
            else ""
        )
        raise ConfigurationError(
            f"the law could not be created, it raised {describe_thrown(e)}{hint}"
        ) from None
    runs = read_limit(probe, "runs")
    max_actions = read_limit(probe, "max_actions")
    read_rejections(probe)

    ctx = Ctx(name, law_class, max_actions, propagate)
    rng = Rng(seed)

    def failed(o: Outcome, message: str | None = None) -> Report:
        assert o.failure is not None
        return Report(
            name, "failed", seed, ctx.count, o.failure.reason,
            message if message is not None else o.failure.message, o.steps,
        )  # fmt: skip

    for _ in range(runs):
        try:
            o = run_once(ctx, random_chooser(rng))
        except HookError as h:
            earlier = failed(h.outcome) if h.outcome.failure is not None else None
            raise _hook_failure(name, seed, h, earlier) from None
        if o.failure is not None:
            return _settle(ctx, o, failed, seed)
    message = vacuity(ctx)
    if message is not None:
        return Report(name, "failed", seed, ctx.count, "vacuous", message, [])
    return Report(name, "passed", seed, ctx.count)


def _hook_failure(name: str, seed: int, h: HookError, earlier: Report | None) -> HookFailure:
    return HookFailure(name, h.hook, h.cause_text, seed, earlier, h.second_text)


def _settle(ctx: Ctx, o: Outcome, failed: _Fail, seed: int) -> Report:
    """Repeats the failed run once, then shrinks it. Each run is a full run (EN-6).

    A hook failure on the way raises with the report of the original, unshrunk failure (RR-4).
    """

    def replay(steps: list[Recorded]) -> Outcome:
        return run_once(ctx, replay_chooser(steps))

    assert o.failure is not None
    original = failed(o)
    try:
        repeat = replay(o.taken)
        if not same(repeat.failure, o.failure):
            return failed(o, f"{o.failure.message}; {NO_REPEAT}")
        return failed(shrink(replay, o.taken, repeat))
    except HookError as h:
        raise _hook_failure(ctx.name, seed, h, original) from None
