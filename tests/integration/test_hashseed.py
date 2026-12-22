"""EN-2: the same law gives the same steps under any PYTHONHASHSEED."""

import json
import os
import subprocess
import sys
from pathlib import Path

SUPPORT = Path(__file__).resolve().parents[1] / "support"
SRC = Path(__file__).resolve().parents[2] / "src"


MIXED_STEPS = [
    {"action": "put", "input": {"b": False, "k": "x", "n": 296, "s": ""}, "rejected": False},
    {
        "action": "put",
        "input": {"b": False, "k": "x", "n": 372, "s": "<QEq866D _rß7zm\t=('+8Z!Nré,l)^]"},
        "rejected": False,
    },
    {
        "action": "put",
        "input": {"b": False, "k": "x", "n": 173, "s": "qV'r!éL\ti~i>Ek_Ha4😀EQDß!&,WU"},
        "rejected": False,
    },
]


def child(hash_seed: str) -> str:
    env = {**os.environ, "PYTHONHASHSEED": hash_seed, "PYTHONPATH": str(SRC)}
    done = subprocess.run(
        [sys.executable, str(SUPPORT / "print_steps.py")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_two_hash_seeds_give_identical_steps() -> None:
    zero, one, rnd = child("0"), child("1"), child("random")
    assert zero == one == rnd
    reports = json.loads(zero)
    assert [r["status"] for r in reports] == ["failed", "failed"]
    assert reports[0]["steps"] == [
        {"action": "withdraw", "input": {"amount": 101}, "rejected": False}
    ]
    assert reports[1]["steps"] == MIXED_STEPS


def test_a_child_gives_the_same_steps_as_this_process() -> None:
    sys.path.insert(0, str(SUPPORT))
    try:
        import dataclasses

        from wallet_law import make_law

        from lexlegis import execute

        here = dataclasses.asdict(execute(make_law(True), seed=1))
    finally:
        sys.path.remove(str(SUPPORT))
    assert json.loads(child("2"))[0] == here
