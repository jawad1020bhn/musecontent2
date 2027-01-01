#!/usr/bin/env python3
"""Mechanical stage gates. Every check returns observable evidence or FAIL."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import struct
import subprocess

from run import (ROOT, creative_render_authorized, load_state, read_receipts, sha256,
                 validate_human_approval)
from schema import validate_named
from verify import audit_receipts, verify_manifest, verify_reference_rights


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _inside_run(run: Path, relative: str) -> Path | None:
    rel = Path(relative)
    if rel.is_absolute() or ".." in rel.parts or rel.as_posix() != relative:
        return None
    target = (run / rel).resolve()
    return target if target.is_relative_to(run.resolve()) else None


def _inside_root(relative: str) -> Path | None:
    rel = Path(relative)
    if rel.is_absolute() or ".." in rel.parts or rel.as_posix() != relative:
        return None
    target = (ROOT / rel).resolve()
    return target if target.is_relative_to(ROOT.resolve()) else None


def check_manifest(run: Path) -> list[str]:
    errors = verify_manifest() + verify_reference_rights()
    report = ROOT / "install_report.json"
    log = ROOT / "bootstrap.log"
    if not report.is_file():
        errors.append("install_report.json missing")
    if not log.is_file() or not log.read_text(encoding="utf-8", errors="replace").strip():
        errors.append("bootstrap.log missing/empty")
    if report.is_file():
        data = read_json(report)
        if not isinstance(data, dict) or data.get("status") != "ready":
            errors.append("bootstrap is not ready: " + json.dumps(data.get("blockers", data.get("status")), ensure_ascii=False))
    return errors


def _installation_artifact(value) -> Path | None:
    if not isinstance(value, str) or not value:
        return None
    path = Path(value)
    target = path.resolve() if path.is_absolute() else (ROOT / path).resolve()
    return target if target.is_relative_to(ROOT.resolve()) else None


def _check_png(path: Path, expected_hash: str, expected_bytes: int, width: int, height: int) -> list[str]:
    if not path.is_file():
        return [f"probe PNG missing: {path.name}"]
    data = path.read_bytes()
    errors = []
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        errors.append(f"probe is not a PNG: {path.name}")
    else:
        actual_size = struct.unpack(">II", data[16:24])
        if actual_size != (width, height):
            errors.append(f"probe dimensions {actual_size} != {(width, height)}: {path.name}")
    if sha256(path) != expected_hash:
        errors.append(f"probe hash mismatch: {path.name}")
    if expected_bytes is not None and len(data) != expected_bytes:
        errors.append(f"probe byte count mismatch: {path.name}")
    return errors


def check_install_probes(run: Path) -> list[str]:
    """Validate the actual local install evidence, not just a ready label."""
    path = ROOT / "install_report.json"
    if not path.is_file():
        return ["install_report.json missing for probe validation"]
    try:
        report = read_json(path)
    except (OSError, json.JSONDecodeError) as error:
        return [f"install_report.json invalid: {error}"]
    errors: list[str] = []
    required_probes = {"manifest", "hosts", "python", "node", "ffmpeg", "ffprobe",
                       "chromium", "fonts", "motionsmith_single_frame"}
    results = report.get("probe_results", {})
    missing = sorted(required_probes - set(results))
    if missing or any(results.get(name) is not True for name in required_probes):
        errors.append("install probe results missing/not true: " + ", ".join(missing or ["one or more false"]))
    log = ROOT / "bootstrap.log"
    if not log.is_file() or "BOOTSTRAP_OK" not in log.read_text(encoding="utf-8", errors="replace"):
        errors.append("bootstrap.log has no BOOTSTRAP_OK receipt")
    hosts = report.get("hosts", {})
    expected_hosts = {"github.com", "codeload.github.com", "api.github.com",
                      "registry.npmjs.org", "pypi.org", "files.pythonhosted.org"}
    if set(hosts) != expected_hosts or any(not row.get("reachable") for row in hosts.values()):
        errors.append("host allowlist probe evidence incomplete")

    tools_root = (ROOT / ".tools").resolve()
    for key in ("ffmpeg", "ffprobe"):
        target = _installation_artifact(report.get(key))
        if target is None or not target.is_file() or not target.is_relative_to(tools_root):
            errors.append(f"{key} is not an executable inside .tools/: {report.get(key)!r}")
        elif not target.stat().st_mode & 0o111:
            errors.append(f"{key} is not executable: {target}")
    node_modules = _installation_artifact(report.get("node_modules"))
    if node_modules is None or not node_modules.is_dir() or not node_modules.is_relative_to(tools_root):
        errors.append("node_modules is not a local .tools directory")
    media = report.get("media", {})
    buildconf = media.get("ffmpeg", {}).get("buildconf", "")
    if any(flag not in buildconf for flag in ("--enable-libass", "--enable-libx264")):
        errors.append("ffmpeg required build flags absent from recorded buildconf")

    chromium = report.get("chromium", {})
    if not chromium.get("ok") or not chromium.get("gpu", {}).get("webgl"):
        errors.append("Chromium/WebGL probe not ok")
    if not chromium.get("arabic_measured_width", 0) > 0:
        errors.append("Arabic text measurement evidence missing")
    loaded = chromium.get("loaded_fonts", {})
    if set(loaded) != {"Archivo", "Fraunces", "JetBrains Mono", "Noto Sans Arabic"} or not all(loaded.values()):
        errors.append("required font loading evidence incomplete")
    chrome_png = _installation_artifact(chromium.get("screenshot"))
    if chrome_png is not None:
        errors.extend(_check_png(chrome_png, chromium.get("screenshot_sha256", ""),
                                 chromium.get("screenshot_bytes"), 1080, 1920))
    else:
        errors.append("Chromium proof path escapes installation root")

    frame = report.get("motionsmith", {})
    if not frame.get("ok") or frame.get("video_created") is not False:
        errors.append("MotionSmith single-frame probe not ok or video_created is not false")
    if frame.get("requested_samples") != 2 or not frame.get("seconds_per_frame", 0) > 0:
        errors.append("MotionSmith two-sample frame timing evidence missing")
    if not frame.get("gpu", {}).get("webgl") or frame.get("page_errors"):
        errors.append("MotionSmith GPU/page error evidence failed")
    frame_png = _installation_artifact(frame.get("output"))
    if frame_png is not None:
        width = frame.get("width")
        height = frame.get("height")
        if (width, height) != (1080, 1920):
            errors.append("MotionSmith probe is not 1080x1920")
        errors.extend(_check_png(frame_png, frame.get("screenshot_sha256", ""),
                                 frame.get("screenshot_bytes"), width, height))
    else:
        errors.append("MotionSmith proof path escapes installation root")
    if frame.get("frame") != int(frame.get("time", -1) * frame.get("fps", 0)):
        errors.append("MotionSmith frame/time/fps evidence inconsistent")

    fonts = report.get("fonts", [])
    font_names = {Path(row.get("file", "")).name for row in fonts}
    if not {"Archivo-VF.ttf", "Fraunces-VF.ttf", "JetBrainsMono-VF.ttf", "NotoSansArabic.ttf"}.issubset(font_names):
        errors.append("font inventory lacks a required probe font")
    for row in fonts:
        target = _installation_artifact(row.get("file"))
        notice = _installation_artifact(row.get("license_notice"))
        if target is None or not target.is_file() or sha256(target) != row.get("sha256"):
            errors.append(f"font hash/missing evidence: {row.get('file')}")
        if notice is None or not notice.is_file():
            errors.append(f"font license notice missing: {row.get('license_notice')}")

    # Raw stdout is evidence too: it must parse to the same probe objects.
    for key, saved in (("chromium", "probes/chromium-probe.stdout.json"),
                       ("motionsmith", "probes/motionsmith-frame.stdout.json")):
        raw_path = ROOT / saved
        if not raw_path.is_file():
            errors.append(f"raw probe stdout missing: {saved}")
            continue
        try:
            raw = json.loads(raw_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            errors.append(f"raw probe stdout invalid: {saved}: {error}")
            continue
        if raw != report.get(key):
            errors.append(f"raw probe stdout differs from install report: {saved}")
    return errors


def check_sources(run: Path) -> list[str]:
    path = run / "00-admin" / "sources.json"
    if not path.is_file():
        return ["sources.json missing"]
    data = read_json(path)
    errors = validate_named(data, "sources")
    aggregators = ("instagram.com", "tiktok.com", "youtube.com", "facebook.com", "x.com", "twitter.com")
    for item in data.get("items", []):
        if any(domain in item["source_url"] for domain in aggregators):
            errors.append(f"aggregator-only source: {item['id']}")
        if not item["source_url"].startswith("https://"):
            errors.append(f"source is not HTTPS: {item['id']}")
    return errors


def check_benchmark(run: Path) -> list[str]:
    path = run / "02-research" / "benchmark.json"
    if not path.is_file():
        return ["benchmark.json missing"]
    data = read_json(path)
    errors = validate_named(data, "benchmark")
    state = load_state(run)
    seen = set()
    for ref in data.get("references", []):
        if ref["id"] in seen:
            errors.append(f"duplicate reference: {ref['id']}")
        seen.add(ref["id"])
        target = _inside_run(run, ref["path"])
        if target is None or not target.is_file() or sha256(target) != ref["sha256"]:
            errors.append(f"reference missing/hash mismatch: {ref['id']}")
        if not ref["topic_match"]:
            errors.append(f"reference is not topic-matched: {ref['id']}")
        metrics = ref.get("metrics", {})
        if metrics.get("format_id") != state["brief"]["format_id"] or metrics.get("topic") != state["brief"]["topic"]:
            errors.append(f"reference format/topic evidence does not match brief: {ref['id']}")
    teardown = run / "02-research" / "teardown.md"
    sheets = run / "02-research" / "contact-sheets"
    if not teardown.is_file() or not teardown.read_text(encoding="utf-8").strip():
        errors.append("three-reference teardown.md missing/empty")
    if not sheets.is_dir() or not any(sheets.iterdir()):
        errors.append("reference contact-sheets missing/empty")
    return errors


def check_style(run: Path) -> list[str]:
    tokens = run / "04-design" / "design-tokens.json"
    if not tokens.is_file():
        return ["design-tokens.json missing"]
    errors = validate_named(read_json(tokens), "design-tokens")
    state = load_state(run)
    if state["locks"]["tokens_sha256"] != sha256(tokens):
        errors.append("token lock does not match design-tokens.json")
    try:
        approved = validate_human_approval(run, "style")
        if not any(relative.startswith("04-design/") and relative.lower().endswith(".png")
                   for relative, _ in approved):
            errors.append("STYLE approval does not bind a rendered design PNG")
    except (RuntimeError, ValueError, OSError, json.JSONDecodeError) as error:
        errors.append(str(error))
    return errors


def check_first_frame(run: Path) -> list[str]:
    frame = run / "04-design" / "first-frame.png"
    if not frame.is_file():
        return ["first-frame.png missing"]
    errors = []
    state = load_state(run)
    if state["locks"]["styleframe_sha256"] != sha256(frame):
        errors.append("styleframe lock does not match first-frame.png")
    try:
        validate_human_approval(run, "first_frame")
    except (RuntimeError, ValueError, OSError, json.JSONDecodeError) as error:
        errors.append(str(error))
    return errors


def _shot_registry() -> tuple[dict[str, dict], list[str]]:
    """Load the tracked registry; a code is not valid just because it matches SXX."""
    path = ROOT / "kernel" / "shot-registry.json"
    if not path.is_file():
        return {}, ["shot registry missing: kernel/shot-registry.json"]
    try:
        data = read_json(path)
    except (OSError, json.JSONDecodeError) as error:
        return {}, [f"shot registry invalid: {error}"]
    errors = validate_named(data, "shot-registry")
    registry: dict[str, dict] = {}
    for row in data.get("shots", []):
        if not isinstance(row, dict) or not isinstance(row.get("shot_code"), str):
            continue
        code = row["shot_code"]
        if code in registry:
            errors.append(f"duplicate shot registry code: {code}")
        registry[code] = row
    return registry, errors


def check_shots(run: Path) -> list[str]:
    path = run / "03-script" / "shot-list.json"
    if not path.is_file():
        return ["shot-list.json missing"]
    data = read_json(path)
    errors = validate_named(data, "shot-list")
    shots = data.get("shots", [])
    registry, registry_errors = _shot_registry()
    errors.extend(registry_errors)
    codes = [shot.get("shot_code") for shot in shots if isinstance(shot, dict)]
    if len(codes) != len(set(codes)):
        errors.append("shot codes are not unique")
    registered_types = [registry[code].get("shot_type") for code in codes if code in registry]
    if len(registered_types) != len(set(registered_types)):
        errors.append("shot types are not unique")
    for code in codes:
        if code not in registry:
            errors.append(f"unregistered shot code: {code}")
    if shots and shots[0].get("shot_code") not in {"S01", "S02", "S03", "S05"}:
        errors.append("frame-1 shot type is illegal")
    if shots:
        approved_duration = float(load_state(run)["brief"]["duration_s"])
        total = sum(float(shot["duration_s"]) for shot in shots)
        if abs(total - approved_duration) > 0.1:
            errors.append(f"shot durations total {total}, not the approved {approved_duration}s")
        for shot in shots:
            if shot["real_asset_seconds"] > shot["duration_s"]:
                errors.append(f"real asset duration exceeds shot: {shot['shot_code']}")
    scene_order: list[str] = []
    scene_signatures: dict[str, set[tuple[str, str]]] = {}
    for shot in shots:
        if shot["scene"] not in scene_order:
            scene_order.append(shot["scene"])
        scene_signatures.setdefault(shot["scene"], set()).add((shot["composition"], shot["camera"]))
    for previous, current in zip(scene_order, scene_order[1:]):
        if scene_signatures[previous] & scene_signatures[current]:
            errors.append(f"adjacent scenes share composition+camera at {current}")
    for index, shot in enumerate(shots):
        for earlier in shots[max(0, index - 7):index]:
            if earlier["shot_code"] == shot["shot_code"]:
                errors.append(f"shot code repeated within eight scenes: {shot['shot_code']}")
    return errors


def check_pacing(run: Path) -> list[str]:
    path = run / "03-script" / "pacing-map.json"
    if not path.is_file():
        return ["pacing-map.json missing"]
    data = read_json(path)
    errors = validate_named(data, "pacing-map")
    scenes = data.get("scenes", [])
    approved_duration = float(load_state(run)["brief"]["duration_s"])
    durations = [scene["t_end"] - scene["t_start"] for scene in scenes]
    if any(value <= 0 for value in durations):
        errors.append("non-positive shot duration")
    if any(value < 1.2 - 1e-9 or value > 3.5 + 1e-9 for value in durations):
        errors.append("scene duration outside the 1.2..3.5s bounds")
    if abs(sum(durations) - approved_duration) > 0.1:
        errors.append(f"pacing-map duration total does not match the approved {approved_duration}s")
    if scenes:
        if scenes[0]["t_start"] != 0 or abs(scenes[-1]["t_end"] - approved_duration) > 0.1:
            errors.append(f"pacing map must cover 0..{approved_duration}s within 0.1s")
        for previous, current in zip(scenes, scenes[1:]):
            if previous["t_end"] != current["t_start"]:
                errors.append(f"pacing gap/overlap at {current['scene']}")
    if len(durations) > 1:
        # Keep the original pacing-variance and metronome rules unchanged.
        mean = sum(durations) / len(durations)
        variance = sum((value - mean) ** 2 for value in durations) / len(durations)
        cv = (variance ** 0.5 / mean) if mean else 0
        if cv < 0.35:
            errors.append(f"pacing CV below 0.35: {cv:.3f}")
        for index in range(len(durations) - 3):
            window = durations[index:index + 4]
            if max(window) <= min(window) * 1.15:
                errors.append(f"metronome run at scene index {index}")
    return errors


def check_placeholders(run: Path) -> list[str]:
    errors = []
    pattern = re.compile(
        r"TBD|Lorem|your text|\{\{[A-Z_]+\}\}|\bTITLE\b|PLACEHOLDER|"
        r"EXAMPLE_ONLY|replace me|example\.invalid",
        re.I,
    )
    for folder in ("02-research", "03-script", "04-design", "06-code", "09-publish"):
        for path in (run / folder).rglob("*"):
            if path.is_file() and path.suffix.lower() in {".md", ".json", ".js", ".mjs", ".html", ".css", ".ass", ".txt"}:
                text = path.read_text(encoding="utf-8", errors="replace")
                if pattern.search(text):
                    errors.append(f"placeholder text in {path.relative_to(run)}")
    return errors


def check_layout(run: Path) -> list[str]:
    path = run / "08-qa" / "layout-report.json"
    if not path.is_file():
        return ["layout-report.json missing: clipping/safe-zone evidence absent"]
    data = read_json(path)
    errors = validate_named(data, "layout-report")
    for row in data.get("text_boxes", []):
        box = row["bbox"]
        if box["x"] < 72 or box["x"] + box["width"] > 1008 or box["y"] < 280 or box["y"] + box["height"] > 1450:
            errors.append(f"text outside safe zone: {row.get('id', 'unknown')}")
        if row.get("overlaps", False):
            errors.append(f"text overlap: {row.get('id', 'unknown')}")
    return errors


def _ledger() -> tuple[dict, list[str]]:
    path = ROOT / "library" / "ledger.json"
    if not path.is_file():
        return {"items": []}, ["library ledger missing"]
    data = read_json(path)
    return data, validate_named(data, "ledger")


def check_assets(run: Path) -> list[str]:
    ledger, errors = _ledger()
    rows = ledger.get("items", [])
    for row in rows:
        target = _inside_root(row["file"])
        if target is None or not target.is_file() or sha256(target) != row["sha256"]:
            errors.append(f"ledger file missing/hash mismatch: {row['id']}")
    used = run / "05-assets" / "used"
    if not used.is_dir() or not any(used.iterdir()):
        errors.append("no used real assets")
    hashes = {row["sha256"] for row in rows}
    for path in used.rglob("*"):
        if path.is_file() and sha256(path) not in hashes:
            errors.append(f"used asset has no ledger row: {path.relative_to(run)}")
    shot_path = run / "03-script" / "shot-list.json"
    if shot_path.is_file():
        shots = read_json(shot_path).get("shots", [])
        real_seconds = sum(float(shot.get("real_asset_seconds", 0)) for shot in shots)
        total_seconds = sum(float(shot.get("duration_s", 0)) for shot in shots)
        if total_seconds and real_seconds / total_seconds < 0.50:
            errors.append("real-asset runtime below 50% floor")
    return errors


def check_audio(run: Path) -> list[str]:
    final = run / "09-publish" / "final.mp4"
    if not final.is_file():
        return ["final.mp4 missing"]
    ledger, errors = _ledger()
    audio_rows = [row for row in ledger.get("items", []) if row["type"] in {"music", "sfx"}]
    if not any(row["type"] == "music" for row in audio_rows):
        errors.append("no licensed/provided music bed ledger row")
    if not any(row["type"] == "sfx" for row in audio_rows):
        errors.append("no licensed/provided SFX ledger row")
    audio_hashes = set()
    for row in audio_rows:
        target = _inside_root(row["file"])
        if target is None or not target.is_file() or sha256(target) != row["sha256"]:
            errors.append(f"audio ledger file missing/hash mismatch: {row['id']}")
        audio_hashes.add(row["sha256"])
    state = load_state(run)
    locked = set(state["locks"]["audio_sha256"] or [])
    if not locked:
        errors.append("audio lock missing")
    if not locked.issubset(audio_hashes):
        errors.append("audio lock contains a hash absent from the licensed ledger")
    metadata_path = run / "09-publish" / "metadata.json"
    if metadata_path.is_file():
        metadata = read_json(metadata_path)
        errors.extend(validate_named(metadata, "metadata"))
        metadata_hashes = set(metadata.get("audio_sha256", []))
        if not metadata_hashes.issubset(audio_hashes):
            errors.append("metadata audio hash is not in licensed ledger")
        if locked and metadata_hashes != locked:
            errors.append("metadata audio hashes do not match the audio lock")
    report = ROOT / "install_report.json"
    ffprobe = None
    if report.is_file():
        ffprobe = read_json(report).get("ffprobe")
    if not ffprobe:
        errors.append("ffprobe path missing from install_report.json")
    else:
        ffprobe_path = Path(ffprobe)
        if not ffprobe_path.is_absolute():
            ffprobe_path = ROOT / ffprobe_path
        if not ffprobe_path.is_file():
            errors.append("ffprobe path missing from install_report.json")
        else:
            probe = subprocess.run([str(ffprobe_path), "-v", "error", "-show_entries",
                                    "stream=codec_type,width,height:format=duration", "-of", "json", str(final)],
                                   text=True, capture_output=True)
            if probe.returncode:
                errors.append("ffprobe could not decode final.mp4")
            else:
                try:
                    data = json.loads(probe.stdout)
                    streams = data.get("streams", [])
                    if not any(stream.get("codec_type") == "audio" for stream in streams):
                        errors.append("final has no audio stream")
                    video = next((stream for stream in streams if stream.get("codec_type") == "video"), {})
                    if video.get("width") != 1080 or video.get("height") != 1920:
                        errors.append("final is not 1080x1920")
                    approved_duration = float(load_state(run)["brief"]["duration_s"])
                    if abs(float(data.get("format", {}).get("duration", 0)) - approved_duration) > 0.15:
                        errors.append("final duration does not match the approved brief")
                except (json.JSONDecodeError, ValueError, TypeError):
                    errors.append("ffprobe returned invalid metadata")
    return errors


def check_invocations(run: Path) -> list[str]:
    audit = audit_receipts(run, require_consumption=False)
    errors = list(audit["errors"])
    errors.extend(f"failed invocation receipt: {receipt_id}" for receipt_id in audit["failed"])
    for receipt in audit["receipts"]:
        command = " ".join(receipt["argv"])
        if re.search(r"\bPIL\b|drawtext|slideshow|remotion|hyperframes\s+render|build_soundtrack\.py|voice\.py|voice_plan\.py|scripts/sfx/|imagegen\.py", command, re.I):
            errors.append(f"denied invocation in receipt: {receipt['receipt_id']}")
        if re.search(r"kernel/host\.mjs|scripts/render\.mjs", command, re.I):
            errors.append(f"unapproved renderer in receipt: {receipt['receipt_id']}")
        if re.search(r"render_stream\.mjs|render_parallel\.mjs|sample_frames\.mjs|determinism_check\.mjs", command, re.I) and not creative_render_authorized():
            errors.append(f"creative render not authorized in receipt: {receipt['receipt_id']}")
    for path in (run / "06-code").rglob("*"):
        if path.is_file() and path.suffix in {".py", ".js", ".mjs", ".sh"}:
            if re.search(r"from\s+PIL|import\s+PIL|drawtext|slideshow|remotion|hyperframes\s+render|build_soundtrack\.py|voice\.py|voice_plan\.py|scripts/sfx/|imagegen\.py", path.read_text(encoding="utf-8", errors="replace"), re.I):
                errors.append(f"denied renderer/audio code in {path.relative_to(run)}")
    return errors


def check_consumption(run: Path) -> list[str]:
    audit = audit_receipts(run, require_consumption=True)
    return audit["errors"]


def _raw_critic(run: Path) -> tuple[Path | None, dict, list[str]]:
    folder = run / "08-qa" / "critic-raw"
    entries = list(folder.iterdir()) if folder.is_dir() else []
    if len(entries) != 1 or not entries[0].is_file():
        return None, {}, ["exactly one raw critic output required"]
    raw = entries[0]
    try:
        data = read_json(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return raw, {}, ["raw critic output is not parseable JSON"]
    return raw, data, validate_named(data, "critic-raw")


def check_critic(run: Path) -> list[str]:
    raw, data, errors = _raw_critic(run)
    if raw is None:
        return errors
    if data.get("total", 0) < 80:
        errors.append("critic total below 80")
    if any(value < 6 for value in data.get("dimensions", {}).values()):
        errors.append("critic dimension below 6")
    if data.get("loops", 3) > 2:
        errors.append("critic fix-loop budget exceeded")
    if any(not gate.get("pass", False) for gate in data.get("hard_gates", [])):
        errors.append("raw critic hard gate failed")
    if "critic" in data and data["critic"] != "motionmaxxing":
        errors.append("raw critic is not identified as MotionMaxxing")
    audit = audit_receipts(run, require_consumption=False)
    errors.extend(audit["errors"])
    raw_relative = raw.relative_to(run).as_posix()
    raw_hash = sha256(raw)
    matching = [receipt for receipt in audit["receipts"]
                if receipt["stage"] == "CRITIC" and receipt["exit_code"] == 0
                and "motionmaxxing" in receipt["tool"].lower()
                and receipt.get("output_path") == raw_relative
                and receipt.get("output_sha256") == raw_hash]
    if len(matching) != 1:
        errors.append("raw critic must have exactly one successful independent MotionMaxxing invocation receipt")
    return errors


def check_qa(run: Path) -> list[str]:
    raw, raw_data, errors = _raw_critic(run)
    path = run / "08-qa" / "qa-report.json"
    if not path.is_file():
        errors.append("qa-report.json missing")
        return errors
    data = read_json(path)
    errors.extend(validate_named(data, "qa"))
    if raw is None:
        return errors
    raw_hash = sha256(raw)
    if data.get("raw_critic_path") != raw.relative_to(run).as_posix() or data.get("raw_sha256") != raw_hash:
        errors.append("QA report does not bind raw critic hash")
    for key in ("dimensions", "total", "loops", "hard_gates"):
        if data.get(key) != raw_data.get(key):
            errors.append(f"QA report {key} differs from raw critic")
    if data.get("total", 0) < 80 or any(value < 6 for value in data.get("dimensions", {}).values()):
        errors.append("QA critic threshold failed")
    if any(not gate.get("pass", False) for gate in data.get("hard_gates", [])):
        errors.append("QA hard gate failed")
    audit = audit_receipts(run, require_consumption=False)
    errors.extend(audit["errors"])
    qa_relative = path.relative_to(run).as_posix()
    matching = [receipt for receipt in audit["receipts"]
                if receipt["stage"] in {"CRITIC", "QA"} and receipt["exit_code"] == 0
                and receipt.get("output_path") == qa_relative
                and receipt.get("output_sha256") == sha256(path)
                and raw_hash in receipt["input_hashes"]]
    if not matching:
        errors.append("QA report has no receipt binding the raw critic input and QA output")
    return errors


def _manifest(run: Path) -> tuple[dict, list[str]]:
    path = run / "06-code" / "render-manifest.json"
    if not path.is_file():
        return {}, ["render-manifest.json missing"]
    data = read_json(path)
    return data, validate_named(data, "render-manifest")


def _receipt_for_output(receipts: list[dict], relative: str, digest: str, stages: set[str]) -> list[dict]:
    return [receipt for receipt in receipts if receipt["exit_code"] == 0
            and receipt["stage"] in stages and receipt.get("output_path") == relative
            and receipt.get("output_sha256") == digest]


def check_proxy_lineage(run: Path) -> list[str]:
    data, errors = _manifest(run)
    if not data:
        return errors
    proxy = data.get("proxy", {})
    relative = proxy.get("file", "")
    target = _inside_run(run, relative)
    if target is None or not target.is_file() or sha256(target) != proxy.get("sha256"):
        errors.append("proxy missing/hash mismatch")
        return errors
    if data.get("chunks"):
        errors.append("full-resolution chunks declared at proxy gate")
    audit = audit_receipts(run, require_consumption=False)
    errors.extend(audit["errors"])
    receipts = audit["receipts"]
    if not _receipt_for_output(receipts, relative, proxy["sha256"], {"PROXY"}):
        errors.append("proxy has no successful PROXY invocation receipt")
    if any((receipt.get("output_path") or "").startswith("07-renders/chunks/") for receipt in receipts):
        errors.append("full-resolution chunk receipt exists before proxy gate")
    return errors


def check_render_lineage(run: Path) -> list[str]:
    data, errors = _manifest(run)
    if not data:
        return errors
    audit = audit_receipts(run, require_consumption=False)
    errors.extend(audit["errors"])
    receipts = audit["receipts"]
    proxy = data.get("proxy", {})
    proxy_hash = proxy.get("sha256")
    chunks = data.get("chunks", [])
    if not chunks:
        errors.append("no render chunks")
    chunk_indices = []
    for chunk in chunks:
        relative = chunk["file"]
        target = _inside_run(run, relative)
        digest = chunk["file_sha256"]
        if target is None or not target.is_file() or sha256(target) != digest:
            errors.append(f"chunk missing/hash mismatch: {relative}")
            continue
        matching = _receipt_for_output(receipts, relative, digest, {"RENDER"})
        if not matching:
            errors.append(f"chunk has no successful RENDER invocation receipt: {relative}")
        elif not any(proxy_hash in receipt["input_hashes"] for receipt in matching):
            errors.append(f"chunk receipt does not consume proxy hash: {relative}")
        chunk_indices.extend(receipts.index(receipt) for receipt in matching)
    proxy_indices = [index for index, receipt in enumerate(receipts)
                     if receipt["stage"] == "PROXY" and receipt.get("output_sha256") == proxy_hash]
    if not proxy_indices:
        errors.append("no proxy invocation receipt")
    elif chunk_indices and min(chunk_indices) < max(proxy_indices):
        errors.append("full-resolution chunk rendered before proxy")
    final = data.get("final")
    if not final:
        errors.append("final render lineage is null")
    else:
        relative = final["file"]
        target = _inside_run(run, relative)
        digest = final["sha256"]
        if target is None or not target.is_file() or sha256(target) != digest:
            errors.append("final render missing/hash mismatch")
        else:
            matching = _receipt_for_output(receipts, relative, digest, {"RENDER", "ASSEMBLY"})
            if not matching:
                errors.append("final render has no successful invocation receipt")
            if relative == "09-publish/final.mp4":
                state = load_state(run)
                if state["lineage"]["final_mp4_sha256"] != digest:
                    errors.append("state final lineage hash mismatch")
    return errors


def check_package(run: Path) -> list[str]:
    required = ["09-publish/final.mp4", "09-publish/cover.png", "09-publish/captions.ass",
                "09-publish/metadata.json", "09-publish/checklist.md", "09-publish/publish-approval.json"]
    errors = [f"publish package missing {name}" for name in required if not (run / name).is_file()]
    metadata_path = run / "09-publish" / "metadata.json"
    if metadata_path.is_file():
        metadata = read_json(metadata_path)
        errors.extend(validate_named(metadata, "metadata"))
        state = load_state(run)
        for key in ("topic", "format_id", "duration_s", "width", "height", "caption_language"):
            if metadata.get(key) != state["brief"][key]:
                errors.append(f"metadata {key} does not match approved brief")
        final = run / "09-publish" / "final.mp4"
        if final.is_file() and state["lineage"]["final_mp4_sha256"] != sha256(final):
            errors.append("publish final is not bound by state lineage")
    try:
        validate_human_approval(run, "publish")
    except (RuntimeError, ValueError, OSError, json.JSONDecodeError) as error:
        errors.append(str(error))
    return errors


def check_required_artifacts(run: Path, stage: str) -> list[str]:
    card = next(item for item in json.loads((ROOT / "kernel" / "stages.json").read_text())["stages"] if item["id"] == stage)
    errors = []
    for relative in card.get("required", []):
        target = (ROOT if stage == "BOOTSTRAP" else run) / relative
        if target.is_dir():
            if not any(target.iterdir()):
                errors.append(f"required directory empty: {relative}")
        elif not target.is_file() or target.stat().st_size == 0:
            errors.append(f"required artifact missing/empty: {relative}")
    return errors


CHECKS = {
    "BOOTSTRAP": [check_manifest, check_install_probes],
    "RESEARCH": [check_sources, check_benchmark],
    "CONCEPT": [check_sources, check_placeholders],
    "SCRIPT": [check_shots, check_pacing, check_placeholders],
    "DESIGN": [check_style, check_placeholders],
    "ASSETS": [check_assets],
    "BUILD": [check_shots, check_invocations],
    "FIRST_FRAME": [check_style, check_first_frame],
    "PROXY": [check_proxy_lineage, check_invocations],
    "CRITIC": [check_critic, check_qa],
    "RENDER": [check_render_lineage, check_invocations],
    "ASSEMBLY": [check_audio, check_render_lineage, check_invocations],
    "QA": [check_critic, check_qa, check_audio, check_layout, check_render_lineage, check_invocations],
    "PACKAGE": [check_package, check_qa, check_audio, check_render_lineage, check_invocations, check_consumption],
    "PUBLISHED": [check_package, check_qa, check_audio, check_render_lineage, check_invocations, check_consumption],
}


def run_checks(run: Path, stage: str) -> dict:
    errors = check_required_artifacts(run, stage)
    results = [{"check": "required_artifacts", "pass": not errors, "errors": errors}]
    for check in CHECKS[stage]:
        try:
            errors = check(run)
        except Exception as error:  # fail closed with the named check
            errors = [f"{check.__name__} error: {error}"]
        results.append({"check": check.__name__, "pass": not errors, "errors": errors})
    failed = [row for row in results if not row["pass"]]
    return {"ok": not failed, "stage": stage, "results": results}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", required=True)
    parser.add_argument("--run-dir", required=True)
    args = parser.parse_args()
    aliases = {
        "publish": "PACKAGE", "package": "PACKAGE", "first-frame": "FIRST_FRAME",
        "first_frame": "FIRST_FRAME", "teardown": "RESEARCH", "research": "RESEARCH",
    }
    stage = aliases.get(args.stage.lower(), args.stage.upper())
    run = Path(args.run_dir).resolve()
    if stage not in CHECKS:
        print(json.dumps({"ok": False, "error": f"unknown stage {args.stage}"}))
        return 2
    report = run_checks(run, stage)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
