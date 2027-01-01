# Reusable templates

Copy a template into the current run, replace every `EXAMPLE_ONLY`, `replace me`, and example path/value, then regenerate hashes and approvals. The examples are intentionally unsafe if left unchanged: placeholder gates, pacing/shot gates, raw-critic binding, and human-approval checks reject them.

- `brief.json`: approved creative brief input.
- `sources.json`: primary-source register.
- `design-tokens.json`: locked visual system.
- `pacing-map.json`: scene timing map.
- `shot-list.json`: shot and real-asset plan.
- `qa-report.json`: parser output bound to raw MotionMaxxing output.
- `approval.json`: human approval template; a director value is deliberately invalid.
