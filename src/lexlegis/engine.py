"""One run of a law: the run loop that search, repeat and shrinking all use (EN-6 to EN-9)."""

from __future__ import annotations

import copy
from collections.abc import Callable, Sequence
from typing import Literal

from lexlegis.errors import ConfigurationError
from lexlegis.gen import ChoiceSpec
from lexlegis.law import Action, C, Law
from lexlegis.records import ActionTally, Candidate, Choose, Ctx, Failure, Outcome, Recorded
from lexlegis.report import Reason, Step
from lexlegis.thrown import describe_thrown, error_type
from lexlegis.validate import (
    check_actions,
    check_condition,
    check_list,
    check_not_awaitable,
    check_same,
    declarations,
    read_rejections,
)

_At = Callable[[str], None]


def run_once(ctx: Ctx, choose: Choose) -> Outcome:
    ctx.count += 1
    return _body(ctx, choose)


def _assertion_message(e: AssertionError) -> str:
    try:
        return str(e) or "check failed"
    except Exception:
        return "check failed"


class HookError(Exception):
    """A reset hook raised. `execute` turns it into `HookFailure`. Never leaves the package."""

    def __init__(self, hook: Literal["before_run", "after_run"], cause_text: str) -> None:
        super().__init__(f"{hook}: {cause_text}")
        self.hook = hook
        self.cause_text = cause_text
        self.second_text: str | None = None
        self.outcome = Outcome()


def _hook(ctx: Ctx, law: Law, name: Literal["before_run", "after_run"]) -> None:
    try:
        result = getattr(law, name)()
    except ctx.propagate:
        raise
    except (Exception, SystemExit) as e:
        raise HookError(name, describe_thrown(e)) from None
    check_not_awaitable(result, "it", (f"{name}()",))


def _body(ctx: Ctx, choose: Choose) -> Outcome:
    """One run: before_run, the steps, then after_run whatever happened in between."""
    out = Outcome()
    made: list[Law] = []
    primary: BaseException | None = None
    try:
        _steps(ctx, choose, out, made)
    except BaseException as e:  # after_run must run first, then `e` is raised again
        primary = e
    second: HookError | None = None
    if made:
        try:
            _hook(ctx, made[0], "after_run")
        except HookError as h:
            second = h
    if isinstance(primary, HookError):
        # The first failed hook is named. A failed after_run is added to the message.
        primary.second_text = second.cause_text if second is not None else None
        primary.outcome = out
        raise primary
    if primary is not None:
        if second is not None:  # the caller's exception wins, but the hook failure is not lost
            primary.add_note(f"lexlegis: {second}")
        raise primary
    if second is not None:
        second.outcome = out
        raise second
    return out


def _steps(ctx: Ctx, choose: Choose, out: Outcome, made: list[Law]) -> None:
    source = "given"

    def at(s: str) -> None:
        nonlocal source
        source = s

    def fail(reason: Reason, message: str, e: BaseException | None = None) -> None:
        out.failure = Failure(reason, message, error_type(e) if e is not None else ())

    try:
        law = ctx.law_class()
        made.append(law)
        _hook(ctx, law, "before_run")
        check_not_awaitable(law.given(), "it", ("given()",))
        source = "actions"
        actions = check_actions(law.actions())
        rejections = _prepare(ctx, law, actions)

        for n in range(ctx.max_actions + 1):
            source = "check"
            failed = _run_check(ctx, law)
            if failed is not None:
                fail("check", failed)
                return
            if n == ctx.max_actions or not _act(ctx, actions, rejections, choose, out, at):
                break
    except HookError:
        raise
    except ConfigurationError as e:
        raise (e if e.where else e.within(source)) from None
    except ctx.propagate:
        raise
    except (Exception, SystemExit) as e:
        fail("error", f"{source}: {describe_thrown(e)}", e)


def _prepare(ctx: Ctx, law: Law, actions: list[Action]) -> tuple[type[Exception], ...]:
    """Compares the declarations with the first run, reads the rejections, sets up the tally."""
    decl = declarations(actions)
    if ctx.earlier is None:
        ctx.earlier = decl
    else:
        check_same(ctx.earlier, decl)
    rejections = read_rejections(law)
    if not ctx.tally.actions:
        ctx.tally.actions = [ActionTally(a.name) for a in actions]
    return rejections


def _run_check(ctx: Ctx, law: Law) -> str | None:
    """Runs `check` once. Returns the failure message, or None if the check passed."""
    c = C()
    assertion: str | None = None
    try:
        check_not_awaitable(law.check(c), "it", ("check()",))
    except BaseException as e:
        # A type in `propagate` wins over the AssertionError rule: the caller asked for it.
        if isinstance(e, AssertionError) and not isinstance(e, ctx.propagate):
            assertion = _assertion_message(e)
        else:
            c.closed = True
            if c.wrong is not None:
                raise c.wrong from None
            raise
    c.closed = True
    if c.wrong is not None:
        raise c.wrong from None
    if c.failed is not None:
        return c.failed
    if assertion is not None:
        return assertion
    if c.count > 0:
        ctx.tally.verified += 1
    return None


def _act(
    ctx: Ctx,
    actions: Sequence[Action],
    rejections: tuple[type[Exception], ...],
    choose: Choose,
    out: Outcome,
    at: _At,
) -> bool:
    """Chooses and calls one action. Returns False if no action was chosen."""
    tally = ctx.tally.actions
    avail = _available(actions, at)
    for c in avail:
        tally[c.index].available += 1
    if not avail:
        return False
    p = choose(avail, actions)
    if p is None:
        return False
    cand = avail[p.pick]
    a = actions[cand.index]
    tally[cand.index].selected += 1
    values: dict[str, object] = {}
    for i, (name, _) in enumerate(a.inputs):
        items = cand.lists[i]  # set only for a choice input
        v = p.args[i].v
        values[name] = v if items is None else items[int(v)]
    step = Step(a.name, _snapshot(values), False)
    out.steps.append(step)
    out.taken.append(Recorded(cand.index, p.args))
    at(f'action "{a.name}"')
    try:
        check_not_awaitable(a.call(**values), "the action", (f"action {a.name}",))
        tally[cand.index].accepted += 1
    except ConfigurationError:
        raise
    except ctx.propagate:
        raise
    except rejections as e:
        out.steps[-1] = Step(a.name, step.input, True)
        if tally[cand.index].rejection is None:
            tally[cand.index].rejection = describe_thrown(e)
    return True


def _snapshot(values: dict[str, object]) -> dict[str, object]:
    """A copy of the inputs taken before the call, so an action cannot change the report."""
    out: dict[str, object] = {}
    for k, v in values.items():
        try:
            out[k] = copy.deepcopy(v)
        except Exception:
            out[k] = v
    return out


def _available(actions: Sequence[Action], at: _At) -> list[Candidate]:
    """First each condition in declared order, then the computed lists of each open action."""
    open_ = []
    for a in actions:
        if a.cond is None:
            open_.append(True)
        else:
            at(f'condition "{a.name}"')
            open_.append(check_condition(a.name, a.cond()))
    avail: list[Candidate] = []
    for index, a in enumerate(actions):
        if not open_[index]:
            continue
        at(f'choice "{a.name}"')
        lists: list[tuple[object, ...] | None] = []
        for key, spec in a.inputs:
            if not isinstance(spec, ChoiceSpec):
                lists.append(None)
            elif callable(spec.source):
                lists.append(check_list(a.name, key, spec.source()))
            else:
                lists.append(spec.source)
        if any(x is not None and len(x) == 0 for x in lists):
            continue
        avail.append(Candidate(index, tuple(lists)))
    return avail


def vacuity(ctx: Ctx) -> str | None:
    """The message after a search with no failure, or None if the law is not vacuous (EN-9)."""
    lines: list[str] = []
    for a in ctx.tally.actions:
        if a.accepted > 0:
            continue
        if a.available == 0:
            lines.append(
                f"action {a.name}: never available. Check its condition and its choice functions."
            )
        elif a.selected == 0:
            lines.append(f"action {a.name}: never selected. Raise runs() or max_actions().")
        else:
            lines.append(
                f"action {a.name}: always rejected ({a.rejection})."
                " Check its inputs, its condition and rejections()."
            )
    if ctx.tally.verified == 0:
        lines.append(
            "no check verified anything in any run. Call c.verify in check."
            " A passing assert statement is not a verification."
        )
    if not lines:
        return None
    return "\n".join(["no failure was found, but the search tested too little:", *lines])
