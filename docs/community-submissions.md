# Community results submissions

Contributors package one or more selected local runs and attach the ZIP to the
[Submit Crucible results form](https://github.com/schaferandrew/crucible-dashboard/issues/new?template=submit-results.yml).
The dashboard links to the form from About. The GitHub issue and ZIP are public.
A successful submission receives a link to a pull request. A maintainer reviews and merges it.

## Repository setup

The issue form and Results submission workflow take effect after they are on the default branch.
The form applies the `community-results` label. Create the label in any test repository using the form.
The workflow needs authorization to push a branch, open a PR, and comment on the issue.

- For automatic PR checks, install a GitHub App on this repository with **Contents**, **Pull requests**,
  and **Issues** write access. Set the `RESULTS_BOT_APP_ID` Actions variable and
  `RESULTS_BOT_PRIVATE_KEY` Actions secret.
- To use the built-in workflow token for an MVP, enable **Allow GitHub Actions to create and approve
  pull requests** under **Settings → Actions → General → Workflow permissions**. Review approval
  behavior for CI runs opened by `GITHUB_TOKEN` and run or approve any required checks before merging.

The bot downloads attachments from GitHub, validates paths and record hashes, and reuses an existing
PR when an issue event is retried. It only writes run records, outputs, eligible server-generated
scores, and updates an existing manifest. Submitted scores never determine ranking. Text scores can
be recomputed when the pinned task is compatible. Scores that need a workspace or session are
unverified and are not written to the score directory. Hardware and performance are self-reported.

## Import a ZIP from a review checkout

Use the same importer as the bot with the Crucible ref pinned in `.crucible-version`.

```sh
uv run --project /path/to/pinned/crucible python scripts/import_submission.py \
  /path/to/crucible-results.zip --bundle bundle --submitter GITHUB_LOGIN
```

## Run the proof locally

From a dashboard checkout, with the pinned Crucible version available locally, run:

```sh
uv run --project /path/to/pinned/crucible python scripts/check_submission.py \
  /path/to/crucible-with-submit --site-data /tmp/crucible-submission-proof
```

The proof packages a synthetic run, feeds a representative GitHub issue to the real bot code, and
pushes to a temporary git remote. It simulates GitHub's attachment and PR APIs, verifies retry
behavior and malformed submissions, and renders the imported run into site data.

For a live test, download the `crucible-results-smoke` CI artifact, extract the inner ZIP and attach
it in a real submission issue after activating the workflow.
Check that the job creates only a results branch and PR, that the issue gets the PR link, and that
reopening the issue reuses the original PR. Close the synthetic PR without merging so the
fixture never enters the public leaderboard.
