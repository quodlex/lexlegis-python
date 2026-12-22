"""A law that never holds."""

from lexlegis import Action, C, Law, action


class FailingLaw(Law):
    def runs(self) -> int:
        return 3

    def given(self) -> None:
        return None

    def actions(self) -> list[Action]:
        return [action("tick", {}, lambda: None)]

    def check(self, c: C) -> None:
        c.verify(False, "always broken")
