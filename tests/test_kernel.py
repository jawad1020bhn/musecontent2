#!/usr/bin/env python3
"""Non-creative integration and negative tests for the harness kernel."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import struct
import zlib

REPO = Path(__file__).resolve().parents[1]


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class KernelIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="arena-kernel-test-")
        self.root = Path(self.temp.name) / "harness"
        self.root.mkdir()
        for folder in ("kernel", "scripts", "tests"):
            shutil.copytree(REPO / folder, self.root / folder,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for name in ("AGENTS.md", "README.md"):
            shutil.copy2(REPO / name, self.root / name)
        (self.root / "harness-manifest.yaml").write_text(json.dumps({
            "schema_version": "1.0", "creative_render_authorized": False,
        }), encoding="utf-8")
        (self.root / "bootstrap.log").write_text("ready\nBOOTSTRAP_OK fixture\n", encoding="utf-8")
        self._make_reference_videos()
        (self.root / "library").mkdir()
        (self.root / "library" / "ledger.json").write_text(json.dumps({
            "version": "1.0", "items": [],
        }), encoding="utf-8")
        self._write_bootstrap_fixture()
        self._write_manifest()
        self._git("init", "-q")
        self._git("config", "user.email", "tests@example.invalid")
        self._git("config", "user.name", "Kernel Tests")
        self._git("add", ".")
        self._git("commit", "-qm", "test fixture")
        self.brief = self.root / "inputs" / "brief-source.json"
        self.brief.parent.mkdir(exist_ok=True)
        # Deliberately non-canonical bytes: init must not rewrite the approved file.
        self.brief.write_text('{\n    "topic": "test topic", "format_id": "ranking",\n'
                              '    "duration_s": 15, "platform": "reels",\n'
                              '    "caption_language": "en", "width": 1080, "height": 1920\n}',
                              encoding="utf-8")
        self.brief_approval = self.root / "inputs" / "brief-approval.json"
        self.brief_approval.write_text(json.dumps({
            "approver": "human", "decision": "approve", "brief_sha256": digest(self.brief),
            "notes": "test approval", "approved_at": "2027-01-01T00:00:00Z",
        }), encoding="utf-8")
        self.run_dir = self.root / "runs" / "test"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _git(self, *args: str) -> None:
        subprocess.run(["git", *args], cwd=self.root, check=True,
                       capture_output=True, text=True)

    def _make_reference_videos(self) -> None:
        folder = self.root / "inputs" / "reference-videos"
        folder.mkdir(parents=True)
        files = {}
        for name in ("one.mp4", "two.mp4", "three.mp4"):
            path = folder / name
            path.write_bytes(("reference:" + name).encode())
            files[name] = digest(path)
        (folder / "RIGHTS.json").write_text(json.dumps({"files": files}), encoding="utf-8")

    @staticmethod
    def _png(width: int = 1080, height: int = 1920) -> bytes:
        """Small valid grayscale PNG fixture; no browser is needed for unit tests."""
        def chunk(kind: bytes, data: bytes) -> bytes:
            return (struct.pack(">I", len(data)) + kind + data
                    + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
        header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
        scanlines = b"".join(b"\x00" + b"\x00" * width for _ in range(height))
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
                + chunk(b"IDAT", zlib.compress(scanlines, 9)) + chunk(b"IEND", b""))

    def _write_bootstrap_fixture(self) -> None:
        tools = self.root / ".tools"
        (tools / "node" / "node_modules").mkdir(parents=True)
        for name in ("ffmpeg", "ffprobe"):
            path = tools / name
            path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            path.chmod(0o755)
        probes = self.root / "probes"
        probes.mkdir()
        chromium_png = self._png()
        frame_png = self._png()
        (probes / "chromium-proof.png").write_bytes(chromium_png)
        (probes / "motionsmith-frame.png").write_bytes(frame_png)
        chromium = {
            "ok": True, "gpu": {"webgl": True}, "arabic_measured_width": 100,
            "loaded_fonts": {name: True for name in
                             ("Archivo", "Fraunces", "JetBrains Mono", "Noto Sans Arabic")},
            "screenshot": "probes/chromium-proof.png",
            "screenshot_sha256": digest(probes / "chromium-proof.png"),
            "screenshot_bytes": len(chromium_png),
        }
        frame = {
            "ok": True, "video_created": False, "requested_samples": 2,
            "seconds_per_frame": 0.25, "gpu": {"webgl": True}, "page_errors": [],
            "time": 1, "fps": 30, "frame": 30, "width": 1080, "height": 1920,
            "output": "probes/motionsmith-frame.png",
            "screenshot_sha256": digest(probes / "motionsmith-frame.png"),
            "screenshot_bytes": len(frame_png),
        }
        (probes / "chromium-probe.stdout.json").write_text(json.dumps(chromium), encoding="utf-8")
        (probes / "motionsmith-frame.stdout.json").write_text(json.dumps(frame), encoding="utf-8")
        font_rows = []
        for name, notice in (("Archivo-VF.ttf", "OFL-Archivo.txt"),
                             ("Fraunces-VF.ttf", "OFL-Fraunces.txt"),
                             ("JetBrainsMono-VF.ttf", "OFL-JetBrainsMono.txt"),
                             ("NotoSansArabic.ttf", "OFL-NotoSansArabic.txt")):
            font = self.root / "library" / "assets" / name
            font.parent.mkdir(parents=True, exist_ok=True)
            font.write_bytes(("fixture font:" + name).encode())
            license_path = self.root / "library" / "licenses" / notice
            license_path.parent.mkdir(parents=True, exist_ok=True)
            license_path.write_text("fixture OFL notice", encoding="utf-8")
            font_rows.append({"file": font.relative_to(self.root).as_posix(),
                              "sha256": digest(font),
                              "license_notice": license_path.relative_to(self.root).as_posix()})
        hosts = {name: {"reachable": True} for name in
                 ("github.com", "codeload.github.com", "api.github.com",
                  "registry.npmjs.org", "pypi.org", "files.pythonhosted.org")}
        report = {
            "status": "ready", "ffmpeg": str(tools / "ffmpeg"), "ffprobe": str(tools / "ffprobe"),
            "node_modules": str(tools / "node" / "node_modules"),
            "media": {"ffmpeg": {"buildconf": "--enable-libass --enable-libx264"}},
            "hosts": hosts,
            "probe_results": {name: True for name in
                              ("manifest", "hosts", "python", "node", "ffmpeg", "ffprobe",
                               "chromium", "fonts", "motionsmith_single_frame")},
            "chromium": chromium, "motionsmith": frame, "fonts": font_rows,
        }
        (self.root / "install_report.json").write_text(json.dumps(report), encoding="utf-8")

    def _write_manifest(self) -> None:
        covered_files = {"AGENTS.md", "README.md", "harness-manifest.yaml"}
        covered_folders = ("kernel", "scripts", "tests", "library", "inputs/reference-videos")
        for folder in covered_folders:
            for path in (self.root / folder).rglob("*"):
                if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                    covered_files.add(path.relative_to(self.root).as_posix())
        lines = [f"{digest(self.root / name)}  {name}" for name in sorted(covered_files)]
        (self.root / "MANIFEST.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def cli(self, *args: str, expected: int | None = None) -> subprocess.CompletedProcess:
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        result = subprocess.run([sys.executable, *args], cwd=self.root, env=env,
                                capture_output=True, text=True)
        if expected is not None:
            self.assertEqual(result.returncode, expected,
                             msg=f"stdout={result.stdout}\nstderr={result.stderr}")
        return result

    def kernel(self, *args: str, expected: int | None = None) -> subprocess.CompletedProcess:
        return self.cli(str(self.root / "kernel" / "run.py"), *args, expected=expected)

    def gate(self, stage: str, expected: int | None = None) -> subprocess.CompletedProcess:
        return self.cli(str(self.root / "scripts" / "check_gates.py"),
                        "--stage", stage, "--run-dir", str(self.run_dir), expected=expected)

    def init_run(self, duration: int | float = 15) -> None:
        if duration != 15:
            self.brief.write_text(json.dumps({
                "topic": "test topic", "format_id": "ranking", "duration_s": duration,
                "platform": "reels", "caption_language": "en", "width": 1080, "height": 1920,
            }, ensure_ascii=False), encoding="utf-8")
            self.brief_approval.write_text(json.dumps({
                "approver": "human", "decision": "approve", "brief_sha256": digest(self.brief),
                "notes": "test approval", "approved_at": "2027-01-01T00:00:00Z",
            }), encoding="utf-8")
        self.kernel("init", "--run-dir", str(self.run_dir), "--run-id", "test",
                    "--brief", str(self.brief), "--brief-approval", str(self.brief_approval),
                    expected=0)

    def _write_script_fixtures(self, durations: list[float], codes: list[str] | None = None) -> None:
        """Write a contiguous script plan with unique, registered composition signatures."""
        if codes is None:
            codes = [f"S{index:02d}" for index in range(1, len(durations) + 1)]
        self.assertEqual(len(codes), len(durations))
        folder = self.run_dir / "03-script"
        folder.mkdir(parents=True, exist_ok=True)
        shots = []
        scenes = []
        cursor = 0.0
        for index, (duration, code) in enumerate(zip(durations, codes), 1):
            start = round(cursor, 3)
            end = round(cursor + duration, 3)
            cursor = end
            shots.append({
                "scene": f"test-scene-{index:02d}", "shot_code": code,
                "composition": f"test-composition-{index:02d}", "camera": "static",
                "transition_in": "cut", "visual_subject": "drawn test subject",
                "motion_verb": "move", "text_words": ["test text"],
                "duration_s": duration, "real_asset_seconds": 0,
            })
            scenes.append({"scene": f"test-scene-{index:02d}", "t_start": start,
                           "t_end": end, "beat": f"test beat {index}"})
        (folder / "shot-list.json").write_text(json.dumps({"version": "1.0", "shots": shots}, ensure_ascii=False), encoding="utf-8")
        (folder / "pacing-map.json").write_text(json.dumps({"version": "1.0", "scenes": scenes}, ensure_ascii=False), encoding="utf-8")

    def state(self) -> dict:
        return json.loads((self.run_dir / "00-admin" / "state.json").read_text())

    def save_state(self, state: dict) -> None:
        (self.run_dir / "00-admin" / "state.json").write_text(json.dumps(state, indent=2) + "\n")

    def test_init_preserves_approved_brief_and_allows_adjacent_stage(self) -> None:
        self.init_run()
        self.assertEqual((self.run_dir / "01-inputs" / "brief.json").read_bytes(), self.brief.read_bytes())
        self.assertEqual(self.state()["brief_approval_sha256"], digest(self.brief_approval))
        self.kernel("advance", "--run-dir", str(self.run_dir), "--to", "RESEARCH", expected=0)
        self.assertEqual(self.state()["stage"], "RESEARCH")
        # The gate receipt hashed the old state; normal advancement must not make
        # historical receipt verification fail merely because state changed.
        self.kernel("verify", "--run-dir", str(self.run_dir), expected=0)

    def test_stage_skip_is_rejected(self) -> None:
        self.init_run()
        result = self.kernel("advance", "--run-dir", str(self.run_dir), "--to", "SCRIPT", expected=2)
        self.assertIn("stage-skip", result.stderr)
        self.assertEqual(self.state()["stage"], "BOOTSTRAP")

    def test_tampered_receipt_is_rejected(self) -> None:
        self.init_run()
        self.kernel("advance", "--run-dir", str(self.run_dir), "--to", "RESEARCH", expected=0)
        trace = self.run_dir / "00-admin" / "trace.jsonl"
        receipt = json.loads(trace.read_text().splitlines()[0])
        receipt["tool"] = "tampered"
        trace.write_text(json.dumps(receipt) + "\n", encoding="utf-8")
        result = self.kernel("verify", "--run-dir", str(self.run_dir), expected=1)
        self.assertIn("receipt", (result.stdout + result.stderr).lower())

    def test_missing_human_approval_fails_design_gate(self) -> None:
        self.init_run()
        state = self.state()
        state["stage"] = "DESIGN"
        tokens = self.run_dir / "04-design" / "design-tokens.json"
        tokens.write_text(json.dumps({
            "version": "1.0", "world": "dark", "palette": {}, "type_scale_px": {},
            "spacing": [], "safe_zones": {}, "motion": {},
        }), encoding="utf-8")
        state["locks"]["tokens_sha256"] = digest(tokens)
        self.save_state(state)
        result = self.gate("DESIGN", expected=1)
        self.assertIn("human approval missing", result.stdout)

    def test_missing_audio_evidence_fails_assembly_gate(self) -> None:
        self.init_run()
        state = self.state()
        state["stage"] = "ASSEMBLY"
        self.save_state(state)
        (self.run_dir / "09-publish" / "final.mp4").write_bytes(b"not a media fixture")
        (self.run_dir / "09-publish" / "captions.ass").write_text("test", encoding="utf-8")
        (self.run_dir / "08-qa" / "loudnorm.json").write_text("{}", encoding="utf-8")
        result = self.gate("ASSEMBLY", expected=1)
        self.assertIn("audio lock missing", result.stdout)
        self.assertIn("licensed/provided music", result.stdout)

    def test_audio_lock_checks_each_file_against_ledger(self) -> None:
        audio_folder = self.root / "library" / "audio"
        audio_folder.mkdir()
        rows = []
        paths = {}
        for kind in ("music", "sfx"):
            path = audio_folder / f"{kind}.wav"
            path.write_bytes((kind + " licensed fixture").encode())
            paths[kind] = path
            rows.append({
                "id": kind, "file": path.relative_to(self.root).as_posix(), "sha256": digest(path),
                "type": kind, "source": "test", "source_url": "https://example.invalid/licence",
                "creator": "test", "licence": "test licence", "licence_url": "https://example.invalid/licence",
                "attribution_required": False, "attribution_text": "",
                "downloaded_date": "2027-01-01", "certificate_ref": "test", "allowed_use": "test",
            })
        (self.root / "library" / "ledger.json").write_text(json.dumps({"version": "1.0", "items": rows}))
        self._write_manifest()
        self._git("add", ".")
        self._git("commit", "-qm", "audio fixture")
        self.init_run()
        self.kernel("lock", "--run-dir", str(self.run_dir),
                    "--audio", str(paths["music"]), "--audio", str(paths["sfx"]), expected=0)
        self.assertEqual(set(self.state()["locks"]["audio_sha256"]),
                         {digest(paths["music"]), digest(paths["sfx"])})
        paths["music"].write_bytes(b"tampered")
        result = self.kernel("lock", "--run-dir", str(self.run_dir),
                             "--audio", str(paths["music"]), expected=2)
        self.assertIn("not licensed/provided", result.stderr)

    def test_example_only_artifact_fails_placeholder_gate(self) -> None:
        self.init_run()
        state = self.state()
        state["stage"] = "CONCEPT"
        self.save_state(state)
        (self.run_dir / "03-script" / "script.md").write_text("EXAMPLE_ONLY", encoding="utf-8")
        result = self.gate("CONCEPT", expected=1)
        self.assertIn("placeholder text", result.stdout)

    def test_bootstrap_gate_rejects_missing_probe_png(self) -> None:
        self.init_run()
        (self.root / "probes" / "chromium-proof.png").unlink()
        result = self.gate("BOOTSTRAP", expected=1)
        self.assertIn("probe PNG missing", result.stdout)

    def test_missing_critic_receipt_fails_critic_gate(self) -> None:
        self.init_run()
        state = self.state()
        state["stage"] = "CRITIC"
        self.save_state(state)
        raw = self.run_dir / "08-qa" / "critic-raw" / "critic.json"
        hard_gates = [{"id": "safe", "pass": True, "evidence": "test"}]
        dimensions = {"clarity": 8}
        raw.write_text(json.dumps({
            "critic": "motionmaxxing", "dimensions": dimensions, "total": 90,
            "loops": 0, "hard_gates": hard_gates,
        }), encoding="utf-8")
        (self.run_dir / "08-qa" / "qa-report.json").write_text(json.dumps({
            "hard_gates": hard_gates, "dimensions": dimensions, "total": 90,
            "raw_critic_path": "08-qa/critic-raw/critic.json", "raw_sha256": digest(raw),
            "loops": 0,
        }), encoding="utf-8")
        result = self.gate("CRITIC", expected=1)
        self.assertIn("independent MotionMaxxing", result.stdout)
        self.assertIn("QA report has no receipt", result.stdout)

    def test_45_second_brief_and_registered_shots_pass_script_gate(self) -> None:
        self.init_run(duration=45)
        # Alternating short/long beats total 45s and retain the original CV rule.
        self._write_script_fixtures([1.5, 3.5] * 9)
        result = self.gate("SCRIPT", expected=0)
        self.assertTrue(json.loads(result.stdout)["ok"])

    def test_uniform_pacing_still_fails_for_45_seconds(self) -> None:
        self.init_run(duration=45)
        self._write_script_fixtures([3.0] * 15)
        result = self.gate("SCRIPT", expected=1)
        self.assertIn("pacing CV below 0.35", result.stdout)

    def test_duplicate_shot_code_still_fails(self) -> None:
        self.init_run(duration=45)
        self._write_script_fixtures([1.5, 3.5] * 9, ["S01"] + ["S02"] * 17)
        result = self.gate("SCRIPT", expected=1)
        self.assertIn("shot codes are not unique", result.stdout)

    def test_unregistered_shot_code_fails_even_with_valid_syntax(self) -> None:
        self.init_run(duration=45)
        codes = ["S01", "S99"] + [f"S{index:02d}" for index in range(2, 18)]
        self._write_script_fixtures([1.5, 3.5] * 9, codes)
        result = self.gate("SCRIPT", expected=1)
        self.assertIn("unregistered shot code: S99", result.stdout)


if __name__ == "__main__":
    unittest.main()
