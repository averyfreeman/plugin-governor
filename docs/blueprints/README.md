# Governor Core Component Blueprint

`governor.py` is a single-file, standard-library-only Python 3.11+ CLI. It separates policy validation, Git synchronization, harness projection, legacy cleanup, and verification into pure helper functions and explicit side-effecting orchestrators.

## System Topology

```mermaid
flowchart TD
    CFG["governor.toml / governor.json"] --> LOAD["load_config & path containment<br/>(expand_path, require_inside, relative_path)"]
    LOAD --> CLI["CLI Router<br/>(make_parser, main)"]

    CLI --> STATUS["status<br/>print_status"]
    CLI --> SYNC["sync<br/>clone_or_update_plugin"]
    CLI --> LINK["link<br/>link_harnesses"]
    CLI --> CLEANUP["cleanup<br/>cleanup_harnesses"]
    CLI --> VERIFY["verify<br/>verify_all"]
    CLI --> DEPLOY["deploy<br/>sync -> prepare -> link -> cleanup -> install -> verify"]

    SYNC --> GIT["Git & Submodule Engine<br/>sync_state, publish_local_changes,<br/>check_submodule_updates, refresh_latest_tag_submodules"]
    DEPLOY --> PREP["Build & Command Runner<br/>prepare_plugin, run_manifest_commands,<br/>command_environment"]
    LINK --> SYM["Symlink Projection<br/>Hermes, Antigravity CLI, Antigravity IDE"]
    CLEANUP --> CLN["Legacy Metadata Pruning<br/>Hermes YAML, Pi JSON, Codex TOML/cache, Agy JSON"]
    DEPLOY --> INST["Harness CLI Installers<br/>install_harnesses, write_codex_catalog"]
```

## Module Layering inside `governor.py`

| Layer | Key Symbols | Responsibility |
| :--- | :--- | :--- |
| **1. Path & Config Boundary** | `GovernorError`, `expand_path`, `require_inside`, `relative_path`, `resolve_plugins_root`, `load_config` | Loads TOML/JSON schema v2 manifests, validates unique plugin ids, `allowed_git_prefixes`, no pinned refs, non-colliding `legacy_ids`, and enforces path confinement inside `plugins_root`. |
| **2. Process & Git Primitives** | `command_text`, `command_environment`, `run_command`, `git_output`, `parse_default_branch`, `default_branch` | Runs subprocesses with explicit working directories, strips shadowing Python virtualenv variables for `uv`/`python*` commands, and discovers remote default branches via `git ls-remote --symref`. |
| **3. Semver & Submodule Policy** | `parse_semver_tag`, `remote_tag_entries`, `latest_remote_tag`, `commit_bump_level`, `next_semver_tag`, `submodule_expectation`, `resolve_remote_ref`, `check_submodule_updates`, `refresh_latest_tag_submodules`, `update_submodules` | Computes Conventional Commits semver bumps, resolves remote refs/tags, detects submodule drift, and updates `latest-tag` submodules alongside `submodule_pin_file`. |
| **4. Two-Way Sync Orchestrator** | `ensure_git_excludes`, `remove_generated_paths`, `sync_state`, `publish_local_changes`, `clone_or_update_plugin` | Clones missing checkouts, classifies checkout state (`synced`, `fast-forwarded`, `local-changes`, `blocked`, `diverged`), skips diverged/blocked repos safely, and runs the interactive/auto-confirmed commit-tag-push flow. |
| **5. Harness Projection & Install** | `ensure_symlink`, `link_harnesses`, `codex_catalog_document`, `write_codex_catalog`, `parse_hermes_enabled`, `is_pi_package_installed`, `is_pi_mcp_installed`, `is_codex_plugin_installed`, `install_harnesses` | Projects canonical plugin packages into Hermes, Pi Coder, Codex, Antigravity CLI, and optional Antigravity IDE without duplicating skill files. |
| **6. Legacy Metadata Cleanup** | `cleanup_hermes_config`, `cleanup_pi_metadata`, `cleanup_antigravity_metadata`, `cleanup_codex_metadata`, `cleanup_harnesses` | Conservatively prunes renamed `legacy_ids` and `obsolete_marketplaces` across YAML, JSON, TOML, caches, and catalogs while preserving unrelated user configuration. |
| **7. Build & Verification Gate** | `manifest_file`, `read_plugin_manifest`, `verify_plugin_structure`, `run_manifest_commands`, `prepare_plugin`, `verify_all` | Validates plugin manifests, required files, `SKILL.md` presence, runtime commands, submodule state, pnpm builds, and `verify_commands` (including `expect_stdout` / `expect_stdout_regex` assertions). |
| **8. CLI Entrypoint** | `print_status`, `make_parser`, `main` | Parses subcommands (`status`, `sync`, `link`, `cleanup`, `deploy`, `verify`), orchestrates workflows, prints JSON/human reports, and translates `GovernorError` into exit code `1`. |

## Security & Reliability Invariants

1. **Path Confinement:** Every plugin directory, package path, pin file, generated artifact, and command `cwd` is verified with `require_inside(plugins_root, ...)` before touching the filesystem.
2. **Non-Destructive Defaults:** `ensure_symlink` refuses to overwrite non-symlink files or directories unless `--force` is specified; `clone_or_update_plugin` never force-pushes or auto-merges diverged history.
3. **Atomic Catalog & Validated Config Writes:** Codex `marketplace.json` is written via a `.tmp` file and `Path.replace()`; Codex `config.toml` rewrites are parsed back through `tomllib.loads()` before saving.
4. **Zero Third-Party Python Dependencies:** Core runtime and test suite use only Python 3.11+ stdlib (`tomllib`, `unittest`, `pathlib`, `subprocess`, `json`, `argparse`, `re`, `shlex`, `shutil`).
