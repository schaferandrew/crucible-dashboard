"""Process a GitHub submission issue in a clean dashboard checkout."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

from import_submission import MAX_ZIP_BYTES, UUID, SubmissionError, import_zip

LABEL = "community-results"
UNRESOLVED_TRAILER = "Submission-Unresolved-Run"
UNRESOLVED_LINE = re.compile(rf"{UNRESOLVED_TRAILER}: ({UUID})")
MAX_REVIEW_EXAMPLES = 10
ATTACHMENT = re.compile(
    r"https://github\.com/user-attachments/files/[0-9]+/[A-Za-z0-9_.%-]+\.zip", re.IGNORECASE
)
ASSET_HOSTS = {"github.com", "objects.githubusercontent.com", "github-production-user-asset-6210df.s3.amazonaws.com",
               "github-production-repository-file-5c1aeb.s3.amazonaws.com"}


class GitHubAssetRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if (target.scheme != "https" or target.netloc not in ASSET_HOSTS
                or target.hostname == "github.com" and not ATTACHMENT.fullmatch(newurl)):
            raise SubmissionError("GitHub redirected the attachment to an unsupported host.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def attachment_url(body: str) -> str:
    heading = re.search(r"^### Results ZIP[ \t]*\r?$", body, re.MULTILINE)
    if not heading:
        raise SubmissionError("Use the submission form and attach a ZIP in the Results ZIP field.")
    field = re.split(r"^### ", body[heading.end():], maxsplit=1, flags=re.MULTILINE)[0]
    match = re.fullmatch(r"\s*\[[^\r\n]*\]\((" + ATTACHMENT.pattern + r")\)\s*", field, re.IGNORECASE)
    if not match:
        raise SubmissionError("Attach exactly one ZIP using GitHub's file uploader, with no extra text in that field.")
    return match.group(1)


def download(url: str, destination: Path) -> str:
    if not ATTACHMENT.fullmatch(url) or urlsplit(url).netloc != "github.com":
        raise SubmissionError("Use a GitHub ZIP attachment.")
    try:
        with build_opener(GitHubAssetRedirect).open(url, timeout=30) as response:
            data = response.read(MAX_ZIP_BYTES + 1)
    except (URLError, TimeoutError) as exc:
        raise SubmissionError("GitHub could not serve the attachment. Wait for the upload to finish and try again.") from exc
    if len(data) > MAX_ZIP_BYTES:
        raise SubmissionError("The ZIP exceeds 20 MiB.")
    destination.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def command(*args: str) -> str:
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


def model_review(unresolved: tuple[str, ...]) -> str:
    if not unresolved:
        return ""
    examples = ", ".join(f"`{uuid}`" for uuid in unresolved[:MAX_REVIEW_EXAMPLES])
    more = f" (first {MAX_REVIEW_EXAMPLES} shown)" if len(unresolved) > MAX_REVIEW_EXAMPLES else ""
    return (f"\n\n### Model identity review\n\n"
            f"The dashboard registry could not resolve the model for {len(unresolved)} "
            f"run{'s' if len(unresolved) != 1 else ''}. Affected run UUIDs{more} are {examples}. "
            "Review the recorded model IDs before merging. Add any confirmed model or alias to "
            "the Crucible registry through a maintainer-reviewed change.")


def process(repo: str, number: int, base: str, *, fetch=download, backfill=False) -> str | None:
    issue = json.loads(command("gh", "api", f"repos/{repo}/issues/{number}"))
    labels = {label["name"] for label in issue.get("labels", [])}
    submitter = issue["user"]["login"]
    owner_submission = submitter.casefold() == repo.split("/", 1)[0].casefold()
    if backfill and (not owner_submission or issue["state"] != "closed"):
        raise SubmissionError("Score backfills require a closed submission from the repository owner.")
    if (not backfill and issue["state"] != "open") or "pull_request" in issue or LABEL not in labels:
        return None
    branch = f"community-results/issue-{number}"
    if backfill:
        branch += "-scores"
    previous = json.loads(command("gh", "pr", "list", "--repo", repo, "--head", branch,
                                  "--base", base, "--state", "all", "--limit", "1", "--json", "url,state"))
    if previous:
        pr = previous[0]
        return f"Submission review: {pr['url']} ({pr['state'].lower()})."

    with TemporaryDirectory() as folder:
        path = Path(folder) / "results.zip"
        digest = fetch(attachment_url(issue["body"] or ""), path)
        remote_ref = command("git", "ls-remote", "--heads", "origin", f"refs/heads/{branch}")
        if remote_ref:
            command("git", "fetch", "origin", f"refs/heads/{branch}")
            message = command("git", "log", "-1", "--format=%B", "FETCH_HEAD")
            if f"Submission-SHA256: {digest}" not in message.splitlines():
                raise SubmissionError("This issue already has a branch for a different attachment. Open a new submission.")
            unresolved = tuple(match[1] for line in message.splitlines()
                               if (match := UNRESOLVED_LINE.fullmatch(line)))
        else:
            result = import_zip(path, Path("bundle"), submitter,
                                accept_submitted_scores=owner_submission, backfill_only=backfill)
            if not (result.added or result.scores_added):
                if backfill:
                    return "This ZIP has no eligible missing scores."
                return "Already submitted. All runs in this ZIP are already published."
            command("git", "config", "user.name", "github-actions[bot]")
            command("git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
            command("git", "add", "--", "bundle")
            unresolved = result.unresolved_runs
            trailers = [f"Submission-SHA256: {digest}",
                        *(f"{UNRESOLVED_TRAILER}: {uuid}" for uuid in unresolved)]
            command("git", "commit", "-m", f"Import community results from issue #{number}",
                    "-m", "\n".join(trailers))
            command("git", "push", "origin", f"HEAD:refs/heads/{branch}")
        prefix = "Add scores from" if backfill else "Review"
        issue_ref = f"Original submission #{number}" if backfill else f"Closes #{number}"
        url = command("gh", "pr", "create", "--repo", repo, "--base", base, "--head", branch,
                      "--title", f"{prefix} Crucible results from issue #{number}",
                      "--body", f"{issue_ref}\n\nReview the imported runs before merging. "
                      "Run metadata and metrics are self-reported. Eligible text scores were recomputed. "
                      "Agentic scores from the repository owner are included for maintainer review."
                      + model_review(unresolved))
    return f"Submission validated. Review pull request: {url}"


def respond(repo: str, number: int, base: str, *, fetch=download) -> None:
    try:
        message = process(repo, number, base, fetch=fetch)
    except SubmissionError as exc:
        message = f"**Submission rejected.** {exc} Edit the issue to retry."
    if message:
        command("gh", "issue", "comment", str(number), "--repo", repo, "--body", message)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("issue", type=int)
    parser.add_argument("--backfill", action="store_true")
    args = parser.parse_args()
    if args.backfill:
        message = process(os.environ["GITHUB_REPOSITORY"], args.issue, os.environ["DEFAULT_BRANCH"], backfill=True)
        if message:
            print(message)
            if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
                with Path(summary).open("a", encoding="utf-8") as output:
                    print(message, file=output)
        return
    respond(os.environ["GITHUB_REPOSITORY"], args.issue, os.environ["DEFAULT_BRANCH"])


if __name__ == "__main__":
    main()
