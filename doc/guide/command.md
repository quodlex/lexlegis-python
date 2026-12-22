# The lexlegis command

The `lexlegis` command runs your laws and gives an exit code that a build can trust. It never gives exit code 0 when a law did not run. Use it in CI. Plain `pytest` also runs laws, but it does not give these guarantees (see [limits](limits.md)).

## Install

<!-- not run: lexlegis is not published, and a test must not use the network -->
```console
$ pip install lexlegis
```

The package needs Python 3.11 or later and pytest 9. It is tested on Linux only. macOS has not been tested, and Windows is not supported.

## Run

Start the command in the root of your project, where the directory `laws/` is:

```console
$ lexlegis
$ lexlegis --law=balance_never_negative
$ lexlegis --json=report.json
```

| Option | Meaning |
| --- | --- |
| `--json=<file>` | Also write the JSON report to this file. A relative path is relative to the current directory. |
| `--law=<name>` | Run only the law with this name. |

Write each option as `--option=value`. An unknown option, a repeated option, an empty value, `--help`, `-h` and any other argument give exit code 2 and a short usage text on standard error. A `--law` name that no law has gives exit code 2, and the message lists the known laws.

Set `LEXLEGIS_SEED` to run with a fixed seed. A seed that is not a whole number from 0 to 9223372036854775807 gives exit code 2.

## Where laws live

- A law is a subclass of `Law`. Put it in a file `*.py` under `laws/`, at any depth.
- The command skips files and directories whose name starts with `_` or `.`. A directory called `build`, `dist`, `node_modules`, `venv` or `*.egg` under `laws/` is searched.
- A link to a directory is followed. A loop is read once. A broken link whose name ends in `.py` gives exit code 2.
- A class that a file only imports is not a law of that file. The class must be defined in the file.
- The name of a law is the class name without a final `Law`, in snake case. `BalanceNeverNegativeLaw` is `balance_never_negative`. A class name may use only ASCII letters, digits and `_`.
- Two laws with one name give exit code 2, also when you use `--law`. The message names both files.
- Each file is loaded once. Two files with the same base name in different directories are fine.
- A file that does not end in `.py`, or that is outside `laws/`, is not a law file.

The command starts `python -m pytest` in the current directory, so the code of your project is importable from the laws when it sits in that directory. If your code is in `src/`, install your project in the environment (`pip install -e .`).

Your own pytest settings do not apply. The command ignores `pytest.ini`, `pyproject.toml`, `tox.ini`, `PYTEST_ADDOPTS`, `PYTEST_PLUGINS` and `PYTHONOPTIMIZE`, and it starts no plugin from your environment. A `conftest.py` is still read. If it hides a law (skip, deselect, `xfail`), the command gives exit code 2.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Every law that was selected ran and passed. |
| 1 | A law failed, and every law ran. |
| 2 | A law did not run, or something else went wrong. |

The command decides this itself, from what the laws recorded and from how the child process ended. It never passes on the exit code of pytest. Exit code 2 covers, for example:

- no `laws/` directory, or no law in it;
- a file that fails to load, or two laws with one name;
- a law that did not start, did not finish, or did not run because of a configuration error or a failed reset hook;
- a law that pytest skipped, deselected or marked `xfail`;
- a child process that ended by a signal, ended without its report, or gave a code that is not a result of the laws;
- a `--json` path that holds a file that is not a report, or a report that cannot be written;
- an interrupt of the command.

If one law failed and another did not run, the exit code is 2, and the text report still shows the failure and its seed. The standard error has one line `lexlegis: ...` for each cause.

## The text report

The command writes what pytest wrote, unchanged, and then the report of lexlegis on standard output. The report has one block per law, in order of name (see [reports](report.md)). A failed law ends with a replay line:

```
FAILED balance_never_negative (check)
  balance is -1
  seed 48213, 17 runs
  steps:
    1. withdraw amount=101
  replay: LEXLEGIS_SEED=48213 lexlegis --law=balance_never_negative
```

Run the replay line to see the same failure again.

Text from your laws, your application and your files (names, messages, causes, paths) is escaped in the report and in the lines on standard error. A message of more than 2000 characters is cut, and `…` follows. The output that your own code prints is not changed.

## The JSON file

With `--json=<file>` the command writes the JSON report (see [reports](report.md)) when the exit code is 0 or 1. With exit code 2 it writes no file.

- Before any law runs, the command removes an earlier lexlegis report at the path. Any other file, a directory or a link at the path stays. The command then runs no law and gives exit code 2.
- The directory of the path must exist and be writable. The command creates no directory.
- The command writes the file with mode 0600, through a temporary file in the same directory and a hard link. If a file appeared at the path while the laws ran, that file stays, and the exit code is 2 with the message "cannot write". A file system that refuses hard links gives the same result.
- No temporary file stays.

A report can hold secrets or personal data. See [reports](report.md).

## Stop the command

SIGINT (Ctrl-C) and SIGTERM end the run. The command stops the child process with SIGTERM, and with SIGKILL after 5 seconds. It removes its temporary files, writes no JSON file and gives exit code 2. A second signal ends the command at once, without a report. A repeat within half a second counts as the first signal.

## Use in CI

Run `lexlegis` and use its exit code. Do not run `pytest laws/` in CI: it gives other exit codes, does not see duplicate names and writes no JSON file.

To switch the plugin off in a plain `pytest` run, use `-p no:lexlegis.pytest_plugin`. The name `lexlegis` alone does not match it.
