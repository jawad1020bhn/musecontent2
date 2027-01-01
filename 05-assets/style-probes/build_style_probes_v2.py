#!/usr/bin/env python3
"""Create six MotionSmith style-probe compositions; never renders video or audio."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
PROBE_ROOT = ROOT / "05-assets" / "style-probes"
PIECES = PROBE_ROOT / "pieces-v2"
TEMPLATE = PROBE_ROOT / "piece-template-v2.js"
VARIANTS = [
    {"id": "hook-a-v2", "kind": "hook", "variant": "A", "exercise": "none"},
    {"id": "hook-b-v2", "kind": "hook", "variant": "B", "exercise": "none"},
    {"id": "hook-c-v2", "kind": "hook", "variant": "C", "exercise": "none"},
    {"id": "montage-a-v2", "kind": "montage", "variant": "A", "exercise": "row"},
    {"id": "montage-b-v2", "kind": "montage", "variant": "B", "exercise": "rdl"},
    {"id": "montage-c-v2", "kind": "montage", "variant": "C", "exercise": "y"},
]
NAMES = {
    "row": "Chest-Supported Row",
    "rdl": "Romanian Deadlift",
    "y": "Prone Y Raise",
    "hip": "Hip Thrust",
    "bug": "Dead Bug",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    if PIECES.exists() and any(PIECES.iterdir()):
        raise SystemExit(f"refusing to overwrite existing probe pieces: {PIECES}")
    PIECES.mkdir(parents=True, exist_ok=True)
    template = TEMPLATE.read_text(encoding="utf-8")
    rows = []
    for spec in VARIANTS:
        destination = PIECES / spec["id"]
        command = [
            sys.executable, str(ROOT / "skills/motionsmith/scripts/new_piece.py"), str(destination),
            "--format", "reel", "--fps", "30", "--duration", "3",
            "--title", "Style probe", "--audio", "forbidden",
        ]
        subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True)
        fonts = destination / "assets" / "fonts"
        shutil.copy2(ROOT / "library/assets/NotoSansArabic.ttf", fonts / "NotoSansArabic.ttf")
        shutil.copy2(ROOT / "library/assets/Archivo-VF.ttf", fonts / "Archivo-VF.ttf")
        shutil.copy2(ROOT / "library/licenses/OFL-NotoSansArabic.txt", fonts / "OFL-NotoSansArabic.txt")
        shutil.copy2(ROOT / "library/licenses/OFL-Archivo.txt", fonts / "OFL-Archivo.txt")
        with (fonts / "fonts.css").open("a", encoding="utf-8") as handle:
            handle.write('\n@font-face { font-family: "Noto Sans Arabic"; src: url("NotoSansArabic.ttf") format("truetype"); font-weight: 100 900; font-stretch: 62% 125%; font-style: normal; font-display: block; }\n')
        piece = template.replace("__VARIANT__", spec["variant"]).replace("__KIND__", spec["kind"]).replace("__EXERCISE__", spec["exercise"])
        (destination / "piece.js").write_text(piece, encoding="utf-8")
        subprocess.run(["node", "--check", str(destination / "piece.js")], cwd=ROOT, check=True, capture_output=True, text=True)
        html_path = destination / "index.html"
        html = html_path.read_text(encoding="utf-8").replace("<title>Motionsmith piece</title>", "")
        html_path.write_text(html, encoding="utf-8")
        plan_path = destination / "plan.json"
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        label = "ظهرك منحني؟" if spec["kind"] == "hook" else NAMES[spec["exercise"]]
        plan["safe_area"] = {"x": 72, "y": 280, "width": 936, "height": 1170}
        plan["scenes"] = [{
            "id": "style-probe", "start_frame": 0, "end_frame": 90,
            "intent": f"{spec['kind']} {spec['variant']} style option",
            "action": "Perform the drawn hero object and land the whole-line text",
            "text": label,
            "transition": {"kind": "end", "carrier": ""},
        }]
        plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        rows.append({
            **spec,
            "piece_dir": destination.relative_to(ROOT).as_posix(),
            "piece_js_sha256": sha(destination / "piece.js"),
            "plan_sha256": sha(plan_path),
            "index_sha256": sha(html_path),
            "arabic_font_sha256": sha(fonts / "NotoSansArabic.ttf"),
            "archivo_font_sha256": sha(fonts / "Archivo-VF.ttf"),
            "source": "drawn-in-code",
        })
    scaffold = {
        "schema_version": "1.0",
        "created_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "template_sha256": sha(TEMPLATE),
        "renderer": "MotionSmith Stage.run; pinned single-frame probe only",
        "video_created": False,
        "audio_created": False,
        "pieces": rows,
    }
    scaffold_path = PROBE_ROOT / "scaffold-v2.json"
    scaffold_path.write_text(json.dumps(scaffold, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "pieces": len(rows), "scaffold": str(scaffold_path.relative_to(ROOT)), "video_created": False, "audio_created": False}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
