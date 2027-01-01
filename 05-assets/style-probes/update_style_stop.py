#!/usr/bin/env python3
"""Replace the stale style stop with the exact A/B/C hash-review stop.

The previous stop and report are preserved before any write. This command does
not create a style approval or advance the reducer stage.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RUN = ROOT / "videos/2027/2027-01-01_posture-12-week_001"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", type=Path, default=DEFAULT_RUN)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run = args.run_dir.resolve()
    output = args.output.resolve()
    previous = run / "00-admin/stop-previous-style-options.json"
    report = run / "00-admin/style-frames-stop-report.md"
    if previous.exists() or report.exists():
        raise SystemExit("refusing to overwrite preserved stop evidence")
    stop_path = run / "stop.json"
    old = json.loads(stop_path.read_text(encoding="utf-8"))
    if not old.get("exact_question", "").startswith("Which corrected style pair"):
        raise SystemExit("refusing to replace an unrecognized stop")
    manifest_path = run / "04-design/style-frames/style-frames.json"
    validation_path = run / "04-design/style-frames/validation.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    if not validation.get("ok") or manifest.get("style_approval_recorded") is not False:
        raise SystemExit("style review validation/approval state is not safe")
    previous.write_text(json.dumps(old, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    new = {
        "trigger_id": "S-08",
        "evidence_paths": [
            "04-design/style-frames/style-frames.json",
            "04-design/style-frames/validation.json",
            "04-design/style-frames/contact-sheet.jpg",
            "00-admin/style-frames-stop-report.md",
            "00-admin/trace.jsonl",
        ],
        "exact_question": "Approve direction A/B/C?",
        "options": [
            {"id": "A", "label": "A — Clinical Mint", "description": manifest["directions"][0]["description"]},
            {"id": "B", "label": "B — Amber Blueprint", "description": manifest["directions"][1]["description"]},
            {"id": "C", "label": "C — Ice Scan", "description": manifest["directions"][2]["description"]},
        ],
    }
    output.write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Stop report — final style directions",
        "",
        "**Status:** STOPPED FOR HUMAN, HASH-BOUND STYLE APPROVAL",
        "",
        f"- Run: `{run.relative_to(ROOT).as_posix()}`",
        "- Reducer stage: `BOOTSTRAP` (no stage advancement is claimed)",
        f"- Review manifest SHA-256: `{sha256(manifest_path)}`",
        f"- Review validation SHA-256: `{sha256(validation_path)}`",
        f"- Contact sheet SHA-256: `{manifest['contact_sheet']['sha256']}`",
        "- Style approval recorded: `false`",
        "- Video/audio created: `false` / `false`",
        "",
        "## Directions awaiting review",
        "",
        "| Direction | Hook SHA-256 | Montage SHA-256 |",
        "| --- | --- | --- |",
    ]
    for direction in manifest["directions"]:
        hook = next(row for row in direction["frames"] if row["kind"] == "hook")
        montage = next(row for row in direction["frames"] if row["kind"] == "montage")
        lines.append(f"| {direction['id']} — {direction['name']} | `{hook['sha256']}` | `{montage['sha256']}` |")
    lines += [
        "",
        "All six PNGs are 1080×1920 MotionSmith single-frame probes with two requested motion samples and no page errors. The contact sheet is a review aid only. Historical failed receipts remain preserved; this stop does not waive them.",
        "",
        "Exact human decision requested: **Approve direction A/B/C?** Reply with the direction and the exact hook and montage hashes above. Only that reply can be recorded as hash-bound STYLE approval; no first-frame approval or video render is authorized by this stop.",
        "",
    ]
    report.write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({
        "ok": True, "stop": str(output), "stop_sha256": sha256(output),
        "previous_stop": str(previous), "previous_stop_sha256": sha256(previous),
        "report": str(report), "report_sha256": sha256(report),
        "manifest_sha256": sha256(manifest_path), "validation_sha256": sha256(validation_path),
        "style_approval_recorded": False, "video_created": False, "audio_created": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
