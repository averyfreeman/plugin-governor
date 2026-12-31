# Specification 001: Standardized Agent Directives & Spec-Driven Workflow (`v0.4.1`)

## Overview

Adopt the standardized project-wide `AGENTS.md` structure, `.gitignore` hygiene (`.worktrees/`, `.task-runner/`, `.tokensave/`), and lightweight `specs/<NNN>-<slug>/{spec.md,tasks.md}` specification workflow in `plugin-governor`, matching sibling repositories (`spit-roast`, `spec-bbq`, `task-runner`, `jupyter-js`).

## Functional Requirements

- **FR-1 (`AGENTS.md` Standardization):** Provide a root `AGENTS.md` with `## Core Architecture & Vocabulary`, `## Toolchain & Verification Gates`, and `## Mandatory Task, Worktree, Merge & Semver Release Workflow` tailored to `governor.py`'s stdlib-only Python architecture and gitignored `governor.toml` boundary.
- **FR-2 (`.gitignore` Hygiene):** Ignore `.worktrees/`, `.task-runner/`, and `.tokensave/` alongside existing Python caches and `governor.toml`.
- **FR-3 (Spec & Contract Test Coverage):** Maintain formal feature specifications under `specs/` and verify `AGENTS.md`, `.gitignore`, and `specs/001-standardized-workflow-directives/` presence via `test_governor.py`.

## Acceptance Criteria

- `python3 -m unittest discover -s . -p 'test_*.py' -v` passes all unit and contract tests with exit code `0`.
- `git status --short` is clean after fast-forward merge and worktree removal.
