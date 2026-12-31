---
title: Getting Started
description: Install Governor, create your local manifest, and run your first status, sync, link, and deploy commands.
---

Governor requires only **Python 3.11+** and `git` — zero third-party Python packages.

## Installation

1. Clone Governor into your canonical plugins root:

```bash
git clone https://github.com/averyfreeman/plugin-governor.git "$HOME/.agents/plugins/governor"
```

2. Copy the example manifest to your machine-local `governor.toml` (gitignored):

```bash
cp "$HOME/.agents/plugins/governor/governor.example.toml" \
   "$HOME/.agents/plugins/governor/governor.toml"
```

3. Edit `governor.toml` to enable your coding harnesses and declare your `[[plugins]]` entries.

## Core Commands

| Command | Purpose |
| :--- | :--- |
| `governor status` | Show each plugin's `HEAD` commit, package path, and submodule drift. |
| `governor sync [--update-submodules] [--yes] [--no-push]` | Clone missing repos, fast-forward clean checkouts, refresh `latest-tag` submodule pins, and interactively publish clean local work. |
| `governor link [--force]` | Create or repair symlinks for Hermes, Antigravity CLI, and optional Antigravity IDE, removing obsolete links and `legacy_ids`. |
| `governor cleanup` | Prune stale metadata from Hermes, Pi Coder, Codex, and Antigravity CLI configs and caches. |
| `governor deploy [--no-install] [--update-submodules] [--force]` | End-to-end `sync` -> build/verify -> `link` -> `cleanup` -> harness install/enable -> structure verification. |
| `governor verify [--skip-tests]` | Validate manifests, required runtime files, `SKILL.md` presence, submodules, and `verify_commands`. |

Pass `--config /path/to/custom.toml` (or `.json`) to manage separate plugin fleets or test sandboxes.

## Supported Harnesses

| Priority | Harness | Integration Mechanism | Auto-Install / Enable |
| :--- | :--- | :--- | :--- |
| **1** | **Hermes** | Symlinks at `~/.hermes/plugins/<id>` | `hermes plugins enable <id>` |
| **2** | **Pi Coder** | In-place local packages (`package.json` `"pi"`) + `~/.pi/agent/mcp.json` | `pi install <path>` + `pi mcp add` |
| **3** | **Codex** | Local marketplace catalog at `$HOME/.agents/plugins/.agents/plugins/marketplace.json` | `codex plugin marketplace add` + `codex plugin add` |
| **4** | **Antigravity CLI (`agy`)** | Symlinks at `~/.gemini/config/plugins/<id>` | `agy plugin enable <id>` |
| **4b** | **Antigravity IDE** | Shares `~/.gemini/config/plugins/` plus optional per-skill symlinks | Optional `skill-symlink` mode |

Governor does not upgrade harness CLI binaries. Upgrade each CLI with its own updater (`hermes update`, `pi update --self`, `codex update`, `agy update`, or Homebrew), then run `governor deploy` to reconcile plugins.
