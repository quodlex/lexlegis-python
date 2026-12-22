# Protect laws from unapproved changes

A law is useful only while it still states the rule and still runs. The author of a change can make a failing law pass. They can weaken the law, rename its file so that no runner loads it, add a `conftest.py` that skips it, change a dependency, or edit the CI job. A coding agent that is told to "make CI green" can do the same.

The [specification](https://github.com/quodlex/lexlegis-spec/blob/main/doc/spec/lexlegis.md#protection-of-laws) requires that a person approves each change to `laws/`, to the lexlegis configuration and to the CI file that runs the laws. The approver must not be the author. CI must enforce this. A local git hook does not meet the requirement, because the author can skip it. This guide shows a setup for GitHub and pip.

**Status.** The GitHub behavior in this guide is not verified. Each statement about GitHub is marked "(not verified)". No trial on a real repository has been done. Until a trial shows that GitHub blocks the merge in each case, this setup is not shown to meet the specification.

## What the host must do

On any code host, the setup needs these six things. A host that cannot enforce them does not meet the specification.

1. Each protected file has an owner, and a change to it needs the approval of an owner.
2. A branch that receives merges accepts changes only through a reviewed change request, never by a direct push or a force push, and only when the law job passed. The host accepts the law job result only from the CI system that runs it.
3. New commits remove earlier approvals. The approval must be for the most recent push.
4. The rules apply to administrators too, and nobody can bypass them.
5. A coding agent has its own identity. It is not an approver, has no administrator rights and does not use the token of a person.
6. The approver is not the author. A person who pushed a commit to a change is also its author. A change that an approver writes needs a second person. A project with one person cannot meet this.

## Files to protect

| Path | Why a change matters |
| --- | --- |
| `/laws/` | The laws and their support code. This includes `laws/conftest.py`, which pytest reads before the laws and which can skip, deselect or change them |
| `/conftest.py` | pytest reads it from the directory where the command starts. It can add hooks that change which laws run. The command gives exit code 2 when a law is hidden, but a hook can still change a law |
| `/pyproject.toml` | The version of lexlegis and of each dependency, and the build backend that `pip install .` runs. Its `[tool.pytest.ini_options]` settings apply to plain `pytest`, not to the command, but a change of them can still hide laws from a team that runs `pytest` |
| `/requirements*.txt` | The exact code that `pip install -r` installs, with the source and the version of lexlegis |
| `/uv.lock`, `/poetry.lock` | The exact code that a lock-based install uses. Protect the file of your tool. Protect it also while it does not exist |
| `/pytest.ini`, `/tox.ini`, `/setup.cfg` | Other places for pytest settings. The command ignores them, plain `pytest` does not. Protect them also while they do not exist |
| `/.github/` | The law job, other workflows that can report a check with the same name, and the code owners file |

- Add each other file that the law job or a law reads, for example a setup script or a data file.
- The paths assume one project at the root of the repository. For another layout, such as a monorepo, change the paths.
- A code owners line covers a whole file. You cannot protect one setting of `pyproject.toml`. So each dependency change needs an approver.
- The sample project in [`tests/support/protection_sample/`](../../tests/support/protection_sample/) has these files, and a test checks that each path of this table exists there or is marked as optional.

## Set it up on GitHub

1. Add `lexlegis` to `requirements.txt`, or to your lock file.
2. Copy the lines of [`protection/CODEOWNERS`](protection/CODEOWNERS) to the **end** of `.github/CODEOWNERS`. A later matching line replaces an earlier one (not verified). If your code owners file is in another place, move it to `.github/`.
3. Replace `@your-org/law-approvers` with the people or the team who approve law changes. They need write access (not verified).
4. Copy [`protection/laws.yml`](protection/laws.yml) to `.github/workflows/laws.yml`. Set the branches that receive merges.
5. Merge these files, and let the law job run once.
6. A person, not a coding agent, turns on the host settings below.

If you already have a workflow, you can add the job to it. Keep the job name `laws` unique, and add no path filter.

### Host settings

A person changes these settings. They are not verified on GitHub.

1. Protect each branch that receives merges, with a branch protection rule or a ruleset. Require a pull request, require review from code owners, and require the status check `laws` to pass. Keep force pushes off.
2. In the required check setting, select GitHub Actions as the expected source of `laws` (not verified). Without this, another app or a token can possibly report a status with the same name.
3. Dismiss earlier approvals when new commits arrive, and require approval of the most recent push.
4. Apply the rules to administrators, and allow no bypass.
5. Give each coding agent an identity that is not a code owner, has no administrator rights and does not use the token of a person.
6. The approver must not be an author. It is not verified that GitHub blocks an approval from a code owner who pushed an earlier commit to the change. The approver must read the commit list and must not approve a change that holds their own commit.

The code owners file alone blocks nothing. The protection exists only when these settings are on.

## The law job

The example workflow runs `laws`, one job with no matrix. It:

- runs on `pull_request` for the protected branches;
- has read-only permission (`contents: read`) and uses no secret;
- checks out with `persist-credentials: false`;
- sets a fixed Python version in the workflow file, so that it needs no other protected file;
- pins each action by a full commit hash, with the version tag in a comment;
- installs with `python -m pip install -r requirements.txt`;
- runs `lexlegis --json=${{ runner.temp }}/lexlegis.json` from the project root. The report path is outside the checkout;
- uploads the JSON report with `if: ${{ !cancelled() }}`, `if-no-files-found: ignore` and a retention of 7 days.

The command in the workflow is the one that the sample project runs in its test (`lexlegis --json=<file>`).

Rules for the job:

- Make `laws` the required check.
- Keep the command in the workflow file, not in a script of your project.
- Add the services that the laws need, such as a disposable database.
- Add no path filter, no condition and no `continue-on-error`. Do not add `--law` or `LEXLEGIS_SEED`: `--law` skips other laws, and a fixed seed narrows the search.
- CI uses the command, not plain `pytest`. Plain `pytest` does not detect duplicate law names, gives other exit codes and writes no JSON report (see [limits](limits.md)).
- The exit code is 0 when each law passed, 1 when a law failed, and 2 when laws did not run. [`command.md`](command.md) explains the exit codes and the report.
- The uploaded report can hold secrets or personal data. A person with read access to the repository can download it (not verified). Use test data only.
- A project with a merge queue must also run the job for the queue (not verified).

## Limits

- An approval only shows that a person accepted the change. It does not show that the law is still strong.
- Code outside the protected files can change what a law tests. Examples are a base class or a fake outside `laws/`, or an error class that now matches a rejection.
- The code under test runs in the same process as the law. It can behave in another way under test.
- A removed law file is invisible to the command while another law remains. So is a file or a directory under `laws/` whose name starts with `_` or `.`, and a law class that a file only imports. The reviewer must look for these. A project with no law at all gives exit code 2.
- The command ignores the pytest settings of the project, but a `conftest.py` is read. A path in `sys.path`, a `.pth` file or a `sitecustomize.py` outside the protected paths can change what a law imports. Add such a file to the protected paths if you use one.
- A person who controls the host settings can remove the protection. The package does not detect this.
- The host can possibly accept an approval from a person who pushed an earlier commit (not verified). The approver must check the commit list.
- An approved change to the law job can skip it or stop it from starting. The host can possibly count a skipped job as passed (not verified). The approver must reject a change that adds a condition to the law job, removes it or changes its trigger.
- The protection does not exist until the host settings are on. The code owners file alone blocks nothing.
- Because `pyproject.toml` and the requirements files are protected, each dependency change needs an approver. This includes a pull request from a dependency bot.
- The example workflow pins each action by a commit hash. A person who updates a hash must check the new version.
