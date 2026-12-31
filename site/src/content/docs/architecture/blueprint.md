---
title: Core Component Blueprint
description: Architectural layering, data flow, and safety invariants of governor.py.
---

`governor.py` is a single-file, standard-library-only Python 3.11+ CLI. It keeps pure parsing and policy functions cleanly separated from subprocess and filesystem orchestrators.

## Layered Architecture

| Layer | Key Symbols | Responsibility |
| :--- | :--- | :--- |
| **1. Path & Config Boundary** | `GovernorError`, `expand_path`, `require_inside`, `relative_path`, `resolve_plugins_root`, `load_config` | Validates schema v2 TOML/JSON manifests, unique ids, `allowed_git_prefixes`, no pinned refs, non-colliding `legacy_ids`, and enforces path confinement inside `plugins_root`. |
| **2. Process & Git Primitives** | `command_text`, `command_environment`, `run_command`, `git_output`, `parse_default_branch`, `default_branch` | Runs subprocesses with explicit `cwd`, isolates Python/uv environments (`VIRTUAL_ENV`, `PYTHONPATH`, `PYTHONHOME` cleared; `PYTHONNOUSERSITE=1`), and resolves remote default branches. |
| **3. Semver & Submodule Policy** | `parse_semver_tag`, `latest_remote_tag`, `commit_bump_level`, `next_semver_tag`, `submodule_expectation`, `resolve_remote_ref`, `check_submodule_updates`, `refresh_latest_tag_submodules`, `update_submodules` | Computes Conventional Commits bumps, resolves remote refs, detects submodule drift, and updates `latest-tag` submodules + `submodule_pin_file`. |
| **4. Two-Way Sync Orchestrator** | `ensure_git_excludes`, `remove_generated_paths`, `sync_state`, `publish_local_changes`, `clone_or_update_plugin` | Clones missing repos, classifies sync state, protects diverged/blocked repos, fast-forwards remote-ahead checkouts, and publishes clean local changes. |
| **5. Harness Projection & Install** | `ensure_symlink`, `link_harnesses`, `codex_catalog_document`, `write_codex_catalog`, `parse_hermes_enabled`, `is_pi_package_installed`, `is_pi_mcp_installed`, `is_codex_plugin_installed`, `install_harnesses` | Projects canonical checkouts into Hermes, Pi Coder, Codex, Antigravity CLI, and optional Antigravity IDE without duplicating `SKILL.md` files. |
| **6. Legacy Metadata Cleanup** | `cleanup_hermes_config`, `cleanup_pi_metadata`, `cleanup_antigravity_metadata`, `cleanup_codex_metadata`, `cleanup_harnesses` | Conservatively prunes renamed `legacy_ids` and `obsolete_marketplaces` across YAML, JSON, TOML, caches, and catalogs. |
| **7. Build & Verification Gate** | `manifest_file`, `read_plugin_manifest`, `verify_plugin_structure`, `run_manifest_commands`, `prepare_plugin`, `verify_all` | Validates plugin manifests, required files, `SKILL.md` presence, runtime binaries, submodule state, pnpm builds, and `verify_commands` output expectations. |
| **8. CLI Entrypoint** | `print_status`, `make_parser`, `main` | Parses CLI subcommands, runs end-to-end workflows, emits human/JSON output, and maps `GovernorError` to exit code `1`. |

## Security & Reliability Invariants

1. **Path Confinement:** Every plugin directory, package path, pin file, generated artifact, and command `cwd` is verified with `require_inside(plugins_root, ...)`.
2. **Non-Destructive Defaults:** `ensure_symlink` never replaces a real file or directory without `--force`, and `clone_or_update_plugin` never auto-merges or force-pushes diverged Git history.
3. **Atomic Catalog & Validated Config Writes:** Codex `marketplace.json` uses `.tmp` + `Path.replace()`, and rewritten Codex `config.toml` is validated via `tomllib.loads()` before saving.
4. **Zero Third-Party Dependencies:** Only Python 3.11+ standard library modules are used across `governor.py`, `test_governor.py`, and `scripts/gen_api_docs.py`.

See also the repository blueprint file at `docs/blueprints/README.md`.
