# Specification 002: Documentation Site, PEP 257 Docstrings, Terminal Demo & GitHub Pages (`v0.5.0`)

## Overview

Establish complete, repeatable documentation, API reference generation, terminal demonstrations, architectural vocabulary, and GitHub Pages publishing for `plugin-governor` (`averyfreeman/plugin-governor`) while keeping `governor.py` strictly stdlib-only Python 3.11+ and preserving 100% existing runtime behavior.

## Functional Requirements

- **FR-1 (Tech Debt, `.gitignore`, Vocabulary & Blueprint):**
  - Normalize non-script tracked files (`LICENSE`, `README.md`, `governor.example.toml`, `.gitignore`, `assets/hero.png`) to `0644`.
  - Add `site/node_modules/`, `site/dist/`, and `site/.astro/` to `.gitignore`.
  - Provide concise domain glossary in `CONTEXT.md` and core component blueprint in `docs/blueprints/README.md`.
- **FR-2 (PEP 257 Google Docstrings & AST API Reference Generator):**
  - Add accurate, evidence-backed Google-style PEP 257 docstrings to all 61 public functions and classes in `governor.py`.
  - Pass `ruff check governor.py`, `pdoc --docformat google`, and the full `unittest` suite with zero regressions.
  - Provide zero-dependency stdlib generator `scripts/gen_api_docs.py` that inspects `governor.py` via `ast` and writes Markdown reference docs to `site/src/content/docs/reference/api.md`.
- **FR-3 (Deterministic Terminal Demo & STE80 README Polish):**
  - Record a deterministic, fixture-backed asciinema v2 `.cast` file (`site/public/demos/governor-demo.cast`) using an isolated temp directory with local fake fixture plugins (no personal paths, secrets, or live network calls) demonstrating `governor status`, `governor verify --skip-tests`, and `governor link`.
  - Render `site/public/demos/governor-demo.gif` using `agg --theme monokai --font-size 16` and write an accessible transcript page at `site/src/content/docs/guides/demo.md`.
  - Polish `README.md` with links to the live Starlight site and companion ecosystem plugins (`spec-bbq`, `spit-roast`, `task-runner`), running 3 STE80 passes verified with `ste_check.py`.
- **FR-4 (Astro Starlight Site & Contract Tests):**
  - Scaffold Astro Starlight site under `site/` (`astro: ^7.5.5`, `@astrojs/starlight: ^0.43.4`, `passthroughImageService()`, `site: 'https://averyfreeman.github.io'`, `base: process.env.DOCS_BASE ?? '/plugin-governor'`).
  - Include splash landing page (`index.mdx`) using `site/src/assets/hero.png`, guides (`getting-started`, `configuration`, `sync-and-submodules`, `cleanup`, `demo`), architecture (`blueprint`, `vocabulary`), and generated `reference/api.md`.
  - Commit `site/pnpm-lock.yaml` and enforce contract tests in `test_governor.py` covering `CONTEXT.md`, `docs/blueprints/README.md`, `site/astro.config.mjs`, `.github/workflows/pages.yml`, and 100% public docstring coverage on `governor.py`.
- **FR-5 (GitHub Pages Workflow, Merge & `v0.5.0` Release):**
  - Add least-privilege `.github/workflows/pages.yml` running `unittest`, `scripts/gen_api_docs.py`, frozen-lockfile `pnpm install`, `pnpm build`, and deploying `site/dist` to GitHub Pages.
  - Fast-forward merge `feat/docs-site-and-pages` into `main`, remove worktree and feature branch, re-run full verification gate on `main`, tag annotated `v0.5.0`, and push `main` with tags.
- **FR-6 (Pages Enablement, Repo Metadata & Issue Closure):**
  - Enable workflow-based GitHub Pages on `averyfreeman/plugin-governor`, configure homepage URL and 12 discovery topics, and close all 6 issues referencing the merged commit SHA, `v0.5.0`, and live docs URL.

## Acceptance Criteria

- `python3 -m unittest discover -s . -p 'test_*.py' -v` exits `0`.
- `ruff check governor.py` exits `0`.
- `pdoc --docformat google -o /tmp/governor-pdoc-check ./governor.py` parses cleanly.
- `pnpm --dir site build` exits `0`.
- `site/public/demos/governor-demo.cast` parses cleanly as asciinema v2 JSON lines and contains no personal paths or secrets.
- `v0.5.0` tag and GitHub Pages site (`https://averyfreeman.github.io/plugin-governor/`) are published and verified.
