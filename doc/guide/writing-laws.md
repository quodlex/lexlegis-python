# Writing laws

This guide answers four questions that come up when a project has more than a few laws: where to put code that laws share, how to share a base, how to vary the setup, and what `check` sees first.

## Share helper code

A file or directory under `laws/` whose name starts with `_` is never read as a law file (see [the command guide](command.md)). Use such a file for helpers. The command runs from the project root, so `laws` is importable as a package. Import a helper by its full name:

```python
from laws._support import make_world
```

`import _support` does not work. The file is not on the import path under that name, and the error is a `ModuleNotFoundError`.

## Share a base between laws

The package treats each subclass of `Law` that a law file defines as a law. A base class that is still abstract (it lacks `given`, `actions` or `check`) cannot be created, so the command gives exit code 2 with a message that names the class.

Write a shared base as a plain mixin that does not subclass `Law`. List it before `Law`:

```python
class Shared:
    def given(self) -> None:
        self.rig = None

    def check(self, c: C) -> None:
        if self.rig is None:
            return  # see "What check sees first" below
        c.verify(self.rig.total >= 0, f"total is {self.rig.total}")


class FirstLaw(Shared, Law):
    def actions(self) -> list[Action]:
        ...
```

Put the mixin in a `_` file if more than one law file uses it.

## Vary the setup

`given()` takes no input, so it cannot draw a value. To search over setups, make the choice the first action. Give it `when` so it runs once, and give each other action `when` so it waits for the choice:

```python
action("configure", {"size": Gen.int(1, 3)}, self.configure).when(lambda: self.rig is None)
action("push", {"n": Gen.int(0, 5)}, self.push).when(lambda: self.rig is not None)
```

The choice is a step, so a failure report shows it, and shrinking keeps it.

## What `check` sees first

The specification runs every check after the setup and after each action. So `check` runs once on the state that `given` made, before any action. A law that builds its state in an action must let `check` return early while that state does not exist yet. A `check` that returns without calling `c.verify` verifies nothing for that step. That is allowed: the law fails as vacuous only if no run ever verified anything.

## Code that is not synchronous

Actions and checks are plain functions, and `async` actions are not supported (see [limits](limits.md)). Call async code with `asyncio.run(...)` inside the action.
