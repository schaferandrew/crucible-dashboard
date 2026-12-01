# Community results submissions

Contributors package a batch of task runs and attach the ZIP to the
[Submit Crucible results form](https://github.com/schaferandrew/crucible-dashboard/issues/new?template=submit-results.yml).
The dashboard links to the form from About. The GitHub issue and ZIP are public.
A successful submission receives a link to a pull request. A maintainer reviews and merges it.

## Package a batch

The `submit-results` skill finds a matching batch, packages its ZIP, and can follow the GitHub issue
until the bot posts a review PR or an error. From the CLI, use `crucible submit --list-batches` to
find a batch, then run `crucible submit --batch BATCH_ID`. If the benchmark used
`--output DIR`, add `--runs DIR`. To package older results saved in a dedicated output directory,
use `crucible submit --from-directory DIR`. Repeated `--run PATH` remains available for hand-picked
runs from mixed results.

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
PR when an issue event is retried. It only writes run records, outputs, eligible scores, and updates an existing manifest. The importer recomputes eligible text scores
against the pinned tasks. For issues authored by the repository owner, it also includes submitted
agentic score files in the review PR. Those scores depend on the workspace or session used by the
submitter and should be reviewed before merging. For other contributors, agentic runs are imported
without scores. Hardware and performance are self-reported.

An owner can submit a ZIP again in a new issue to add missing scores to already-published runs.
The run UUID, content hash, and submitter must match. The import preserves existing run and score
files. For a closed issue, maintainers can run the Results submission workflow manually with
the original issue number to open a score backfill PR.

## Model corrections

Submission archives accept run, score and output files. Bundles containing
`corrections.json`, registry data or other configuration are rejected. Model IDs stay as recorded
in the imported run, so their content hashes remain valid.

The bot and the dashboard resolve model IDs against the dashboard bundle's reviewed `registry/`
files when present, or the registry from the pinned Crucible checkout. The registry's existing
aliases and overrides apply when the dashboard builds. `bundle/corrections.json` is a compatibility
export for the legacy reader.

If a run's model is unresolved, the review PR lists its UUID. Before merging, check the recorded
metadata and submit any confirmed model, alias or override as a separate maintainer-reviewed registry
change in Crucible. Model identity review does not reject an otherwise valid submission.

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

The proof packages two synthetic task runs from one batch, feeds a representative GitHub issue to the real bot code, and
pushes to a temporary git remote. It simulates GitHub's attachment and PR APIs, verifies retry
behavior and malformed submissions, and checks the imported runs' model identities in site data.

For a live test, download the `crucible-results-smoke` CI artifact, extract the inner ZIP and attach
it in a real submission issue after activating the workflow.
Check that the job creates only a results branch and PR, that the issue gets the PR link, and that
reopening the issue reuses the original PR. Close the synthetic PR without merging so the
fixture never enters the public leaderboard.
