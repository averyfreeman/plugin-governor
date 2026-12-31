---
title: Sync & Submodule Policy
description: Two-way Git synchronization, Conventional Commits semver tagging, and submodule pin tracking.
---

`governor sync` inspects every configured repository against `origin/<default-branch>` before modifying working trees.

## Sync State Classification

| State | Condition | Governor Behavior |
| :--- | :--- | :--- |
| `synced` | Clean checkout, 0 ahead, 0 behind, no unpushed tags | No-op |
| `fast-forwarded` | Clean checkout, remote ahead (`behind > 0`) | Runs `git merge --ff-only origin/<default-branch>` |
| `local-changes` | Dirty files, unpushed commits, or unpushed tags (and not behind) | Prompts once on a TTY (or publishes with `--yes`, reports only with `--no-push`) |
| `blocked` | Local changes exist while remote is also ahead | Prints `BLOCKED` and skips untouched |
| `diverged` | Both `ahead > 0` and `behind > 0` | Prints `DIVERGED` and skips untouched |

## Interactive Publish & Semver Cadence

When local work is detected on a TTY, Governor prints a single-line prompt:

```text
spec-bbq: 2 changed file(s), 1 unpushed commit(s) -> commit, tag v0.8.2, push? [y/N]
```

- Answering `y` stages changes, commits `chore: sync local changes` if needed, creates the next annotated semver tag, and pushes the branch plus tags.
- Answering `n` skips the repository and continues syncing the rest of the fleet.
- Passing `--yes` auto-confirms publishing; `--no-push` reports pending work without committing or pushing.

Tag bumps follow **Conventional Commits** since the latest local tag:

- No existing tag -> `v0.1.0`
- On `0.x`: breaking (`!:` / `BREAKING CHANGE`) or `feat` bumps minor (`v0.X.0`); other commits bump patch (`v0.X.Y`)
- From `1.0` onward: breaking bumps major, `feat` bumps minor, other commits bump patch

## Submodule Policy (`[plugins.submodule_policy]`)

Each submodule listed in `.gitmodules` defaults to tracking remote `HEAD`, or can declare an explicit policy:

| Policy Value | Drift Detection (`status` / `verify`) | `sync` / `--update-submodules` Behavior |
| :--- | :--- | :--- |
| `"HEAD"` (default) | Compares recorded SHA to remote `HEAD` | Updated when `--update-submodules` is passed |
| `"skip"` | Excluded from drift checks | Never modified |
| `"latest-tag"` | Compares recorded SHA to highest stable semver tag (`vX.Y.Z`) on `origin` | Automatically checked out during `sync`, updating `submodule_pin_file` JSON |
| Tag, branch, or 40-char SHA | Compares recorded SHA to resolved remote ref | Left pinned even when `--update-submodules` is passed |

When `submodule_pin_file` (for example `"upstream-pins.json"`) is configured and exists inside the repository, `refresh_latest_tag_submodules` updates the entry keyed by submodule basename with `{"ref": "<tag>", "commit": "<sha>"}`.
