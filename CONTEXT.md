# Governor Domain Vocabulary (`CONTEXT.md`)

Canonical terms for contributors and coding agents working in `plugin-governor`. Keep code, config schemas, tests, and documentation aligned to these definitions.

## Core Entities

- **Plugins Root (`plugins_root`):** The canonical parent directory holding one Git checkout per managed repository (default `$HOME/.agents/plugins`). Every resolved plugin checkout, package path, generated artifact path, and command working directory must stay inside `plugins_root` (`require_inside` / `relative_path`).
- **Manifest (`governor.toml` / `governor.json`):** Declarative schema v2 configuration declaring `plugins_root`, `allowed_git_prefixes`, `[harnesses.<name>]`, and `[[plugins]]`. `governor.toml` is machine-local and gitignored; `governor.example.toml` is the committed schema reference.
- **Plugin Checkout (`directory`):** The canonical local Git clone for a `[[plugins]]` entry under `plugins_root`. Must be a real Git clone, never a symlink.
- **Plugin Package (`package_path`):** Subdirectory inside a plugin checkout (default `.`) containing the plugin manifest (`plugin.json`, `.codex-plugin/plugin.json`, or `.claude-plugin/plugin.json`) and its `skills/` tree.
- **Manage-Only Repository (`manage_only = true`):** A repository tracked by `governor sync` and `governor status` (such as Governor itself) that skips harness linking, installation, and package/skills structure verification.

## Harnesses & Integration Modes

- **Harness (`[harnesses.<name>]`):** A target coding-agent runtime configured in the manifest: `hermes`, `pi`, `codex`, `antigravity_cli`, and optional `antigravity_ide`.
- **Symlink Mode (`symlink`):** Used by `hermes` and `antigravity_cli`. Governor maintains `<plugins_dir>/<plugin-id>` symlinks pointing to each plugin package and enables plugins via the harness CLI.
- **Local Package Mode (`local-package`):** Used by `pi`. Governor registers local plugin packages via `pi install <package_path>` and optional MCP servers via `pi mcp add`.
- **Marketplace Mode (`marketplace`):** Used by `codex`. Governor writes an atomic local catalog at `<plugins_root>/.agents/plugins/marketplace.json`, registers the marketplace with `codex plugin marketplace add`, and installs versioned `<id>@<marketplace>` snapshots.
- **Skill Symlink Mode (`skill-symlink`):** Optional mode for `antigravity_ide` (disabled by default). Creates one symlink per `SKILL.md` directory at `<skills_dir>/<plugin-id>--<skill-folder>`.

## Sync, Submodule & Cleanup Terms

- **Sync State (`sync_state`):** Classification of a plugin checkout relative to `origin/<default-branch>`: `synced`, `fast-forwarded` (remote ahead), `local-changes` (dirty files, unpushed commits, or unpushed tags), `blocked` (local work while remote is also ahead), or `diverged` (both local and remote commits exist; skipped untouched).
- **Submodule Policy (`[plugins.submodule_policy]`):** Per-submodule tracking rule: `"HEAD"` (default remote HEAD comparison), `"skip"` (intentionally frozen), `"latest-tag"` (track highest stable semver tag and update `submodule_pin_file`), or an explicit tag, branch, or 40-character commit SHA.
- **Submodule Pin File (`submodule_pin_file`):** Optional JSON file inside a plugin checkout updated by `refresh_latest_tag_submodules` with `{"ref": "<tag>", "commit": "<sha>"}` keyed by submodule basename.
- **Legacy ID (`legacy_ids`):** Former plugin id(s) from before a rename. Removed from symlink directories by `governor link` and pruned from harness configs, filters, and caches by `governor cleanup`.
- **Obsolete Marketplace (`obsolete_marketplaces`):** Retired Codex marketplace names pruned from `~/.codex/config.toml`, `~/.codex/plugins/cache/`, and matching local `marketplace.json` catalogs by `governor cleanup`.
- **Isolated Command Environment (`command_environment`):** Environment sanitization for `uv` and `python*` verify/build commands that strips inherited `VIRTUAL_ENV`, `PYTHONPATH`, and `PYTHONHOME` and sets `PYTHONNOUSERSITE=1`.
