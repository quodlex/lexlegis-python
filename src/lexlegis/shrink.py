"""The shrinking passes (EN-11). Their details fix what a seed gives: a change needs a note.

The shrinker does no input or output: it gets a function that runs recorded steps.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from lexlegis.draw import target
from lexlegis.gen import BoolSpec, IntSpec, StringSpec
from lexlegis.records import Arg, Failure, Outcome, Recorded

LIMIT = 1000

Run = Callable[[list[Recorded]], Outcome]


class _LimitReached(Exception):
    pass


def same(found: Failure | None, want: Failure) -> bool:
    """The same reason and, for `error`, the same error type. Messages can differ."""
    return (
        found is not None
        and found.reason == want.reason
        and (want.reason != "error" or found.err_type == want.err_type)
    )


def distance(a: Arg) -> int:
    """How far a value is from its shrink target."""
    if isinstance(a.spec, IntSpec):
        return abs(int(a.v) - target(a.spec))
    if isinstance(a.spec, BoolSpec):
        return 1 if a.v else 0
    if isinstance(a.spec, StringSpec):
        return len(str(a.v))
    return int(a.v)


def measure(steps: Sequence[Recorded]) -> int:
    return sum(distance(a) for s in steps for a in s.args)


def _key(steps: Sequence[Recorded]) -> tuple[tuple[object, ...], ...]:
    return tuple((s.a, *(a.v for a in s.args)) for s in steps)


def _sign(x: int) -> int:
    return (x > 0) - (x < 0)


def shrink(run: Run, start: list[Recorded], repeat: Outcome) -> Outcome:
    """Shrinks the steps of a failure that repeated. `repeat` is the result of running `start`.

    A candidate is accepted only if it gives the same failure and is smaller. A candidate that
    raises (a configuration error) ends the search by raising.
    """
    assert repeat.failure is not None
    want = repeat.failure
    seen: dict[tuple[tuple[object, ...], ...], None] = {_key(start): None}
    left = LIMIT
    best = repeat

    def attempt(cand: list[Recorded]) -> bool:
        """An identical candidate does not run again, is not counted and is rejected."""
        nonlocal left, best
        k = _key(cand)
        if k in seen:
            return False
        if left == 0:
            raise _LimitReached
        seen[k] = None
        left -= 1
        o = run(cand)
        if not same(o.failure, want):
            return False
        smaller = len(o.taken) < len(best.taken) or (
            len(o.taken) == len(best.taken) and measure(o.taken) < measure(best.taken)
        )
        if not smaller:
            return False
        best = o
        return True

    def with_value(s: int, j: int, v: int | bool | str) -> list[Recorded]:
        return [
            st
            if x != s
            else Recorded(
                st.a, tuple(Arg(a.spec, v) if y == j else a for y, a in enumerate(st.args))
            )
            for x, st in enumerate(best.taken)
        ]

    def blocks() -> None:
        """Pass 1: remove blocks of n, n/2, ... 1 steps. After a removal, retry the index."""
        k = len(best.taken)
        while k >= 1:
            i = 0
            while i < len(best.taken):
                t = best.taken
                if not attempt([*t[:i], *t[i + k :]]):
                    i += k
            k //= 2

    def value(s: int, j: int) -> None:
        n = len(best.taken)

        def shorter() -> bool:
            return len(best.taken) < n

        def put(v: int | bool | str) -> bool:
            return attempt(with_value(s, j, v))

        a = best.taken[s].args[j]
        if isinstance(a.spec, BoolSpec):
            if a.v is True:
                put(False)
        elif isinstance(a.spec, StringSpec):
            _shrink_string(str(a.v), lambda: str(best.taken[s].args[j].v), put, shorter)
        else:
            _shrink_number(a, put, shorter)

    def values() -> None:
        """Pass 2: each value in step order, then in declared input order."""
        s = j = 0
        while s < len(best.taken):
            if j >= len(best.taken[s].args):
                s += 1
                j = 0
                continue
            n = len(best.taken)
            value(s, j)
            if len(best.taken) == n:
                j += 1

    def lower(p: tuple[int, int], q: tuple[int, int], a: Arg, b: Arg, sa: int) -> bool:
        """Lowers both integers by the same amount, halving it until a candidate is accepted."""
        d = min(distance(a), distance(b))
        while d > 0:
            cand = with_value(p[0], p[1], int(a.v) - sa * d)
            cand = [
                st
                if x != q[0]
                else Recorded(
                    st.a,
                    tuple(
                        Arg(y.spec, int(b.v) - sa * d) if m == q[1] else y
                        for m, y in enumerate(st.args)
                    ),
                )
                for x, st in enumerate(cand)
            ]
            if attempt(cand):
                return True
            d //= 2
        return False

    def pair(p: tuple[int, int], q: tuple[int, int], n: int) -> bool:
        """Lowers a pair until it cannot. Returns True if a candidate has fewer than n steps."""
        while True:
            a = best.taken[p[0]].args[p[1]]
            b = best.taken[q[0]].args[q[1]]
            assert isinstance(a.spec, IntSpec)
            assert isinstance(b.spec, IntSpec)
            sa = _sign(int(a.v) - target(a.spec))
            sb = _sign(int(b.v) - target(b.spec))
            if sa == 0 or sa != sb:  # at its target, or on opposite sides
                return False
            if not lower(p, q, a, b, sa):
                return False
            if len(best.taken) < n:
                return True

    def pair_round() -> bool:
        n = len(best.taken)
        ints = [
            (s, j)
            for s, st in enumerate(best.taken)
            for j, a in enumerate(st.args)
            if isinstance(a.spec, IntSpec)
        ]
        for pi, p in enumerate(ints):
            for q in ints[pi + 1 :]:
                if pair(p, q, n):
                    return True
        return False

    def pairs() -> None:
        """Pass 3: lower two integers by the same amount. After fewer steps, start again."""
        while pair_round():
            pass

    try:
        before: Outcome | None = None
        while before is not best:
            before = best
            blocks()
            values()
            pairs()
    except _LimitReached:
        pass
    return best


def _shrink_string(
    start: str,
    current: Callable[[], str],
    put: Callable[[str], bool],
    shorter: Callable[[], bool],
) -> None:
    """First to the empty string, then without blocks of code points."""
    if start == "" or put(""):
        return
    k = len(start) // 2
    while k >= 1:
        i = 0
        while True:
            s = current()
            if i >= len(s):
                break
            if not put(s[:i] + s[i + k :]):
                i += k
            elif shorter():
                return
        k //= 2


def _shrink_number(a: Arg, put: Callable[[int], bool], shorter: Callable[[], bool]) -> None:
    """Moves an int towards its target, a choice towards position 0, on the side of the value."""
    t = target(a.spec) if isinstance(a.spec, IntSpec) else 0
    v = int(a.v)
    if v == t:
        return

    def at(d: int) -> int:
        return t + d if v > t else t - d

    if put(at(0)):
        return
    lo, hi = 0, distance(a)
    while hi - lo > 1:
        mid = lo + (hi - lo) // 2
        if put(at(mid)):
            if shorter():
                return
            hi = mid
        else:
            lo = mid
