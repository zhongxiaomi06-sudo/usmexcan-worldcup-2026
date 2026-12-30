<!--
Sync Impact Report
- Version change: template → 1.0.0
- Modified principles: none (initial ratification)
- Added principles: User-Visible Truth; Preserve User Data; Evidence Before Mutation;
  Official Editor Compatibility; End-to-End Verification
- Added sections: Operational Constraints; Delivery Workflow
- Removed sections: none
- Follow-up TODOs: none
-->
# 美加墨世界杯造世界 Constitution

## Core Principles

### I. User-Visible Truth
Completion MUST be judged from the user's visible experience in the official editor. Internal files,
registered resources, successful scripts, or AI-detectable scene data MUST NOT be described as a
successful delivery unless the intended project name, cover, timestamps, and scene are visible and
usable through the official application flow.

### II. Preserve User Data
Existing editor projects, scene data, resources, credentials, and unrelated working-tree changes
MUST be preserved. Before any mutation, the exact target project MUST be identified from stable
evidence such as project ID, world ID, scene contents, and modification time. Destructive cleanup,
replacement, or broad cache deletion requires explicit user approval and a recoverable backup.

### III. Evidence Before Mutation
Changes MUST follow a read-only diagnosis that records the current metadata, application state,
relevant logs, and validation results. Assumptions about undocumented editor behavior MUST be
tested against observed application data. When evidence conflicts, the conflict MUST be reported
and resolved before writing.

### IV. Official Editor Compatibility
Project metadata and assets MUST use the schema and storage locations consumed by the installed
official 造世界 editor. Generated or edited files MUST remain parseable by the editor, retain required
fields, and avoid invented APIs or unsupported metadata. External workspace exports are secondary
artifacts and MUST NOT be confused with the editor's live project record.

### V. End-to-End Verification
Every delivery MUST include proportional validation at three levels: file/schema checks, editor
process or log checks, and a user-visible UI check. A feature is final only when the official editor
shows the expected result after a fresh reload or relaunch. Failed checks MUST be disclosed as
preview or pending verification rather than reported as complete.

## Operational Constraints

- The live editor project under `AI World Creator/projects` is external application state and MUST
  be backed up before direct edits.
- The repository remains the auditable source for specifications, tooling, validation records, and
  reproducible assets; external mutations MUST be documented here.
- Secrets, signed URLs, QR payloads, and account identifiers MUST NOT be copied into project docs.
- Existing dirty working-tree content is user-owned and MUST remain untouched unless explicitly in
  scope.

## Delivery Workflow

1. Identify the live target project and capture a minimal backup of files to be changed.
2. Define user-visible acceptance criteria before implementation.
3. Make the smallest schema-compatible change.
4. Validate files and resource references without launching destructive repair steps.
5. Reload or relaunch the official editor and inspect the exact user-facing page.
6. Record results, remaining risks, and recovery information in project documentation.

## Governance

This constitution governs all project work and supersedes conflicting local practices. Amendments
require a documented rationale, an impact summary, and explicit user approval when they alter
rights, safety, verification, or user-visible quality gates. Semantic versioning applies: MAJOR for
incompatible governance changes, MINOR for new or materially expanded rules, and PATCH for
clarifications. Every implementation review MUST verify compliance, and exceptions MUST be
documented with scope, owner, and expiry.

**Version**: 1.0.0 | **Ratified**: 2026-10-14 | **Last Amended**: 2026-10-14
