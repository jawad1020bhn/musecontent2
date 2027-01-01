# Stop report — 45-second posture reel

**Status:** STOPPED FOR HUMAN, HASH-BOUND STYLE APPROVAL

- Run: `videos/2027/2027-01-01_posture-12-week_001`
- Reducer stage: `BOOTSTRAP` (no stage advancement is claimed)
- Brief duration: `45s`
- Brief SHA-256: `4d8fade2d91f41d629b26113ce1d39580ecd2bbcc7b731483b3bd4daadf40451`
- Root manifest SHA-256: `f9f1cc0bc2517f13e6fb0de3020c741904e71b050c47f02b96da41f7d471afb7`
- Design tokens SHA-256: `edd60437b8b6a30b9a7dca77afb48b678b28a6e4e96efa92bdf213c12d43f50b`
- Style manifest SHA-256: `529916c7215262ef0dc00be40e34b9a154132adc5fa4f5af83a029f1ede22544`
- Review sheet SHA-256: `f07f64078a3db34db020d6dbb647217d6bb31da310877c00f46b646d8b864ba3`

## Evidence summary

- PASS: root manifest verification (`test-output/manifest-verify-final.raw.json`; receipt 7c64291e05720bdfd80da3bbb5b619836bfa8d5cd8e6d5afd7472828037b9349).
- PASS: bootstrap/install exited 0 and reported ready (`test-output/bootstrap-install-final.raw.log`; receipt c3e7134f7d70e2ba3dff90ccc9aaa946255068c541c92d601c4ebf5bb57bd691).
- PASS: 15/15 unit tests, including the 45-second, uniform-pacing, duplicate-code, and unregistered-code regressions (`test-output/unit-tests-final.raw.log`; receipt bc96674dc851a44ad521d9d4143baee11880ccd36be8df2b616b341dc46cd721).
- PASS: BOOTSTRAP gate (`test-output/bootstrap-gate-final.raw.json`; receipt 129cf4b3994fcb92c35f25a281177153e8648e35191f4cf1226c60aa881cb2d5).
- PASS: all six corrected candidates and four superseded drafts match their PNG/report hashes, dimensions, sample counts, and render flags (`test-output/style-evidence-validation-final.json`).
- FAIL (expected): DESIGN gate exited 1 because `04-design/style-approval.json` and human style approval are absent (`00-admin/design-gate.raw.json`).
- FAIL (preserved): full run verification exited 1 because failed receipt 4c9b8be7ead678b6fbe69fc0d092d77f82aa76458d6c270653c2ecf788c7da38 has no output hash and is explicitly failed (`00-admin/run-verify.raw.json`). No receipt was rewritten or waived.

## Corrected style candidates awaiting human review

| Candidate | PNG | SHA-256 | Render receipt |
| --- | --- | --- | --- |
| `hook-a-v2` | `04-design/style-options/hook-a-v2.png` | `bfb92b6016a2fe2a6abd1a6fcb1c6654c36b007f00db14fa31a0bca317e2cfd0` | `3b1bf3765df386dcb17820bd788f673f88c5e7d81e5bfca52945bebf72aed286` |
| `hook-b-v2` | `04-design/style-options/hook-b-v2.png` | `28f147c00211b526f7615d71609ce07f43ff171f5f44ac5a908ff8af6f6bf901` | `13883fd541042a0f7cd7ad0f246d27744b8043f76f89977a469792cb1715a59c` |
| `hook-c-v2` | `04-design/style-options/hook-c-v2.png` | `5ad22f66348756e418ee9ea9a1329fa5077b773545c07592a8542b2c55ecc395` | `43915a80f3d31241d9022496ee359bddb3b66d2126fc38d226ea55164ab6abd5` |
| `montage-a-v2` | `04-design/style-options/montage-a-v2.png` | `4919e5c0da771190f1b9e13c2927272a93d7fc2222d3a5a42c3a08bbe879f356` | `5196cca7e942f857125552a9e1d0658325a434d9c6d72ed7583d3fccdba69811` |
| `montage-b-v2` | `04-design/style-options/montage-b-v2.png` | `1abcefc7a49d7c0c4a217e1875774d56cd717a835ed5869ff970332be2561a9f` | `5eb01f48830acfda928267217b6442cbfa791a493d12f7fff4c06010ae696522` |
| `montage-c-v2` | `04-design/style-options/montage-c-v2.png` | `3520a6c22c298c6bbedce73b90273cc278f7abe8c7b47786fb51578b268ad881` | `1bcbd8a5569bc511cdfd5d642c62d89a00b84dbc8ef9980933f8fc3403a17fb0` |

All six candidates are 1080×1920 MotionSmith `Stage.run` single-frame probes with `MOTION_MAX_SAMPLES=2`, `ok:true`, no page errors, and `video_created:false`. The four v1 PNGs are retained only as superseded drafts. The contact sheet is a review aid, not an approval.

## Failed and not-required actions

- Pillow contact-sheet attempt exited 1 because Pillow is absent; receipt `4c9b8be7ead678b6fbe69fc0d092d77f82aa76458d6c270653c2ecf788c7da38` is preserved. The ffmpeg `xstack` fallback exited 0 and produced the review sheet.
- The first style-manifest preflight exited 2 for nonexistent montage inputs; it produced no receipt or raw output. The corrected existing-input invocation succeeded.
- The `file` utility check exited 127 because the utility is unavailable; Python PNG/header/hash checks supplied the successful verification.
- No music, voice, or audio synthesis was run. No Instagram fetch, full video render, final scene build, MotionMaxxing critic, first-frame approval, publish gate, or final package was run at this checkpoint; each is marked `not_required` with a reason in `00-admin/invocation-log.json`.

## Exact human decision requested

Which corrected style pair should I lock for scene 1 and scene 8: hook A + montage A, hook B + montage B, hook C + montage C, any other pair, or revise? Your choice will be recorded only as a hash-bound human approval for the exact PNGs; no scenes or video will be built before then.

Options: `hook-a-montage-a`, `hook-b-montage-b`, `hook-c-montage-c`, `revise-style` (custom combinations are allowed).

No style approval, first-frame approval, critic score, final MP4, or publish approval is recorded. The general instruction to proceed autonomously did not select or approve any specific PNG hash, so it was not treated as self-approval.
