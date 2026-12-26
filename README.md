# Governor (`plugin-governor`)

![Governor hero](assets/hero.png)

Centralized multi-harness plugin, symlink, and Git submodule manager for locally developed coding-agent plugins.

Governor keeps one canonical Git checkout of every plugin under `$HOME/.agents/plugins/` and wires each configured coding harness cleanly using its native discovery mechanism. Zero third-party Python dependencies (Python 3.11+ standard library only).

## Supported Coding Harnesses

| Priority | Harness | Integration Mechanism | Auto-Install / Enable |
| :--- | :--- | :--- | :--- |
| **1** | **Hermes** | Native symlinks at `~/.hermes/plugins/<id>` (Agent Plugins v1 `plugin.json` + `mcp.json`) | `hermes plugins enable <id>` |
| **2** | **Pi Coder** | In-place local Pi packages (`package.json` `"pi"` manifest) + `~/.pi/agent/mcp.json` | `pi install <path>` + `pi mcp add` |
| **3** | **Codex** | Local marketplace catalog at `$HOME/.agents/plugins/.agents/plugins/marketplace.json` | `codex plugin marketplace add` + `codex plugin add` |
| **4** | **Antigravity CLI (`agy`)** | Native symlinks at `~/.gemini/config/plugins/<id>` (`plugin.json` + `mcp_config.json`) | `agy plugin enable <id>` |
| **4b** | **Antigravity IDE** | Shares `~/.gemini/config/plugins/` with `agy`, plus optional per-skill symlinks into `~/.gemini/antigravity/skills/` | Optional `skill-symlink` mode |

## Why Governor?

Running multiple AI coding harnesses on the same workstation usually devolves into duplicate clones, broken cache symlinks, and stale Git submodules. Governor solves this with four rules:

1. **One canonical source tree:** Every plugin is cloned once into `$HOME/.agents/plugins/<directory>` and follows its remote default branch. `governor sync` detects local uncommitted/unpushed work, remote-ahead commits, and diverged branches instead of silently overwriting local edits.
2. **Declarative TOML or JSON config:** Copy `governor.example.toml` to `governor.toml` (gitignored) and declare your plugins (including `manage_only` repositories such as Governor itself), submodule checks, build/test commands, and target harnesses.
3. **Submodule awareness:** `governor status` inspects `.gitmodules` and compares recorded commits against upstream policy; `governor sync` can refresh `latest-tag` submodule pins and update `submodule_pin_file` metadata automatically.
4. **Safe symlinks & idempotent installs:** `governor link` creates or repairs symlinks across harnesses (refusing to clobber non-symlink directories unless `--force` is passed) and retires obsolete link names cleanly.

## How Skills Are Managed

Governor does not duplicate or merge individual `SKILL.md` files. It keeps one canonical copy inside each plugin checkout under `$HOME/.agents/plugins/<directory>/.../skills/` and exposes the whole plugin package to each harness:

| Harness | Where skills are discovered |
| :--- | :--- |
| **Hermes** | `~/.hermes/plugins/<id>` is a symlink to the plugin package; Hermes reads the package manifest's `skills` directory (for example `./skills/`). |
| **Pi Coder** | `pi install <package>` records the local package path in `~/.pi/agent/settings.json`; `package.json` `pi.skills` points Pi at the package's `./skills` directory. |
| **Codex** | `codex plugin add <id>@<marketplace>` copies a versioned package snapshot into `~/.codex/plugins/cache/<marketplace>/<id>/<version>/`, including its `skills/` tree. |
| **Antigravity CLI (`agy`)** | `~/.gemini/config/plugins/<id>` is a symlink to the plugin package; `agy` reads the package manifest's skills. |
| **Antigravity IDE (optional)** | With `[harnesses.antigravity_ide] enabled = true` and `mode = "skill-symlink"`, Governor creates one symlink per skill folder in `~/.gemini/antigravity/skills/<plugin-id>--<skill-folder>`. Disabled by default. |

Skills are managed per plugin, not per individual skill: `[[plugins]].harnesses` selects which harnesses receive each plugin, and all skills declared by that plugin's manifest are exposed together. Obsolete links listed in `remove_obsolete_links` are removed automatically when they are symlinks; pass `governor link --force` to remove legacy non-symlink directories too.

## Quick Start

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
| `governor sync [--update-submodules] [--yes] [--no-push]` | Clones missing repos, fast-forwards remote-ahead checkouts, refreshes `latest-tag` submodule pins, and offers a single-line y/n publish flow for local work (commit, semver tag, push). Diverged repos are flagged and skipped untouched. Add `--update-submodules` to advance `HEAD`-policy submodules. `--yes` auto-confirms publishes; `--no-push` only detects and reports. |
| `governor link [--force]` | Creates/repairs symlinks for Hermes, Antigravity CLI, and (if enabled) Antigravity IDE skills, and removes configured obsolete links. |
| `governor deploy [--no-install] [--update-submodules] [--force]` | Runs `sync` -> build/verify -> `link` -> harness install/enable checks -> structure verification. |
| `governor verify [--skip-tests]` | Validates plugin manifests, required runtime files, submodule state, and test commands. |

Pass `--config /path/to/custom.toml` (or `.json`) to manage separate fleets or test configurations.

## Configuration (`governor.example.toml`)

See [`governor.example.toml`](governor.example.toml) for the full schema:
- `plugins_root`: Canonical directory for plugin checkouts (default `"$HOME/.agents/plugins"`).
- `allowed_git_prefixes`: Optional allowlist of repository URL prefixes (e.g. `["https://github.com/"]`).
- `[harnesses.<name>]`: Per-harness `enabled`, target directory, CLI name, `mode` (`"symlink"`, `"local-package"`, `"marketplace"`, `"skill-symlink"`), and optional `remove_obsolete_links`.
- `[[plugins]]`: Plugin `id`, `display_name`, `repository`, `directory`, `package_path`, `harnesses`, `check_submodules`, `verify_commands`, optional `manage_only`, optional `submodule_pin_file`, optional `[plugins.submodule_policy]`, optional `[plugins.pnpm]`, and optional `[plugins.pi_mcp]`.
- `manage_only = true`: The repository participates in `sync`/`status` but is skipped by harness linking, installation, and package/skills structure verification. Use it for repositories such as Governor itself.
- `verify_commands` entries may be argv lists or tables with `cwd`, `argv`, and optional `expect_stdout` or `expect_stdout_regex`; a missing expected output line/regex fails verification. Commands that run `uv` or Python executables have inherited `VIRTUAL_ENV`, `PYTHONPATH`, and `PYTHONHOME` removed so plugin environments cannot be shadowed by a harness runtime.
- `[plugins.submodule_policy]`: Optional per-submodule policy map. Use `"skip"` for intentionally pinned modules, `"latest-tag"` to resolve the highest stable semver tag from the submodule remote, or a tag, branch, or 40-character commit SHA to compare against that reference. With `latest-tag`, `sync` checks out the newest tag and updates `submodule_pin_file` (for example `"upstream-pins.json"`) entries keyed by submodule basename. `--update-submodules` leaves pinned modules untouched.

## Sync behavior

For each configured repository, `sync` fetches origin and classifies state before changing anything:

- **synced:** no local work and no remote-ahead commits.
- **remote ahead:** clean checkout is fast-forwarded to `origin/<default-branch>`.
- **local work:** uncommitted files, unpushed commits, or unpushed tags. On a TTY, Governor prints one line such as `spec-bbq: 2 changed file(s), 1 unpushed commit(s) -> commit, tag v0.8.2, push? [y/N]`. `y` stages changes, commits `chore: sync local changes` if needed, creates the next annotated semver tag, and pushes the branch plus tags. `n` skips the repo and continues. Non-interactive runs only report pending work.
- **diverged:** local commits and remote-ahead commits both exist. Governor prints `DIVERGED` and skips the repository without merging, committing, tagging, or pushing; the rest of the fleet still syncs.

Semver tag cadence uses Conventional Commits since the latest tag on the 0.x line: breaking (`!`/`BREAKING CHANGE`) or `feat` bumps the minor version (`v0.x.0`), other changes bump the patch version (`v0.x.y`); from 1.0 a breaking change bumps major and `feat` bumps minor.

## Testing

```bash
python3 -m unittest discover -s "$HOME/.agents/plugins/governor" -p "test_governor.py" -v
```

## License

MIT License — Copyright (c) 2026 Avery Freeman. See [`LICENSE`](LICENSE).
