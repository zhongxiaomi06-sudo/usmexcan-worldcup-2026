# Tasks: 官方项目列表可见性

**Input**: Design documents from `specs/001-show-project-listing/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/project-card.md`

**Tests**: Required because the specification mandates file, scene, UI, and restart verification.

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Preserve the approved visual and establish the feature's auditable inputs.

- [X] T001 Create `assets/project-covers/` and save the approved image as `assets/project-covers/world-cup-stadium.jpg`
- [X] T002 [P] Record the exact live project identity, project metadata, and registry baseline in `specs/001-show-project-listing/implementation-log.md`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Build a safe, repeatable metadata updater before touching the official project.

- [X] T003 [P] Add unit tests for identity guards, data-URI encoding, field preservation, dry-run, and backup behavior in `tools/test_update_project_listing.py`
- [X] T004 Implement the guarded check/apply/backup workflow in `tools/update_project_listing.py`
- [X] T005 Run `tools/test_update_project_listing.py` and record the passing result in `specs/001-show-project-listing/implementation-log.md`

**Checkpoint**: No live external project file has been modified; updater behavior is tested.

---

## Phase 3: User Story 1 - 在官方首页识别项目 (Priority: P1) 🎯 MVP

**Goal**: Official homepage card visibly shows the approved title, stadium cover, and official time.

**Independent Test**: Relaunch the editor and inspect the homepage without opening any project.

- [X] T006 [US1] Run the updater in `--check` mode against `project_wxxc7tqh` and record all identity guards in `specs/001-show-project-listing/implementation-log.md`
- [X] T007 [US1] Apply the guarded transaction to live `project_wxxc7tqh/project.json` and global `projects.json`, then record its backup path in `specs/001-show-project-listing/implementation-log.md`
- [X] T008 [US1] Relaunch the official editor and capture a homepage screenshot showing title, cover, time, and badge in `specs/001-show-project-listing/evidence/`

**Checkpoint**: User Story 1 is complete only if the official homepage card is visibly identifiable.

---

## Phase 4: User Story 2 - 从卡片进入正确世界 (Priority: P2)

**Goal**: The visible card still opens the existing World Cup project with all content intact.

**Independent Test**: Compare live project identity and scene/module counts before and after metadata deployment.

- [X] T009 [P] [US2] Re-run scene and asset validation against the live `project_wxxc7tqh/scene.data` and `assets-cache.json`
- [X] T010 [US2] Compare world ID, 40 scene nodes, 31 placed instances, and three registered modules against the baseline in `specs/001-show-project-listing/implementation-log.md`
- [X] T011 [US2] Open the visible card in the official editor and record the loaded project identity in `specs/001-show-project-listing/implementation-log.md`

**Checkpoint**: The card is proven to represent the existing content-rich project, not a renamed blank project.

---

## Phase 5: User Story 3 - 重启后仍可见 (Priority: P3)

**Goal**: Card metadata and window visibility persist across complete application restarts.

**Independent Test**: Perform two complete quit/relaunch cycles and compare the visible card fields.

- [X] T012 [US3] Complete the first quit/relaunch cycle and record visible card fields in `specs/001-show-project-listing/implementation-log.md`
- [X] T013 [US3] Complete the second quit/relaunch cycle and record visible card fields in `specs/001-show-project-listing/implementation-log.md`
- [X] T014 [US3] Capture final persistence evidence in `specs/001-show-project-listing/evidence/official-homepage-final.png`

**Checkpoint**: All three user stories are independently satisfied.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Close documentation, risk, and convergence gates.

- [X] T015 [P] Append the resolved root cause, recovery path, validation results, and known spawn-height issue to `docs/error-log.md`
- [X] T016 Run the full `specs/001-show-project-listing/quickstart.md` validation and resolve any metadata/card regression
- [X] T017 Run `$speckit-converge` and append any remaining work to `specs/001-show-project-listing/tasks.md`

---

## Dependencies & Execution Order

- Phase 1 precedes the updater because the approved cover is a required input.
- Phase 2 blocks all live mutations.
- US1 is the MVP and blocks US2/US3 because the card must exist before it can be opened or restarted.
- US2 and US3 may proceed after US1; US3 provides final delivery evidence.
- Polish depends on all selected user stories.

## Parallel Opportunities

- T002 and T003 touch different files and can proceed in parallel.
- After US1, T009 scene validation can run independently of restart preparation.
- T015 documentation can run after validation facts are stable while final convergence checks proceed.

## Implementation Strategy

1. Preserve the approved cover and baseline.
2. Test the guarded updater before any live write.
3. Deliver the visible card as the MVP.
4. Prove the card points to the intact project.
5. Prove persistence across two restarts.
6. Record recovery details and converge.

## Format Validation

All tasks use the required checkbox, sequential ID, optional `[P]`, story label, and explicit file path format.
