# Governor (`plugin-governor`)

![Governor hero](assets/hero.png)

Centralized multi-harness plugin, symlink, and Git submodule manager for locally developed coding-agent plugins.

Governor keeps one canonical Git checkout of each plugin under `$HOME/.agents/plugins/`. It connects each configured coding harness through its native discovery mechanism. Governor uses only the Python 3.11+ standard library and requires zero third-party Python dependencies.

Read the [full documentation](https://averyfreeman.github.io/plugin-governor/), watch the [terminal demo and transcript](https://averyfreeman.github.io/plugin-governor/guides/demo/), or browse the [Python API reference](https://averyfreeman.github.io/plugin-governor/reference/api/).

## Supported coding harnesses

| Priority | Harness | Integration Mechanism | Auto-Install / Enable |
| :--- | :--- | :--- | :--- |
| **1** | **Hermes** | Native symlinks at `~/.hermes/plugins/<id>` (Agent Plugins v1 `plugin.json` + `mcp.json`) | `hermes plugins enable <id>` |
| **2** | **Pi Coder** | In-place local Pi packages (`package.json` `"pi"` manifest) + `~/.pi/agent/mcp.json` | `pi install <path>` + `pi mcp add` |
| **3** | **Codex** | Local marketplace catalog at `$HOME/.agents/plugins/.agents/plugins/marketplace.json` | `codex plugin marketplace add` + `codex plugin add` |
| **4** | **Antigravity CLI (`agy`)** | Native symlinks at `~/.gemini/config/plugins/<id>` (`plugin.json` + `mcp_config.json`) | `agy plugin enable <id>` |
| **4b** | **Antigravity IDE** | Shares `~/.gemini/config/plugins/` with `agy`, plus optional per-skill symlinks into `~/.gemini/antigravity/skills/` | Optional `skill-symlink` mode |

## Why Governor?

Multiple AI coding harnesses on one workstation usually lead to duplicate clones, broken cache symlinks, and stale Git submodules. Governor prevents this drift with four rules:

1. **One canonical source tree:** Governor clones each plugin once into `$HOME/.agents/plugins/<directory>` and tracks its remote default branch. `governor sync` detects local uncommitted work, unpushed commits, remote-ahead commits, and diverged branches instead of silently overwriting local edits.
2. **Declarative TOML or JSON config:** Copy `governor.example.toml` to `governor.toml` (gitignored). Declare your plugins (including `manage_only` repositories such as Governor itself), submodule checks, build or test commands, and target harnesses.
3. **Submodule awareness:** `governor status` inspects `.gitmodules` and compares recorded commits against upstream policy. `governor sync` refreshes `latest-tag` submodule pins and updates `submodule_pin_file` metadata automatically.
4. **Safe symlinks, legacy cleanup, and idempotent installs:** `governor link` creates or repairs symlinks across harnesses. It refuses to replace non-symlink directories unless you pass `--force`. `governor cleanup` retires legacy metadata from renamed plugins and retired marketplaces.

## How Governor manages skills

Governor does not duplicate or merge individual `SKILL.md` files. It keeps one canonical copy inside each plugin checkout under `$HOME/.agents/plugins/<directory>/.../skills/` and exposes the whole plugin package to each configured harness:

| Harness | Where skills live |
| :--- | :--- |
| **Hermes** | `~/.hermes/plugins/<id>` is a symlink to the plugin package. Hermes reads the package manifest's `skills` directory (for example `./skills/`). |
| **Pi Coder** | `pi install <package>` records the local package path in `~/.pi/agent/settings.json`. The `package.json` `pi.skills` field points Pi at `./skills`. |
| **Codex** | `codex plugin add <id>@<marketplace>` copies a versioned package snapshot into `~/.codex/plugins/cache/<marketplace>/<id>/<version>/`, including its `skills/` tree. |
| **Antigravity CLI (`agy`)** | `~/.gemini/config/plugins/<id>` is a symlink to the plugin package. `agy` reads the package manifest's skills. |
| **Antigravity IDE (optional)** | With `[harnesses.antigravity_ide] enabled = true` and `mode = "skill-symlink"`, Governor creates one symlink per skill folder in `~/.gemini/antigravity/skills/<plugin-id>--<skill-folder>`. Disabled by default. |

Governor manages skills per plugin, not per individual skill. `[[plugins]].harnesses` selects which harnesses receive each plugin, and Governor exposes all skills from that plugin's manifest together. `governor link` deletes obsolete symlinks listed in `remove_obsolete_links` or `legacy_ids`. Pass `governor link --force` to remove legacy non-symlink directories as well.

## Rename and legacy-state cleanup

When a plugin id changes, add its former names to `legacy_ids` and list any retired Codex marketplaces in `[harnesses.codex].obsolete_marketplaces`. `governor cleanup` runs standalone or automatically during `governor deploy` after `governor link`. It prunes stale state conservatively:

- **Hermes:** removes matching ids from `plugins.enabled` and `plugins.disabled` list entries in `config.yaml` and leaves the rest of the file untouched.
- **Pi Coder:** rewrites legacy path components in that package's `skills` and `extensions` filters. It keeps the leading `+` or `-` and rewrites an entry only if the renamed target exists under the package root.
- **Antigravity CLI:** removes matching plugin keys from `config.json`.
- **Codex:** removes `[marketplaces.<obsolete>]` tables and matching legacy or obsolete plugin tables from `config.toml`. It deletes obsolete marketplace and legacy plugin directories under `plugins/cache/`. It removes `<source>/.agents/plugins/marketplace.json` only when its `name` matches the retired marketplace.
- **Symlink harnesses:** `link` removes legacy symlink names, and `governor cleanup` prunes the associated registration metadata.

Cleanup skips missing files or entries and runs safely more than once. Hermes and Antigravity CLI also accept `config_file` when their config files live outside the parent of `plugins_dir`. Governor does not update CLI binaries for target runtimes. Update each tool with its own updater, then run `governor deploy` to reconcile plugin installations.

## Quick start

```bash
# 1. Clone Governor into your canonical plugins root
git clone https://github.com/averyfreeman/plugin-governor.git "$HOME/.agents/plugins/governor"

# 2. Copy and customize your local manifest
cp "$HOME/.agents/plugins/governor/governor.example.toml" \
   "$HOME/.agents/plugins/governor/governor.toml"

# 3. Check current status, symlinks, and submodule drift
python3 "$HOME/.agents/plugins/governor/governor.py" status

# 4. Sync repos, create/repair harness symlinks, install, and verify
python3 "$HOME/.agents/plugins/governor/governor.py" deploy
```

### Commands

| Command | What it does |
| :--- | :--- |
| `governor status` | Shows each plugin's checked-out commit, package path, and submodule drift against remote `HEAD`. |
| `governor sync [--update-submodules] [--yes] [--no-push]` | Clones missing repos, fast-forwards remote-ahead checkouts, refreshes `latest-tag` submodule pins, and prompts with a one-line y/n flow for local work (commit, semver tag, push). Flags and skips diverged repos untouched. `--update-submodules` advances `HEAD`-policy submodules. `--yes` auto-confirms publishes. `--no-push` reports local work without pushing. |
| `governor link [--force]` | Creates or repairs symlinks for Hermes, Antigravity CLI, and (if enabled) Antigravity IDE skills, and removes configured obsolete links plus legacy ids. |
| `governor cleanup` | Removes legacy plugin metadata from Hermes, Pi, Antigravity CLI, and Codex configs, caches, and catalogs driven by `legacy_ids` and `obsolete_marketplaces`. |
| `governor deploy [--no-install] [--update-submodules] [--force]` | Runs `sync` -> build/verify -> `link` -> `cleanup` -> install/enable checks -> structure verification. |
| `governor verify [--skip-tests]` | Validates plugin manifests, required runtime files, submodule state, and test commands. |

Pass `--config /path/to/custom.toml` (or `.json`) to manage separate fleets or test configurations.

## Configuration (`governor.example.toml`)

See [`governor.example.toml`](governor.example.toml) for the full schema:

- `plugins_root`: Canonical directory for plugin checkouts (default `"$HOME/.agents/plugins"`).
- `allowed_git_prefixes`: Optional allowlist of repository URL prefixes (for example `["https://github.com/"]`).
- `[harnesses.<name>]`: Per-runtime `enabled`, target directory, CLI name, `mode` (`"symlink"`, `"local-package"`, `"marketplace"`, `"skill-symlink"`), optional `remove_obsolete_links`, and optional `obsolete_marketplaces` (Codex). Hermes and Antigravity CLI also accept `config_file` to override config discovery.
- `[[plugins]]`: Plugin `id`, `display_name`, `repository`, `directory`, `package_path`, `harnesses`, `check_submodules`, `verify_commands`, optional `manage_only`, optional `legacy_ids`, optional `submodule_pin_file`, optional `[plugins.submodule_policy]`, optional `[plugins.pnpm]`, and optional `[plugins.pi_mcp]`.
- `manage_only = true`: Includes a repository in `sync` and `status` and skips linking, installation, and package or skills verification. Use this option for repositories such as Governor itself.
- `verify_commands`: Entries may be argv lists or tables with `cwd`, `argv`, and optional `expect_stdout` or `expect_stdout_regex`. A missing expected line or regex fails verification. For `uv` and Python executables, Governor clears `VIRTUAL_ENV`, `PYTHONPATH`, and `PYTHONHOME` and sets `PYTHONNOUSERSITE=1` so an outer runtime cannot shadow plugin environments.
- `[plugins.submodule_policy]`: Optional per-submodule policy map. Set `"skip"` for intentionally pinned modules, `"latest-tag"` to track the highest stable semver tag, or a tag, branch, or 40-character commit SHA. With `latest-tag`, `sync` checks out the newest tag and updates `submodule_pin_file` (for example `"upstream-pins.json"`) keyed by submodule basename. `--update-submodules` leaves pinned modules untouched.

## Sync behavior

For each configured repository, `sync` fetches `origin` and classifies repository state before it makes changes:

- **synced:** No local work and no remote-ahead commits.
- **remote ahead:** Governor fast-forwards a clean checkout to `origin/<default-branch>`.
- **local work:** Uncommitted files, unpushed commits, or unpushed tags exist. On a TTY, Governor prints one line such as `spec-bbq: 2 changed file(s), 1 unpushed commit(s) -> commit, tag v0.8.2, push? [y/N]`. Answer `y` to stage changes, commit `chore: sync local changes` if needed, create the next annotated semver tag, and push the branch and tags. Answer `n` to skip the repo and continue. Non-interactive runs report pending work without changes.
- **diverged:** Both local commits and remote-ahead commits exist. Governor prints `DIVERGED` and skips the repository without merge, commit, tag, or push operations. The rest of the fleet still syncs.

Semver tag cadence follows Conventional Commits since the latest tag. On the 0.x line, a breaking change (`!` or `BREAKING CHANGE`) or `feat` bumps the minor version (`v0.x.0`), and other commits bump the patch version (`v0.x.y`). From 1.0 onward, a breaking change bumps major and `feat` bumps minor.

## Companion ecosystem plugins

Governor manages a family of local-first agent engineering plugins:

- [`spec-bbq`](https://github.com/averyfreeman/spec-bbq): Spec-driven planning, domain modeling, code review, and branch workflows.
- [`spit-roast`](https://github.com/averyfreeman/spit-roast): Polyglot docstring generation, Astro Starlight docs sites, and terminal demo recording.
- [`task-runner`](https://github.com/averyfreeman/task-runner): Persistent local task queue for vertical-slice implementation plans.

## Harness tooling updates

Governor manages plugin checkouts, links, installs, and legacy metadata, not runtime binaries. Update each CLI with its own updater (`hermes update`, `pi update --self`, `codex update`, `agy update`, or the owning package manager), then run `governor deploy` to reconcile plugin state. For Homebrew-managed installs, upgrade through Homebrew so metadata and binaries stay aligned.

## Testing

```bash
python3 -m unittest discover -s "$HOME/.agents/plugins/governor" -p "test_governor.py" -v
```

## License

MIT License. Copyright (c) 2026 Avery Freeman. See [`LICENSE`](LICENSE).
