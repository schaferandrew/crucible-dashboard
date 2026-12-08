"""Replay hidden graders with an offline, disposable filesystem and process namespace."""

from __future__ import annotations

import json
import os
import subprocess
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from crucible import workspace

PREPARED_IMAGE = os.environ.get("CRUCIBLE_GRADER_IMAGE")
IMAGE = PREPARED_IMAGE or "crucible-submission-grader:local"


@cache
def build_image() -> None:
    if PREPARED_IMAGE and subprocess.run(["docker", "image", "inspect", IMAGE],
                                         capture_output=True, timeout=30).returncode == 0:
        return
    dockerfile = Path(__file__).with_name("submission-grader.Dockerfile")
    subprocess.run(["docker", "build", "-f", str(dockerfile), "-t", IMAGE, str(workspace.REPO_ROOT)],
                   check=True, timeout=1200)


def score_hidden(request: Path) -> dict:
    build_image()
    name = f"crucible-grader-{uuid4()}"
    # No workflow token, repository checkout, Docker socket, or other host mount
    # is passed through. The image contains the pinned grader and seeded dependencies.
    command = [
        "docker", "run", "--rm", "--name", name, "--network", "none", "--read-only",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--pids-limit", "128",
        "--memory", "3g", "--cpus", "2", "--tmpfs", "/tmp:rw,exec,nosuid,nodev,size=1g",
        "--mount", f"type=bind,src={request.resolve()},dst=/evidence-input,readonly", IMAGE,
    ]
    try:
        with TemporaryDirectory() as folder:
            stdout = Path(folder) / "stdout"
            with stdout.open("wb") as stream:
                subprocess.run(command, check=True, timeout=1800, stdout=stream, stderr=subprocess.PIPE)
            if stdout.stat().st_size > 5 * 1024 * 1024:
                raise RuntimeError("The grader response exceeds its size limit.")
            return json.loads(stdout.read_bytes())
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or b"").decode("utf-8", errors="replace")[-1000:]
        raise RuntimeError(f"Offline grader exited with status {exc.returncode}: {detail}") from exc
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], check=False, timeout=15,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        raise
