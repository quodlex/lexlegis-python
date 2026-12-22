# ADR: Language limits of the Python library

## Status

ACCEPTED (2026-12-22)

## RACI

| Who | Role | RACI |
| --- | --- | --- |
| Project owner | Author and sole engineer | R, A |

## Context

The [specification](https://github.com/quodlex/lexlegis-spec/blob/main/doc/spec/lexlegis.md#language-limits) lists nine cases in which a library may differ, if it documents each case and its effect on the exit code. Each case was checked against this package, and [the limits guide](../guide/limits.md) records the result.

## Decision

The package differs from the specification only in these cases. Each is in [the limits guide](../guide/limits.md).

- **Plain pytest.** `pytest laws/` runs the laws through the plugin, but gives pytest's own exit codes, does not see duplicate names, writes no JSON and does not stop other laws after a failed hook. It also cannot see a law that pytest skips or deselects. CI must use `lexlegis`.
- **The command does not start.** A missing `lexlegis` script, a failed install or a wrong environment means no library code runs. The shell or the installer reports the error. The package cannot change that.
- **A kill from outside.** If something kills the command itself, the exit code is the one of the killer.
- **Project code that fakes the run.** The command checks its records against the report of pytest. Tests cover a skip, a deselect, `xfail`, a forced exit status, a removed record and a record that turns a failure into a pass. A project that fakes both the records and the report is not defended against.

The package does not differ in the other cases: a child process that ends early, a skipped law, a hook error, and output that looks like the end of a run all give exit code 2 through the command.

## Consequences

- No difference exists that the guide does not name.
- A case that is not in this list is a defect, not a limit.
