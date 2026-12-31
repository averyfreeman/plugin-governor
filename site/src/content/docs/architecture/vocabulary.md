---
title: Domain Vocabulary
description: Canonical terms and definitions shared across Governor configs, code, tests, and documentation.
---

This glossary mirrors the repository's root `CONTEXT.md` vocabulary.

## Core Entities

- **Plugins Root (`plugins_root`):** Canonical parent directory holding one Git checkout per managed repository (default `$HOME/.agents/plugins`). All resolved plugin paths stay bounded inside `plugins_root`.
- **Manifest (`governor.toml` / `governor.json`):** Declarative schema v2 configuration declaring `plugins_root`, `allowed_git_prefixes`, `[harnesses.<name>]`, and `[[plugins]]`. `governor.toml` is local and gitignored.
- **Plugin Checkout (`directory`):** Canonical local Git clone under `plugins_root`. Must be a real Git clone, never a symlink.
- **Plugin Package (`package_path`):** Subdirectory inside a plugin checkout (default `.`) containing `plugin.json` (or `.codex-plugin/plugin.json` / `.claude-plugin/plugin.json`) and its `skills/` tree.
- **Manage-Only Repository (`manage_only = true`):** A repository tracked by `status` and `sync` (such as Governor itself) that skips harness linking, installation, and package/skills structure verification.

## Harness Modes

- **`symlink`:** Used by `hermes` and `antigravity_cli`. Maintains `<plugins_dir>/<plugin-id>` symlinks to each plugin package.
- **`local-package`:** Used by `pi`. Registers local packages via `pi install <package_path>` and optional MCP servers via `pi mcp add`.
- **`marketplace`:** Used by `codex`. Writes an atomic `<plugins_root>/.agents/plugins/marketplace.json` catalog and installs versioned `<id>@<marketplace>` snapshots.
- **`skill-symlink`:** Optional mode for `antigravity_ide` (disabled by default). Creates `<skills_dir>/<plugin-id>--<skill-folder>` symlinks for each `SKILL.md` directory.

## Sync, Submodule & Cleanup Terms

- **Sync State (`sync_state`):** `synced`, `fast-forwarded`, `local-changes`, `blocked`, or `diverged`.
- **Submodule Policy (`[plugins.submodule_policy]`):** `"HEAD"`, `"skip"`, `"latest-tag"`, or an explicit tag, branch, or 40-character commit SHA.
- **Submodule Pin File (`submodule_pin_file`):** JSON file updated by `refresh_latest_tag_submodules` with `{"ref": "<tag>", "commit": "<sha>"}` per submodule basename.
- **Legacy ID (`legacy_ids`):** Former plugin id(s) pruned from symlink directories and harness registration configs/caches.
- **Obsolete Marketplace (`obsolete_marketplaces`):** Retired Codex marketplace names pruned from `config.toml`, `plugins/cache/`, and matching local `marketplace.json` catalogs.
- **Isolated Command Environment (`command_environment`):** Strips `VIRTUAL_ENV`, `PYTHONPATH`, and `PYTHONHOME` and sets `PYTHONNOUSERSITE=1` for `uv` and `python*` verify commands.
