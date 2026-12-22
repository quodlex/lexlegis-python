# Command and pytest plugin PRD (phase 3)

Status: Draft · Owner: project owner · Last updated: 2026-12-22

Rules read: [architecture](../rules/architecture.md), [testing](../rules/testing.md). Decisions: [ADR 0001](../adr/0001-public-api-package-and-build.md) to [ADR 0004](../adr/0004-command-pytest-discovery-and-exit-codes.md). Builds on the [engine PRD](spec-engine.md) and the [reset and reports PRD](spec-reset-reports.md).

Prefix: `CM`

## Problem and goal

pytest gives neither the exit codes nor the JSON file of the [specification](https://github.com/quodlex/lexlegis-spec/blob/main/doc/spec/lexlegis.md#command). A build must never be green because a law did not run. The `lexlegis` command runs the laws in a child process, reads what the pytest plugin recorded, and decides the exit code itself.

Goal: `lexlegis` follows the specification for options, exit codes, the JSON file and the text report. The wallet case and all 14 behavior cases run through the command and pass.

Success criteria:

- Each behavior case in [`conformance/behavior.md`](https://github.com/quodlex/lexlegis-spec/blob/main/doc/conformance/behavior.md) is an integration test through the real command, with the exit code and file effects the case states.
- A law that ends the process (`os._exit(0)`) gives exit code 2.
- A setting of the project's pytest configuration or environment cannot add a file that is not a law or remove a law.
- The command never gives exit code 0 when a law did not run.

## Scope

| Topic | In or out |
| --- | --- |
| Law discovery and names across files (CM-1) | In |
| Command line (CM-2) | In |
| The child process and its isolation (CM-3) | In |
| Records and the plugin (CM-4, CM-5) | In |
| Exit codes (CM-6) | In |
| JSON file and the text output (CM-7, CM-8) | In |
| Signals (CM-9) | In |
| Plain `pytest` use, the `pytest11` entry point (CM-10) | In |
| Conformance cases through the command (CM-11) | In |
| Guides: command, documented limits (CM-12) | In |
| Law protection files (`CODEOWNERS`, CI example), release, packaging checks, mutation run | Out (phases 4 and 5) |
| `--runner`, other test runners, Windows, `pytest-xdist`, async actions, law fixtures | Out |

## Internal API and files

`lexlegis.__all__` does not change. New modules:

- `lexlegis.pytest_plugin`: the plugin. `lexlegis.reportdir`: the record protocol (read, write, atomic rename, stop file). `lexlegis.cli.main`: `main()` only calls `run_command(argv, env, stdout, stderr, cwd) -> int`. `lexlegis.cli.command`: `run_command`. Both take their dependencies as arguments, so a unit test needs no process.
- `pyproject.toml`: console script `lexlegis = "lexlegis.cli.main:main"`, and the entry point `[project.entry-points.pytest11] "lexlegis.pytest_plugin" = "lexlegis.pytest_plugin"` ([ADR 0005](../adr/0005-plugin-entry-point-name.md)).

## Records

The command makes a temporary directory with mode 0700 and passes it in `LEXLEGIS_REPORT_DIR`. It passes `--law` in `LEXLEGIS_LAW`. It removes inherited copies of both. These two variables are internal.

A record is a file `<random>.json` in that directory, JSON object `{"v": 1, "state": ..., "name": ..., "file": ...}` with, depending on the state, `"cause"` (text), `"report"` (name, status, reason, message, seed, runs, steps with encoded inputs) and `"earlier"` (a report). The plugin replaces a record only by writing a temporary file in the same directory and `os.replace`. States:

| State | Written | Meaning |
| --- | --- | --- |
| `found` | at collection, for each law class | The law exists |
| `started` | when the law's test begins | The law began and did not finish |
| `passed`, `failed` | at the end | With the report |
| `filtered` | at the start, for a law that `LEXLEGIS_LAW` does not select | The law passes and does not run |
| `did not run` | at the end | A configuration error, a hook failure (with `cause`, and `earlier` if a failure was found) or a stop after a hook failure |
| `collection error` | at collection | A law file failed to load (with `cause`) |

The command reads only the files of its own directory. A record that cannot be read or has another `v` is exit code 2.

## User stories

**CM-1 Discovery and names.** Given a project root with `laws/`, then every file `*.py` under `laws/` at any depth is a law file, except files and directories whose name starts with `_` or `.`. A directory named `build`, `dist`, `node_modules`, `venv` or `*.egg` under `laws/` is searched too. A link to a directory is followed, a loop is read once, and a broken link whose name ends in `.py` is exit code 2 with its name. A class is a law if it is a subclass of `Law`, is not `Law`, and its `__module__` is the module of the file. Each file is imported once, under a module name made from its path relative to the project root, and `sys.path` is not changed by the plugin. The name of a law is as in [ADR 0004](../adr/0004-command-pytest-discovery-and-exit-codes.md). Two laws with one name are a configuration error and exit code 2 whatever their files. No `laws/` directory, or no law, is exit code 2. A file that fails to import is a `collection error` record and exit code 2.

**CM-2 Command line.** Given `lexlegis [--json=<file>] [--law=<name>]`, then only the form `--option=value` is valid. An unknown option, a repeated option, an empty value, `--help`, `-h`, and any argument that is not an option give exit code 2 and a short usage text on standard error. A `--law` value that is not a valid law name, or that no law has, is exit code 2. The command runs from the current directory, which is the project root.

**CM-3 The child process.** Given a valid command line, then the command starts one child, `sys.executable -m pytest`, and waits. The child has: the current directory as working directory and `rootdir`; `-c` with an empty configuration file made in the temporary directory; `-p no:cacheprovider`; `-p lexlegis.pytest_plugin`; `-o python_files=<a name that no file has>`; `-o norecursedirs=` empty (so that `build` or `dist` under `laws/` is searched); `-o addopts=` empty; the directory `laws/` as the only argument; and no `-O`. The environment has `PYTEST_ADDOPTS`, `PYTEST_PLUGINS`, `PYTHONOPTIMIZE`, `LEXLEGIS_REPORT_DIR` and `LEXLEGIS_LAW` removed (and set again where the command sets them), and `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`. `LEXLEGIS_SEED` is passed on. The code of the project is importable because `python -m pytest` puts the current directory on `sys.path`. The command passes standard input from `/dev/null`.

**CM-4 Plugin: collection.** Given the child, then the plugin collects only files under `<rootdir>/laws/`. For each law it adds one test item named by the law name and writes a `found` record. If two laws have one name, the plugin writes a record that names both files and the command exits with 2. A law file that fails to import gives a `collection error` record, once.

**CM-5 Plugin: running a law.** Given a law item, when it runs, then the plugin: writes `started`; if `LEXLEGIS_LAW` is set and differs from the name, writes `filtered` and passes; if the stop file exists, writes `did not run` naming the law that stopped the run, and fails the item; otherwise calls `execute(law_class, propagate=(pytest.exit.Exception,))` (seed from `LEXLEGIS_SEED` or new) and writes `passed` or `failed` with the report. A failed law fails the item with the text report as its message. A `ConfigurationError` writes `did not run` with its message and fails the item. A `HookFailure` writes `did not run` with the cause and `earlier`, creates the stop file with `os.link` (the first writer wins), and fails the item. Every law runs one at a time, in order of name. Without `LEXLEGIS_REPORT_DIR` the plugin writes nothing and the item behaves as an ordinary test.

**CM-6 Exit code.** Given the child ended and the records, then the command exits with 2 if any of these is true, with 1 if not and a law `failed`, and with 0 otherwise:
- No law file or no law exists, no record of a selected law exists, or `--law` matches no law.
- Two records have one law name.
- A record is `found`, `started`, `did not run` or `collection error`.
- A record cannot be read, or its test was not reported.
- pytest reports a skipped, `xfail`, error or deselected outcome for an item under `laws/`, or an error outside a law.
- The child exit code is not 0 or 1. The child ended by a signal, or did not end.
- The child exit code is 1 and no `failed` record explains it, or it is 0 and a record is `failed`.
- The `--json` path holds a file that is not a lexlegis report (CM-7).
- The command was interrupted (CM-9).
The command never passes the exit code of pytest on. If one law failed and another did not run, the exit code is 2, and the text output keeps the failure and its seed.

**CM-7 JSON file.** Given `--json=<file>`, then before any law runs the command: removes a regular file at the path if it is a lexlegis report (valid JSON object with `spec` and `laws`); keeps any other file, a directory and a link, runs no law and exits with 2; creates no directory. At the end, only for exit code 0 or 1, it writes the document from `render_json` (laws in order of name, only the laws that ran) to a temporary file in the same directory with mode 0600 and publishes it with `os.link`, then removes the temporary file. If the path is taken by then (`FileExistsError`) or the file system refuses the link (`OSError`), the file stays, no report is written, and the exit code is 2 with "cannot write". With exit code 2 no file is written and no temporary file stays.

**CM-8 Text output.** Given the records, then the command writes `render_text` of the reports of all laws that finished (also when the exit code is 2) to standard output, in order of name. For each law that did not run, and for each cause of exit code 2, it writes one line to standard error that names the law or the cause. All text from laws, the application or the child (names, messages, causes, file paths) goes through `escape_text`, and a text cut at 2000 characters ends in `…`. The text for a `HookFailure` names the law, the hook, the cause and the seed. A failed law shows its replay line `LEXLEGIS_SEED=<seed> lexlegis --law=<name>`. The output of the child itself (standard output and error of the laws and of pytest) is passed on without change, before the report.

**CM-9 Signals.** Given the command receives SIGINT or SIGTERM, then it ends the child (SIGTERM, then SIGKILL after 5 seconds), removes the temporary directory, writes no JSON file and exits with 2. A second signal ends the command at once with exit code 2 and no report. A repeat within 500 milliseconds counts as the first signal.

**CM-10 Plain pytest.** Given `pytest laws/` run by the developer, then the plugin (through the `pytest11` entry point) collects the laws under `<rootdir>/laws/` and a failing law fails its test, with no records, no JSON and pytest's own exit codes. A directory named `laws` elsewhere in a project (not at the root of pytest's `rootdir`) is not collected. The guide says that CI must use the command.

**CM-11 Conformance.** Given the [wallet case](https://github.com/quodlex/lexlegis-spec/blob/main/doc/conformance/wallet.md) and each of the 14 [behavior cases](https://github.com/quodlex/lexlegis-spec/blob/main/doc/conformance/behavior.md), then there is one integration test per case that creates a throwaway project in a temporary directory, runs the real `lexlegis` command in a child process, and asserts the exit code, the presence or absence of the JSON file, and the key fields of the JSON and text report. The "Hooks" case checks the counts through a file that the hooks write. The wallet test also runs with the bug removed (exit 0), and replays the failure with the reported seed in `LEXLEGIS_SEED` and compares the steps.

**CM-12 Guides.** Given the documentation, then `doc/guide/command.md` gives install, options, exit codes, the JSON file, the text report, the replay line, the layout of `laws/`, and how the project's code must be importable. `doc/guide/limits.md` lists each documented language limit with its effect on the exit code: plain `pytest` use; a crash or `os._exit` in the child (exit 2); a law that the child never starts; skipped, deselected and `xfail` laws (exit 2); a hook that ends the process; a timeout or kill from outside (exit code of the killer, not controllable); no support for async actions, `pytest-asyncio`, `pytest-xdist`, other plugins and fixtures; `python -O`; `pytest.fail()` in a law (exit 2, because there is no failed record); and the reset limits. Each is in the documentation index. A test fails if a guide loses the words `exit code 2` (limits) or `--json` (command).

## Test scenarios

- The 14 behavior cases and the wallet case through the command (CM-11).
- Process death: `os._exit(0)`, `os.kill(os.getpid(), SIGKILL)`, an infinite loop with an external kill by the test, a law that calls `sys.exit(0)` at import time.
- Project settings: `pytest.ini`, `pyproject.toml`, `tox.ini` and `conftest.py` in the project root with `addopts = -x -k nomatch`, `-p no:...`, `testpaths`, `python_files = *.py`, `norecursedirs = laws`; `PYTEST_ADDOPTS`, `PYTEST_PLUGINS=nonexistent`, `PYTHONOPTIMIZE=2`, a third-party plugin that reseeds `random` (`pytest-randomly` style, a fake). None of them changes which laws run or the exit code.
- Discovery: the files and directories of CM-1, a link loop, a broken `.py` link, a same-named file in two directories, two laws with one name in two files, a law class imported into another file, a file with an import error, a `__init__.py`, a file starting with `_`.
- Records: a record with an unknown `v`, a truncated file, an extra file in the directory, a record directory with foreign records (the command reads only its own).
- JSON file: a path that is a report, a non-report file, a directory, a symlink, a path in a missing directory, a file that appears during the run, a file system that refuses `os.link` (a fake), exit code 2 leaves no file and no temporary file, mode 0600.
- Escaping: a law name or message that holds ESC, U+202E and a newline appears escaped on standard output and standard error.
- Signals: SIGINT and SIGTERM during a long law; a second signal; the child is gone afterwards.
- Plain pytest: `pytest laws/` with the entry point, in an installed package (an editable install in the test virtual environment).
- Unit tests for `run_command` with fakes for the process, the clock, the file system and the output.

## Assumptions pending validation

- Loading the plugin through the `pytest11` entry point from an installed package was not tried before phase 3. CM-10 is the first proof.
- `-o norecursedirs=` and `-o addopts=` override the settings of the configuration file and the environment as intended. A test per pytest 9 release proves it.
- The 5 second SIGKILL delay and the 500 millisecond repeat window follow the TypeScript library.
- A `found` record at collection (instead of the TypeScript library's file scan) is enough to see a law that never started.
