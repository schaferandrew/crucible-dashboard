"""Exercise evidence ZIPs from the current packager against the dashboard importer."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from crucible import graders, runrecord, submit, versioning, workspace
from tests.records import run_meta, write_run

from import_submission import import_zip


def check_image_failure(root: Path) -> None:
    image_task = "sports-fan-from-photo"
    timeout_task = "logic-and-game-puzzles"
    runs = []
    for index, (task, outcome) in enumerate((
        (image_task, {"status": "harness_error", "returncode": 1,
                      "invalid": {"reason": "Harness error", "marked_at": "2026-01-01T00:00:00Z"}}),
        (timeout_task, {"status": "timeout", "timed_out": True, "returncode": 1}),
    ), 1):
        uuid = f"20000000-0000-4000-8000-{index:012d}"
        record = run_meta(task, run_uuid=uuid, **outcome)
        record["task"].update(versioning.task_identity(workspace.load_task(task)))
        runs.append(write_run(root / task, record, ""))

    archive = root / "image-failure.zip"
    submit.package(runs, archive)
    target = root / "image-failure-bundle"
    target.mkdir()
    result = import_zip(archive, target, "contributor")
    assert result.added == result.scores_added == 1
    assert result.skipped_image_runs == ("20000000-0000-4000-8000-000000000001",)
    score, = target.glob("scores/*/*.json")
    assert runrecord.read_json(score)["score"] == 0


def check(all_graders: bool = False) -> None:
    with TemporaryDirectory() as folder:
        root = Path(folder)
        check_image_failure(root)
        runs = []
        hidden = sorted(path.parent.name for path in graders.GRADERS_DIR.glob("*/grader.yaml")) if all_graders else [
            "php-booking-to-ruby", "js-to-typescript-port",
        ]
        names = ["calendar-free-at-330", "two-calendar-slots-json", "login-recovery", *hidden]
        for index, name in enumerate(names, 1):
            prompt = workspace.load_task(name)
            uuid = f"10000000-0000-4000-8000-{index:012d}"
            record = run_meta(name, run_uuid=uuid)
            record["task"].update(versioning.task_identity(prompt))
            record["harness"]["id"] = "pi"
            answer = "ANSWER: free" if name == "calendar-free-at-330" else "FAILURE: wrong password"
            if name == "two-calendar-slots-json":
                answer = ""  # This rubric reads the file even when the harness emitted no answer.
            run = write_run(root / name, record, answer)
            runs.append(run)
            state = run / "workspace"
            state.mkdir()
            if name == "calendar-free-at-330":
                tool = next(c for c in prompt["checks"] if c["type"] == "tool_calls")["items"][0]["tool"]
                runrecord.write_json(run / "session.json", [{"type": "toolCall", "name": tool, "args": {}}])
            elif name == "two-calendar-slots-json":
                (state / "slots.json").write_text('{"slots": []}')
            elif name == "login-recovery":
                workspace._copy_into(workspace.REPOS_DIR / prompt["repo"], state, contents_only=True)
                for fixture in workspace.fixture_names(prompt):
                    workspace._copy_into(workspace.FIXTURES_DIR / fixture, state)
                audit = state / ".crucible" / "audit.jsonl"
                audit.parent.mkdir(exist_ok=True)
                previous = "genesis"
                with audit.open("w") as output:
                    for seq, event in enumerate(("login_failed", "reset_requested", "password_reset",
                                                 "login_success", "dashboard_ok"), 1):
                        line = json.dumps({"seq": seq, "prev": previous, "event": event,
                                           "user": "testuser", "session": "test-session"})
                        output.write(line + "\n")
                        previous = hashlib.sha256(line.encode()).hexdigest()
            else:
                if prompt.get("repo"):
                    shutil.copytree(workspace.REPOS_DIR / prompt["repo"], state, dirs_exist_ok=True)
                shutil.copytree(graders.GRADERS_DIR / name / "solution", state, dirs_exist_ok=True)

        zip_path = root / "results.zip"
        assert submit.package(runs, zip_path) == len(names)
        with ZipFile(zip_path) as archive:
            members = archive.namelist()
            assert any(name.endswith("/workspace/slots.json") for name in members)
            assert any(name.endswith("/workspace/.crucible/audit.jsonl") for name in members)
            assert not any(name.endswith("/session.json") or "/.git/" in name for name in members)
        target = root / "bundle"
        target.mkdir()
        result = import_zip(zip_path, target, "contributor")
        assert result.added == result.scores_added == len(names)
        assert {entry.name for entry in target.iterdir()} == {"runs", "outputs", "scores"}
        failures = []
        for index, name in enumerate(names, 1):
            if index < 3:  # text and file fixtures above intentionally earn partial credit
                continue
            score, = target.glob(f"scores/*/10000000-0000-4000-8000-{index:012d}.*.json")
            value = runrecord.read_json(score)["score"]
            if value != 10:
                failures.append(f"{name} scored {value}/10")
            print(f"{name}: {value}/10", flush=True)
        assert not failures, "; ".join(failures)
        if not all_graders:
            assert import_zip(zip_path, target, "contributor").added == 0
        print(f"Replayed three context checks and {len(hidden)} hidden graders.")


if __name__ == "__main__":
    check(all_graders="--all-graders" in sys.argv[1:])
