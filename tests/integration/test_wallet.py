"""The wallet case (doc/conformance/wallet.md) through `execute`, with golden steps."""

import pytest
from wallet_law import InvalidAmount, Wallet, make_law

from lexlegis import Report, Step, execute

SEEDS = [1, 2, 3, 42, 9223372036854775807]


def replay_balance(steps: list[Step]) -> int:
    wallet = Wallet(buggy=True)
    for s in steps:
        try:
            getattr(wallet, s.action)(**s.input)
        except InvalidAmount:
            assert s.rejected
        else:
            assert not s.rejected
    return wallet.balance


def test_the_buggy_wallet_fails_with_reason_check() -> None:
    r = execute(make_law(True), seed=1)
    assert (r.name, r.status, r.reason, r.message) == (
        "balance_never_negative",
        "failed",
        "check",
        "balance is -1",
    )


@pytest.mark.parametrize("seed", SEEDS)
def test_the_last_step_is_a_withdraw_that_leaves_minus_one(seed: int) -> None:
    r = execute(make_law(True), seed=seed)
    assert r.steps is not None
    assert r.steps[-1].action == "withdraw"
    assert not r.steps[-1].rejected
    assert replay_balance(r.steps) == -1


@pytest.mark.parametrize("seed", SEEDS)
def test_the_shrunk_sequence_has_at_most_three_steps(seed: int) -> None:
    r = execute(make_law(True), seed=seed)
    assert r.seed == seed
    assert r.steps is not None
    assert 1 <= len(r.steps) <= 3


@pytest.mark.parametrize("seed", SEEDS)
def test_the_same_seed_gives_the_same_report(seed: int) -> None:
    assert execute(make_law(True), seed=seed) == execute(make_law(True), seed=seed)


@pytest.mark.parametrize("seed", SEEDS)
def test_without_the_bug_the_law_passes(seed: int) -> None:
    r = execute(make_law(False), seed=seed)
    assert r == Report("balance_never_negative", "passed", seed, 500)


def test_golden_steps_for_seed_1() -> None:
    # A change to this test changes what a seed gives: it needs a release note (ADR 0002).
    r = execute(make_law(True), seed=1)
    assert r.runs == 225
    assert r.steps == [Step("withdraw", {"amount": 101}, False)]


def test_golden_steps_for_seed_9223372036854775807() -> None:
    r = execute(make_law(True), seed=9223372036854775807)
    assert r.runs == 131
    assert r.steps == [
        Step("withdraw", {"amount": 62}, False),
        Step("withdraw", {"amount": 23}, False),
        Step("withdraw", {"amount": 16}, False),
    ]


@pytest.mark.parametrize(("seed", "amounts"), [(2, [22, 79]), (3, [101]), (42, [101])])
def test_golden_steps_for_other_seeds(seed: int, amounts: list[int]) -> None:
    r = execute(make_law(True), seed=seed)
    assert r.steps == [Step("withdraw", {"amount": a}, False) for a in amounts]
