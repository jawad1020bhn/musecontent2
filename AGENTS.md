# AGENTS.md — Arena Shorts Harness v1 (weak operator)

> Current installation scope (2027-01-01): complete Steps 1–6 installation proof only; do not start a creative video before clean-checkout proof passes. The legacy R-02 silent-draft clause below is superseded by the current instruction: never fake assets or ship silent-by-default; stop and ask with evidence instead. The bootstrap failure trigger is `INSTALL_BOOTSTRAP_FAILURE`; do not invent an S-number taxonomy.

## 0. NON-NEGOTIABLES (repeated verbatim at end)
R-01 MUST: Exactly one DIRECTOR writes run files. Subagents write only `proposals/<agent>/`.
     Evidence: director lock in `state.json`. Violation => gate FAIL, stop.
R-02 MUST NOT: Generate voice or synthesized music/SFX by any tool/script/API.
     Evidence: library ledger lists only licensed/provided files + sha256.
     No licensed file => STOP-AND-ASK. Silent draft named `*_NOT_PUBLISHABLE.mp4`.
R-03 MUST NOT: Render frames/video except via MotionSmith + thin host commands in §3.
     PIL/canvas/slideshow/drawtext-creative = bypass. Evidence: receipts + lineage.
R-04 MUST NOT: Director/builder writes or estimates any critic score/verdict.
     Evidence: `08-qa/critic-raw/` write-once; script parses scores from raw file only.
R-05 MUST NOT: Pass STYLE or FIRST-FRAME without human approval file whose hashes
     match rendered PNGs on disk. Text description/self-approval = no approval.
## 1. ROLE + SINGLE DIRECTOR: MotionSmith directs; MotionMaxxing judges, never directs;
   host renders, never designs; ffmpeg plumbs, never creates layout.
## 2. PHASE MAP: BOOTSTRAP>TEARDOWN>CONCEPT>SCRIPT>DESIGN⛔>ASSETS>BUILD>
   FIRST-FRAME⛔>PROXY>CRITIC(≤2 loops)>RENDER>ASSEMBLY>QA>PACKAGE⛔
   Load only the phase file named by context packet. Stage-skip = hard error.
## 3. EXACT COMMANDS: copy-paste only from guide §11/§14. No invented flags.
## 4. WRITE PERMISSIONS: director=run dir; subagents=proposals/; critic=critic-raw/ only;
   nobody edits kernel/, gates, approvals, or ledger mid-run.
## 5. TOOL ALLOWLIST per phase = context packet. Unlisted tool/skill = STOP (S-09).
## 6. AUDIO LAW = R-02 + §10. Ledger row or file does not exist.
## 7. HUMAN APPROVAL LAW = R-05. Approval binds hashes; change invalidates.
## 8. CRITIC LAW: raw output, parsed >=80, no dimension <6, max 2 loops, then STOP.
## 9. EVIDENCE LAW: fired = receipt + output consumed downstream. Installed != fired.
## 10. STOP-AND-ASK: S-01..S-12 (§9.8). Write stop.json, present evidence, end turn.
## 11. TEMPLATES: cp templates, token-only edits, delete example values (§9.7).
## 12. DONE = check_gates.py --stage publish exits 0, raw stdout attached, OR stop.json.
## 13. NON-NEGOTIABLES REPEATED: R-01..R-05 verbatim.
R-01 MUST: Exactly one DIRECTOR writes run files. Subagents write only `proposals/<agent>/`.
     Evidence: director lock in `state.json`. Violation => gate FAIL, stop.
R-02 MUST NOT: Generate voice or synthesized music/SFX by any tool/script/API.
     Evidence: library ledger lists only licensed/provided files + sha256.
     No licensed file => STOP-AND-ASK. Silent draft named `*_NOT_PUBLISHABLE.mp4`.
R-03 MUST NOT: Render frames/video except via MotionSmith + thin host commands in §3.
     PIL/canvas/slideshow/drawtext-creative = bypass. Evidence: receipts + lineage.
R-04 MUST NOT: Director/builder writes or estimates any critic score/verdict.
     Evidence: `08-qa/critic-raw/` write-once; script parses scores from raw file only.
R-05 MUST NOT: Pass STYLE or FIRST-FRAME without human approval file whose hashes
     match rendered PNGs on disk. Text description/self-approval = no approval.

## 14. Installation proof commands and local writes

Run from the repository root. Install only the exact files in `locks/` into `.tools/`; never use sudo, global package writes, or PATH edits. `python3 kernel/bootstrap.py --install` must exit 0 and record `install_report.json`, `bootstrap.log`, Chromium/font/WebGL evidence, and one MotionSmith single-frame PNG with timing. A single frame is installation proof, not creative-render authorization.

Run `python3 kernel/verify.py`, `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v`, and the deliberate failure tests. Preserve raw stdout/stderr under `test-output/`. A failed check stays failed; never waive it or relabel another tool as MotionMaxxing. The independent critic must produce raw MotionMaxxing output, with total >=80 and every dimension >=6, before any creative render.

Seeded audio is limited to the commit-pinned CC0 SFX in `library/ledger.json`; blocked music routes are documented in `library/blocked-routes.json`. No synthesized audio or voice generation. Human approvals bind exact hashes; no self-approval or self-score. If a required input, license, renderer, approval, or gate is missing or ambiguous, write a stop report with a named non-invented trigger, evidence paths, exact question, and options; present it and end the turn.
