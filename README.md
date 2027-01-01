# Arena Shorts Harness

A single-director installation and creative harness. MotionSmith renders picture, independent MotionMaxxing judges from preserved raw output, and ffmpeg only plumbs approved picture/audio/captions. Installation evidence is committed; creative rendering is authorized only for `videos/2027/2027-01-01_posture-12-week_001/` under the human authorization recorded in that run's `00-admin/` files. Style and first-frame approvals are still required.

## Quick start

Requirements for the bootstrap host: Python 3.10+, Node.js 22+, and npm. The bootstrap creates its own `.tools/` virtual environment; it never runs sudo, writes global Python/npm packages, or edits shell PATH configuration.

```sh
git clone <approved-repository-url> musecontent2
cd musecontent2
python3 kernel/bootstrap.py --install
```

The second command is the authoritative installation. It:

1. verifies `MANIFEST.sha256` against `kernel/verify.py`;
2. installs `locks/python-requirements.txt` into `.tools/venv` and `locks/node/package-lock.json` into `.tools/node` with `npm ci --ignore-scripts`;
3. records reachability probes for the six allowed package/source hosts;
4. discovers ffmpeg/ffprobe from the pinned venv packages and checks the required ffmpeg build flags;
5. extracts only Chromium's pinned AL2023 shared libraries under `.tools/chromium`;
6. captures a Chromium PNG probe with WebGL, local font, and Arabic measurement evidence;
7. generates a temporary three-second MotionSmith starter through vendored `skills/motionsmith/scripts/new_piece.py`, seeks a single frame through MotionSmith's own `Stage.run` contract, and records `probes/motionsmith-frame.png`, its JSON report, frame time, and `seconds_per_frame` with `MOTION_MAX_SAMPLES=2`.

Success exits 0 and writes `install_report.json`. Failure exits 2, records the named error in `install_report.json` and `bootstrap.log`, and writes a stop-style report without pretending installation succeeded. Re-running `--install` is idempotent with respect to the venv/packages and overwrites generated probe outputs.

For an already installed checkout, `python3 kernel/bootstrap.py` repeats verification and probes without reinstalling. Run from the repository root.

## Tools and exact pins

| Capability | Pinned route |
| --- | --- |
| Python ffmpeg | `imageio-ffmpeg==0.8.2` from PyPI; bundled executable discovered through the installed package, with libass/libx264 build-conf check |
| Python ffprobe | `ffprobe-binaries-only==0.1.2`; executable discovered recursively from the venv |
| Brotli (Chromium library archive) | `brotli==1.2.1` |
| Chromium | npm `@sparticuz/chromium==158.0.1` |
| Browser driver | npm `puppeteer-core==26.3.0`; no downloaded Google Chrome required |
| Renderer reference | MotionSmith commit `831b461b2cd0c083a0c421d4a2b98f713857114d`, MIT; vendored under `skills/motionsmith/` |
| Independent judge skill | MotionMaxxing commit `8c8ec0f2a6f6c9a0da15cd24f7b1298ab298368c`, Apache-2.0; skill documentation/references vendored under `skills/motionmaxxing/` (the independent raw-critic executable remains a required gate) |
| GSAP skill guides | commit `aed9cfd3277740755f6bfc1155c7aa645403b760`; vendored under `skills/gsap-core/` and `skills/gsap-timeline/` |

The installer uses npm and PyPI only for these locked dependencies. It has no apt/global-install fallback. `harness-manifest.yaml` is JSON-compatible YAML so the verification/bootstrap path remains stdlib-only. `scripts/generate_manifest.py` regenerates `MANIFEST.sha256` for covered source, skill, lock, library, template, prompt, and input files. Runtime evidence is intentionally not self-covered.

## Licensed library and rights

`library/ledger.json` records each local asset's SHA-256, exact source URL, creator/provenance, license, attribution obligation, allowed use, and retrieval date. The seeded files are:

- six named SFX from `sat0oshi/free-sound-effects` at commit `8bf25f5d6e7fd6b56fbed08f0e7381dfdabcfd1c`: whoosh, impact, riser, tick, crowd-swell, and whistle;
- the vendored Archivo variable font and a commit-pinned Noto Sans Arabic variable font, each with its SIL OFL notice.

License/credit copies are in `library/licenses/`. The sat0oshi upstream `LICENSE` and `CREDITS.md` declare CC0 sources and per-file metadata is in upstream `sounds.json`. Fonts are subject to SIL OFL 1.1; retain their notices and attribution. No synthesized audio or voice generation is permitted.

**Music route blocked:** Open Bars describes a public CC0 collection but its release manifest lacks per-track license/creator fields, so no Open Bars music was seeded. The unpinned Kenney mirror and unconfirmed Boyquotes mirror were also rejected. Exact probe evidence and dispositions are in `library/blocked-routes.json` and `library/blocked/`. Creative assembly must stop for track-cleared music rather than using a blocked route or shipping silent-by-default.

## Roles and stage prompts

Role cards are in `agents/`; reusable deliberately invalid examples are in `templates/`; all fifteen stage prompts are in `prompts/`. Subagents produce proposals only. One locked director coordinates. Style and first-frame/package publication require human approval bound to exact artifact hashes. The critic must be MotionMaxxing using raw output; total score must be >=80 and no dimension below 6.

Every tool invocation needs an invocation log with exact command, exit code, input/output hashes, and downstream consumer, or an explicit `not_required` plus reason. “Installed” never means “fired.” No bypass renderer, self-approval, self-score, silent-by-default publication, or generated audio/voice.

## Verification and tests

```sh
python3 kernel/verify.py
python3 -m unittest discover -s tests -v
python3 tests/test_installation.py
```

`tests/test_installation.py` deliberately creates temporary broken manifests/pieces/reports to prove fail-closed behavior. It does not create a video. Installation evidence belongs in `install_report.json`, `bootstrap.log`, and `probes/`; raw test output belongs in `test-output/`.

## Current scope

The library seed and installation probes are provided so installation can pass in a clean checkout. They are **not** evidence that a creative render has run. Do not start a video until clean-checkout Step 6 passes. No S-01 stop-trigger taxonomy is invented here; the bootstrap uses its named INSTALL_BOOTSTRAP_FAILURE installation failure report and the harness's existing gate triggers.
