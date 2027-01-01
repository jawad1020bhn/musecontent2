#!/usr/bin/env python3
"""Deterministic stage reducer and hash-chained invocation receipts (stdlib only)."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from schema import validate_named

ROOT = Path(__file__).resolve().parents[1]
ZERO = "0" * 64
HASH_RE = re.compile(r"^[0-9a-f]{64}$")


class RunError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def git_head() -> str:
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, capture_output=True)
    if result.returncode:
        raise RunError(result.stderr.strip())
    return result.stdout.strip()


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def stages() -> list[dict]:
    return json.loads((ROOT / "kernel" / "stages.json").read_text(encoding="utf-8"))["stages"]


def stage_ids() -> list[str]:
    return [stage["id"] for stage in stages()]


def next_stage(stage: str) -> str | None:
    for item in stages():
        if item["id"] == stage:
            return item["next"]
    raise RunError(f"unknown stage {stage}")


def admin(run: Path) -> Path:
    return run / "00-admin"


def state_path(run: Path) -> Path:
    return admin(run) / "state.json"


def trace_path(run: Path) -> Path:
    return admin(run) / "trace.jsonl"


def inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def safe_input(path: Path) -> Path:
    path = path.resolve()
    if not inside(path, ROOT) or not path.is_file():
        raise RunError(f"input must be an existing file inside {ROOT}: {path}")
    return path


def safe_output(path: Path) -> Path:
    path = path.resolve()
    if not inside(path, ROOT):
        raise RunError(f"output must stay inside {ROOT}: {path}")
    return path


def load_state(run: Path) -> dict:
    path = state_path(run)
    if not path.is_file():
        raise RunError(f"missing state: {path}")
    state = json.loads(path.read_text(encoding="utf-8"))
    errors = validate_named(state, "state")
    if errors:
        raise RunError("state schema FAIL: " + "; ".join(errors))
    if state["stage"] not in stage_ids():
        raise RunError(f"unknown stage in state: {state['stage']}")
    lock = state["director_lock"]
    if (lock["director_id"] != state["director_id"]
            or Path(lock["run_dir"]).resolve() != run.resolve()):
        raise RunError("director lock does not match this run")
    if not HASH_RE.fullmatch(state["brief_approval_sha256"]):
        raise RunError("invalid brief approval hash in state")
    manifest = ROOT / "MANIFEST.sha256"
    if not manifest.is_file():
        raise RunError("missing MANIFEST.sha256; cannot authenticate this run")
    if state["kernel_manifest_sha256"] != sha256(manifest):
        raise RunError("kernel manifest changed; run state is no longer authenticated")
    return state


def save_state(run: Path, state: dict) -> None:
    errors = validate_named(state, "state")
    if errors:
        raise RunError("refusing invalid state: " + "; ".join(errors))
    path = state_path(run)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def manifest_hash() -> str:
    path = ROOT / "MANIFEST.sha256"
    if not path.is_file():
        raise RunError("missing MANIFEST.sha256")
    return sha256(path)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def validate_brief(brief_path: Path, approval_path: Path) -> tuple[dict, str]:
    brief_path = safe_input(brief_path)
    approval_path = safe_input(approval_path)
    brief = read_json(brief_path)
    errors = validate_named(brief, "brief")
    if errors:
        raise RunError("brief schema FAIL: " + "; ".join(errors))
    approval = read_json(approval_path)
    errors = validate_named(approval, "brief-approval")
    if errors:
        raise RunError("brief approval schema FAIL: " + "; ".join(errors))
    if approval["approver"] != "human" or approval["decision"] != "approve":
        raise RunError("brief requires explicit human approval")
    if approval["brief_sha256"] != sha256(brief_path):
        raise RunError("brief approval hash does not match brief")
    return brief, sha256(approval_path)


def init_run(args: argparse.Namespace) -> int:
    # Verify the kernel before creating any run file.
    from verify import verify_manifest
    errors = verify_manifest()
    if errors:
        raise RunError("kernel manifest FAIL: " + "; ".join(errors))
    run = Path(args.run_dir).resolve()
    if not inside(run, ROOT):
        raise RunError(f"run directory must be inside {ROOT}")
    if run.exists() and any(run.iterdir()):
        raise RunError(f"run directory is not empty: {run}")
    brief, approval_hash = validate_brief(Path(args.brief), Path(args.brief_approval))
    for folder in ("00-admin", "01-inputs", "02-research", "03-script", "04-design",
                   "05-assets", "06-code", "07-renders", "08-qa", "09-publish"):
        (run / folder).mkdir(parents=True, exist_ok=True)
    for folder in ("proxy", "chunks", "final"):
        (run / "07-renders" / folder).mkdir(exist_ok=True)
    (run / "08-qa" / "critic-raw").mkdir(parents=True, exist_ok=True)
    # Preserve the exact bytes approved by the human.  Canonicalizing JSON here
    # would change the brief hash and invalidate an otherwise valid approval.
    (run / "01-inputs" / "brief.json").write_bytes(Path(args.brief).read_bytes())
    (run / "00-admin" / "brief-approval.json").write_bytes(Path(args.brief_approval).read_bytes())
    state = {
        "run_id": args.run_id, "schema_version": "1.0", "stage": "BOOTSTRAP", "stage_status": "active",
        "director_id": "motionsmith", "brief": brief,
        "locks": {"audio_sha256": None, "styleframe_sha256": None, "tokens_sha256": None},
        "assets": [],
        "budgets": {"wall_deadline": args.wall_deadline, "render_attempts_used": 0,
                    "fix_loops_used": 0, "subagents_used": 0, "download_bytes_used": 0},
        "attempts": {}, "gate_results": [], "approvals": [],
        "lineage": {"final_mp4_sha256": None, "input_hashes": []}, "last_error": {},
        "git_head": git_head(), "kernel_manifest_sha256": manifest_hash(),
        "brief_approval_sha256": approval_hash,
        "director_lock": {"director_id": "motionsmith", "run_dir": str(run), "locked_at": now()},
    }
    save_state(run, state)
    trace_path(run).write_text("", encoding="utf-8")
    print(json.dumps({"ok": True, "run_dir": str(run), "state": str(state_path(run))}, indent=2))
    return 0


def validate_transition(state: dict, target: str) -> str:
    if target not in stage_ids():
        raise RunError(f"unknown target stage {target}")
    expected = next_stage(state["stage"])
    if target != expected:
        raise RunError(f"stage-skip rejected: {state['stage']} -> {target}; expected {expected}")
    return expected


def approval_file(run: Path, gate: str) -> Path:
    return run / {"style": "04-design/style-approval.json",
                  "first_frame": "04-design/first-frame-approval.json",
                  "publish": "09-publish/publish-approval.json"}[gate]


def validate_human_approval(run: Path, gate: str) -> list[tuple[str, str]]:
    path = approval_file(run, gate)
    if not path.is_file():
        raise RunError(f"human approval missing for {gate}: {path}")
    data = read_json(path)
    errors = validate_named(data, "approval")
    if errors or data["approver"] != "human" or data["stage"] != gate or data["decision"] != "approve":
        raise RunError(f"invalid human approval for {gate}: {errors}")
    if len(data["approved_paths"]) != len(data["approved_sha256"]):
        raise RunError("approval path/hash count mismatch")
    approved: list[tuple[str, str]] = []
    for relative, expected_hash in zip(data["approved_paths"], data["approved_sha256"]):
        rel = Path(relative)
        if rel.is_absolute() or ".." in rel.parts:
            raise RunError(f"unsafe approval path: {relative}")
        artifact = (run / rel).resolve()
        if not inside(artifact, run) or not artifact.is_file():
            raise RunError(f"approval artifact outside run or missing: {relative}")
        if sha256(artifact) != expected_hash:
            raise RunError(f"approval hash mismatch; stage reopened: {relative}")
        if gate in {"style", "first_frame"} and artifact.suffix.lower() != ".png":
            raise RunError(f"STYLE/FIRST-FRAME approval must bind rendered PNGs: {relative}")
        approved.append((relative, expected_hash))
    if gate == "first_frame" and "04-design/first-frame.png" not in data["approved_paths"]:
        raise RunError("FIRST-FRAME approval does not bind 04-design/first-frame.png")
    if gate == "publish":
        required = {"09-publish/final.mp4", "09-publish/cover.png", "09-publish/captions.ass",
                    "09-publish/metadata.json", "09-publish/checklist.md"}
        if not required.issubset(set(data["approved_paths"])):
            raise RunError("publish approval does not bind the complete publish package")
    return approved


def run_gate_receipt(run: Path, stage: str) -> tuple[dict, dict]:
    """Run the independent gate wrapper and capture it as a receipt."""
    command = [sys.executable, str(ROOT / "scripts" / "check_gates.py"), "--stage", stage, "--run-dir", str(run)]
    receipt, result = execute_receipt(run, "arena-gate", "1.0", command,
                                      [state_path(run), ROOT / "MANIFEST.sha256"], None)
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise RunError(f"gate wrapper did not emit JSON: {error}") from error
    return receipt, report


def advance(args: argparse.Namespace) -> int:
    run = Path(args.run_dir).resolve()
    state = load_state(run)
    current = state["stage"]
    target = args.to
    validate_transition(state, target)
    if state["budgets"]["render_attempts_used"] > 3 or state["budgets"]["fix_loops_used"] > 2 or state["budgets"]["subagents_used"] > 3:
        raise RunError("budget exhausted")
    receipt, report = run_gate_receipt(run, current)
    for row in report.get("results", []):
        state["gate_results"].append({"stage": current, "check": row["check"], "pass": bool(row["pass"]),
                                      "evidence_receipt": receipt["receipt_id"]})
    if not report.get("ok"):
        state["last_error"] = {"trigger_id": "S-08", "message": "stage gate FAIL",
                               "evidence_paths": [str(receipt["stdout_path"])]}
        save_state(run, state)
        print(json.dumps({"ok": False, "stage": current, "gate": report}, indent=2))
        return 1
    if current in {"DESIGN", "FIRST_FRAME", "PACKAGE"}:
        gate = {"DESIGN": "style", "FIRST_FRAME": "first_frame", "PACKAGE": "publish"}[current]
        approved = validate_human_approval(run, gate)
        for relative, artifact_hash in approved:
            state["approvals"].append({"gate": gate, "artifact_sha256": artifact_hash,
                                       "approver": "human", "decision": "approve", "at": now()})
    # Approved token/style/audio locks cannot silently change after approval.
    tokens = run / "04-design/design-tokens.json"
    if current not in {"BOOTSTRAP", "RESEARCH", "CONCEPT", "SCRIPT", "DESIGN"} and tokens.is_file():
        if not state["locks"]["tokens_sha256"] or state["locks"]["tokens_sha256"] != sha256(tokens):
            raise RunError("approved token hash changed; DESIGN approval invalidated")
    state["stage"] = target
    stage_card = next(item for item in stages() if item["id"] == target)
    state["stage_status"] = "awaiting_human" if stage_card.get("human_gate") else "active"
    if target == "PUBLISHED":
        state["stage_status"] = "published"
    state["git_head"] = git_head()
    state["kernel_manifest_sha256"] = manifest_hash()
    state["last_error"] = {}
    save_state(run, state)
    print(json.dumps({"ok": True, "from": current, "stage": target, "next": next_stage(target)}, indent=2))
    return 0


def read_receipts(run: Path) -> list[dict]:
    path = trace_path(run)
    if not path.exists():
        return []
    receipts = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            raise RunError(f"blank receipt line {number}")
        receipt = json.loads(line)
        errors = validate_named(receipt, "receipt")
        if errors:
            raise RunError(f"receipt {number} schema FAIL: " + "; ".join(errors))
        if len(receipt["input_paths"]) != len(receipt["input_hashes"]):
            raise RunError(f"receipt {number} input path/hash count mismatch")
        receipts.append(receipt)
    return receipts


def receipt_body(receipt: dict) -> dict:
    return {key: value for key, value in receipt.items() if key != "receipt_id"}


def receipt_id(body: dict) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def verify_chain(run: Path) -> None:
    previous = ZERO
    seen = set()
    for number, receipt in enumerate(read_receipts(run), 1):
        if receipt["prev_receipt_hash"] != previous:
            raise RunError(f"receipt chain FAIL at line {number}")
        if receipt_id(receipt_body(receipt)) != receipt["receipt_id"]:
            raise RunError(f"receipt ID FAIL at line {number}")
        if receipt["receipt_id"] in seen:
            raise RunError(f"duplicate receipt ID at line {number}")
        seen.add(receipt["receipt_id"])
        previous = receipt["receipt_id"]


def append_receipt(run: Path, receipt: dict) -> None:
    receipts = read_receipts(run)
    verify_chain(run)
    previous = receipts[-1]["receipt_id"] if receipts else ZERO
    if receipt["prev_receipt_hash"] != previous or receipt_id(receipt_body(receipt)) != receipt["receipt_id"]:
        raise RunError("receipt prev hash or ID mismatch")
    errors = validate_named(receipt, "receipt")
    if errors:
        raise RunError("receipt schema FAIL: " + "; ".join(errors))
    with trace_path(run).open("a", encoding="utf-8") as f:
        f.write(json.dumps(receipt, ensure_ascii=False, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())


def denied_command(command: list[str]) -> str | None:
    text = " ".join(command)
    patterns = {
        "bypass renderer": r"\bPIL\b|drawtext|slideshow|remotion|hyperframes\s+render",
        "generated audio/voice": r"build_soundtrack\.py|voice\.py|voice_plan\.py|scripts/sfx/|imagegen\.py",
        "unapproved thin host": r"kernel/host\.mjs",
        "creative render": r"render_stream\.mjs|render_parallel\.mjs|sample_frames\.mjs|determinism_check\.mjs|scripts/render\.mjs",
    }
    for label, pattern in patterns.items():
        if re.search(pattern, text, re.I):
            return label
    return None


def creative_render_authorized() -> bool:
    path = ROOT / "harness-manifest.yaml"
    if not path.is_file():
        return False
    try:
        # The manifest is JSON-compatible YAML so the stdlib can parse it.
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return False
    return data.get("creative_render_authorized") is True


def execute_receipt(run: Path, tool: str, tool_version: str, command: list[str], inputs: list[Path], output: Path | None) -> tuple[dict, subprocess.CompletedProcess]:
    if not command:
        raise RunError("empty invocation")
    state = load_state(run)
    if denied_command(command) and not (tool == "arena-gate"):
        raise RunError(f"denied invocation: {denied_command(command)}")
    if creative_render_authorized() is False and any(re.search(r"render_stream\.mjs|render_parallel\.mjs|sample_frames\.mjs|determinism_check\.mjs|scripts/render\.mjs|kernel/host\.mjs", x) for x in command):
        raise RunError("creative render is not authorized by harness-manifest.yaml")
    input_paths = [safe_input(value) for value in inputs]
    input_hashes = [sha256(value) for value in input_paths]
    output = safe_output(output) if output is not None else None
    if output is not None:
        if not inside(output, run) or output == run or output.is_dir():
            raise RunError(f"receipt output must be a file inside the run directory: {output}")
        relative_output = output.relative_to(run)
        protected = {
            "04-design/style-approval.json", "04-design/first-frame-approval.json",
            "09-publish/publish-approval.json",
        }
        if (relative_output.parts[0] == "00-admin" or relative_output.as_posix() in protected):
            raise RunError(f"receipt output targets protected state/approval files: {relative_output}")
        if (relative_output.parts[:2] == ("08-qa", "critic-raw")
                and not (state["stage"] == "CRITIC" and "motionmaxxing" in tool.lower())):
            raise RunError("only the independent MotionMaxxing critic may write critic-raw")
    receipts = read_receipts(run)
    number = len(receipts) + 1
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    stdout_path = admin(run) / f"stdout-{number:04d}-{stamp}.log"
    stderr_path = admin(run) / f"stderr-{number:04d}-{stamp}.log"
    started = now()
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    stdout_path.write_text(result.stdout, encoding="utf-8")
    stderr_path.write_text(result.stderr, encoding="utf-8")
    output_hash = sha256(output) if output and output.is_file() else None
    if output is not None and output_hash and output.resolve() == (run / "09-publish" / "final.mp4").resolve():
        # The publish artifact is terminal evidence; later package checks bind
        # this hash through the state lineage and the human approval.
        state["lineage"]["final_mp4_sha256"] = output_hash
        state["lineage"]["input_hashes"] = input_hashes
        save_state(run, state)
    body = {
        "prev_receipt_hash": receipts[-1]["receipt_id"] if receipts else ZERO,
        "ts": started, "stage": state["stage"], "tool": tool, "argv": command, "cwd": str(ROOT),
        "git_head": git_head(), "tool_version": tool_version, "exit_code": result.returncode,
        "stdout_path": str(stdout_path.relative_to(run)), "stdout_sha256": sha256(stdout_path),
        "stderr_path": str(stderr_path.relative_to(run)), "stderr_sha256": sha256(stderr_path),
        "output_path": str(output.relative_to(run)) if output and inside(output, run) else (str(output) if output else None),
        "output_sha256": output_hash,
        "input_paths": [str(value) for value in input_paths], "input_hashes": input_hashes,
    }
    body["receipt_id"] = receipt_id(body)
    append_receipt(run, body)
    return body, result


def receipt_command(args: argparse.Namespace) -> int:
    run = Path(args.run_dir).resolve()
    output = Path(args.output) if args.output else None
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        raise RunError("receipt requires a command after --")
    receipt, result = execute_receipt(run, args.tool, args.tool_version, command,
                                      [Path(value) for value in args.input], output)
    print(json.dumps({"receipt_id": receipt["receipt_id"], "exit_code": result.returncode,
                      "output_sha256": receipt["output_sha256"]}, indent=2))
    return result.returncode


def verify_command(args: argparse.Namespace) -> int:
    run = Path(args.run_dir).resolve()
    # Import lazily: run.init also uses the verifier during bootstrap.
    from verify import audit_receipts
    audit = audit_receipts(run, require_consumption=True)
    errors = list(audit["errors"])
    if audit["failed"]:
        errors.append("failed invocation receipts present: " + ", ".join(audit["failed"]))
    result = {"ok": not errors and bool(audit["receipts"]),
              "receipts": len(audit["receipts"]), "errors": errors,
              "unconsumed_output_hashes": audit["unconsumed"],
              "failed_receipts": audit["failed"]}
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


def lock_command(args: argparse.Namespace) -> int:
    run = Path(args.run_dir).resolve()
    state = load_state(run)
    if not any([args.tokens, args.style_frame, args.audio]):
        raise RunError("lock requires at least one --tokens, --style-frame, or --audio")
    if args.tokens:
        path = safe_input(Path(args.tokens))
        if not inside(path, run) or validate_named(read_json(path), "design-tokens"):
            raise RunError("invalid design tokens lock")
        state["locks"]["tokens_sha256"] = sha256(path)
    if args.style_frame:
        path = safe_input(Path(args.style_frame))
        if not inside(path, run) or path.suffix.lower() != ".png":
            raise RunError("style frame lock must be a PNG inside the run")
        state["locks"]["styleframe_sha256"] = sha256(path)
    if args.audio:
        ledger_path = ROOT / "library" / "ledger.json"
        if not ledger_path.is_file():
            raise RunError("audio lock requires library/ledger.json")
        ledger = read_json(ledger_path)
        errors = validate_named(ledger, "ledger")
        if errors:
            raise RunError("ledger schema FAIL: " + "; ".join(errors))
        hashes = state["locks"]["audio_sha256"] or []
        for value in args.audio:
            path = safe_input(Path(value))
            digest = sha256(path)
            matches = []
            for row in ledger["items"]:
                if row["type"] not in {"music", "sfx"} or row["sha256"] != digest:
                    continue
                ledger_relative = Path(row["file"])
                if ledger_relative.is_absolute() or ".." in ledger_relative.parts:
                    continue
                if (ROOT / ledger_relative).resolve() == path:
                    matches.append(row)
            if not matches:
                raise RunError(f"audio is not licensed/provided and ledgered at this path: {path}")
            if digest not in hashes:
                hashes.append(digest)
        state["locks"]["audio_sha256"] = hashes
    save_state(run, state)
    print(json.dumps({"ok": True, "locks": state["locks"]}, indent=2))
    return 0


def stop_command(args: argparse.Namespace) -> int:
    run = Path(args.run_dir).resolve() if args.run_dir else ROOT
    path = run / "stop.json"
    if path.exists():
        raise RunError(f"stop.json already exists: {path}")
    data = {"trigger_id": args.trigger_id, "evidence_paths": args.evidence,
            "exact_question": args.question,
            "options": [{"id": value, "label": value} for value in args.options]}
    errors = validate_named(data, "stop")
    if errors:
        raise RunError("stop schema FAIL: " + "; ".join(errors))
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(str(path))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="operation", required=True)
    p = sub.add_parser("init")
    p.add_argument("--run-dir", required=True); p.add_argument("--run-id", required=True)
    p.add_argument("--brief", required=True); p.add_argument("--brief-approval", required=True)
    p.add_argument("--wall-deadline", default="2027-01-01T23:59:59Z"); p.set_defaults(func=init_run)
    p = sub.add_parser("advance"); p.add_argument("--run-dir", required=True); p.add_argument("--to", required=True); p.set_defaults(func=advance)
    p = sub.add_parser("receipt")
    p.add_argument("--run-dir", required=True); p.add_argument("--tool", required=True); p.add_argument("--tool-version", required=True)
    p.add_argument("--output"); p.add_argument("--input", action="append", default=[])
    p.add_argument("command", nargs=argparse.REMAINDER); p.set_defaults(func=receipt_command)
    p = sub.add_parser("verify"); p.add_argument("--run-dir", required=True); p.set_defaults(func=verify_command)
    p = sub.add_parser("lock")
    p.add_argument("--run-dir", required=True); p.add_argument("--tokens"); p.add_argument("--style-frame"); p.add_argument("--audio", action="append", default=[])
    p.set_defaults(func=lock_command)
    p = sub.add_parser("stop"); p.add_argument("--run-dir"); p.add_argument("--trigger-id", required=True)
    p.add_argument("--evidence", action="append", required=True); p.add_argument("--question", required=True)
    p.add_argument("--options", nargs="+", required=True); p.set_defaults(func=stop_command)
    args = parser.parse_args()
    try:
        return args.func(args)
    except (RunError, RuntimeError, ValueError, OSError, json.JSONDecodeError) as error:
        print(json.dumps({"ok": False, "error": str(error)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
