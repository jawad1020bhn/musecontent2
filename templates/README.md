# Reusable templates

Copy a template into the current run, replace every `EXAMPLE_ONLY`, `replace me`, and example path/value, then regenerate hashes and approvals. The 45-second timing example uses registered shot codes and 1.2–3.5-second scenes; retime both files to the approved brief (10–60 seconds, pacing total within 0.1s). The examples are intentionally unsafe if left unchanged: placeholder gates, asset rules, raw-critic binding, and human-approval checks reject them. `kernel/shot-registry.json` is the authoritative shot-code/type registry; new codes require a named shot type and description there.

- `brief.json`: approved creative brief input.
- `sources.json`: primary-source register.
- `design-tokens.json`: locked visual system.
- `pacing-map.json`: scene timing map.
- `shot-list.json`: shot and real-asset plan.
- `qa-report.json`: parser output bound to raw MotionMaxxing output.
- `approval.json`: human approval template; a director value is deliberately invalid.
