#!/usr/bin/env python3
"""Build and validate the three-direction, hash-bound style review packet.

This script only reads rendered PNGs and writes JSON review metadata. It never
renders a frame, creates audio, or records a human approval.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUN = ROOT / "videos/2027/2027-01-01_posture-12-week_001"
EXPECTED = (("a", "hook"), ("a", "montage"), ("b", "hook"),
            ("b", "montage"), ("c", "hook"), ("c", "montage"))


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def png_dimensions(path: Path) -> tuple[int, int]:
    with path.open("rb") as handle:
        header = handle.read(24)
    if len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n" or header[12:16] != b"IHDR":
        raise ValueError(f"invalid PNG header: {path}")
    return struct.unpack(">II", header[16:24])


def trace_rows(run: Path) -> list[dict]:
    path = run / "00-admin/trace.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def successful_receipt(rows: list[dict], identifier: str, relative: str, digest: str) -> str:
    matches = [row for row in rows
               if row.get("exit_code") == 0
               and row.get("output_path") == relative
               and row.get("output_sha256") == digest
               and identifier in row.get("tool", "")]
    if len(matches) != 1:
        raise ValueError(f"expected one successful receipt for {identifier}; found {len(matches)}")
    return matches[0]["receipt_id"]


def relative_run(path: Path, run: Path) -> str:
    return path.resolve().relative_to(run.resolve()).as_posix()


def collect(run: Path) -> tuple[dict, list[str]]:
    scaffold_path = ROOT / "05-assets/style-probes/scaffold-style-frames.json"
    scaffold = read_json(scaffold_path)
    errors: list[str] = []
    rows = trace_rows(run)
    directions = []
    flat = []
    for spec in scaffold["directions"]:
        letter = spec["id"].lower()
        token_path = run / spec["tokens_path"]
        token_hash = sha256(token_path)
        if token_hash != spec["tokens_sha256"]:
            errors.append(f"token hash mismatch: {spec['tokens_path']}")
        item = {
            "id": spec["id"], "name": spec["name"], "description": spec["description"],
            "tokens_path": spec["tokens_path"], "tokens_sha256": token_hash,
            "frames": [],
        }
        for kind in ("hook", "montage"):
            identifier = f"{letter}-{kind}"
            png = run / "04-design/style-frames" / f"{identifier}.png"
            report_path = Path(str(png) + ".json")
            digest = sha256(png)
            report = read_json(report_path)
            try:
                dimensions = png_dimensions(png)
            except (OSError, ValueError) as error:
                errors.append(str(error))
                dimensions = (0, 0)
            if dimensions != (1080, 1920):
                errors.append(f"wrong dimensions: {identifier} {dimensions}")
            if report.get("ok") is not True or report.get("page_errors") != []:
                errors.append(f"renderer report failed: {identifier}")
            if report.get("requested_samples") != 2:
                errors.append(f"wrong sample count: {identifier}")
            if report.get("video_created") is not False:
                errors.append(f"unexpected video output: {identifier}")
            if (report.get("width"), report.get("height")) != dimensions:
                errors.append(f"report dimensions differ: {identifier}")
            if report.get("screenshot_sha256") != digest:
                errors.append(f"PNG/report hash mismatch: {identifier}")
            relative = relative_run(png, run)
            receipt = successful_receipt(rows, f"motionsmith-style-frame-{identifier}", relative, digest)
            row = {
                "id": identifier, "kind": kind,
                "path": relative, "sha256": digest,
                "report_path": relative_run(report_path, run), "report_sha256": sha256(report_path),
                "width": dimensions[0], "height": dimensions[1],
                "requested_samples": 2, "render_receipt_id": receipt,
            }
            item["frames"].append(row)
            flat.append(row)
        directions.append(item)
    contact = run / "04-design/style-frames/contact-sheet.jpg"
    manifest = {
        "schema_version": "1.0",
        "run_id": "posture-12-week-001",
        "status": "awaiting_human_style_review",
        "style_approval_recorded": False,
        "video_created": False,
        "audio_created": False,
        "renderer": "MotionSmith Stage.run; pinned single-frame probe only",
        "base_tokens_sha256": scaffold["base_tokens_sha256"],
        "contact_sheet": {
            "path": "04-design/style-frames/contact-sheet.jpg", "sha256": sha256(contact),
        },
        "directions": directions,
        "png_sha256": {row["id"]: row["sha256"] for row in flat},
    }
    if len(flat) != 6 or {row["id"] for row in flat} != {f"{a}-{b}" for a, b in EXPECTED}:
        errors.append("the review packet must contain exactly the six requested PNGs")
    if len(set(manifest["png_sha256"].values())) != 6:
        errors.append("the six PNG hashes are not distinct")
    if (run / "04-design/style-approval.json").exists():
        errors.append("style approval file unexpectedly exists")
    return manifest, errors


def command_manifest(args: argparse.Namespace) -> int:
    run = args.run_dir.resolve()
    output = args.output.resolve()
    manifest, errors = collect(run)
    if errors:
        print(json.dumps({"ok": False, "errors": errors}, indent=2), file=sys.stderr)
        return 1
    if not args.dry_run:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "dry_run": args.dry_run, "directions": 3, "pngs": 6,
                      "output": str(output), "video_created": False, "audio_created": False}, indent=2))
    return 0


def command_validate(args: argparse.Namespace) -> int:
    run = args.run_dir.resolve()
    manifest_path = args.manifest.resolve()
    output = args.output.resolve()
    manifest = read_json(manifest_path)
    errors: list[str] = []
    if manifest.get("status") != "awaiting_human_style_review":
        errors.append("review status is not awaiting_human_style_review")
    if manifest.get("style_approval_recorded") is not False:
        errors.append("style approval is marked recorded")
    if manifest.get("video_created") is not False or manifest.get("audio_created") is not False:
        errors.append("video/audio creation flag is not false")
    frames = [frame for direction in manifest.get("directions", []) for frame in direction.get("frames", [])]
    if len(frames) != 6:
        errors.append("manifest does not contain six frames")
    seen = set()
    for frame in frames:
        identifier = frame.get("id")
        if identifier in seen:
            errors.append(f"duplicate frame: {identifier}")
        seen.add(identifier)
        png = run / frame["path"]
        report_path = run / frame["report_path"]
        if not png.is_file() or not report_path.is_file():
            errors.append(f"missing frame/report: {identifier}")
            continue
        digest = sha256(png)
        if digest != frame.get("sha256") or manifest.get("png_sha256", {}).get(identifier) != digest:
            errors.append(f"manifest PNG hash mismatch: {identifier}")
        if png_dimensions(png) != (1080, 1920):
            errors.append(f"PNG dimensions mismatch: {identifier}")
        report = read_json(report_path)
        if sha256(report_path) != frame.get("report_sha256"):
            errors.append(f"report hash mismatch: {identifier}")
        if report.get("screenshot_sha256") != digest or report.get("requested_samples") != 2:
            errors.append(f"report binding mismatch: {identifier}")
        if report.get("page_errors") != [] or report.get("video_created") is not False:
            errors.append(f"report flags mismatch: {identifier}")
    for direction in manifest.get("directions", []):
        token_path = run / direction["tokens_path"]
        if not token_path.is_file() or sha256(token_path) != direction.get("tokens_sha256"):
            errors.append(f"token binding mismatch: {direction.get('id')}")
    contact = run / manifest["contact_sheet"]["path"]
    if not contact.is_file() or sha256(contact) != manifest["contact_sheet"]["sha256"]:
        errors.append("contact sheet hash mismatch")
    if (run / "04-design/style-approval.json").exists():
        errors.append("style approval file exists; self-approval is forbidden")
    result = {
        "ok": not errors, "errors": errors, "manifest_sha256": sha256(manifest_path),
        "png_count": len(frames), "all_dimensions": "1080x1920",
        "style_approval_recorded": False, "video_created": False, "audio_created": False,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


def main() -> int:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="operation", required=True)
    build = sub.add_parser("manifest")
    build.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    build.add_argument("--output", type=Path, required=True)
    build.add_argument("--dry-run", action="store_true")
    build.set_defaults(func=command_manifest)
    validate = sub.add_parser("validate")
    validate.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    validate.add_argument("--manifest", type=Path, required=True)
    validate.add_argument("--output", type=Path, required=True)
    validate.set_defaults(func=command_validate)
    args = parser.parse_args()
    try:
        return args.func(args)
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
        print(json.dumps({"ok": False, "error": str(error)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
