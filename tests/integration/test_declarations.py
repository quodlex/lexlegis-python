"""EN-5: the declarations of a law must be the same in every run."""

from collections.abc import Callable

import pytest

from lexlegis.errors import ConfigurationError
from lexlegis.gen import Gen, Spec
from lexlegis.law import Action, action
from lexlegis.validate import check_actions, check_same, declarations

PREFIX = "lexlegis: configuration error: actions(): "
WHY = (
    " The declarations must be the same in every run."
    " A value that changes belongs in Gen.choice(a function)"
)


def noop(**_: object) -> None:
    return None


Make = Callable[[int], list[Action]]


def runs(make: Make, n: int = 3) -> None:
    """Reads the declarations n times, as the engine does at the start of each run."""
    first = declarations(check_actions(make(0)))
    for i in range(1, n):
        check_same(first, declarations(check_actions(make(i))))


def one(inputs: dict[str, Spec], name: str = "a") -> list[Action]:
    return [action(name, inputs, noop)]


def test_the_same_declarations_pass() -> None:
    runs(lambda i: one({"n": Gen.int(0, 5), "s": Gen.string(), "c": Gen.choice([1, 2])}))


def test_a_choice_list_may_change_its_content() -> None:
    runs(lambda i: one({"c": Gen.choice([i, i + 1, i + 2])}))
    runs(lambda i: one({"c": Gen.choice(lambda: [i])}))


def test_an_action_name_that_changes() -> None:
    with pytest.raises(ConfigurationError) as info:
        runs(lambda i: one({}, name=f"a{i}"))
    assert str(info.value) == PREFIX + "the actions were [a0] in the first run, now [a1]." + WHY


def test_an_action_that_appears_in_a_later_run() -> None:
    with pytest.raises(ConfigurationError) as info:
        runs(lambda i: one({}) + ([action("b", {}, noop)] if i == 1 else []))
    assert str(info.value) == PREFIX + "the actions were [a] in the first run, now [a, b]." + WHY


def test_an_input_name_that_changes() -> None:
    with pytest.raises(ConfigurationError) as info:
        runs(lambda i: one({"x" if i == 0 else "y": Gen.bool()}))
    assert str(info.value) == (
        PREFIX + "action a was a(x: bool) in the first run, now a(y: bool)." + WHY
    )


def test_an_input_type_that_changes() -> None:
    with pytest.raises(ConfigurationError) as info:
        runs(lambda i: one({"x": Gen.bool() if i == 0 else Gen.string()}))
    assert str(info.value) == (
        PREFIX + "action a was a(x: bool) in the first run, now a(x: string)." + WHY
    )


def test_an_input_range_that_changes() -> None:
    with pytest.raises(ConfigurationError) as info:
        runs(lambda i: one({"x": Gen.int(0, 10 + i)}))
    assert str(info.value) == (
        PREFIX + "action a was a(x: int(0, 10)) in the first run, now a(x: int(0, 11))." + WHY
    )


def test_an_input_that_is_added() -> None:
    with pytest.raises(ConfigurationError) as info:
        runs(lambda i: one({"x": Gen.bool(), **({"y": Gen.bool()} if i else {})}))
    assert str(info.value) == (
        PREFIX + "action a was a(x: bool) in the first run, now a(x: bool, y: bool)." + WHY
    )


def test_a_fixed_list_length_that_changes() -> None:
    with pytest.raises(ConfigurationError) as info:
        runs(lambda i: one({"c": Gen.choice([1] * (2 + i))}))
    assert str(info.value) == (
        PREFIX
        + "action a was a(c: choice of 2 fixed values) in the first run,"
        + " now a(c: choice of 3 fixed values)."
        + WHY
    )


def test_a_fixed_list_that_becomes_a_function() -> None:
    with pytest.raises(ConfigurationError, match="choice of a computed list"):
        runs(lambda i: one({"c": Gen.choice([1]) if i == 0 else Gen.choice(lambda: [1])}))


def test_a_condition_that_appears() -> None:
    def make(i: int) -> list[Action]:
        a = action("a", {}, noop)
        return [a.when(lambda: True)] if i else [a]

    with pytest.raises(ConfigurationError) as info:
        runs(make)
    assert str(info.value) == PREFIX + "action a was a() in the first run, now a().when(...)." + WHY


def test_a_changed_declaration_in_a_later_run_is_found() -> None:
    with pytest.raises(ConfigurationError, match="int\\(0, 12\\)"):
        runs(lambda i: one({"x": Gen.int(0, 10 if i < 2 else 12)}), n=4)


def _law(make: Make, name: str = "ShiftLaw") -> type:
    from laws import build

    calls = [0]

    def actions(self: object) -> list[Action]:
        calls[0] += 1
        return make(calls[0] - 1)

    return build(name, actions=actions, check=lambda self, c: c.verify(True, "ok"))


def _run(make: Make) -> object:
    from lexlegis import execute

    return execute(_law(make), seed=1)


def test_execute_rejects_an_action_name_that_changes() -> None:
    with pytest.raises(ConfigurationError) as info:
        _run(lambda i: one({}, name=f"a{i}"))
    assert str(info.value) == (
        "lexlegis: configuration error: law shift, actions(): "
        "the actions were [a0] in the first run, now [a1]." + WHY
    )


def test_execute_rejects_an_input_name_that_changes() -> None:
    with pytest.raises(
        ConfigurationError, match=r"a\(x: bool\) in the first run, now a\(y: bool\)"
    ):
        _run(lambda i: one({"x" if i == 0 else "y": Gen.bool()}))


def test_execute_rejects_an_input_range_that_changes() -> None:
    with pytest.raises(ConfigurationError, match=r"int\(0, 10\).*now a\(x: int\(0, 11\)\)"):
        _run(lambda i: one({"x": Gen.int(0, 10 + i)}))


def test_execute_rejects_a_fixed_list_length_that_changes() -> None:
    with pytest.raises(ConfigurationError, match=r"choice of 2 fixed values.*choice of 3 fixed"):
        _run(lambda i: one({"c": Gen.choice([1] * (2 + i))}))


def test_execute_accepts_a_choice_list_whose_content_changes() -> None:
    assert _run(lambda i: one({"c": Gen.choice([i, i + 1])})).status == "passed"  # type: ignore[attr-defined]
