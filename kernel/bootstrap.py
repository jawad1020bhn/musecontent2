#!/usr/bin/env python3
"""Fail-closed bootstrap: verify pins, install only lockfile deps, probe capabilities."""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_HOSTS = {"github.com", "codeload.github.com", "api.github.com", "registry.npmjs.org", "pypi.org", "files.pythonhosted.org"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def run_logged(log, command: list[str], **kwargs):
    log.write("$ " + " ".join(command) + "\n")
    log.flush()
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, **kwargs)
    log.write(result.stdout + result.stderr + f"\n[exit={result.returncode}]\n")
    log.flush()
    return result


def probe_hosts(log) -> dict:
    results = {}
    for host in sorted(ALLOWED_HOSTS):
        url = f"https://{host}/"
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "arena-shorts-bootstrap"})
            with urllib.request.urlopen(request, timeout=10) as response:
                results[host] = {"status": response.status, "url": url}
        except Exception as error:
            # A reachable host can return 404 on /; record the HTTP error as reachable.
            if hasattr(error, "code"):
                results[host] = {"status": error.code, "url": url, "reachable": True}
            else:
                results[host] = {"error": str(error), "url": url, "reachable": False}
        log.write(json.dumps({host: results[host]}) + "\n")
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", action="store_true", help="install missing pinned dependencies from locks/")
    args = parser.parse_args()
    log_path = ROOT / "bootstrap.log"
    report_path = ROOT / "install_report.json"
    with log_path.open("a", encoding="utf-8") as log:
        log.write(f"\n=== BOOTSTRAP {dt.datetime.now(dt.timezone.utc).isoformat()} ===\n")
        required = [ROOT / "AGENTS.md", ROOT / "harness-manifest.yaml", ROOT / "MANIFEST.sha256"]
        missing = [str(path) for path in required if not path.is_file()]
        if missing:
            log.write("MISSING " + json.dumps(missing) + "\n")
            return 2
        verify = subprocess.run([sys.executable, str(ROOT / "kernel/verify.py")], cwd=ROOT, text=True, capture_output=True)
        log.write(verify.stdout + verify.stderr)
        if verify.returncode:
            return verify.returncode
        for folder in ("inputs", "outputs", "temp", "archive"):
            (ROOT / folder).mkdir(exist_ok=True)
        hosts = probe_hosts(log)
        if any(not row.get("reachable", True) for row in hosts.values()):
            log.write("BLOCKED_HOST " + json.dumps(hosts) + "\n")
            return 4
        # Versions and capability probes are recorded as raw command output.
        commands = [
            ["python3", "-V"], ["node", "-v"], ["npm", "-v"],
            [str(ROOT / ".tools/venv/bin/python"), "-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"],
            [str(ROOT / ".tools/venv/lib/python3.11/site-packages/ffprobe_binaries_only/bin/ffprobe"), "-version"],
        ]
        for command in commands:
            result = run_logged(log, command)
            if result.returncode:
                return result.returncode
        ffmpeg = subprocess.check_output([str(ROOT / ".tools/venv/bin/python"), "-c", "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"], text=True).strip()
        result = run_logged(log, [ffmpeg, "-buildconf"])
        if result.returncode or not all(flag in result.stdout for flag in ("--enable-libass", "--enable-libx264")):
            log.write("FFMPEG_BUILD_FLAGS_MISSING\n")
            return 5
        report = {"bootstrapped_at": dt.datetime.now(dt.timezone.utc).isoformat(), "hosts": hosts,
                  "ffmpeg": ffmpeg, "ffprobe": str(ROOT / ".tools/venv/lib/python3.11/site-packages/ffprobe_binaries_only/bin/ffprobe"),
                  "node_modules": str(ROOT / ".tools/node/node_modules"), "status": "capability_probe_incomplete"}
        report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        log.write("CAPABILITY_PROBE_INCOMPLETE: browser/frame/font/timing probes must be recorded before BOOTSTRAP gate\n")
        return 6


if __name__ == "__main__":
    raise SystemExit(main())
