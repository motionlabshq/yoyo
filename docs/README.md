# Documentation (WIP)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="../assets/yoyo-banner-dark.png" />
    <source media="(prefers-color-scheme: light)" srcset="../assets/yoyo-banner-light.png" />
    <img src="../assets/yoyo-banner-light.png" alt="Yoyo brand banner" width="100%" />
  </picture>
</p>

This folder contains starter documentation for Yoyo. It is intentionally rough and will be expanded.

## Contents

- [install.md](install.md) - local setup and Windows build/run notes
- [architecture.md](architecture.md) - high-level codebase map and data flow
- [workflow.md](workflow.md) - development and contribution workflow
- [security.md](security.md) - local security model and reporting notes
- [previews.md](previews.md) - preview/diff format notes

## Project goals

Yoyo aims to provide:

- automatic local version history for design files
- safe restore (new copy, never overwrite originals)
- visual comparison (side-by-side, overlay, diff)
- local-only operation with no cloud dependency

## Status

The project is under active development. Some format pipelines exist in code but require validation with files saved by real design applications.
