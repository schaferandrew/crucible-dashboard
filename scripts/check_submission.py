"""Prove the contributor-to-PR flow with synthetic runs and an isolated git remote."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from crucible import bundle, registry, runrecord, versioning, workspace

import submission_bot as bot

REPO = "schaferandrew/crucible-dashboard"
ISSUE = 42
BATCH_ID = "11000000-0000-4000-8000-000000000042"
UUID = "10000000-0000-4000-8000-000000000042"
UNKNOWN_UUID = "10000000-0000-4000-8000-000000000043"
REVIEWED_BASE = "qwen3.8-27b-splash"
UNRESOLVED_BASE = "example/unregistered-submission-fixture"
CANONICAL_MODEL = "qwen/qwen3.8-27b"
ATTACHMENT = "https://github.com/user-attachments/files/1234/crucible-results.zip"
PR_URL = f"https://github.com/{REPO}/pull/100"
DASHBOARD = Path(__file__).resolve().parent.parent


def git(cwd: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def fixture(packer: Path, folder: Path) -> Path:
    generate = '''
import json
import sys
from pathlib import Path
from tests.records import run_meta, write_run

task = json.loads(sys.argv[1])
record = run_meta(task["id"], run_uuid=sys.argv[2], model="openrouter/openai/gpt-5")
record["task"].update(task)
record["model"]["base"] = sys.argv[4]
record["local"]["batch"] = {"id": sys.argv[5], "planned": 2}
write_run(Path(sys.argv[3]), record, "Canberra")
'''
    archive = folder / "crucible-results.zip"
    runs = folder / "runs"
    fixtures = ((UUID, REVIEWED_BASE, "capitals-not-largest-city"),
                (UNKNOWN_UUID, UNRESOLVED_BASE, "proofread-customer-email"))
    for uuid, model_base, task_id in fixtures:
        task = workspace.load_task(task_id)
        identity = {key: value for key, value in versioning.task_identity(task).items()
                    if key in {"version", "rubric_version", "content_hash", "rubric_hash"}}
        identity["id"] = task_id
        run = runs / "fixture-model" / task_id / uuid
        subprocess.run(["uv", "run", "python", "-c", generate, json.dumps(identity), uuid, str(run), model_base, BATCH_ID],
                       cwd=packer, check=True)
    listed = subprocess.check_output(["uv", "run", "crucible", "submit", "--list-batches",
                                      "--json", "--runs", str(runs)], cwd=packer, text=True)
    batch, = json.loads(listed)
    assert batch["id"] == BATCH_ID
    assert batch["recorded"] == batch["planned"] == 2
    assert batch["task_ids"] == sorted(row[2] for row in fixtures)
    subprocess.run(["uv", "run", "crucible", "submit", "--batch", batch["id"], "--runs", str(runs),
                    "--output", str(archive)], cwd=packer, check=True)
    return archive


def agentic_archive(archive: Path, root: Path, task_id: str, *, include_claim: bool = False) -> Path:
    source = root / f"{task_id}.zip"
    output = "Synthetic agentic output."
    task = workspace.load_task(task_id)
    with ZipFile(archive) as original, ZipFile(source, "w") as submission:
        run_path, = (name for name in original.namelist() if name.endswith(f"/{UUID}.json"))
        run = json.loads(original.read(run_path))
        run["task"].update(versioning.task_identity(task), id=task_id)
        run["harness"].update(id="pi", version="1.4.0")
        run["provenance"]["content_hash"] = bundle.content_hash(run, output)
        score = {"record": "score", "format_version": 3, "run_uuid": UUID, "method": "checks",
                 "raw": {"passed": 10, "total": 10, "unit": "points"}, "score": 10.0, "scale": 10}
        score["rubric_version"] = run["task"]["rubric_version"]
        score["rubric_hash"] = run["task"]["rubric_hash"]
        for name in original.namelist():
            if UNKNOWN_UUID in name:
                submission.writestr(name, original.read(name))
        submission.writestr(run_path, json.dumps(run))
        submission.writestr(run["output_ref"], output)
        if include_claim:
            submission.writestr(f"scores/{bundle.month(run)}/{bundle.score_name(score)}", json.dumps(score))

    return source


def check(packer: Path, out: Path | None, fixture_out: Path | None) -> None:
    with TemporaryDirectory() as folder:
        root = Path(folder)
        archive = fixture(packer, root)
        agentic = agentic_archive(archive, root, "calendar-free-at-330", include_claim=True)
        eligible = agentic_archive(archive, root, "calendar-hour-with-jamie")
        target = root / "verified-agentic"
        target.mkdir()
        verified = bot.import_zip(eligible, target, "Smoke-Contributor")
        assert (verified.added, verified.scores_added) == (2, 2)
        agentic_record, = target.glob(f"runs/*/{UUID}.json")
        assert runrecord.read_json(agentic_record)["provenance"]["verification"]["score"] == "rescored"
        remote, checkout = root / "remote.git", root / "dashboard"
        git(root, "init", "--bare", "--initial-branch=main", str(remote))
        git(root, "clone", str(remote), str(checkout))
        git(checkout, "config", "user.email", "smoke@example.invalid")
        git(checkout, "config", "user.name", "Submission smoke test")
        target = checkout / "bundle"
        reg = registry.load()
        for name, record in reg.files().items():
            runrecord.write_json(target / "registry" / f"{name}.json", record)
        legacy = bundle.corrections(reg)
        legacy["models"].append({"base": UNRESOLVED_BASE, "to_base": CANONICAL_MODEL, "reason": "legacy-only alias"})
        runrecord.write_json(target / "corrections.json", legacy)
        git(checkout, "add", "bundle")
        git(checkout, "commit", "-m", "Synthetic dashboard baseline")
        git(checkout, "push", "origin", "main")

        issue = {
            "title": "[Results submission] smoke test",
            "labels": [{"name": bot.LABEL}],
            "body": f"### Results ZIP\n\n[crucible-results.zip]({ATTACHMENT})",
            "state": "open",
            "user": {"login": "Smoke-Contributor"},
        }
        pull_requests = []
        open_pulls = []
        comments = []
        fail_pr_once = True

        def github(*args: str) -> str:
            nonlocal fail_pr_once
            if args[0] == "git":
                return git(checkout, *args[1:])
            if args == ("gh", "api", "--paginate", "--slurp",
                        f"repos/{REPO}/pulls?state=open&base=main&per_page=100"):
                return json.dumps(open_pulls)
            if args[:2] == ("gh", "api") and args[-1] in {
                f"repos/{REPO}/issues/{ISSUE}", f"repos/{REPO}/issues/{ISSUE + 1}",
            }:
                return json.dumps(issue)
            if args[:3] == ("gh", "pr", "list"):
                head = args[args.index("--head") + 1]
                return json.dumps(pull_requests if head == f"community-results/issue-{ISSUE}" else [])
            if args[:3] == ("gh", "pr", "create"):
                assert args[args.index("--base") + 1] == "main"
                body = args[args.index("--body") + 1]
                assert f"Closes #{ISSUE}" in body
                assert "### Model identity review" in body
                assert UNKNOWN_UUID in body and UUID not in body
                if fail_pr_once:
                    fail_pr_once = False
                    raise subprocess.CalledProcessError(1, args)
                pull_requests.append({"url": PR_URL, "state": "OPEN"})
                return PR_URL
            if args[:3] == ("gh", "label", "create"):
                return ""
            if args[:4] == ("gh", "issue", "edit", str(ISSUE)):
                if "--add-label" in args:
                    issue["labels"].append({"name": args[-1]})
                else:
                    issue["labels"] = [label for label in issue["labels"] if label["name"] != args[-1]]
                return ""
            if args[:4] == ("gh", "issue", "comment", str(ISSUE)):
                comments.append(args[args.index("--body") + 1])
                return ""
            raise AssertionError(args)

        def fetch(url: str, path: Path, source: Path = archive) -> str:
            assert url == ATTACHMENT
            data = source.read_bytes()
            path.write_bytes(data)
            return hashlib.sha256(data).hexdigest()

        original_cwd = Path.cwd()
        os.chdir(checkout)
        try:
            with patch.object(bot, "command", github):
                for login in ("Smoke-Contributor", REPO.split("/")[0]):
                    issue["user"]["login"] = login
                    bot.respond(REPO, ISSUE, "main", fetch=lambda url, path: fetch(url, path, agentic))
                    assert "needs verification evidence" in comments[-1]
                    assert {"name": bot.FAILED} in issue["labels"]
                    assert not pull_requests
                    assert not git(checkout, "ls-remote", "--heads", "origin", "community-results/*")
                    assert not list(target.glob("runs/*/*.json"))
                issue["user"]["login"] = "Smoke-Contributor"
                try:
                    bot.process(REPO, ISSUE, "main", fetch=fetch)
                except subprocess.CalledProcessError:
                    pass  # Simulate a GitHub failure after push but before PR creation.
                first = git(checkout, "rev-parse", f"origin/community-results/issue-{ISSUE}")
                git(checkout, "reset", "--hard", "origin/main")
                bot.respond(REPO, ISSUE, "main", fetch=fetch)
                assert PR_URL in comments[-1]
                assert {"name": bot.FAILED} not in issue["labels"]
                bot.respond(REPO, ISSUE, "main", fetch=fetch)
                assert PR_URL in comments[-1]
                assert len(pull_requests) == 1
                assert git(checkout, "rev-parse", "origin/main") != first
                assert git(checkout, "rev-parse", f"origin/community-results/issue-{ISSUE}") == first
                # Model two PRs that each add one of the incoming run UUIDs.
                renamed = root / "renamed.zip"
                shutil.copyfile(archive, renamed)
                for number, uuid in ((100, UUID), (101, UNKNOWN_UUID)):
                    git(checkout, "reset", "--hard", "origin/main")
                    git(checkout, "checkout", first, "--", f":(glob)bundle/runs/*/{uuid}.json")
                    git(checkout, "commit", "-m", f"Add fixture run {uuid}")
                    git(checkout, "push", "origin", f"HEAD:refs/pull/{number}/head")
                git(checkout, "reset", "--hard", "origin/main")
                second_issue = ISSUE + 1
                second_branch = f"refs/heads/community-results/issue-{second_issue}"
                first_pr = {"number": 100, "html_url": PR_URL}
                second_url = f"https://github.com/{REPO}/pull/101"
                second_pr = {"number": 101, "html_url": second_url}

                open_pulls[:] = [[first_pr]]
                assert bot.pending_review(REPO, "main", {UNKNOWN_UUID}) is None
                partial = bot.process(REPO, second_issue, "main", fetch=lambda url, path: fetch(url, path, renamed))
                assert PR_URL in partial and UUID in partial and UNKNOWN_UUID not in partial
                assert "Repackage the remaining runs" in partial
                assert not git(checkout, "ls-remote", "--heads", "origin", second_branch)

                git(checkout, "reset", "--hard", "origin/main")
                # Remove untracked run files left by the discarded import in this fixture.
                git(checkout, "clean", "-fd", "--", "bundle")
                open_pulls[:] = [[first_pr], [second_pr]]
                full = bot.process(REPO, second_issue, "main", fetch=lambda url, path: fetch(url, path, renamed))
                assert full.startswith("Already under review.")
                assert PR_URL in full and second_url in full
                assert not git(checkout, "ls-remote", "--heads", "origin", second_branch)
                git(checkout, "clean", "-fd", "--", "bundle")
                git(checkout, "merge", "--ff-only", first)

                assert git(checkout, "diff", "--name-only", "origin/main", first, "--",
                           "bundle/corrections.json", "bundle/registry") == ""
                record, = target.glob(f"runs/*/{UUID}.json")
                data = runrecord.read_json(record)
                assert data["model"]["base"] == REVIEWED_BASE
                assert data["provenance"]["submitter"] == {"login": "smoke-contributor"}
                assert data["provenance"]["verification"]["score"] == "rescored"
                actual_score, = target.glob(f"scores/*/{UUID}.*.json")
                assert runrecord.read_json(actual_score)["score"] < 10
                assert bundle.check_folder(target, target / "outputs") == []
                assert bot.import_zip(archive, target, "Smoke-Contributor").added == 0
                mismatch = root / "mismatch.zip"
                wrong = runrecord.read_json(actual_score)
                wrong["score"] = 10.0
                with ZipFile(archive) as original, ZipFile(mismatch, "w") as modified:
                    for name in original.namelist():
                        modified.writestr(name, original.read(name))
                    modified.writestr(actual_score.relative_to(target).as_posix(), json.dumps(wrong))
                expect_error(lambda: bot.import_zip(mismatch, target, "Smoke-Contributor"))

                for filename in ("corrections.json", "registry/models.json"):
                    with ZipFile(archive) as original, ZipFile(root / "policy.zip", "w") as modified:
                        for name in original.namelist():
                            modified.writestr(name, original.read(name))
                        modified.writestr(filename, "{}")
                    expect_error(lambda: bot.import_zip(root / "policy.zip", target, "smoke-contributor"))

                unsafe = root / "unsafe.zip"
                with ZipFile(unsafe, "w") as output:
                    output.writestr("../unsafe.txt", "unexpected file")
                expect_error(lambda: bot.import_zip(unsafe, target, "smoke-contributor"))
                expect_error(lambda: bot.import_zip(archive, target, "different-contributor"))
                expect_error(lambda: bot.attachment_url("### Results ZIP\n\n[zip](https://example.com/results.zip)"))
                with ZipFile(archive) as original, ZipFile(unsafe, "w") as invalid:
                    for name in original.namelist():
                        invalid.writestr(name, b"edited output" if name.startswith("outputs/") else original.read(name))
                expect_error(lambda: bot.import_zip(unsafe, target, "smoke-contributor"))
                with ZipFile(archive) as original, ZipFile(unsafe, "w") as conflict:
                    for name in original.namelist():
                        if name.startswith("runs/"):
                            changed = json.loads(original.read(name))
                            changed["elapsed_s"] += 1
                            output = original.read(changed["output_ref"]).decode("utf-8")
                            changed["provenance"]["content_hash"] = bundle.content_hash(changed, output)
                            conflict.writestr(name, json.dumps(changed))
                        else:
                            conflict.writestr(name, original.read(name))
                expect_error(lambda: bot.import_zip(unsafe, target, "smoke-contributor"))
                assert git(checkout, "status", "--porcelain") == ""
                pull_requests.clear()
                issue["body"] = "### Results ZIP\n\nNo attachment"
                bot.respond(REPO, ISSUE, "main", fetch=fetch)
                assert comments[-1].startswith("**Submission rejected.**")

                if out:
                    # Build dashboard data with the real catalogs, plus the synthetic PR's added records.
                    for name in ("catalog", "display.yml", "fallbacks.yml"):
                        (target / name).symlink_to(DASHBOARD / "bundle" / name)
                    subprocess.run([sys.executable, "-m", "crucible.cli", "site-data",
                                    "--bundle", str(target), "--outputs", str(target / "outputs"),
                                    "--display", str(target / "display.yml"), "--fallbacks", str(target / "fallbacks.yml"),
                                    "--out", str(out)], check=True)
                    reviewed = runrecord.read_json(out / "runs" / f"{UUID}.json")
                    unresolved = runrecord.read_json(out / "runs" / f"{UNKNOWN_UUID}.json")
                    assert reviewed["resolution"]["model"] == CANONICAL_MODEL
                    assert reviewed["resolution"]["sources"]["model_from"] == "alias"
                    assert unresolved["resolution"]["sources"]["model_from"] == "unknown"
                    assert reviewed["summary"]["task"]["id"] != unresolved["summary"]["task"]["id"]
            if fixture_out:
                shutil.copyfile(archive, fixture_out)
        finally:
            os.chdir(original_cwd)
    print("Passed ZIP packaging, validation, registry review, bot PR retry, and dashboard data generation.")


def expect_error(call) -> None:
    try:
        call()
    except bot.SubmissionError:
        return
    raise AssertionError("The invalid submission was accepted.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packer", type=Path)
    parser.add_argument("--site-data", type=Path)
    parser.add_argument("--fixture-out", type=Path, help="Keep a copy of the synthetic ZIP for a live smoke test.")
    args = parser.parse_args()
    check(args.packer.resolve(), args.site_data.resolve() if args.site_data else None,
          args.fixture_out.resolve() if args.fixture_out else None)
