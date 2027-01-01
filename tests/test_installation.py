#!/usr/bin/env python3
"""Deliberate fail-closed installation tests (no network or video render)."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]


class InstallationFailureTest(unittest.TestCase):
    def test_missing_manifest_inputs_stop_with_named_report(self) -> None:
        with tempfile.TemporaryDirectory(prefix="arena-install-failure-") as temporary:
            root = Path(temporary)
            (root / "kernel").mkdir()
            shutil.copy2(REPO / "kernel" / "bootstrap.py", root / "kernel" / "bootstrap.py")
            result = subprocess.run(
                [sys.executable, str(root / "kernel" / "bootstrap.py"), "--install"],
                cwd=root, text=True, capture_output=True,
                env={"PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(result.returncode, 2, msg=result.stdout + result.stderr)
            report = json.loads((root / "install_report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "failed")
            self.assertEqual(report["error"]["name"], "MANIFEST_INPUT_MISSING")
            self.assertIn("AGENTS.md", report["error"]["message"])
            stop = json.loads((root / "stop.json").read_text(encoding="utf-8"))
            self.assertEqual(stop["trigger_id"], "INSTALL_BOOTSTRAP_FAILURE")
            self.assertIn("exact_question", stop)
            self.assertIn("MANIFEST_INPUT_MISSING", (root / "bootstrap.log").read_text(encoding="utf-8"))

    def test_missing_lockfile_is_not_silently_ignored(self) -> None:
        with tempfile.TemporaryDirectory(prefix="arena-lock-failure-") as temporary:
            root = Path(temporary)
            (root / "kernel").mkdir()
            (root / "locks" / "node").mkdir(parents=True)
            shutil.copy2(REPO / "kernel" / "bootstrap.py", root / "kernel" / "bootstrap.py")
            (root / "AGENTS.md").write_text("test", encoding="utf-8")
            (root / "harness-manifest.yaml").write_text("{}", encoding="utf-8")
            (root / "MANIFEST.sha256").write_text("", encoding="utf-8")
            (root / "locks" / "python-requirements.txt").write_text("", encoding="utf-8")
            # Deliberately omit locks/node/package-lock.json.
            result = subprocess.run(
                [sys.executable, str(root / "kernel" / "bootstrap.py"), "--install"],
                cwd=root, text=True, capture_output=True,
                env={"PYTHONDONTWRITEBYTECODE": "1"},
            )
            self.assertEqual(result.returncode, 2, msg=result.stdout + result.stderr)
            report = json.loads((root / "install_report.json").read_text(encoding="utf-8"))
            self.assertEqual(report["error"]["name"], "MANIFEST_INPUT_MISSING")
            self.assertIn("locks/node/package-lock.json", report["error"]["message"])


if __name__ == "__main__":
    unittest.main()
