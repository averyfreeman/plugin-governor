---
title: Terminal Demo & Transcript
description: Deterministic fixture-backed walkthrough of governor status, verify, and link with an accessible transcript.
---

This recording shows Governor running against a self-contained local fixture workspace with two repositories (`demo-toolkit` and a `manage_only` `governor` checkout) plus a pre-existing obsolete Hermes symlink (`legacy-toolkit`).

![Governor CLI terminal demo showing status, verify --skip-tests, and link](/plugin-governor/demos/governor-demo.gif)

- Download the raw asciinema v2 recording: [`governor-demo.cast`](/plugin-governor/demos/governor-demo.cast)
- Replay locally with `asciinema play governor-demo.cast`

## Accessible Text Transcript

### 1. Inspect checkout commits and package paths

```text
$ governor status
Governor plugins_root: ~/.agents/plugins
- demo-toolkit (Demo Toolkit): 4855ba6 [~/.agents/plugins/demo-toolkit]
- governor (Governor): ee40595 [~/.agents/plugins/governor]
```

Governor lists each configured repository, its short `HEAD` commit hash, its resolved package directory, and any submodule drift when `check_submodules = true`.

### 2. Validate plugin manifests and skills structure

```text
$ governor verify --skip-tests
Verified demo-toolkit (2 skill(s))
Verified governor (managed repository)
```

`governor verify --skip-tests` checks `plugin.json` metadata, confirms the plugin id matches the manifest, counts `SKILL.md` files under `./skills/`, and skips package structure verification for `manage_only = true` repositories.

### 3. Link enabled harnesses and prune legacy symlinks

```text
$ governor link
{
  "hermes": [
    "removed obsolete link legacy-toolkit",
    "demo-toolkit: created"
  ],
  "antigravity_cli": [
    "demo-toolkit: created"
  ]
}
```

`governor link` removes the obsolete `legacy-toolkit` symlink declared in `legacy_ids` and creates canonical symlinks to `~/.agents/plugins/demo-toolkit` for both Hermes and Antigravity CLI.
