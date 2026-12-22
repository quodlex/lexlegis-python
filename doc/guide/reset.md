# Reset hooks

A law runs many times. State that lives outside the law must return to its start before each run. If it does not, one run can change the next, and a seed no longer repeats a failure.

A law has two hooks for this. Both are methods of the law. Both take no argument and are not async.

| Hook | When it runs |
| --- | --- |
| `before_run` | At the start of each run, before `given`. |
| `after_run` | At the end of each run, always. It also runs after a failed run or an error. |

Each run is: a new law object, `before_run`, `given`, the steps with their checks, `after_run`. The next run starts after `after_run` returns. The repeat run and each run of the shrinker are full runs, with both hooks. The first law object, which only reads `runs`, `max_actions` and `rejections`, is not a run and calls no hook.

## If a hook fails

A hook that raises an `Exception` or `SystemExit` stops the search at once. The law is never reported as passed. No more runs and no shrinking follow. The error names the law, the hook, the cause and the seed. If the law had already found a failure, the error also holds that failure.

If `before_run` fails, `after_run` still runs for that run. `KeyboardInterrupt` and the error types that you set to propagate are not hook failures. They pass through, and so does any other `BaseException`, such as `GeneratorExit`. If the run itself ends in one of these and `after_run` then fails, the first one is raised and the failure of `after_run` is lost.

## What a reset does not undo

A hook resets only what you write in it. The library does not undo anything else. A reset does not undo:

- HTTP requests that the law already sent.
- Jobs that went to an external queue.
- Files outside the state that the hook resets.
- Global module state, such as a cache or a counter at module level.
- Clocks and random generators.
- Rows that another process wrote.

If one of these can change the result of a law, reset it in `before_run`, replace it with a fake, or leave it out of the law.

## Example

The store here is outside the law, so it lives for the whole search. `before_run` empties it. Without that line, the second run would start with the rows of the first run, and the check would fail.

```python
from lexlegis import C, Gen, Law, action, execute


class Store:
    def __init__(self) -> None:
        self.rows: dict[int, int] = {}


store = Store()


class StoreLaw(Law):
    def before_run(self) -> None:
        store.rows.clear()

    def given(self) -> None:
        self.expected = 0

    def actions(self):
        def add(key: int) -> None:
            if key not in store.rows:
                self.expected += 1
            store.rows[key] = 1

        return [action("add", {"key": Gen.int(0, 5)}, add)]

    def check(self, c: C) -> None:
        c.verify(len(store.rows) == self.expected, "the store and the model differ")


report = execute(StoreLaw, seed=1)
```
