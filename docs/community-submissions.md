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
runs from mixed results. Keep the original workspace and session files for Agentic runs. The
updated packager includes selected workspace files, audit logs, and normalized tool-call summaries
when the task rubric uses them.

Review the ZIP's outputs and evidence before uploading. Attach exactly one ZIP (up to 20 MiB) in the form's
**Results ZIP** field, wait for the upload to finish, and leave only the attachment link in that
field. The issue and attachment are public. After a maintainer merges the review PR, the dashboard
publishes the runs and reproduced scores on its next deployment.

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

The bot downloads the ZIP, validates its records and reproduces each score against the pinned
task and rubric. Every account follows the same checks. The review PR contains scores generated
by the verifier. Any score claimed in the ZIP must match the reproduced score and rubric.
Metrics and model execution are self-reported.

The verifier handles deterministic final-answer checks, workspace and tool-call checks, and
hidden graders. Hidden graders run in an offline container using the pinned Crucible tasks and
seeded dependencies. The dashboard bundle gets only runs, outputs, and reproduced scores. The
evidence stays in the public issue attachment. Reproducing a score establishes how the pinned
rubric scored the submitted evidence. Model execution and evidence origin are self-reported.
Retired tasks without a deterministic rubric cannot be scored by the bot.
A run recorded as timed out can be submitted without a final answer. The verifier applies
the pinned rubric to the empty answer and any submitted evidence.
An image task marked invalid after a harness error is omitted if it has no answer, evidence,
or claimed score. The bot lists omitted runs, then opens a review for the verified results.

A default-branch workflow warms the offline grader image cache when the Crucible pin or image
recipe changes, and checks it twice a week. The cache key includes the Crucible commit, Dockerfile,
and runner platform. Issue-triggered submissions restore the image. If it is unavailable, the
submission workflow builds it when the first hidden grader is needed.

If any run fails verification, the workflow labels the issue
`verification-failed`, explains the failure, and leaves the issue open without creating a PR.
A temporary workflow error is marked `verification-retryable`.

Maintainers can run the Results submission workflow manually with a closed issue number to
reproduce missing scores for already-published runs. The import preserves existing records.

## Model corrections

Submission archives accept run, score, output and rubric evidence files. Bundles containing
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
