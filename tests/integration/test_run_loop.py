"""EN-6: the run loop."""

from typing import Any

from laws import build

from lexlegis import Action, C, Gen, action, execute


def ok(self: Any, c: C) -> None:
    c.verify(True, "ok")


def test_each_run_starts_with_a_new_object_and_given() -> None:
    objects: list[Any] = []
    law = build(
        "FreshLaw",
        runs=6,
        given=objects.append,
        actions=lambda self: [action("go", {}, lambda: None)],
        check=ok,
    )
    r = execute(law, seed=1)
    assert (r.status, r.runs, len(objects)) == ("passed", 6, 6)
    assert all(objects[i] is not objects[j] for i in range(6) for j in range(i))


def test_checks_run_after_given_and_after_each_action() -> None:
    counts = {"given": 0, "action": 0, "check": 0}

    def bump(key: str) -> None:
        counts[key] += 1

    def check(self: Any, c: C) -> None:
        bump("check")
        c.verify(True, "ok")

    law = build(
        "CountLaw",
        runs=10,
        max_actions=3,
        given=lambda self: bump("given"),
        actions=lambda self: [action("go", {}, lambda: bump("action"))],
        check=check,
    )
    r = execute(law, seed=1)
    assert r.status == "passed"
    assert counts == {"given": 10, "action": 30, "check": 40}


def test_the_default_limits_are_500_runs_of_20_actions() -> None:
    per_run: list[int] = []

    def given(self: Any) -> None:
        per_run.append(0)

    def go() -> None:
        per_run[-1] += 1

    law = build("DefaultLaw", given=given, actions=lambda self: [action("go", {}, go)], check=ok)
    r = execute(law, seed=1)
    assert (r.runs, len(per_run), set(per_run)) == (500, 500, {20})


def test_a_run_ends_early_if_no_action_is_available() -> None:
    steps = {"n": 0}

    def go() -> None:
        steps["n"] += 1

    def given(self: Any) -> None:
        self.left = 2

    def go_once(self: Any) -> None:
        self.left -= 1
        go()

    law = build(
        "EarlyLaw",
        runs=5,
        given=given,
        actions=lambda self: [action("go", {}, lambda: go_once(self)).when(lambda: self.left > 0)],
        check=ok,
    )
    assert execute(law, seed=1).status == "passed"
    assert steps["n"] == 10


def test_actions_are_picked_with_equal_chance() -> None:
    seen = {"a": 0, "b": 0}

    def hit(key: str) -> None:
        seen[key] += 1

    law = build(
        "ChanceLaw",
        runs=1000,
        max_actions=1,
        actions=lambda self: [
            action("a", {}, lambda: hit("a")),
            action("b", {}, lambda: hit("b")),
        ],
        check=ok,
    )
    assert execute(law, seed=5).status == "passed"
    assert seen["a"] + seen["b"] == 1000
    assert 420 <= seen["a"] <= 580


def test_inputs_are_drawn_in_declared_order_and_passed_as_keywords() -> None:
    orders: list[list[str]] = []

    def call(**kwargs: object) -> None:
        orders.append(list(kwargs))

    def given(self: Any) -> None:
        self.start = len(orders)

    law = build(
        "OrderLaw",
        runs=3,
        max_actions=2,
        given=given,
        actions=lambda self: [
            action("go", {"b": Gen.bool(), "a": Gen.int(0, 9), "z": Gen.string()}, call)
        ],
        check=lambda self, c: c.verify(len(orders) == self.start, "stop"),
    )
    r = execute(law, seed=1)
    assert orders[0] == ["b", "a", "z"]
    assert r.steps is not None
    assert list(r.steps[0].input) == ["b", "a", "z"]


def test_the_search_stops_at_the_first_failing_run() -> None:
    givens: list[int] = []

    def given(self: Any) -> None:
        givens.append(1)
        self.did = False

    def go(self: Any) -> None:
        self.did = True

    law = build(
        "StopLaw",
        given=given,
        actions=lambda self: [action("go", {}, lambda: go(self))],
        check=lambda self, c: c.verify(not self.did, "a step ran"),
    )
    r = execute(law, seed=1)
    assert r.status == "failed"
    # The failure is found in run 1, the repeat is run 2, the one candidate (no step) is run 3.
    assert (r.runs, len(givens)) == (3, 3)


def test_a_condition_and_a_computed_choice_list_are_read_at_every_step() -> None:
    def given(self: Any) -> None:
        self.items = [1]

    def add(self: Any) -> None:
        self.items.append(len(self.items) + 1)

    seen: list[object] = []
    law = build(
        "ComputedLaw",
        runs=1,
        max_actions=6,
        given=given,
        actions=lambda self: [
            action("add", {}, lambda: add(self)),
            action("take", {"x": Gen.choice(lambda: self.items)}, lambda x: seen.append(x)),
        ],
        check=ok,
    )
    assert execute(law, seed=3).status == "passed"
    assert set(seen) <= {1, 2, 3, 4, 5, 6}
    assert seen


def test_an_empty_computed_choice_list_makes_the_action_unavailable() -> None:
    law = build(
        "EmptyChoiceLaw",
        runs=3,
        actions=lambda self: [
            action("go", {}, lambda: None),
            action("later", {"x": Gen.choice(lambda: [])}, lambda x: 1 / 0),
        ],
        check=ok,
    )
    r = execute(law, seed=1)
    assert r.status == "failed"
    assert r.reason == "vacuous"
    assert r.message == (
        "no failure was found, but the search tested too little:\n"
        "action later: never available. Check its condition and its choice functions."
    )


def test_the_law_actions_function_is_read_after_given() -> None:
    def given(self: Any) -> None:
        self.names = ["x"]

    def actions(self: Any) -> list[Action]:
        return [action(n, {}, lambda: None) for n in self.names]

    law = build("AfterGivenLaw", given=given, actions=actions, check=ok, runs=2)
    assert execute(law, seed=1).status == "passed"
