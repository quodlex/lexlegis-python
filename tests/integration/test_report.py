"""EN-12: the report value."""

from dataclasses import fields

from laws import build
from wallet_law import make_law

from lexlegis import Gen, Report, Step, action, execute


def test_a_passed_law_has_no_reason_message_or_steps() -> None:
    r = execute(make_law(False), seed=7)
    assert r == Report("balance_never_negative", "passed", 7, 500, None, None, None)
    assert isinstance(r, Report)


def test_a_failed_law_has_reason_message_and_steps() -> None:
    r = execute(make_law(True), seed=1)
    assert [f.name for f in fields(r)] == [
        "name",
        "status",
        "seed",
        "runs",
        "reason",
        "message",
        "steps",
    ]
    assert (r.name, r.status, r.seed, r.reason, r.message) == (
        "balance_never_negative",
        "failed",
        1,
        "check",
        "balance is -1",
    )
    assert r.steps == [Step("withdraw", {"amount": 101}, False)]
    assert all(isinstance(s, Step) for s in r.steps)


def test_an_action_without_input_has_an_empty_input() -> None:
    law = build(
        "NoInputLaw",
        given=lambda self: setattr(self, "n", 0),
        actions=lambda self: [action("go", {}, lambda: setattr(self, "n", 1))],
        check=lambda self, c: c.verify(self.n == 0, "moved"),
    )
    r = execute(law, seed=1)
    assert r.steps == [Step("go", {}, False)]


def test_a_vacuous_law_has_empty_steps() -> None:
    law = build(
        "VacuousLaw", actions=lambda self: [action("go", {}, lambda: None)], check=lambda s, c: None
    )
    r = execute(law, seed=1)
    assert (r.status, r.reason, r.steps) == ("failed", "vacuous", [])
    assert r.runs == 500


def test_the_seed_is_in_the_report_and_a_given_seed_wins_over_the_environment() -> None:
    from lexlegis.execute import execute_with

    law = make_law(False)
    assert execute_with({"LEXLEGIS_SEED": "7"}, law, None, ()).seed == 7
    assert execute_with({"LEXLEGIS_SEED": "7"}, law, 9, ()).seed == 9
    fresh = execute_with({}, law, None, ()).seed
    assert 0 <= fresh <= 9223372036854775807


def test_a_choice_input_is_the_entry_and_shrinks_to_the_first() -> None:
    law = build(
        "ChoiceReportLaw",
        given=lambda self: setattr(self, "hit", False),
        actions=lambda self: [
            action("pick", {"x": Gen.choice(["a", "b", "c"])}, lambda x: setattr(self, "hit", True))
        ],
        check=lambda self, c: c.verify(not self.hit, "hit"),
    )
    assert execute(law, seed=4).steps == [Step("pick", {"x": "a"}, False)]


def test_the_seed_must_be_a_valid_seed() -> None:
    import pytest

    from lexlegis.errors import ConfigurationError

    for bad in (-1, 2**63, True, "1"):
        with pytest.raises(
            ConfigurationError, match="seed must be an int from 0 to 9223372036854775807"
        ):
            execute(make_law(False), seed=bad)  # type: ignore[arg-type]
    with pytest.raises(ConfigurationError, match="execute needs a subclass of Law"):
        execute(int)  # type: ignore[arg-type]


def test_an_action_that_changes_its_input_does_not_change_the_report() -> None:
    def pick(x: list[int]) -> None:
        x.append(9)
        pick_law_state["n"] = 1

    pick_law_state = {"n": 0}
    law = build(
        "MutatingLaw",
        given=lambda self: pick_law_state.update(n=0),
        actions=lambda self: [action("a", {"x": Gen.choice([[1]])}, pick)],
        check=lambda self, c: c.verify(pick_law_state["n"] == 0, "bad"),
    )
    assert execute(law, seed=1).steps == [Step("a", {"x": [1]}, False)]
