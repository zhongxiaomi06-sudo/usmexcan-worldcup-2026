# Tasks: 造世界 MCP
## Setup / Foundation
- [x] T001 Create installable package in pyproject.toml.
- [x] T002 Define strict recipe schema in src/zaoworld_mcp/models.py.
## US1: isolated build
- [x] T003 [US1] Implement ZIP-preserving terrain-aware builder in src/zaoworld_mcp/build.py.
- [x] T004 [US1] Verify source preservation, heights and negative cases in tests/mcp/test_build.py.
## US2: protocol / apply
- [x] T005 [US2] Implement schema-bearing stdio tools in src/zaoworld_mcp/server.py.
- [x] T006 [US2] Verify backup, stale hash and running editor guards in tests/mcp/test_build.py.
- [x] T007 [US2] Add real subprocess client smoke in examples/mcp/smoke.py.
## US3: official editor
- [x] T008 [US3] Implement CDP identity checks, import, upload and status in src/zaoworld_mcp/editor.py.
- [x] T009 [US3] Verify failure branches and one-shot payload ordering in tests/mcp/test_editor.py.
## Delivery
- [x] T010 Add configuration and recipe in examples/mcp/.
- [x] T011 Build wheel, install in clean environment and record evidence in docs/mcp-validation.md.

Dependencies: T001 → T002 → T003/T008 → T005 → T007 → T011. T004/T006/T009 follow implementation. MVP=US1+US2. Separate test files can run concurrently; no agent delegation required.

## Phase 5: structure and stability validation (2026-10-15 user request)
- [x] T012 Correct validation scope to official 造世界 only after user correction; record in docs/official-mcp-run-validation.md.
- [x] T013 Close the superseded Blender verification route; exclude its artifacts from official MCP evidence per user correction.
- [x] T014 Exercise installed MCP repeated builds, restarts and failure guards in examples/mcp/check_builds.py.
- [x] T015 Record actual official import interruption and unmet editor/upload gates in docs/official-mcp-run-validation.md.

## Phase 6: official acceptance remaining
- [ ] T016 Resolve official import unknown outcome and source identity changes before another mutation per Constitution III; evidence in docs/official-mcp-run-validation.md.
- [x] T017 Verify a new official upload version and remote state=3 using examples/mcp/official_check.py after user handles the editor agreement.
- [ ] T018 Verify newly constructed scene after official editor reload and local gameplay; record in docs/official-mcp-run-validation.md.

- [x] T019 Add and verify official local-preview MCP actions in src/zaoworld_mcp/editor.py and server.py per FR-008.

- [ ] T020 Harden official registration receipt recovery after renderer/process disconnect; current unknown receipt is disclosed in docs/official-mcp-run-validation.md.

- [x] T021 Fix review/dev version selection and verify official version 8 with 0.1.2 installed MCP; regression coverage in tests/mcp/test_editor.py.

## Phase 7: Kimi and scripted MCP validation
- [x] T022 Audit project-specific Kimi discovery and error logs without exposing credentials.
- [x] T023 Add packaged deterministic MCP workflow client and failure-stop verification.
- [x] T024 Build/install wheel, run actual-project read-only and isolated-build scripts through stdio.
- [x] T025 Add project-local Kimi config and verify with available Kimi runtime; distinguish model-level verification.
- [x] T026 Record reproducible results and limits in docs/kimi-mcp-validation.md.

## Phase 8: actual VS Code model acceptance
- [x] T027 Execute actual Kimi model discovery, manual approvals, one installed-MCP script build and source-preservation checks; conditional evidence in docs/kimi-vscode-acceptance.md.
- [ ] T028 Resolve project-local MCP loading in actual VS Code extension and re-verify without temporary user registration.
