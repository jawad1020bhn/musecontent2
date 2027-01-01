#!/usr/bin/env python3
"""Compile a bounded stage packet; never load the whole repository."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--stage", required=True)
    parser.add_argument("--skill", action="append", default=[])
    args = parser.parse_args()
    if len(args.skill) > 1:
        raise SystemExit("context packet allows at most one skill excerpt")
    run = Path(args.run_dir).resolve()
    state = json.loads((run / "00-admin/state.json").read_text(encoding="utf-8"))
    stage = next(item for item in json.loads((ROOT / "kernel/stages.json").read_text())["stages"] if item["id"] == args.stage)
    invariants = "R-01..R-05 apply. Exactly one director writes run files. No generated audio. No bypass renderer. No self-score or self-approval. Evidence or it did not happen."
    stage_card = json.dumps(stage, ensure_ascii=False)
    state_summary = json.dumps({key: state[key] for key in ("run_id", "stage", "stage_status", "brief", "budgets")}, ensure_ascii=False)
    locked = json.dumps(state["locks"], ensure_ascii=False)
    assets = json.dumps(state["assets"], ensure_ascii=False)
    skill_text = ""
    if args.skill:
        path = ROOT / "skills" / args.skill[0] / "SKILL.md"
        if not path.is_file():
            raise SystemExit(f"missing skill {args.skill[0]}")
        skill_text = path.read_text(encoding="utf-8")[:12000]
    packet = "\n\n".join([f"# CONTEXT {args.stage}", f"INVARIANTS\n{invariants}", f"STAGE CARD\n{stage_card}", f"STATE SUMMARY\n{state_summary}", f"LOCKED DECISIONS\n{locked}", f"ASSET MANIFEST\n{assets}", f"SKILL EXCERPT {args.skill[0] if args.skill else 'none'}\n{skill_text}"])
    # Heuristic packet cap: 60k characters, with the skill excerpt explicitly bounded.
    if len(packet) > 60000:
        raise SystemExit("context packet exceeds 60000-character cap")
    destination = ROOT / "context" / f"{args.stage}.md"
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(packet + "\n", encoding="utf-8")
    print(json.dumps({"packet": str(destination), "characters": len(packet), "sha256": sha256(destination)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
