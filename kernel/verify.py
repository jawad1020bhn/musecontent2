#!/usr/bin/env python3
"""Independent, fail-closed verification of the harness evidence.

The verifier deliberately does not create or repair evidence.  It reports missing,
unsafe, changed, or unconsumed artifacts instead.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

from run import (ROOT, approval_file, load_state, read_receipts, sha256, stage_ids,
                 state_path, verify_chain)
from schema import validate_named

HASH_RE = re.compile(r"^[0-9a-f]{64}$")
COVERED_FOLDERS = (
    "kernel", "skills", "locks", "scripts", "tests", "agents",
    "templates", "prompts", "library", "inputs/reference-videos",
)
COVERED_FILES = (
    "AGENTS.md", "README.md", "harness-manifest.yaml",
)
# install_report.json and bootstrap.log are runtime outputs.  They are required
# separately by the BOOTSTRAP gate; covering bootstrap.log would make the
# bootstrap process invalidate its own manifest while appending to the log.
APPROVAL_GATES = {"style": "DESIGN", "first_frame": "FIRST_FRAME", "publish": "PACKAGE"}


def _relative_file(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def _covered_files() -> set[str]:
    covered = set(COVERED_FILES)
    for folder in COVERED_FOLDERS:
        directory = ROOT / folder
        if not directory.is_dir():
            continue
        for path in directory.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts or path.suffix == ".pyc":
                continue
            covered.add(_relative_file(path))
    return covered


def _safe_relative(relative: str) -> Path | None:
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != relative:
        return None
    return path


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def verify_manifest() -> list[str]:
    """Verify the kernel manifest and every covered file's current hash."""
    path = ROOT / "MANIFEST.sha256"
    if not path.is_file():
        return ["MANIFEST.sha256 is missing"]
    errors: list[str] = []
    seen: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            expected, relative = line.split(None, 1)
            relative = relative.strip()
        except ValueError:
            errors.append(f"manifest line {number} is malformed")
            continue
        if not HASH_RE.fullmatch(expected):
            errors.append(f"manifest line {number} has invalid SHA-256")
        rel = _safe_relative(relative)
        if rel is None:
            errors.append(f"manifest line {number} has unsafe/non-canonical path: {relative}")
            continue
        normalized = rel.as_posix()
        if normalized == "MANIFEST.sha256":
            errors.append("manifest must not list itself")
            continue
        if normalized in seen:
            errors.append(f"manifest duplicate path: {normalized}")
        seen.add(normalized)
        target = ROOT / rel
        if not _inside(target, ROOT):
            errors.append(f"manifest path escapes repository: {normalized}")
            continue
        if not target.is_file():
            errors.append(f"manifest missing file: {normalized}")
        elif sha256(target) != expected:
            errors.append(f"manifest hash mismatch: {normalized}")
    covered = _covered_files()
    for relative in sorted(covered - seen):
        errors.append(f"manifest does not cover {relative}")
    for relative in sorted(seen - covered):
        errors.append(f"manifest lists unexpected path: {relative}")
    try:
        harness = json.loads((ROOT / "harness-manifest.yaml").read_text(encoding="utf-8"))
        if (not isinstance(harness, dict) or harness.get("schema_version") != "1.0"
                or not isinstance(harness.get("creative_render_authorized"), bool)):
            errors.append("harness-manifest.yaml is invalid")
    except (OSError, json.JSONDecodeError) as error:
        errors.append(f"harness-manifest.yaml cannot be parsed: {error}")
    return errors


def verify_reference_rights() -> list[str]:
    path = ROOT / "inputs" / "reference-videos" / "RIGHTS.json"
    if not path.is_file():
        return ["inputs/reference-videos/RIGHTS.json is missing"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        return [f"reference RIGHTS.json is invalid: {error}"]
    errors: list[str] = []
    files = data.get("files", {}) if isinstance(data, dict) else {}
    if not isinstance(files, dict) or len(files) != 3:
        errors.append("exactly three vendored reference videos must be declared")
        files = files if isinstance(files, dict) else {}
    for name, expected in files.items():
        rel = _safe_relative(name)
        target = path.parent / rel if rel is not None else path.parent / "__invalid__"
        if rel is None or not _inside(target, path.parent) or not target.is_file() or sha256(target) != expected:
            errors.append(f"reference missing/hash mismatch: {name}")
    actual = {p.name for p in path.parent.glob("*.mp4") if p.is_file()}
    if actual != set(files):
        errors.append("reference MP4 files and RIGHTS.json declarations differ")
    return errors


def verify_brief(run: Path) -> list[str]:
    errors: list[str] = []
    state = load_state(run)
    brief_path = run / "01-inputs" / "brief.json"
    approval_path = run / "00-admin" / "brief-approval.json"
    if not brief_path.is_file() or not approval_path.is_file():
        return ["initialized run is missing its brief or brief approval"]
    try:
        brief = json.loads(brief_path.read_text(encoding="utf-8"))
        approval = json.loads(approval_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        return [f"brief or brief approval is invalid JSON: {error}"]
    errors.extend(validate_named(brief, "brief"))
    errors.extend(validate_named(approval, "brief-approval"))
    if brief != state["brief"]:
        errors.append("state brief differs from 01-inputs/brief.json")
    if approval.get("approver") != "human" or approval.get("decision") != "approve":
        errors.append("brief approval is not explicit human approval")
    if approval.get("brief_sha256") != sha256(brief_path):
        errors.append("brief approval hash mismatch")
    if state["brief_approval_sha256"] != sha256(approval_path):
        errors.append("state brief approval hash mismatch")
    return errors


def _publish_approval_hashes(run: Path) -> set[str]:
    path = approval_file(run, "publish")
    if not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return set(data.get("approved_sha256", []))
    except (OSError, json.JSONDecodeError, TypeError):
        return set()


def verify_approvals(run: Path) -> list[str]:
    """Validate approval files and, once consumed, their reducer records."""
    errors: list[str] = []
    state = load_state(run)
    try:
        current_index = stage_ids().index(state["stage"])
    except ValueError:
        return ["state contains an unknown stage"]
    for gate, gate_stage in APPROVAL_GATES.items():
        path = approval_file(run, gate)
        records = [row for row in state.get("approvals", []) if row.get("gate") == gate]
        required = current_index > stage_ids().index(gate_stage) or bool(records)
        if not path.is_file():
            if required:
                errors.append(f"required {gate} approval file is missing")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            errors.append(f"{gate} approval is invalid JSON: {error}")
            continue
        errors.extend(validate_named(data, "approval"))
        if (data.get("approver") != "human" or data.get("stage") != gate
                or data.get("decision") != "approve"):
            errors.append(f"invalid approver/stage/decision in {path.relative_to(run)}")
        approved_hashes = set(data.get("approved_sha256", []))
        if len(data.get("approved_paths", [])) != len(data.get("approved_sha256", [])):
            errors.append(f"approval path/hash count mismatch in {path.relative_to(run)}")
        for artifact, expected in zip(data.get("approved_paths", []), data.get("approved_sha256", [])):
            rel = _safe_relative(artifact)
            target = run / rel if rel is not None else run / "__invalid__"
            if (rel is None or not _inside(target, run) or not target.is_file()
                    or sha256(target) != expected):
                errors.append(f"approval artifact missing/hash mismatch: {artifact}")
            if gate in {"style", "first_frame"} and target.suffix.lower() != ".png":
                errors.append(f"STYLE/FIRST-FRAME approval does not bind a PNG: {artifact}")
            if gate == "first_frame" and artifact != "04-design/first-frame.png":
                # The complete approval is checked by the reducer; this check
                # ensures the required frame itself is among the bindings.
                if "04-design/first-frame.png" not in data.get("approved_paths", []):
                    errors.append("FIRST-FRAME approval does not bind first-frame.png")
            if required and not any(row.get("artifact_sha256") == expected
                                    and row.get("approver") == "human"
                                    and row.get("decision") == "approve" for row in records):
                errors.append(f"approval file has no reducer-recorded approval: {gate} {artifact}")
        if gate == "first_frame" and "04-design/first-frame.png" not in data.get("approved_paths", []):
            errors.append("FIRST-FRAME approval does not bind first-frame.png")
        if gate == "publish":
            required_paths = {"09-publish/final.mp4", "09-publish/cover.png",
                              "09-publish/captions.ass", "09-publish/metadata.json",
                              "09-publish/checklist.md"}
            if not required_paths.issubset(set(data.get("approved_paths", []))):
                errors.append("publish approval does not bind the complete publish package")
        for row in records:
            if row.get("artifact_sha256") not in approved_hashes:
                errors.append(f"state approval is not bound by current {gate} approval file")
    return errors


def _run_artifact(run: Path, value: str) -> Path | None:
    path = Path(value)
    target = path.resolve() if path.is_absolute() else (run / path).resolve()
    return target if _inside(target, run) else None


def _input_artifact(value: str) -> Path | None:
    path = Path(value)
    target = path.resolve() if path.is_absolute() else (ROOT / path).resolve()
    return target if _inside(target, ROOT) else None


def _terminal_publish_hash(run: Path, state: dict, receipt: dict) -> bool:
    output = receipt.get("output_path")
    if not output or not output.replace("\\", "/").startswith("09-publish/"):
        return False
    digest = receipt.get("output_sha256")
    if digest == state.get("lineage", {}).get("final_mp4_sha256"):
        return True
    return digest in _publish_approval_hashes(run)


def audit_receipts(run: Path, require_consumption: bool = False) -> dict:
    """Audit receipt files without trusting their claims about current bytes.

    ``state.json`` is the one intentionally mutable input.  Its historical hash
    remains in the receipt, but requiring it to equal the current state would
    make every normal stage transition fail verification.
    """
    state = load_state(run)
    errors: list[str] = []
    try:
        verify_chain(run)
        receipts = read_receipts(run)
    except (RuntimeError, ValueError, OSError, json.JSONDecodeError) as error:
        return {"errors": [str(error)], "unconsumed": [], "failed": [], "receipts": []}
    if not receipts:
        errors.append("invocation log is empty")
    failed: list[str] = []
    for number, receipt in enumerate(receipts, 1):
        if receipt["exit_code"] != 0:
            failed.append(receipt["receipt_id"])
        if receipt["stage"] not in stage_ids():
            errors.append(f"receipt {number} has unknown stage")
        if Path(receipt["cwd"]).resolve() != ROOT.resolve():
            errors.append(f"receipt {number} has unexpected cwd")
        for kind in ("stdout", "stderr"):
            target = _run_artifact(run, receipt[f"{kind}_path"])
            if target is None or not target.is_file() or sha256(target) != receipt[f"{kind}_sha256"]:
                errors.append(f"receipt {number} {kind} log missing/unsafe/hash mismatch")
        output_path = receipt.get("output_path")
        output_hash = receipt.get("output_sha256")
        if bool(output_path) != bool(output_hash):
            errors.append(f"receipt {number} output path/hash are not both present or both null")
        if output_path:
            target = _run_artifact(run, output_path)
            if target is None or not target.is_file() or sha256(target) != output_hash:
                errors.append(f"receipt {number} output missing/unsafe/hash mismatch")
            if target is not None and (target == state_path(run).resolve()
                                       or "00-admin" in target.relative_to(run).parts):
                errors.append(f"receipt {number} output targets protected admin state")
        for value, expected in zip(receipt["input_paths"], receipt["input_hashes"]):
            target = _input_artifact(value)
            if target is None or not target.is_file():
                errors.append(f"receipt {number} input missing/unsafe: {value}")
                continue
            # State changes at every normal advance; all other inputs are
            # expected to remain byte-identical for historical verification.
            if target == state_path(run).resolve():
                continue
            if sha256(target) != expected:
                errors.append(f"receipt {number} input hash mismatch: {value}")
    unconsumed: list[str] = []
    if require_consumption:
        for index, receipt in enumerate(receipts):
            digest = receipt.get("output_sha256")
            if not digest:
                continue
            if any(digest in later["input_hashes"] for later in receipts[index + 1:]):
                continue
            if _terminal_publish_hash(run, state, receipt):
                continue
            unconsumed.append(receipt["receipt_id"])
        errors.extend(f"tool output not consumed downstream: {receipt_id}" for receipt_id in unconsumed)
    return {"errors": errors, "unconsumed": unconsumed, "failed": failed, "receipts": receipts}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir")
    args = parser.parse_args()
    errors = verify_manifest() + verify_reference_rights()
    audit: dict | None = None
    if args.run_dir:
        run = Path(args.run_dir).resolve()
        try:
            errors.extend(verify_brief(run))
            errors.extend(verify_approvals(run))
            audit = audit_receipts(run, require_consumption=True)
            errors.extend(audit["errors"])
            if audit["failed"]:
                errors.append("failed invocation receipts present: " + ", ".join(audit["failed"]))
        except (RuntimeError, ValueError, OSError, json.JSONDecodeError) as error:
            errors.append(str(error))
    result = {"ok": not errors, "errors": errors}
    if audit is not None:
        result["receipts"] = len(audit["receipts"])
        result["unconsumed_output_hashes"] = audit["unconsumed"]
        result["failed_receipts"] = audit["failed"]
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
