# UI Contract: Official Project Card

## Input contract

The official editor project service exposes a project item whose observable card fields are:

- `projectPath`: stable identity and React card key.
- `name`: visible project title.
- `cover`: passed through the image asset resolver.
- `latestEditTime`: preferred display and sorting time.
- `latestOpenTime`: fallback display and sorting time.
- `worldType`: visible badge category.
- `quickPreview`: optional preview QR metadata.

## Rendering contract

- The title renders `project.name` verbatim.
- The cover resolver MUST return a non-empty URL; `data:` URLs bypass the cache and are used directly.
- The timestamp renders as `编辑于 MM月DD日 HH:mm`.
- Sorting is descending by `latestEditTime ?? latestOpenTime`.
- Clicking the card opens the same `projectPath` represented by the card.

## Acceptance contract

For `project_wxxc7tqh`, the visible card MUST show:

- Title: `美加墨世界杯`
- Cover: approved football stadium artwork, not the generic gamepad placeholder
- Time: a readable official editor timestamp
- Badge: existing world type, unchanged

The contract MUST remain satisfied after a complete application restart.
