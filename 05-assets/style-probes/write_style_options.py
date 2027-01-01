#!/usr/bin/env python3
"""Bind rendered style PNGs and their probe evidence; never records human approval."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT / "videos/2027/2027-01-01_posture-12-week_001"
OPTIONS = RUN / "04-design/style-options"
PROBES = ROOT / "05-assets/style-probes"
CANDIDATE_IDS = ["hook-a-v2", "hook-b-v2", "hook-c-v2", "montage-a-v2", "montage-b-v2", "montage-c-v2"]
DRAFT_IDS = ["hook-a", "hook-b", "hook-c", "montage-a"]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    trace = [json.loads(line) for line in (RUN / "00-admin/trace.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    receipt_by_output = {row.get("output_path"): row["receipt_id"] for row in trace if row.get("output_path")}
    scaffolds = {row["id"]: row for row in load(PROBES / "scaffold.json")["pieces"]}
    scaffolds.update({row["id"]: row for row in load(PROBES / "scaffold-v2.json")["pieces"]})

    def row_for(identifier: str, status: str) -> dict:
        png = OPTIONS / f"{identifier}.png"
        report_path = Path(str(png) + ".json")
        report = load(report_path)
        data = png.read_bytes()
        dimensions = struct.unpack(">II", data[16:24])
        if not report.get("ok") or report.get("page_errors") or dimensions != (1080, 1920):
            raise RuntimeError(f"invalid style probe evidence: {identifier}")
        if report.get("requested_samples") != 2 or report.get("video_created") is not False:
            raise RuntimeError(f"probe render contract mismatch: {identifier}")
        if sha(png) != report.get("screenshot_sha256"):
            raise RuntimeError(f"probe hash mismatch: {identifier}")
        spec = scaffolds[identifier]
        relative = png.relative_to(RUN).as_posix()
        return {
            "id": identifier,
            "status": status,
            "scene": "HOOK" if spec["kind"] == "hook" else "EXERCISES_MONTAGE",
            "variant": spec["variant"],
            "exercise": spec["exercise"] if spec["kind"] == "montage" else None,
            "path": relative,
            "sha256": sha(png),
            "width": dimensions[0],
            "height": dimensions[1],
            "source": "drawn-in-code",
            "probe_dir": spec["piece_dir"],
            "probe_report": report_path.relative_to(RUN).as_posix(),
            "receipt_id": receipt_by_output.get(relative),
            "requested_samples": report["requested_samples"],
            "page_errors": report["page_errors"],
            "video_created": report["video_created"],
        }

    candidates = [row_for(identifier, "candidate_awaiting_human") for identifier in CANDIDATE_IDS]
    drafts = [row_for(identifier, "superseded_draft") for identifier in DRAFT_IDS]
    sheet = OPTIONS / "contact-sheet.jpg"
    manifest = {
        "schema_version": "1.0",
        "run_id": "posture-12-week-001",
        "brief_sha256": sha(RUN / "01-inputs/brief.json"),
        "design_tokens_sha256": sha(RUN / "04-design/design-tokens.json"),
        "source_lock_sha256": sha(RUN / "00-admin/source-lock.json"),
        "status": "awaiting_human_style_review",
        "approved": False,
        "style_approval_recorded": False,
        "required_approver": "human",
        "renderer": {
            "name": "MotionSmith",
            "composition": "Stage.run",
            "capture_host": "kernel/motionsmith_probe.mjs",
            "motion_max_samples": 2,
            "video_created": False,
            "audio_created": False,
        },
        "candidates": candidates,
        "superseded_drafts": drafts,
        "review_sheet": {
            "path": sheet.relative_to(RUN).as_posix(),
            "sha256": sha(sheet),
            "order": CANDIDATE_IDS,
            "assembly": "ffmpeg xstack of rendered PNGs; no new creative imagery",
        },
        "requested_approval": {
            "decision": "pending",
            "paths": [row["path"] for row in candidates],
            "sha256": [row["sha256"] for row in candidates],
        },
        "drawn_assets": [
            {"id": "anatomical_silhouette", "source": "drawn-in-code", "path": "05-assets/style-probes/piece-template-v2.js"},
            {"id": "spine_correction_line", "source": "drawn-in-code", "path": "05-assets/style-probes/piece-template-v2.js"},
            {"id": "dumbbell", "source": "drawn-in-code", "path": "05-assets/style-probes/piece-template-v2.js"},
            {"id": "exercise_pictograms", "source": "drawn-in-code", "path": "05-assets/style-probes/piece-template-v2.js"},
            {"id": "font-noto-sans-arabic", "source": "library/ledger.json", "path": "library/assets/NotoSansArabic.ttf", "sha256": sha(ROOT / "library/assets/NotoSansArabic.ttf")},
            {"id": "font-archivo", "source": "library/ledger.json", "path": "library/assets/Archivo-VF.ttf", "sha256": sha(ROOT / "library/assets/Archivo-VF.ttf")},
        ],
        "notes": "No style approval has been recorded. The first PNG set is retained only as superseded draft evidence.",
    }
    destination = OPTIONS / "style-options.json"
    destination.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "manifest": destination.relative_to(ROOT).as_posix(), "sha256": sha(destination), "candidates": len(candidates), "superseded_drafts": len(drafts), "approved": False}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
