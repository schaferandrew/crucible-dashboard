"""Validate a community ZIP and add its new records to a dashboard bundle."""

from __future__ import annotations

import argparse
import json
import re
import stat
import zlib
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

from crucible import bundle, checks, manifest, provenance, registry, runrecord, submission_evidence, versioning, workspace
from crucible.sitedata.build import safe_resolve

from submission_sandbox import score_hidden

MAX_ZIP_BYTES = 20 * 1024 * 1024
MAX_EXPANDED_BYTES = 64 * 1024 * 1024
MAX_MEMBER_BYTES = 5 * 1024 * 1024
MAX_MEMBERS = 1000
UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
MONTH = r"[0-9]{4}-(?:0[1-9]|1[0-2])"
RUN = re.compile(rf"runs/({MONTH})/({UUID})\.json")
SCORE = re.compile(rf"scores/({MONTH})/({UUID})\.r([1-9][0-9]*)\.(checks|hidden_tests)\.json")
OUTPUT = re.compile(rf"outputs/({UUID})\.txt")
EVIDENCE = re.compile(rf"evidence/({UUID})/(manifest\.json|workspace/.+)")
HASH = re.compile(r"sha256:[0-9a-f]{64}")
LOGIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")
TASK = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


class SubmissionError(ValueError):
    """A bundle the contributor can correct and resubmit."""


class VerificationError(SubmissionError):
    """The pinned verifier could not reproduce every score in the batch."""


@dataclass(frozen=True)
class ImportResult:
    added: int
    unresolved_runs: tuple[str, ...] = ()
    scores_added: int = 0
    skipped_image_runs: tuple[str, ...] = ()


def failed_image_run(record: dict) -> bool:
    outcome = record["outcome"]
    if outcome.get("status") != "harness_error" or not outcome.get("invalid"):
        return False
    task_id = record["task"]["id"]
    if not TASK.fullmatch(task_id):
        return False
    try:
        return bool(workspace.image_names(workspace.load_task(task_id)))
    except FileNotFoundError:
        return False


def read_archive(path: Path) -> tuple[dict[str, str], dict[str, dict[str, bytes]]]:
    if path.stat().st_size > MAX_ZIP_BYTES:
        raise SubmissionError("The ZIP exceeds 20 MiB.")
    files = {}
    evidence = {}
    seen = set()
    try:
        with ZipFile(path) as archive:
            members = archive.infolist()
            if len(members) > MAX_MEMBERS or sum(info.file_size for info in members) > MAX_EXPANDED_BYTES:
                raise SubmissionError("The ZIP exceeds the file count or expanded size limit.")
            for info in members:
                name = info.filename
                kind = stat.S_IFMT(info.external_attr >> 16)
                section = EVIDENCE.fullmatch(name)
                if (name != info.orig_filename or kind not in {0, stat.S_IFREG} or name in seen
                        or (not section and not any(pattern.fullmatch(name) for pattern in (RUN, SCORE, OUTPUT)))):
                    raise SubmissionError("The ZIP contains an unexpected, duplicate, or non-regular file.")
                seen.add(name)
                if info.compress_type not in {ZIP_STORED, ZIP_DEFLATED}:
                    raise SubmissionError("Use standard ZIP compression.")
                if info.file_size > MAX_MEMBER_BYTES or info.flag_bits & 1:
                    raise SubmissionError("Use unencrypted files no larger than 5 MiB each.")
                with archive.open(info) as member:
                    data = member.read(MAX_MEMBER_BYTES + 1)
                    if len(data) != info.file_size:
                        raise SubmissionError("A ZIP member has an invalid size.")
                    if section:
                        uuid, relative = section.groups()
                        try:
                            submission_evidence.relative_path(relative)
                        except ValueError as exc:
                            raise SubmissionError("Invalid verification evidence path.") from exc
                        evidence.setdefault(uuid, {})[relative] = data
                    else:
                        files[name] = data.decode("utf-8")
    except (BadZipFile, EOFError, NotImplementedError, RuntimeError, UnicodeError, zlib.error) as exc:
        raise SubmissionError("Use a valid ZIP containing UTF-8 records and outputs.") from exc
    return files, evidence


def read_record(text: str, kind: str, path: str) -> dict:
    def invalid_number(_):
        raise ValueError("Non-finite JSON number")

    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate JSON field")
        return result

    try:
        record = json.loads(text, parse_constant=invalid_number, object_pairs_hook=unique)
        if not isinstance(record, dict) or "local" in record:
            raise ValueError("Expected a public record")
        # Reject exponent overflow (for example, 1e10000) as well as JSON NaN literals.
        json.dumps(record, allow_nan=False, ensure_ascii=False).encode("utf-8")
        problems = bundle.record_problems(kind, record, strict=kind == "run")
    except (ValueError, TypeError, RecursionError) as exc:
        raise SubmissionError(f"{path} is not a valid public JSON record.") from exc
    if problems:
        raise SubmissionError(f"{path} does not match the {kind} schema.")
    return record


def validate_records(files: dict[str, str]) -> tuple[dict[str, tuple[str, dict, str | None]], dict[str, list[dict]]]:
    records = {}
    scores: dict[str, list[dict]] = {}
    used = set()
    for path, text in files.items():
        match = RUN.fullmatch(path)
        if not match:
            continue
        month, uuid = match.groups()
        record = read_record(text, "run", path)
        if uuid in records or record["run_uuid"] != uuid or bundle.month(record) != month:
            raise SubmissionError(f"{path} has a duplicate or mismatched run identity.")
        out = f"outputs/{uuid}.txt"
        ref = record.get("output_ref")
        if ref is not None and (ref != out or out not in files):
            raise SubmissionError(f"{path} refers to a missing or invalid output.")
        output = files[out] if ref is not None else None
        content_hash = record["provenance"]["content_hash"]
        if not HASH.fullmatch(content_hash) or content_hash != bundle.content_hash(record, output):
            raise SubmissionError(f"{path} does not match its content hash.")
        records[uuid] = (month, record, output)
        used.add(path)
        if ref is not None:
            used.add(out)
    if not records:
        raise SubmissionError("The ZIP contains no run records.")

    for path, text in files.items():
        match = SCORE.fullmatch(path)
        if not match:
            continue
        month, uuid, _, _ = match.groups()
        record = read_record(text, "score", path)
        if uuid not in records or records[uuid][0] != month or path.rsplit("/", 1)[-1] != bundle.score_name(record):
            raise SubmissionError(f"{path} does not match a run and score identity in this ZIP.")
        scores.setdefault(uuid, []).append(record)
        used.add(path)
    if used != files.keys():
        raise SubmissionError("The ZIP contains output files without a matching run reference.")
    return records, scores


def rescore(record: dict, output: str | None, scratch: Path, evidence: dict[str, bytes] | None = None) -> dict:
    """Reproduce the rubric from the answer and its allowed evidence."""
    task = record["task"]
    task_id = task.get("id")
    if not isinstance(task_id, str) or not TASK.fullmatch(task_id):
        raise VerificationError("Invalid task ID.")
    try:
        prompt = workspace.load_task(task_id)
    except FileNotFoundError as exc:
        raise VerificationError("Task is unavailable in the pinned Crucible release.") from exc
    if bundle.harness_problem(record):
        raise VerificationError("The harness is incompatible with the task.")
    identity = versioning.task_identity(prompt)
    if any(task.get(key) != identity[key] for key in ("version", "content_hash", "rubric_version", "rubric_hash")):
        raise VerificationError("Task or rubric differs from the pinned verifier.")
    if not checks.fully_checked(prompt):
        raise VerificationError("This rubric does not have a deterministic scorer.")
    outcome = record.get("outcome") or {}
    timed_out = outcome.get("status") == "timeout" and outcome.get("timed_out") is True
    if output is None and not evidence and not timed_out:
        raise VerificationError("The ZIP has no final answer for this run.")

    with TemporaryDirectory(dir=scratch) as folder:
        request = Path(folder) / "input"
        request.mkdir()
        evidence_dir = request / "evidence" if evidence else None
        if evidence_dir is not None:
            for relative, data in evidence.items():
                target = evidence_dir / relative
                if target.is_dir() or any(parent.is_file() for parent in target.parents):
                    raise VerificationError("Evidence files and directories conflict.")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        run_dir = Path(folder) / "run"
        run_dir.mkdir()
        try:
            if prompt.get("grader"):
                # Validate evidence in the trusted process before launching the grader.
                submission_evidence.restore(prompt, evidence_dir, run_dir)
                runrecord.write_json(request / "request.json", {"record": record, "output": output})
                # The mount is read-only and readable by the container's unprivileged user.
                request.chmod(0o755)
                for entry in request.rglob("*"):
                    entry.chmod(0o755 if entry.is_dir() else 0o644)
                response = score_hidden(request)
                if "invalid" in response:
                    raise ValueError("The offline grader rejected the evidence.")
                score = response["score"]
            else:
                score = submission_evidence.score(record, output, prompt, evidence_dir, run_dir)
        except (ValueError, RecursionError) as exc:
            raise VerificationError(str(exc)) from exc
        expected_method = "hidden_tests" if prompt.get("grader") else "checks"
        if (score.get("run_uuid") != record["run_uuid"] or score.get("method") != expected_method
                or score.get("rubric_hash") != identity["rubric_hash"]
                or score.get("rubric_version") != identity["rubric_version"]
                or score.get("scale") != 10 or type(score.get("score")) not in (int, float)
                or not 0 <= score["score"] <= 10):
            raise VerificationError("The verifier did not produce a valid score for this run and rubric.")
        score["crucible_version"] = provenance.crucible_version()
        return score


def import_zip(
    path: Path, target: Path, submitter: str, *, backfill_only: bool = False,
) -> ImportResult:
    if not LOGIN.fullmatch(submitter):
        raise SubmissionError("Expected a GitHub login for the submitter.")
    if not target.is_dir():
        raise SubmissionError("The destination bundle directory does not exist.")
    submitter = submitter.lower()
    files, evidence = read_archive(path)
    records, submitted_scores = validate_records(files)
    if not evidence.keys() <= records.keys():
        raise SubmissionError("Verification evidence must belong to a run in this ZIP.")
    known = bundle.known_entries(target)
    backfilled = set()
    reg = registry.load(target) if (target / "registry").is_dir() else registry.load()
    unresolved = []
    skipped_image_runs = []
    failures = []
    # Verify the complete ZIP in staging before changing the bundle.
    with TemporaryDirectory(dir=target.parent) as folder:
        staging = Path(folder)
        publisher = bundle.Publisher(staging, staging / "outputs", submitter=submitter)
        for uuid, (month, record, output) in records.items():
            existing = known.get(uuid)
            if existing and (existing.get("submitter") or "").lower() != submitter:
                raise SubmissionError(f"Run {uuid} is already published under another owner.")
            content_hash = record["provenance"]["content_hash"]
            verdict, _ = manifest.decide(existing, content_hash)
            if verdict == manifest.REJECT:
                raise SubmissionError(f"Run {uuid} conflicts with a published run.")
            if backfill_only and verdict == manifest.ADD:
                raise SubmissionError(f"Run {uuid} must already be published for a score backfill.")
            if (not backfill_only and output is None and uuid not in evidence
                    and uuid not in submitted_scores and failed_image_run(record)):
                skipped_image_runs.append(uuid)
                continue
            try:
                score = rescore(record, output, staging, evidence.get(uuid))
                for claim in submitted_scores.get(uuid, []):
                    if any(claim.get(key) != score.get(key) for key in ("method", "rubric_version", "rubric_hash", "score", "scale")):
                        raise VerificationError("A submitted score differs from the reproduced score or rubric.")
            except VerificationError as exc:
                task_id = record["task"].get("id")
                description = f" ({task_id})" if isinstance(task_id, str) and TASK.fullmatch(task_id) else ""
                failures.append(f"- `{uuid}`{description}: {exc}")
                continue
            score_path = target / "scores" / month / bundle.score_name(score)
            if existing:
                if score_path.exists():
                    continue
                backfilled.add(uuid)
            record["provenance"] = {
                **runrecord.null_provenance(),
                "content_hash": content_hash,
                "submitter": {"login": submitter},
                "verification": {"score": "rescored", "metrics": "self-reported"},
            }
            if safe_resolve(reg, record).sources.get("model_from") == "unknown":
                unresolved.append(uuid)
            publisher.add(record, output, [score], [])
        if failures:
            raise VerificationError(f"Could not verify {len(failures)} run(s). First 100 failures:\n\n" + "\n".join(failures[:100]))
        if len(skipped_image_runs) == len(records):
            raise VerificationError("The ZIP contains only image runs that ended in harness errors without answers.")
        if not publisher.counts["scores"]:
            return ImportResult(0, skipped_image_runs=tuple(skipped_image_runs))
        if publisher.errors or bundle.check_folder(staging, staging / "outputs"):
            raise SubmissionError("One or more records failed validation after scoring.")
        # Stage complete records for validation, then publish only scores for known runs.
        moves = []
        for file in staging.rglob("*"):
            relative = file.relative_to(staging)
            if file.is_file() and (relative.parts[0] == "scores" or file.stem not in backfilled):
                moves.append((file, target / relative))
        if any(dest.exists() or dest.is_symlink() for _, dest in moves):
            raise SubmissionError("A destination file already exists.")
        written = []
        try:
            for source, dest in moves:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.hardlink_to(source)
                written.append(dest)
            if (target / manifest.FILE).is_file():
                indexed = bundle.scan(target)
                for uuid, entry in indexed.items():
                    entry["submitter"] = known.get(uuid, {}).get("submitter") or entry["submitter"]
                staged_manifest = staging / manifest.FILE
                staged_manifest.write_text(manifest.dump({**manifest.empty(), "runs": indexed}), encoding="utf-8")
                staged_manifest.replace(target / manifest.FILE)
        except OSError:
            for dest in written:
                dest.unlink()
            raise
    return ImportResult(publisher.counts["runs"] - len(backfilled), tuple(sorted(unresolved)),
                        publisher.counts["scores"], tuple(skipped_image_runs))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("--bundle", type=Path, default=Path("bundle"))
    parser.add_argument("--submitter", required=True)
    args = parser.parse_args()
    try:
        result = import_zip(args.zip, args.bundle, args.submitter)
    except (SubmissionError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Added {result.added} new runs and {result.scores_added} scores.")
    for uuid in result.unresolved_runs:
        print(f"No dashboard registry model matched run {uuid}.")
    for uuid in result.skipped_image_runs:
        print(f"Skipped image run {uuid}: harness error without a final answer.")


if __name__ == "__main__":
    main()
