#!/usr/bin/env python3
"""Build three named posture-reel style directions as MotionSmith pieces.

This creates source compositions and per-direction design tokens only. It never
renders video or audio. PNG capture is a separate receipted Stage.run invocation.
"""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
PROBE_ROOT = ROOT / "05-assets" / "style-probes"
PIECES = PROBE_ROOT / "style-frame-pieces"
TEMPLATE = PROBE_ROOT / "piece-template-style-frames.js"
RUN = ROOT / "videos/2027/2027-01-01_posture-12-week_001"
OUTPUT = RUN / "04-design" / "style-frames"
BASE_TOKENS = RUN / "04-design" / "design-tokens.json"

DIRECTIONS = [
    {
        "id": "A",
        "name": "Clinical Mint",
        "description": "Mint clinical scan: right-weighted silhouette, horizontal lab-scan texture, and a low exercise name.",
        "palette": {
            "background": "#0b1218", "surface": "#263b45", "ink": "#eef5f2",
            "muted": "#91a8ae", "correction": "#65f2c2", "grid": "#58717b",
            "figure": "#b8cbd0", "glow": "rgba(76,116,130,.24)",
            "mid": "rgba(28,54,65,.13)", "clear": "rgba(11,18,24,0)",
            "beam": "rgba(123,183,195,.10)",
        },
        "type": {"arabic_display": 96, "arabic_secondary": 70, "english_exercise": 72},
    },
    {
        "id": "B",
        "name": "Amber Blueprint",
        "description": "Amber blueprint: flipped left silhouette, warm diagonal drafting grid, large ring, and a high exercise name.",
        "palette": {
            "background": "#171217", "surface": "#3b2830", "ink": "#fff1e8",
            "muted": "#c0a5a0", "correction": "#ffb86b", "grid": "#8a5a4a",
            "figure": "#e6c6b8", "glow": "rgba(160,85,55,.28)",
            "mid": "rgba(70,35,40,.16)", "clear": "rgba(23,18,23,0)",
            "beam": "rgba(255,184,107,.12)",
        },
        "type": {"arabic_display": 90, "arabic_secondary": 66, "english_exercise": 68},
    },
    {
        "id": "C",
        "name": "Ice Scan",
        "description": "Ice scan: centered silhouette, cool vertical light shaft, nested scan arcs, and large typography.",
        "palette": {
            "background": "#081521", "surface": "#17384a", "ink": "#eaf6ff",
            "muted": "#9bb9c9", "correction": "#8bd3ff", "grid": "#3d6b82",
            "figure": "#b5d5e5", "glow": "rgba(70,145,190,.26)",
            "mid": "rgba(20,60,85,.15)", "clear": "rgba(8,21,33,0)",
            "beam": "rgba(139,211,255,.14)",
        },
        "type": {"arabic_display": 100, "arabic_secondary": 74, "english_exercise": 76},
    },
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    if PIECES.exists() and any(PIECES.iterdir()):
        raise SystemExit(f"refusing to overwrite existing style-frame pieces: {PIECES}")
    if OUTPUT.exists() and any(OUTPUT.iterdir()):
        raise SystemExit(f"refusing to overwrite existing style-frame outputs: {OUTPUT}")
    PIECES.mkdir(parents=True, exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    base = load(BASE_TOKENS)
    template = TEMPLATE.read_text(encoding="utf-8")
    rows = []
    direction_rows = []

    for spec in DIRECTIONS:
        letter = spec["id"].lower()
        tokens = copy.deepcopy(base)
        tokens["palette"].update(spec["palette"])
        tokens["type_scale_px"].update(spec["type"])
        token_path = OUTPUT / f"tokens-{letter}.json"
        token_path.write_text(json.dumps(tokens, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        direction_rows.append({
            "id": spec["id"], "name": spec["name"], "description": spec["description"],
            "tokens_path": token_path.relative_to(RUN).as_posix(), "tokens_sha256": sha(token_path),
        })

        for kind in ("hook", "montage"):
            identifier = f"{letter}-{kind}"
            destination = PIECES / identifier
            command = [
                sys.executable, str(ROOT / "skills/motionsmith/scripts/new_piece.py"), str(destination),
                "--format", "reel", "--fps", "30", "--duration", "3",
                "--title", f"Style direction {spec['id']} {kind}", "--audio", "forbidden",
            ]
            subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True)
            fonts = destination / "assets" / "fonts"
            shutil.copy2(ROOT / "library/assets/NotoSansArabic.ttf", fonts / "NotoSansArabic.ttf")
            shutil.copy2(ROOT / "library/assets/Archivo-VF.ttf", fonts / "Archivo-VF.ttf")
            shutil.copy2(ROOT / "library/licenses/OFL-NotoSansArabic.txt", fonts / "OFL-NotoSansArabic.txt")
            shutil.copy2(ROOT / "library/licenses/OFL-Archivo.txt", fonts / "OFL-Archivo.txt")
            with (fonts / "fonts.css").open("a", encoding="utf-8") as handle:
                handle.write('\n@font-face { font-family: "Noto Sans Arabic"; src: url("NotoSansArabic.ttf") format("truetype"); font-weight: 100 900; font-stretch: 62% 125%; font-style: normal; font-display: block; }\n')
            piece = (template.replace("__VARIANT__", spec["id"])
                     .replace("__KIND__", kind)
                     .replace("__EXERCISE__", "row")
                     .replace("__DIRECTION__", spec["id"])
                     .replace("__TOKENS__", json.dumps(tokens, ensure_ascii=False)))
            (destination / "piece.js").write_text(piece, encoding="utf-8")
            subprocess.run(["node", "--check", str(destination / "piece.js")], cwd=ROOT, check=True, capture_output=True, text=True)
            html_path = destination / "index.html"
            html_path.write_text(html_path.read_text(encoding="utf-8").replace("<title>Motionsmith piece</title>", ""), encoding="utf-8")
            plan_path = destination / "plan.json"
            plan = load(plan_path)
            label = "ظهرك منحني؟" if kind == "hook" else "Chest-Supported Row"
            plan["safe_area"] = {"x": 72, "y": 280, "width": 936, "height": 1170}
            plan["scenes"] = [{
                "id": "style-direction-probe", "start_frame": 0, "end_frame": 90,
                "intent": f"Direction {spec['id']} {spec['name']} {kind} probe",
                "action": "Perform the drawn hero object and land the whole-line text",
                "text": label, "transition": {"kind": "end", "carrier": ""},
            }]
            plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            rows.append({
                "id": identifier, "direction": spec["id"], "direction_name": spec["name"],
                "kind": kind, "exercise": None if kind == "hook" else "row",
                "piece_dir": destination.relative_to(ROOT).as_posix(),
                "piece_js_sha256": sha(destination / "piece.js"), "plan_sha256": sha(plan_path),
                "index_sha256": sha(html_path), "tokens_path": token_path.relative_to(RUN).as_posix(),
                "tokens_sha256": sha(token_path),
                "arabic_font_sha256": sha(fonts / "NotoSansArabic.ttf"),
                "archivo_font_sha256": sha(fonts / "Archivo-VF.ttf"), "source": "drawn-in-code",
            })

    scaffold = {
        "schema_version": "1.0",
        "created_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "template_sha256": sha(TEMPLATE), "base_tokens_sha256": sha(BASE_TOKENS),
        "renderer": "MotionSmith Stage.run; pinned single-frame probe only",
        "video_created": False, "audio_created": False,
        "directions": direction_rows, "pieces": rows,
    }
    scaffold_path = PROBE_ROOT / "scaffold-style-frames.json"
    scaffold_path.write_text(json.dumps(scaffold, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "directions": len(direction_rows), "pieces": len(rows),
                      "scaffold": str(scaffold_path.relative_to(ROOT)),
                      "video_created": False, "audio_created": False}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
