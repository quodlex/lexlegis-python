"""RR-5: the hooks reset stored state with no pytest and no application framework."""

import subprocess
import sys
import textwrap
from typing import Any

from hook_laws import with_hooks
from laws import build

from lexlegis import Gen, action, execute


class FakeStore:
    def __init__(self) -> None:
        self.rows: list[int] = []
        self.left_at_after_run: list[int] = []


def test_before_run_clears_and_after_run_records_what_was_left() -> None:
    store = FakeStore()
    seen_at_given: list[int] = []

    base = build(
        "StoreLaw",
        runs=20,
        max_actions=3,
        given=lambda self: seen_at_given.append(len(store.rows)),
        actions=lambda self: [
            action("insert", {"n": Gen.int(0, 9)}, lambda n: store.rows.append(n))
        ],
        check=lambda self, c: c.verify(len(store.rows) <= 3, "at most three rows"),
    )
    law = with_hooks(
        base,
        before=lambda self: store.rows.clear(),
        after=lambda self: store.left_at_after_run.append(len(store.rows)),
    )
    r = execute(law, seed=3)
    assert (r.status, r.runs) == ("passed", 20)
    assert seen_at_given == [0] * 20
    assert len(store.left_at_after_run) == 20
    assert all(0 <= n <= 3 for n in store.left_at_after_run)
    assert max(store.left_at_after_run) == 3


def test_a_failing_run_is_reset_for_the_repeat_and_shrinking() -> None:
    store = FakeStore()
    starts: list[int] = []

    def before(self: Any) -> None:
        store.rows.clear()

    base = build(
        "StoreFails",
        runs=50,
        max_actions=6,
        given=lambda self: starts.append(len(store.rows)),
        actions=lambda self: [
            action("insert", {"n": Gen.int(0, 9)}, lambda n: store.rows.append(n))
        ],
        check=lambda self, c: c.verify(len(store.rows) < 3, "full"),
    )
    r = execute(with_hooks(base, before=before), seed=8)
    assert (r.status, r.reason) == ("failed", "check")
    assert r.steps is not None
    assert len(r.steps) == 3
    assert starts == [0] * r.runs


def test_the_core_runs_hooks_without_importing_pytest() -> None:
    code = textwrap.dedent(
        """
        import sys
        from lexlegis import Law, action, execute

        rows = []

        class StoreLaw(Law):
            def given(self): pass
            def actions(self): return [action("insert", {}, lambda: rows.append(1))]
            def check(self, c): c.verify(len(rows) < 50, "bounded")
            def before_run(self): rows.clear()
            def after_run(self): rows.clear()

        r = execute(StoreLaw, seed=1)
        print(r.status, "pytest" in sys.modules, len(rows))
        """
    )
    done = subprocess.run(
        [sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.strip() == "passed False 0"
