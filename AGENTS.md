# Agent Directives (`plugin-governor`)

Project-wide conventions for coding agents working in this repository.

## Core Architecture & Vocabulary
- Canonical documentation and configuration semantics live in [README.md](README.md) and [governor.example.toml](governor.example.toml).
- Formal feature specifications live in `specs/`.
- `governor.py` is the single-file, stdlib-only Python CLI managing plugin sync, submodule pin tracking, harness linking (`hermes`, `pi`, `codex`, `antigravity_cli`, optional `antigravity_ide`), legacy-state cleanup, and structural/test verification.
- `governor.toml` is machine-local and gitignored; never commit personal `governor.toml` configurations or local harness credentials. Update `governor.example.toml` whenever schema fields change.

## Toolchain & Verification Gates
- Keep `governor.py` and `test_governor.py` stdlib-only Python 3.11+ (`tomllib`, `unittest`, `pathlib`, `subprocess`, `json`); introduce no third-party Python dependencies.
- Keep all plugin path resolutions bounded inside `plugins_root` via `require_inside` / `relative_path`.
- Before claiming any task complete, run and confirm zero errors:
  ```bash
  python3 -m unittest discover -s . -p 'test_*.py' -v
  ```

## Mandatory Task, Worktree, Merge & Semver Release Workflow
All feature work, schema/harness changes, governance updates, and bug fixes in this repository MUST follow this workflow:
1. **Plan & Ticket (`/task-runner:to-tickets`):** Slice approved work into dependency-ordered vertical-slice tasks in `specs/<NNN>-<slug>/tasks.md` (`### Task N:` blocks) and publish matching GitHub issues (`gh issue create`) in dependency order for a complete public audit trail.
2. **Isolate (Git Worktree):** Create a dedicated git worktree and branch before editing code:
   ```bash
   git worktree add .worktrees/feat-<slug> -b feat/<slug>
   ```
3. **Execute (`/task-runner:run-tasks`):** Initialize and execute the queue task-by-task inside the worktree using `task_queue.py` with TDD verification (`python3 -m unittest discover -s . -p 'test_*.py' -v`) and atomic commits per task.
4. **Merge & Clean Up:** Once all tasks and verification gates pass, fast-forward merge the feature branch back into `main` and remove the temporary worktree and feature branch.
5. **Release Tagging (Conventional Semver):** Tag releases on `main` using annotated conventional semver (`vMAJOR.MINOR.PATCH` — `PATCH` for bugfixes/small polish, `MINOR` for new features):
   ```bash
   git tag -a vX.Y.Z -m "Release vX.Y.Z: <concise summary>"
   git push origin main --tags
   ```
6. **Close Audit Trail:** Close all corresponding GitHub issues referencing the merged commit and release tag.
