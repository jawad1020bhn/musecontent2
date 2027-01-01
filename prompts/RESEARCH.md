# RESEARCH mega prompt

## Mission
Verify three topic-matched references and primary sources; record deviations and rights.

## Context packet
Load `context/RESEARCH.md` through `kernel/context.py`; use only the current stage card, approved brief, locks, assets, and one permitted skill excerpt. Do not load unrelated repository material.

## Role and tools
The single locked director coordinates. director owns this stage. Use only the tools named by the context packet. Subagents write proposals only; MotionSmith renders picture; MotionMaxxing judges with raw output; ffmpeg only plumbs.

## Required outputs
["02-research/teardown.md", "02-research/benchmark.json", "02-research/contact-sheets/"]

## Numbered checklist
1. Verify the current stage and adjacent-stage transition; reject stage skips.
2. Check approved brief, token, style-frame, and audio hashes before using them.
3. Produce only the required artifacts and record exact commands, exit codes, input/output hashes, and downstream consumers.
4. Run the stage gate and attach raw stdout. A failed check reopens the stage; it is never waived.
5. For STYLE, FIRST-FRAME, or PACKAGE, obtain explicit human approval bound to the exact artifact hashes.

## Evidence and escalation
Every fired invocation needs a receipt and downstream consumption, or `not_required` plus a reason. No synthesized audio/voice, bypass renderer, self-approval, or self-score. If evidence or a required decision is missing, write the stop report with the named trigger and exact question, present it, and end the turn.
