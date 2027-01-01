#!/usr/bin/env python3
"""Extract the pinned Chromium AL2023 shared libraries into .tools/.

Run with the bootstrap venv Python (which has the pinned brotli package).
No system library directory is changed.
"""
from __future__ import annotations

import io
import json
from pathlib import Path
import shutil
import tarfile

import brotli

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / ".tools/node/node_modules/@sparticuz/chromium"
ARCHIVE = PACKAGE / "bin/al2023.tar.br"
DESTINATION = ROOT / ".tools/chromium"


def main() -> int:
    if not ARCHIVE.is_file():
        print(json.dumps({"ok": False, "error": "CHROMIUM_LIBS_ARCHIVE_MISSING", "archive": str(ARCHIVE)}))
        return 1
    if DESTINATION.exists():
        shutil.rmtree(DESTINATION)
    DESTINATION.mkdir(parents=True)
    try:
        raw = brotli.decompress(ARCHIVE.read_bytes())
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:*") as archive:
            root = DESTINATION.resolve()
            for member in archive.getmembers():
                target = (DESTINATION / member.name).resolve()
                if not target.is_relative_to(root):
                    raise ValueError(f"unsafe archive path: {member.name}")
                if member.issym() or member.islnk():
                    link = Path(member.linkname)
                    if link.is_absolute() or ".." in link.parts:
                        raise ValueError(f"unsafe archive link: {member.name} -> {member.linkname}")
                archive.extract(member, DESTINATION)
    except Exception as error:
        print(json.dumps({"ok": False, "error": "CHROMIUM_LIBS_EXTRACTION_FAILED", "detail": str(error)}))
        return 1
    libraries = DESTINATION / "lib"
    if not libraries.is_dir():
        print(json.dumps({"ok": False, "error": "CHROMIUM_LIBS_DIRECTORY_MISSING", "destination": str(DESTINATION)}))
        return 1
    (ROOT / ".tools/chromium-libs-path.txt").write_text(str(libraries) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "libraries": str(libraries), "archive": str(ARCHIVE)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
