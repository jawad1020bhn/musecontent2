#!/usr/bin/env python3
"""Regenerate MANIFEST.sha256 from the tracked harness inputs.

Runtime evidence (install_report.json, bootstrap.log, probes/) is deliberately
not covered: bootstrap writes it while proving that the covered inputs work.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parents[1]
COVERED_FILES = ("AGENTS.md", "README.md", "harness-manifest.yaml")
COVERED_FOLDERS = (
    "kernel", "scripts", "tests", "skills", "agents", "templates",
    "prompts", "locks", "library", "inputs/reference-videos",
)
EXCLUDED_PARTS = {"__pycache__", ".git", ".tools", "temp"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def covered_files() -> set[str]:
    covered = set(COVERED_FILES)
    for folder in COVERED_FOLDERS:
        directory = ROOT / folder
        if not directory.is_dir():
            continue
        for path in directory.rglob("*"):
            if not path.is_file() or EXCLUDED_PARTS.intersection(path.parts):
                continue
            if path.suffix == ".pyc" or path.name == ".DS_Store":
                continue
            covered.add(path.relative_to(ROOT).as_posix())
    # These are required inputs even if a partial checkout omitted a folder.
    covered.add("library/ledger.json")
    return covered


def main() -> int:
    missing = [name for name in sorted(covered_files()) if not (ROOT / name).is_file()]
    if missing:
        raise SystemExit("cannot generate manifest; missing covered files: " + ", ".join(missing))
    lines = [f"{sha256(ROOT / name)}  {name}" for name in sorted(covered_files())]
    destination = ROOT / "MANIFEST.sha256"
    temporary = destination.with_suffix(".tmp")
    temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(temporary, destination)
    print(f"wrote {destination.relative_to(ROOT)} with {len(lines)} covered files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
