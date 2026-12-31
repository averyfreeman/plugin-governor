---
title: Configuration Reference
description: Complete schema v2 reference for governor.toml and governor.json manifests.
---

Governor reads TOML (`.toml`, default) or JSON (`.json`) manifests with `schema_version = 2`. Keep `governor.toml` machine-local and gitignored; use `governor.example.toml` as your starting template.

## Top-Level Fields

```toml
schema_version = 2
plugins_root = "$HOME/.agents/plugins"
allowed_git_prefixes = ["https://github.com/"]
```

- `schema_version`: Must be `2`.
- `plugins_root`: Canonical parent directory containing all plugin clones. Every resolved checkout, package path, generated path, pin file, and command `cwd` must stay inside `plugins_root`.
- `allowed_git_prefixes`: Optional allowlist of repository URL prefixes. If set, any plugin `repository` outside the allowlist is rejected during `load_config`.

## Harness Tables (`[harnesses.<name>]`)

```toml
[harnesses.hermes]
enabled = true
plugins_dir = "$HOME/.hermes/plugins"
cli = "hermes"
mode = "symlink"
remove_obsolete_links = []
# Optional override if config.yaml is outside plugins_dir's parent:
# config_file = "$HOME/.hermes/config.yaml"

[harnesses.pi]
enabled = true
agent_dir = "$HOME/.pi/agent"
cli = "pi"
mode = "local-package"

[harnesses.codex]
enabled = true
codex_home = "$HOME/.codex"
cli = "codex"
mode = "marketplace"
marketplace_name = "local-governor"
marketplace_display_name = "Local Plugins (Governor)"
obsolete_marketplaces = []

[harnesses.antigravity_cli]
enabled = true
plugins_dir = "$HOME/.gemini/config/plugins"
cli = "agy"
mode = "symlink"
remove_obsolete_links = []

[harnesses.antigravity_ide]
enabled = false
skills_dir = "$HOME/.gemini/antigravity/skills"
mode = "skill-symlink"
```

## Plugin Entries (`[[plugins]]`)

```toml
[[plugins]]
id = "example-plugin"
display_name = "Example Plugin"
repository = "https://github.com/your-org/example-plugin.git"
directory = "example-plugin"
package_path = "."
category = "Developer Tools"
harnesses = ["hermes", "pi", "codex", "antigravity_cli"]
check_submodules = true
legacy_ids = ["old-plugin-id"]
submodule_pin_file = "upstream-pins.json"
runtime_commands = ["python3"]
required_files = ["plugin.json"]
generated_paths = ["dist"]
verify_commands = [
  { cwd = ".", argv = ["python3", "-m", "unittest", "-v"] },
  { cwd = ".", argv = ["uv", "run", "my-tool", "--version"], expect_stdout_regex = "^my-tool \\d+\\.\\d+\\.\\d+$" },
]

[plugins.submodule_policy]
"upstream/some-module" = "latest-tag"
```

### Validation Guardrails

- **No pinned refs:** Plugin entries cannot include `ref`, `branch`, `commit`, `tag`, or `sha`. Plugins always track their remote default branch.
- **Unique IDs & non-colliding `legacy_ids`:** Every plugin `id` must be unique, and no `legacy_ids` entry may match an active `id` or belong to two different plugins.
- **`manage_only = true`:** Participates in `status` and `sync` while skipping harness linking, CLI installation, and package/skills structure checks (ideal for Governor itself).
- **Isolated Python environments:** When `verify_commands` runs `uv` or `python*`, Governor strips inherited `VIRTUAL_ENV`, `PYTHONPATH`, and `PYTHONHOME` and sets `PYTHONNOUSERSITE=1` so an outer harness cannot shadow plugin dependencies.
