"""Runs two laws and prints their reports as JSON. test_hashseed starts it in children."""

import dataclasses
import json

from laws import build
from wallet_law import make_law

from lexlegis import Gen, action, execute


def mixed() -> type:
    def given(self: object) -> None:
        self.used = 0  # type: ignore[attr-defined]

    return build(
        "MixedLaw",
        given=given,
        actions=lambda self: [
            action(
                "put",
                {
                    "s": Gen.string(),
                    "k": Gen.choice(["x", "y", "z"]),
                    "b": Gen.bool(),
                    "n": Gen.int(-5, 500),
                },
                lambda s, k, b, n: setattr(self, "used", self.used + len(s) + n),
            ),
            action(
                "reset", {"k": Gen.choice(lambda: ["p", "q"])}, lambda k: setattr(self, "used", 0)
            ),
        ],
        check=lambda self, c: c.verify(self.used < 900, "too much"),
    )


reports = [execute(make_law(True), seed=1), execute(mixed(), seed=7)]
print(json.dumps([dataclasses.asdict(r) for r in reports], sort_keys=True))
