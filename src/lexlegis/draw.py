from __future__ import annotations

from collections.abc import Sequence

from lexlegis.errors import InternalError
from lexlegis.gen import BoolSpec, ChoiceSpec, IntSpec, Spec, StringSpec
from lexlegis.law import Action
from lexlegis.records import Arg, Candidate, Choose, NextStep, Recorded
from lexlegis.rng import Rng

_ODD_CHARS = ("é", "ß", "€", "😀", "\n", "\t", "\0", " ")


def target(spec: IntSpec) -> int:
    """The value that shrinking moves an int towards: zero, or the bound nearest to zero."""
    return min(max(0, spec.lo), spec.hi)


def draw(rng: Rng, spec: Spec, items: Sequence[object] | None) -> Arg:
    if isinstance(spec, IntSpec):
        return Arg(spec, _draw_int(rng, spec))
    if isinstance(spec, BoolSpec):
        return Arg(spec, rng.below(2) == 1)
    if isinstance(spec, StringSpec):
        return Arg(spec, _draw_string(rng))
    if items is None:
        raise InternalError("a choice draw has no list")
    return Arg(spec, rng.below(len(items)))


def _draw_int(rng: Rng, spec: IntSpec) -> int:
    if rng.below(5) == 0:
        special = [spec.lo, spec.hi]
        if spec.lo <= 0 <= spec.hi:
            special.append(0)
        unique = [v for i, v in enumerate(special) if v not in special[:i]]
        return unique[rng.below(len(unique))]
    return spec.lo + rng.below(spec.hi - spec.lo + 1)


def _draw_string(rng: Rng) -> str:
    if rng.below(5) == 0:
        return ""
    out: list[str] = []
    for _ in range(1 + rng.below(32)):
        # Printable ASCII 32 to 126, or an odd character: never a surrogate code point.
        out.append(
            _ODD_CHARS[rng.below(len(_ODD_CHARS))]
            if rng.below(10) == 0
            else chr(32 + rng.below(95))
        )
    return "".join(out)


def random_chooser(rng: Rng) -> Choose:
    def choose(avail: Sequence[Candidate], actions: Sequence[Action]) -> NextStep | None:
        pick = rng.below(len(avail))
        c = avail[pick]
        args = tuple(
            draw(rng, spec, c.lists[i]) for i, (_, spec) in enumerate(actions[c.index].inputs)
        )
        return NextStep(pick, args)

    return choose


def replay_chooser(steps: Sequence[Recorded]) -> Choose:
    """Replays steps. Skips a step whose action is unavailable or whose choice is out of range."""
    nxt = 0

    def choose(avail: Sequence[Candidate], actions: Sequence[Action]) -> NextStep | None:
        nonlocal nxt
        while nxt < len(steps):
            r = steps[nxt]
            nxt += 1
            pick = next((i for i, c in enumerate(avail) if c.index == r.a), -1)
            if pick < 0:
                continue
            lists = avail[pick].lists
            if any(
                isinstance(a.spec, ChoiceSpec) and isinstance(a.v, int) and a.v >= _size(lists, i)
                for i, a in enumerate(r.args)
            ):
                continue
            return NextStep(pick, r.args)
        return None

    return choose


def _size(lists: Sequence[Sequence[object] | None], i: int) -> int:
    item = lists[i] if i < len(lists) else None
    return 0 if item is None else len(item)
