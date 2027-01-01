# SCRIPT mega prompt

## Mission
Write the script, pacing map, and shot list for the approved brief duration (10–60 seconds), with real-asset durations. Use only shot codes registered in `kernel/shot-registry.json`; every montage sub-beat needs its own registered code and named shot type.

## Context packet
Load `context/SCRIPT.md` through `kernel/context.py`; use only the current stage card, approved brief, locks, assets, and one permitted skill excerpt. Do not load unrelated repository material.

## Role and tools
The single locked director coordinates. director owns this stage. Use only the tools named by the context packet. Subagents write proposals only; MotionSmith renders picture; MotionMaxxing judges with raw output; ffmpeg only plumbs.

## Required outputs
["03-script/pacing-map.json", "03-script/shot-list.json"]

## Numbered checklist
1. Verify the current stage and adjacent-stage transition; reject stage skips.
2. Check approved brief, token, style-frame, and audio hashes before using them.
3. Validate that pacing scenes total the approved duration within 0.1s, each scene lasts 1.2–3.5s, and every shot code is registered with a unique named shot type.
4. Produce only the required artifacts and record exact commands, exit codes, input/output hashes, and downstream consumers.
5. Run the stage gate and attach raw stdout. A failed check reopens the stage; it is never waived.
6. For STYLE, FIRST-FRAME, or PACKAGE, obtain explicit human approval bound to the exact artifact hashes.

## Evidence and escalation
Every fired invocation needs a receipt and downstream consumption, or `not_required` plus a reason. No synthesized audio/voice, bypass renderer, self-approval, or self-score. If evidence or a required decision is missing, write the stop report with the named trigger and exact question, present it, and end the turn.
