# Limits

The library cannot meet every rule of the specification in every case. This page lists each case, and what the exit code of the `lexlegis` command is. In every case that the command can detect, the exit code is 2 and never 0.

## The command does not start

The command is the console script `lexlegis`. If the install failed, if the script is not on `PATH`, or if you use another environment than your project, no lexlegis code runs. Your shell or pip then shows the error, and the package cannot change the exit code. A shell reports "command not found" as 127. Install `lexlegis` in the same environment as your project, and let CI stop on any exit code that is not 0.

## Plain pytest

You can run `pytest laws/` without the command. The plugin loads through the `pytest11` entry point, and each law is a test. Then:

- pytest gives its own exit codes (1 for a failed law, 2 for a collection error, 5 for no tests). They can be green when a law did not run.
- A law that pytest skips or deselects (`-k`, `--deselect`, `addopts`, a `conftest.py`) is not noticed, so the run can be green.
- Duplicate law names are not detected.
- Under `python -O`, `assert` statements are removed. The command never does this, but plain pytest does if you start it so.
- No JSON file is written.
- After a failed reset hook, other laws still run.
- Only the directory `laws/` in the root directory of pytest is collected.
- With the package installed, plain pytest reads each `*.py` file in that `laws/` directory as a law file. An ordinary pytest test in it is not collected, and pytest prints no warning. Keep ordinary tests out of `laws/`. `-p no:lexlegis.pytest_plugin` turns the plugin off.

In CI, use `lexlegis`.

## A child process that does not report

The command runs the laws in a child process and reads the records that the laws wrote.

- A crash, `os._exit()`, `os.kill` of itself or a signal in the child: exit code 2.
- A law that the child never starts, because the child ended first: exit code 2.
- A reset hook that ends the process: exit code 2.
- Output that looks like the end of a test run does not change this: exit code 2.
- A kill of the command itself from outside, for example a timeout of the CI system: the exit code is the one of the killer, and the command cannot control it. If the killer stops only the child process, the exit code is 2.
- Project code that edits the record directory of the command (`LEXLEGIS_REPORT_DIR`) cannot hide a failed law, because the command also checks the report of pytest. A project that fakes both the records and the report of pytest is not defended against.
- The command has no time limit option, so a law that never ends runs until something stops it.

## Laws that pytest does not run

A law that pytest skips, deselects or marks `xfail` did not run: exit code 2. This also holds when a `conftest.py` or a plugin does it. The same holds for an error in set-up or tear-down outside a law, and for an exit status that a plugin changes.

## Files the command does not read

- A file or directory under `laws/` whose name starts with `_` or `.`, such as `__init__.py`, is never read. A law in it does not run, and the command prints nothing about it.
- A class that a law file defines twice is exit code 2: the second definition would hide the first.
  - The check reads the source of the file. A class in each branch of one `if`/`else`, or in `try` and `except`, counts as twice, although only one of them runs. The command gives exit code 2. Define the law once, and choose the body inside it.
  - The check does not see a class that code makes at run time: `exec`, or a function that sets the name with `global`. The second class hides the first, and only one law runs.
  - A second name for a law class (`AliasLaw = AgainLaw`) makes two laws with one name. This is exit code 2 with the message "two laws are named ...". Do not alias a law class in a law file.
- If your terminal cannot encode a character, the command writes it as a backslash escape and does not stop.
- With `--law=NAME`, a law file that cannot be imported stops the run, so exit code 2 comes even if NAME is fine.

## Checks

pytest has no count of passed assertions, so the library counts only `c.verify(...)` as a verification. A bare `assert` that passes counts as nothing, so a law that only uses `assert` in `check` fails as vacuous and is never green by mistake. A failed bare `assert` is a failed check. Use `c.verify`. See [reset hooks](reset.md) for an example.

## Law results that pytest cannot carry

- `pytest.fail()`, `pytest.skip()` and `pytest.exit()` in a law: exit code 2, because no failed record explains the result.
- `python -O` or `PYTHONOPTIMIZE`: the command removes `PYTHONOPTIMIZE` and never starts the child with `-O`.

## Not supported

The command starts pytest with plugin loading off, and with its own settings. So:

- async actions and `pytest-asyncio` are not supported;
- `pytest-xdist` and parallel runs are not supported;
- other pytest plugins, and pytest fixtures in a law, are not supported. State comes from `given` and the reset hooks;
- your `pytest.ini`, `pyproject.toml`, `tox.ini`, `PYTEST_ADDOPTS` and `PYTEST_PLUGINS` have no effect.

A `conftest.py` is still read. Windows is not supported. The `--json` file needs a file system that allows hard links; if it does not, the exit code is 2 with the message "cannot write". Only pytest 9 and Python 3.11 or later are supported. A law file that does not end in `.py`, or that is outside `laws/`, is not seen.

## Hooks and resets

A reset hook that fails gives exit code 2, and the other laws do not run. A `pytest.skip()`, `pytest.fail()` or `pytest.exit()` in a hook gives exit code 2 too. A reset cannot undo effects outside the state of the law. See [reset hooks](reset.md) for what a reset does not undo.

## Decisions on points the specification does not cover

- If an exception from your `propagate` list (or a `KeyboardInterrupt`) ends a run, and `after_run` also fails, the first exception is raised and the hook failure is added to it as a note ([PEP 678](https://peps.python.org/pep-0678/)). Python prints notes with the traceback.
- A collection error in any law file gives exit code 2, also with `--law=<name>`. A law file that did not load can hide the law you chose, so the command fails closed.
- `python -m lexlegis` is the same command as `lexlegis`. The command has no time limit option. Use the time limit of your CI system.
- `LICENSE` is MIT. The package is not published.
