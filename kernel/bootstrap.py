#!/usr/bin/env python3
"""Install pinned local tools and prove the installation capabilities.

The bootstrap never writes to system Python, npm global prefixes, shell PATH
configuration, or system Chromium libraries.  All generated tools and probe
pieces live below .tools/; proof artifacts live below probes/.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / ".tools"
VENV = TOOLS / "venv"
NODE_DIR = TOOLS / "node"
PROBES = ROOT / "probes"
ALLOWED_HOSTS = {
    "github.com", "codeload.github.com", "api.github.com",
    "registry.npmjs.org", "pypi.org", "files.pythonhosted.org",
}


class BootstrapError(RuntimeError):
    def __init__(self, name: str, message: str):
        super().__init__(message)
        self.name = name
        self.message = message


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def run_logged(log, command: list[str], *, env=None, cwd: Path = ROOT):
    command = [str(value) for value in command]
    log.write("$ " + shlex.join(command) + "\n")
    log.flush()
    result = subprocess.run(command, cwd=cwd, env=env, text=True, capture_output=True)
    log.write(result.stdout + result.stderr + f"\n[exit={result.returncode}]\n")
    log.flush()
    return result


def require_success(result, name: str):
    if result.returncode != 0:
        detail = (result.stdout + result.stderr).strip().splitlines()
        suffix = detail[-1] if detail else "no output"
        raise BootstrapError(name, f"command exited {result.returncode}: {suffix}")
    return result


def parse_json_result(result, name: str) -> dict:
    require_success(result, name)
    try:
        value = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise BootstrapError(name, f"probe did not emit valid JSON: {error}") from error
    if not isinstance(value, dict):
        raise BootstrapError(name, "probe JSON must be an object")
    return value


def write_report(report: dict) -> None:
    destination = ROOT / "install_report.json"
    temporary = destination.with_suffix(".tmp")
    temporary.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, destination)


def stop_style(error: BootstrapError) -> dict:
    return {
        "trigger_id": "INSTALL_BOOTSTRAP_FAILURE",
        "evidence_paths": ["install_report.json", "bootstrap.log"],
        "exact_question": f"Bootstrap installation probe failed ({error.name}): {error.message}. Fix the named capability or provide an approved pinned alternative?",
        "options": [
            {"id": "fix-and-retry", "label": "Fix the named capability and retry bootstrap"},
            {"id": "keep-blocked", "label": "Keep installation and creative rendering blocked"},
        ],
    }


def clear_own_stop() -> None:
    """Remove only a stop file previously written by this bootstrap."""
    path = ROOT / "stop.json"
    if not path.is_file():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    if (data.get("trigger_id") == "INSTALL_BOOTSTRAP_FAILURE"
            and data.get("exact_question", "").startswith("Bootstrap installation probe failed")):
        path.unlink()


def probe_hosts(log) -> dict:
    results = {}
    for host in sorted(ALLOWED_HOSTS):
        url = f"https://{host}/"
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "arena-shorts-bootstrap"})
            with urllib.request.urlopen(request, timeout=15) as response:
                results[host] = {"status": response.status, "url": url, "reachable": True}
        except Exception as error:
            # An HTTP error still proves that the allowlisted host is reachable.
            if hasattr(error, "code"):
                results[host] = {"status": error.code, "url": url, "reachable": True,
                                 "error": str(error)}
            else:
                results[host] = {"url": url, "reachable": False, "error": str(error)}
        log.write(json.dumps({host: results[host]}, ensure_ascii=False) + "\n")
        log.flush()
    return results


def venv_python() -> Path:
    if os.name == "nt":
        return VENV / "Scripts" / "python.exe"
    return VENV / "bin" / "python"


def install_dependencies(log) -> dict:
    requirements = ROOT / "locks/python-requirements.txt"
    node_package = ROOT / "locks/node/package.json"
    node_lock = ROOT / "locks/node/package-lock.json"
    for path in (requirements, node_package, node_lock):
        if not path.is_file():
            raise BootstrapError("LOCKFILE_MISSING", f"missing {path.relative_to(ROOT)}")
    if not venv_python().is_file():
        require_success(run_logged(log, [sys.executable, "-m", "venv", str(VENV)]), "PYTHON_VENV_CREATE_FAILED")
    pip_env = dict(os.environ, PIP_NO_CACHE_DIR="1", PIP_CONFIG_FILE=os.devnull,
                   PIP_INDEX_URL="https://pypi.org/simple",
                   PIP_DISABLE_PIP_VERSION_CHECK="1")
    require_success(run_logged(log, [
        str(venv_python()), "-m", "pip", "install", "--no-deps",
        "--disable-pip-version-check", "--requirement", str(requirements),
    ], env=pip_env), "PYTHON_LOCKINSTALL_FAILED")
    freeze = require_success(run_logged(log, [str(venv_python()), "-m", "pip", "freeze"]), "PYTHON_FREEZE_FAILED")
    NODE_DIR.mkdir(parents=True, exist_ok=True)
    npm_cache = TOOLS / "npm-cache"
    npm_cache.mkdir(parents=True, exist_ok=True)
    npm_env = dict(os.environ, npm_config_cache=str(npm_cache),
                   npm_config_registry="https://registry.npmjs.org",
                   npm_config_userconfig=os.devnull)
    shutil.copy2(node_package, NODE_DIR / "package.json")
    shutil.copy2(node_lock, NODE_DIR / "package-lock.json")
    npm = shutil.which("npm")
    if not npm:
        raise BootstrapError("NPM_MISSING", "npm is required to install the pinned Node lockfile")
    require_success(run_logged(log, [
        npm, "ci", "--prefix", str(NODE_DIR), "--ignore-scripts", "--no-audit", "--no-fund",
        "--cache", str(npm_cache),
    ], env=npm_env), "NODE_LOCKINSTALL_FAILED")
    npm_ls = require_success(run_logged(log, [npm, "ls", "--prefix", str(NODE_DIR), "--depth=0"], env=npm_env), "NODE_LOCK_VERIFY_FAILED")
    return {"python_freeze": freeze.stdout, "npm_ls": npm_ls.stdout}


def discover_media_tools(log) -> dict:
    # This runs inside the bootstrap venv.  It intentionally uses sysconfig and
    # package metadata rather than a Python minor-version path.
    code = r'''
import json
import shutil
import sysconfig
from pathlib import Path
from importlib.metadata import distribution
import imageio_ffmpeg
ffmpeg = Path(imageio_ffmpeg.get_ffmpeg_exe())
candidates = []
try:
    dist = distribution("ffprobe-binaries-only")
    candidates.append(Path(dist.locate_file("ffprobe_binaries_only/bin/ffprobe")))
except Exception:
    pass
purelib = Path(sysconfig.get_paths()["purelib"])
package = purelib / "ffprobe_binaries_only"
if package.exists():
    candidates.extend(package.rglob("ffprobe"))
candidates.append(Path(shutil.which("ffprobe") or ""))
ffprobe = next((str(path) for path in candidates if str(path) and path.is_file()), "")
print(json.dumps({"ffmpeg": str(ffmpeg), "ffprobe": ffprobe, "purelib": str(purelib)}))
'''
    result = require_success(run_logged(log, [str(venv_python()), "-c", code]), "MEDIA_TOOL_DISCOVERY_FAILED")
    try:
        tools = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise BootstrapError("MEDIA_TOOL_DISCOVERY_FAILED", f"invalid discovery output: {error}") from error
    for key in ("ffmpeg", "ffprobe"):
        path = Path(tools.get(key, ""))
        if not path.is_file():
            raise BootstrapError(f"{key.upper()}_NOT_FOUND", f"could not discover {key} in the bootstrap venv")
        if not os.access(path, os.X_OK):
            path.chmod(path.stat().st_mode | 0o111)
    return tools


FONT_NOTICE_BY_BASENAME = {
    "Archivo-VF.ttf": "skills/motionsmith/templates/fonts/OFL-Archivo.txt",
    "Archivo-Italic-VF.ttf": "skills/motionsmith/templates/fonts/OFL-Archivo.txt",
    "Fraunces-VF.ttf": "skills/motionsmith/templates/fonts/OFL-Fraunces.txt",
    "Fraunces-Italic-VF.ttf": "skills/motionsmith/templates/fonts/OFL-Fraunces.txt",
    "JetBrainsMono-VF.ttf": "skills/motionsmith/templates/fonts/OFL-JetBrainsMono.txt",
    "NotoSansArabic.ttf": "library/licenses/OFL-NotoSansArabic.txt",
}


def font_inventory() -> list[dict]:
    fonts = []
    for folder in (ROOT / "skills/motionsmith/templates/fonts", ROOT / "library/assets"):
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*")):
            if path.suffix.lower() not in {".ttf", ".otf", ".woff", ".woff2"} or not path.is_file():
                continue
            notice = FONT_NOTICE_BY_BASENAME.get(path.name)
            if notice is None or not (ROOT / notice).is_file():
                raise BootstrapError("FONT_LICENSE_MISSING", f"no known license notice for {path.relative_to(ROOT)}")
            fonts.append({
                "file": path.relative_to(ROOT).as_posix(),
                "sha256": sha256(path),
                "license_notice": notice,
            })
    required = {"Archivo-VF.ttf", "Fraunces-VF.ttf", "JetBrainsMono-VF.ttf", "NotoSansArabic.ttf"}
    actual = {path.rsplit("/", 1)[-1] for path in (row["file"] for row in fonts)}
    if not required.issubset(actual):
        raise BootstrapError("FONT_REQUIRED_MISSING", "missing required probe fonts: " + ", ".join(sorted(required - actual)))
    return fonts


def browser_env() -> dict:
    env = os.environ.copy()
    library_file = TOOLS / "chromium-libs-path.txt"
    if library_file.is_file():
        libraries = library_file.read_text(encoding="utf-8").strip()
        if libraries:
            old = env.get("LD_LIBRARY_PATH", "")
            env["LD_LIBRARY_PATH"] = libraries + (os.pathsep + old if old else "")
    for name in ("tmp", "cache", "config", "home"):
        (TOOLS / name).mkdir(parents=True, exist_ok=True)
    env.update({
        "TMPDIR": str(TOOLS / "tmp"),
        "XDG_CACHE_HOME": str(TOOLS / "cache"),
        "XDG_CONFIG_HOME": str(TOOLS / "config"),
        "HOME": str(TOOLS / "home"),
        "MOTION_MAX_SAMPLES": "2",
    })
    return env


def run_bootstrap(install: bool, log) -> dict:
    required = [
        ROOT / "AGENTS.md", ROOT / "harness-manifest.yaml", ROOT / "MANIFEST.sha256",
        ROOT / "locks/python-requirements.txt", ROOT / "locks/node/package-lock.json",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    if missing:
        raise BootstrapError("MANIFEST_INPUT_MISSING", "missing required installation inputs: " + ", ".join(missing))
    verification = run_logged(log, [sys.executable, str(ROOT / "kernel/verify.py")])
    if verification.returncode:
        raise BootstrapError("MANIFEST_VERIFICATION_FAILED", "kernel/verify.py rejected the covered files; see bootstrap.log")

    install_evidence = {}
    if install:
        install_evidence = install_dependencies(log)
    elif not venv_python().is_file() or not (NODE_DIR / "node_modules/@sparticuz/chromium").is_dir():
        raise BootstrapError("INSTALL_REQUIRED", "run python3 kernel/bootstrap.py --install from a clean checkout")

    hosts = probe_hosts(log)
    unreachable = [host for host, row in hosts.items() if not row.get("reachable")]
    if unreachable:
        raise BootstrapError("HOST_ALLOWLIST_PROBE_FAILED", "unreachable allowlisted hosts: " + ", ".join(unreachable))

    python_version = require_success(run_logged(log, [sys.executable, "-V"]), "PYTHON_VERSION_PROBE_FAILED")
    venv_version = require_success(run_logged(log, [str(venv_python()), "-V"]), "VENV_VERSION_PROBE_FAILED")
    node = shutil.which("node")
    npm = shutil.which("npm")
    if not node or not npm:
        raise BootstrapError("NODE_RUNTIME_MISSING", "node and npm must be available on the existing PATH")
    node_version = require_success(run_logged(log, [node, "--version"]), "NODE_VERSION_PROBE_FAILED")
    npm_version = require_success(run_logged(log, [npm, "--version"]), "NPM_VERSION_PROBE_FAILED")

    tools = discover_media_tools(log)
    ffmpeg = Path(tools["ffmpeg"])
    ffprobe = Path(tools["ffprobe"])
    ffmpeg_version = require_success(run_logged(log, [str(ffmpeg), "-version"]), "FFMPEG_VERSION_PROBE_FAILED")
    buildconf = require_success(run_logged(log, [str(ffmpeg), "-buildconf"]), "FFMPEG_BUILDCONF_PROBE_FAILED")
    build_text = buildconf.stdout + buildconf.stderr
    required_flags = ("--enable-libass", "--enable-libx264")
    missing_flags = [flag for flag in required_flags if flag not in build_text]
    if missing_flags:
        raise BootstrapError("FFMPEG_BUILD_FLAGS_MISSING", "missing required flags: " + ", ".join(missing_flags))
    ffprobe_version = require_success(run_logged(log, [str(ffprobe), "-version"]), "FFPROBE_VERSION_PROBE_FAILED")

    prepare = run_logged(log, [str(venv_python()), str(ROOT / "scripts/prepare_chromium.py")])
    chromium_prepare = parse_json_result(prepare, "CHROMIUM_LIBS_PREPARE_FAILED")
    if not chromium_prepare.get("ok"):
        raise BootstrapError("CHROMIUM_LIBS_PREPARE_FAILED", chromium_prepare.get("error", "unknown extraction error"))
    env = browser_env()

    chromium_result = run_logged(log, [node, str(ROOT / "kernel/probe.mjs"), str(PROBES / "chromium-proof.png")], env=env)
    chromium_probe = parse_json_result(chromium_result, "CHROMIUM_PROBE_FAILED")
    if not chromium_probe.get("ok"):
        raise BootstrapError("CHROMIUM_PROBE_FAILED", json.dumps(chromium_probe, ensure_ascii=False))
    proof = Path(chromium_probe["screenshot"])
    if not proof.is_file() or sha256(proof) != chromium_probe.get("screenshot_sha256"):
        raise BootstrapError("CHROMIUM_PROOF_INVALID", "Chromium screenshot is missing or its hash changed")

    fonts = font_inventory()
    piece = TOOLS / "probes/motionsmith-piece"
    if piece.exists():
        shutil.rmtree(piece)
    piece_result = run_logged(log, [
        str(venv_python()), str(ROOT / "skills/motionsmith/scripts/new_piece.py"), str(piece),
        "--format", "reel", "--fps", "30", "--duration", "3",
        "--title", "INSTALL PROBE", "--audio", "forbidden",
    ])
    piece_report = parse_json_result(piece_result, "MOTIONSMITH_PIECE_GENERATION_FAILED")
    if not piece_report.get("created"):
        raise BootstrapError("MOTIONSMITH_PIECE_GENERATION_FAILED", json.dumps(piece_report, ensure_ascii=False))
    frame_path = PROBES / "motionsmith-frame.png"
    frame_result = run_logged(log, [
        node, str(ROOT / "kernel/motionsmith_probe.mjs"), "--root", str(piece),
        "--out", str(frame_path), "--time", "1.0",
    ], env=env)
    frame_report = parse_json_result(frame_result, "MOTIONSMITH_FRAME_PROBE_FAILED")
    if not frame_report.get("ok"):
        raise BootstrapError("MOTIONSMITH_FRAME_PROBE_FAILED", json.dumps(frame_report, ensure_ascii=False))
    if frame_report.get("requested_samples") != 2 or not frame_report.get("seconds_per_frame", 0) > 0:
        raise BootstrapError("MOTIONSMITH_TIMING_INVALID", "frame probe did not record two-sample positive timing")
    if frame_report.get("video_created") is not False or not frame_path.is_file():
        raise BootstrapError("MOTIONSMITH_FRAME_PROOF_INVALID", "single-frame proof was not created correctly")
    (PROBES / "chromium-probe.stdout.json").write_text(chromium_result.stdout, encoding="utf-8")
    (PROBES / "motionsmith-frame.stdout.json").write_text(frame_result.stdout, encoding="utf-8")

    report = {
        "schema_version": "1.0",
        "status": "ready",
        "bootstrapped_at": utc_now(),
        "install": {
            "requested": install,
            "python_requirements": "locks/python-requirements.txt",
            "node_lock": "locks/node/package-lock.json",
            **install_evidence,
        },
        "python": {"version": python_version.stdout.strip(), "venv_version": venv_version.stdout.strip(),
                   "executable": str(venv_python())},
        "node": {"version": node_version.stdout.strip(), "npm_version": npm_version.stdout.strip(),
                 "executable": node, "node_modules": str(NODE_DIR / "node_modules")},
        # Keep the original top-level path contract used by stage gates.
        "ffmpeg": str(ffmpeg),
        "ffprobe": str(ffprobe),
        "node_modules": str(NODE_DIR / "node_modules"),
        "media": {
            "ffmpeg": {"path": str(ffmpeg), "version": ffmpeg_version.stdout,
                       "buildconf": buildconf.stdout + buildconf.stderr,
                       "required_build_flags": list(required_flags)},
            "ffprobe": {"path": str(ffprobe), "version": ffprobe_version.stdout},
        },
        "hosts": hosts,
        "chromium": chromium_probe,
        "motionsmith": frame_report,
        "fonts": fonts,
        "probe_results": {
            "manifest": True, "hosts": True, "python": True, "node": True,
            "ffmpeg": True, "ffprobe": True, "chromium": True,
            "fonts": True, "motionsmith_single_frame": True,
        },
        "raw_output": {
            "chromium": chromium_result.stdout,
            "motionsmith_frame": frame_result.stdout,
            "ffmpeg_buildconf": buildconf.stdout + buildconf.stderr,
            "ffprobe_version": ffprobe_version.stdout,
        },
    }
    write_report(report)
    log.write("BOOTSTRAP_OK " + json.dumps({"status": "ready", "seconds_per_frame": frame_report["seconds_per_frame"]}) + "\n")
    clear_own_stop()
    print(json.dumps({"ok": True, "status": "ready", "install_report": "install_report.json",
                      "chromium_proof": "probes/chromium-proof.png",
                      "motionsmith_frame": "probes/motionsmith-frame.png",
                      "seconds_per_frame": frame_report["seconds_per_frame"]}, indent=2))
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--install", action="store_true", help="install pinned dependencies into .tools/ before probing")
    args = parser.parse_args()
    PROBES.mkdir(parents=True, exist_ok=True)
    log_path = ROOT / "bootstrap.log"
    with log_path.open("a", encoding="utf-8") as log:
        log.write(f"\n=== BOOTSTRAP {utc_now()} install={args.install} ===\n")
        log.flush()
        try:
            run_bootstrap(args.install, log)
            return 0
        except BootstrapError as error:
            report = {
                "schema_version": "1.0", "status": "failed", "bootstrapped_at": utc_now(),
                "error": {"name": error.name, "message": error.message},
                "errors": [{"name": error.name, "message": error.message}],
                "stop": stop_style(error), "raw_log": "bootstrap.log",
            }
            write_report(report)
            log.write("BOOTSTRAP_FAILED " + json.dumps(report["error"], ensure_ascii=False) + "\n")
            stop_path = ROOT / "stop.json"
            if not stop_path.exists():
                stop_path.write_text(json.dumps(report["stop"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(json.dumps({"ok": False, "error": report["error"], "install_report": "install_report.json"}, indent=2))
            return 2
        except Exception as error:  # fail closed with a named report, never a silent traceback-only exit
            wrapped = BootstrapError("BOOTSTRAP_UNEXPECTED_ERROR", str(error))
            report = {"schema_version": "1.0", "status": "failed", "bootstrapped_at": utc_now(),
                      "error": {"name": wrapped.name, "message": wrapped.message},
                      "errors": [{"name": wrapped.name, "message": wrapped.message}],
                      "stop": stop_style(wrapped), "raw_log": "bootstrap.log"}
            write_report(report)
            log.write("BOOTSTRAP_FAILED " + json.dumps(report["error"], ensure_ascii=False) + "\n")
            print(json.dumps({"ok": False, "error": report["error"]}, indent=2))
            return 2


if __name__ == "__main__":
    raise SystemExit(main())
