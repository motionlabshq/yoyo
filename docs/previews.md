# Preview & Diff Notes (WIP)

This document captures early notes about preview extraction and diff behavior.

## Affinity (`.af`, `.afphoto`, `.afdesign`)

Observed behavior from a real Affinity sample during development:

- Embedded preview PNGs may be present when the source app saves thumbnails.
- One tested sample exposed a small embedded PNG thumbnail (usable for timeline/list preview, but low-resolution for detailed comparison).
- When no embedded preview is available, the UI should report a missing preview and suggest enabling thumbnail saving in the source app.

Notes:
- Preview quality depends on what the source app embeds.
- Full-resolution rendering via external app scripting was not assumed for the MVP.

## PSD / PSB / AI

- PSD/PSB/AI pipelines exist in code paths, but format support should only be claimed after validation with files saved by the real applications.
- Some AI files are PDF-compatible; others may not be previewable with the same path.

## Diff behavior

The diff module compares preview images pixel-by-pixel (with tolerance) and generates a transparent PNG overlay highlighting changed pixels.

- If sizes differ, diff is reported as a size mismatch.
- Diff output is for visual inspection, not semantic layer/object diffing.

## Limitations / TODO

- Improve format-specific preview fidelity.
- Add fixture-based preview validation notes per app/version.
- Document known failure cases and fallbacks.
