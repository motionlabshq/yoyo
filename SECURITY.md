# Security Policy

## Supported versions

This project is currently in early development. Security fixes are generally applied to the latest `main` branch and the latest release.

## Reporting a vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead:

1. Use GitHub's private vulnerability reporting / Security Advisory flow for this repository if it is enabled.
2. If private reporting is not available, contact the MotionLabs maintainers through a private channel and include:
   - a description of the issue
   - affected files/components
   - reproduction steps or proof of concept
   - impact assessment
   - any suggested mitigation

We will acknowledge receipt when possible and work on a fix.

## Security model (important for reporters)

SparklVC is designed as a **local-first desktop tool**:

- The web UI/API is intended to bind to localhost (`127.0.0.1`).
- Write-capable API actions require a local session token.
- The app should never modify/move/rename/delete source design files.
- Restore operations must create new copies.

Reports are especially valuable for issues involving:

- path traversal / arbitrary file read-write outside intended directories
- missing host/token checks on write actions
- unsafe restore/export/backup destination handling
- command execution or installer/startup abuse
- data corruption or hash-verification bypasses

## Out of scope (usually)

- Issues that require an attacker to already have full local machine access
- Social engineering
- Vulnerabilities only in unsupported old forks/releases
