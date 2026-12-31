---
title: Legacy State & Rename Cleanup
description: Conservatively prune renamed plugin ids and retired Codex marketplaces across all supported harnesses.
---

When you rename a plugin or retire a local Codex marketplace, declare the old names in `governor.toml`:

```toml
[harnesses.codex]
obsolete_marketplaces = ["old-marketplace"]

[[plugins]]
id = "new-plugin-id"
legacy_ids = ["old-plugin-id"]
```

Run `governor link` and `governor cleanup` (or `governor deploy`, which runs both in order).

## Per-Harness Cleanup Rules

- **Symlink harnesses (`hermes`, `antigravity_cli`):** `governor link` removes symlinks matching `remove_obsolete_links` and `legacy_ids`. Pass `--force` to also remove legacy non-symlink directories.
- **Hermes (`config.yaml`):** `cleanup_hermes_config` deletes matching entries from `plugins.enabled` and `plugins.disabled` lists while preserving comments, indentation, and unrelated sections.
- **Pi Coder (`settings.json`):** `cleanup_pi_metadata` rewrites legacy path components in per-package `skills` and `extensions` filter arrays, keeping any leading `+` or `-` prefix and applying a rewrite only when the new target path exists under the package root.
- **Antigravity CLI (`config.json`):** `cleanup_antigravity_metadata` deletes matching plugin keys from the top-level `plugins` object.
- **Codex (`config.toml`, caches, catalogs):** `cleanup_codex_metadata`:
  - Removes `[marketplaces.<obsolete>]` tables and plugin tables referencing a legacy id or obsolete marketplace, validating the resulting TOML with `tomllib.loads` before writing.
  - Deletes obsolete marketplace cache folders and legacy plugin cache folders under `~/.codex/plugins/cache/`.
  - Deletes `<source>/.agents/plugins/marketplace.json` only when its `"name"` field matches the retired marketplace.

All cleanup functions are idempotent and safely skip missing files or entries.
