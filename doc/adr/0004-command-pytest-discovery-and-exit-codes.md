# ADR: The lexlegis command, the pytest plugin and law discovery

## Status

ACCEPTED (2026-12-22)

## RACI

| Who | Role | RACI |
| --- | --- | --- |
| Project owner | Author and sole engineer | R, A |

## Context

The [specification](https://github.com/quodlex/lexlegis-spec/blob/main/doc/spec/lexlegis.md#exit-codes) fixes the exit codes and the JSON report. pytest gives neither. It returns 1 for a failed test, 2 for a collection error and 5 for no tests, and the code depends on the options in play (a file that fails to import gave 2 with an isolated configuration, and 1 when `-x` leaked in from `addopts`). It does not see duplicate law names across files.

Checks on pytest 9.2.0 also showed:

- A plugin can collect law classes from `laws/**/*.py` with its own `pytest.File` and `pytest.Item` (#1). `from_parent` does not accept `cls` (#2).
- A file that is named as an argument is also collected by the pytest module collector, so a file that fails to import is reported twice. A directory argument with `python_files` overridden avoids this. A test must prove that a law file is imported once.
- Files with the same base name load when the plugin imports them under unique module names (#3).
- `addopts` in the project's pytest configuration and the variable `PYTEST_ADDOPTS` both reach the run (#7, #8). A project can deselect every law.
- A law that calls `os._exit(0)` ends the process that runs pytest with exit 0 (#10). The specification requires exit 2 when the test process ends before the library can report.

## Decision

### Law names and discovery

- Laws are `Law` subclasses in files `laws/**/*.py` under the project root, at any depth. Files and directories whose names start with `_` or `.` are not read.
- A class is a law if it is a subclass of `Law` other than `Law` itself and its `__module__` is the module of the file. A class that the file only imports is not a law.
- The name in reports is the class name with one final `Law` removed, converted to snake case. `BalanceNeverNegativeLaw` becomes `balance_never_negative`. A name that is empty after the removal, or that holds a character other than ASCII letters, digits and `_`, is a configuration error. Two laws with the same name, in one file or two, are a configuration error.
- The plugin loads each file with `importlib` under a module name made from its path relative to the project root, and does not change `sys.path`. The project code that a law imports must be importable in the child process, for example because the project is installed in the environment.
- A file that fails to import is a configuration error, and the exit code is 2.
- A directory `laws/` with no law is exit code 2.

### Command

- `lexlegis` is a console script. Its options are `--json=<file>` and `--law=<name>`, in the form `--option=value` only. An unknown option, a repeated option, an empty value or any other argument gives exit code 2.
- The command never runs pytest in its own process. It starts a child process, `sys.executable -m pytest`, without `-O`, and reads the records that the child wrote. This is how it meets the process-death limit of the specification: a law that calls `os._exit(0)` ends a process that runs pytest with exit 0.
- The child runs with these settings, so that a project setting cannot add a file that is not a law or remove one:
  - `-c` with an empty configuration file made in a temporary directory, `--rootdir` at the project root, `-p no:cacheprovider`, `-o python_files=` set to a name that no file has, and the directory `laws/` as the only argument;
  - `PYTEST_ADDOPTS` removed from the environment, `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, and the plugin loaded with `-p lexlegis.pytest_plugin`;
- The command passes the temporary directory in `LEXLEGIS_REPORT_DIR` and the `--law` value in `LEXLEGIS_LAW`, and removes inherited copies of both. They are internal.

### Records

Each law, when its test runs, writes a record file to `LEXLEGIS_REPORT_DIR`: first `started` with the name and the file, then the final record (`passed`, `failed`, `filtered` or `did not run`) by an atomic rename. A law that `--law` does not select writes `filtered` and passes. After a hook failure, the first law to fail creates a stop file with `os.link`, and later laws record `did not run`.

### Exit code

The command exits with 2 if any of these is true. Otherwise it exits with 1 if a law failed, and with 0 if not.

- No law file exists, no record of a selected law exists, or `--law` matches no law.
- Two records have the same law name.
- A record is `started` or `did not run`.
- A record cannot be read, or names a test that pytest did not report.
- pytest reports a skipped, `xfail` or error outcome for an item under `laws/`.
- A file under `laws/` fails to load, or pytest reports an error outside a law.
- The child process ends by a signal or does not end its report, for example after `os._exit`, a crash or a timeout.
- A test failed and no failed law record explains it.
- The exit code of the child process is not 0 or 1. pytest uses 2 for an interrupted run (also a collection error, unless `--continue-on-collection-errors` is set, which a project can set in `addopts`), 3 for an internal error, 4 for a usage error and 5 for no tests.
- The `--json` path holds a file that is not a lexlegis report (the command checks before any law runs).
- The command is interrupted.

The command never passes the exit code of pytest on.

### JSON file

The command removes an earlier lexlegis report at the `--json` path before any law runs, and refuses any other file. It writes the report to a temporary file in the same directory as the target and publishes it with `os.link`, so a file that appeared in the meantime is never replaced (`FileExistsError`). The file mode is 0600. If the exit code is 2, no file is written. A file system that refuses hard links (`OSError` other than `FileExistsError`, for example FAT, some network and overlay mounts) gives exit code 2 with the message "cannot write". A test covers both errors.

### Platforms

Version 0.1 supports Linux and macOS. CI tests Linux. Windows is not supported.

## Consequences

- Plain `pytest` can run the law files, but it gives its own exit codes, does not see duplicate names, writes no JSON and does not stop other laws after a hook failure. CI must use the command. The specification allows these as documented limits ([Language limits](https://github.com/quodlex/lexlegis-spec/blob/main/doc/spec/lexlegis.md#language-limits)), and the library must document them.
- A law file that does not end in `.py`, or that sits outside `laws/`, is invisible. Approval of changes to `laws/` is the only guard.
- A plugin that the project needs for its laws (a database fixture plugin, for example) does not load, because autoload is off. A later ADR can add an explicit list.
- With autoload off, plugins such as `pytest-asyncio` and `pytest-xdist` do not load. Async actions and parallel runs are not supported in version 0.1. The guide says so.
- A law cannot use pytest fixtures. State comes from `given` and the reset hooks.
- The plugin uses pytest's collection API. Each supported pytest release needs a test.
