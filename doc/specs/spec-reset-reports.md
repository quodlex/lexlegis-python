# Reset hooks and reports PRD (phase 2)

Status: Draft · Owner: project owner · Last updated: 2026-12-22

Rules read: [architecture](../rules/architecture.md), [testing](../rules/testing.md). Decisions: [ADR 0001](../adr/0001-public-api-package-and-build.md) to [ADR 0004](../adr/0004-command-pytest-discovery-and-exit-codes.md). Builds on the [engine PRD](spec-engine.md).

Prefix: `RR`

## Problem and goal

A law runs many times. State that the application keeps outside the law, for example rows in a database, must return to its start for every run, or a seed stops reproducing a failure. The developer also needs to read a failure, and a program (the command in phase 3) needs the same failure as JSON.

Goal: the two reset hooks work as the [specification](https://github.com/quodlex/lexlegis-spec/blob/main/doc/spec/lexlegis.md#reset) says, a hook failure is never a passed law, and `Report` values render as the text report and the JSON document of the specification. This phase writes no file and starts no process. Files, records and exit codes are phase 3.

Success criteria:

- The behavior cases "Hooks" and "Failed hook" pass in process.
- A broken hook never gives `status` `passed`.
- The JSON document equals the specification example in shape, for a passed law, a failed law and a vacuous law.
- No report text can carry a raw control character or a bidirectional override into a terminal.

## Scope

| Topic | In or out |
| --- | --- |
| `before_run` and `after_run` calls, order, pairing, repeat and shrinking runs (RR-1, RR-2) | In |
| Hook failure, the stop, and the failure that is kept (RR-3, RR-4) | In |
| Hooks without a framework (RR-5) | In |
| Encoding of input values for reports (RR-6) | In |
| Text report (RR-7) and JSON document (RR-8) | In |
| Guide pages: what a reset does not undo, what a report can hold (RR-9) | In |
| Files, `--json`, records, stop file, exit codes, `lexlegis` command, pytest plugin | Out (phase 3) |
| Database or framework reset adapters | Out |

Out of scope everywhere: async hooks, a hook argument, a retry or a time limit for a hook, hook registration, hooks around one action.

## Internal API

No name is added to `lexlegis.__all__`, because only the pytest plugin and the command use these. They live in internal modules.

- `lexlegis.errors.HookFailure(Exception)`: `law` (law name), `hook` (`"before_run"` or `"after_run"`), `cause_text` (the `describe_thrown` text), `seed`, `earlier` (the `Report` of a failure found before the hook failed, or `None`).
- `lexlegis.encode.encode_value(value) -> JsonValue` (RR-6).
- `lexlegis.render.render_text(report) -> str` and `render_json(reports) -> str` (RR-7, RR-8).
- `execute` raises `HookFailure` and never returns a `Report` after a hook failure.

## User stories

**RR-1 Order and count.** Given a law with both hooks, when it runs, then each run is: new law object, `before_run`, `given`, steps with checks, `after_run`. The next run starts only after `after_run` returned. The repeat run and every shrinking candidate run are also full runs with both hooks. A law with counting hooks passes, and both counts are equal and not less than `runs` in the report. The first law object (the probe that reads `runs`, `max_actions` and `rejections`) is not a run: it calls no hook.

**RR-2 After a failure.** Given a run that fails, or `before_run`, `given`, an action, a condition, a choice function or a check that raises, then `after_run` is still called, once, for that run. Given a `propagate` type raised anywhere in the run, then `after_run` is called, and then the exception propagates. Given `before_run` raised, then `given` and the actions do not run.

**RR-3 Hook failure.** Given `before_run` or `after_run` raises any `Exception` (including `AssertionError`, `SystemExit` and a `ConfigurationError`), then `execute` raises `HookFailure` with the hook name and the thrown text, in all of search, repeat and shrinking. The law is never reported as passed, and `execute` stops at once: no more runs, no shrinking. If `before_run` fails, `after_run` of that run is still called (RR-2). If `after_run` fails too, `HookFailure` names the hook that failed first and the message adds the second failure. `KeyboardInterrupt` and `propagate` types are not hook failures: they propagate.

**RR-4 Kept failure.** Given a run failed with a reason, message and steps, and a hook fails later (in the same run's `after_run`, or in the repeat or a shrinking run), then `HookFailure.earlier` holds the `Report` of the original, unshrunk failure with its seed and run count. Given the hook fails before any law failure, `earlier` is `None`. The text of `HookFailure` names the law, the hook, the cause, the seed and, if `earlier` exists, that a failure was found.

**RR-5 No framework.** Given a law that uses only the two hooks, then the core resets stored state with no pytest and no application framework. A test uses a hand-written fake store with `before_run` clearing it and `after_run` recording what was left.

**RR-6 Encode values.** Given the input values of a step, `encode_value` returns a JSON-safe value:
- `bool`, `int`, `str` and `None` as they are. An `int` of any size stays an `int`. A `str` is kept whole. A lone surrogate code point is escaped as text.
- `float`: finite values as they are, `nan` and infinities as the strings `"nan"`, `"inf"` and `"-inf"`.
- `list` and `tuple` as a list, at most 100 entries, then the string `"[<n> more]"` with the count of the rest. `dict` as an object with `str` keys, at most 100 entries, then the key `"[more]"` with `"[<n> more]"`. A key that is not a `str` is its encoded form as text. `set` and `frozenset` as a list sorted by the JSON text of the encoded entries (never in iteration order).
- Depth above 10 gives the string `"<depth>"`. A value that contains itself gives `"<cycle>"` at the repeat. The same part twice (not a cycle) is encoded each time, but the total number of encoded nodes is at most 10 000, then `"<truncated>"`.
- Any other object is `repr(value)` cut at 200 characters, then the text `…`. If `repr` raises, the value is `"<unprintable ClassName>"`. If `ClassName` cannot be read, `"<unprintable>"`.
- Encoding never raises, never calls a method of the value that has side effects beyond `repr`, `__iter__`-free for sets, and gives the same result for the same value in every process (so `PYTHONHASHSEED` has no effect).

**RR-7 Text report.** Given one or more reports, `render_text` gives one block per law, in order of name:

```
FAILED balance_never_negative (check)
  balance is -1
  seed 48213, 17 runs
  steps:
    1. withdraw amount=101
    2. deposit amount=-3 (rejected)
  replay: LEXLEGIS_SEED=48213 lexlegis --law=balance_never_negative
PASSED wallet_ok (500 runs, seed 7)
```

`FAILED` and `PASSED` are the status. A failed law shows reason, message, seed, runs and steps (`steps:` only if there are steps), and the replay line. A step shows the action name and each input as `name=<JSON text of the encoded value>`. Every piece of text that comes from the law, the application or the input values (law name, message, action names, input names and values) goes through `escape_text`: a character of Unicode category `Cc`, `Cf`, `Cs`, `Zl` or `Zp`, and `\x7f`, becomes `\xNN`, `\uNNNN` or `\UNNNNNNNN` in lower-case hex, and a backslash that precedes nothing special stays as it is. `\n` inside a message becomes the two characters `\` and `n`, so a message never breaks a line. The report must also be safe when `message` is very long: it is cut at 2000 characters, then `…`.

**RR-8 JSON document.** Given a list of reports, `render_json` returns the text of the document in the specification: `{"spec": "0.1", "laws": [...]}`, with `laws` in order of name, each with `name`, `status`, `seed`, `runs`, and for a failed law `reason`, `message`, `steps` (a list of `{action, input, rejected}`, `input` an object from input name to encoded value, `{}` for an action with no input, `[]` for a vacuous law). A passed law has no `reason`, `message` or `steps` key. `seed` is always a JSON integer, also above 2^53. The text is valid JSON for every report (`json.loads` round trip), uses `ensure_ascii=False` with no raw control characters and no lone surrogate, ends with one newline, and is the same bytes for the same reports in every process. A duplicate law name in the list is an internal error (phase 3 reports it as exit 2).

**RR-9 Guides.** The guide `doc/guide/reset.md` lists what the hooks do and what a reset does not undo: sent HTTP requests, jobs on external queues, files outside the state that the hook resets, global module state, clocks and random generators, and rows that another process wrote. It gives one worked example with a fake store. The guide `doc/guide/report.md` says that a report can hold secrets or personal data, because step inputs and messages come from the law and the application, and shows both formats. Each guide is in the documentation index. A test fails if a guide loses the words `does not undo` (reset) or `secrets` (report).

## Test scenarios

- Behavior cases "Hooks" and "Failed hook" in process (RR-1, RR-3).
- A hook that raises in each phase (search, repeat, a shrinking candidate), for each hook.
- A property test with Hypothesis: `encode_value` of arbitrary nested values is JSON-safe, deterministic, bounded, and never raises. A test with hostile objects: raising `__repr__`, huge `repr`, self-containing lists, a mapping with a raising `__iter__`.
- A property test: `render_text` has no character of a category named in RR-7 other than the line feed that separates lines.
- A JSON test for the three law kinds, a seed above 2^53, and the specification example.
- Determinism: the text and JSON of one execution are the same bytes in child processes with `PYTHONHASHSEED` 0 and 1.

## Assumptions pending validation

- The 100 entries, depth 10, 10 000 nodes, 200 and 2000 character limits are design choices that follow the TypeScript library's list limit of 100. No measurement supports them.
- The text format is ours. The specification only requires the same laws and values and how to replay.
