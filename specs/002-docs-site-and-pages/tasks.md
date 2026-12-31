# Governor Documentation Site, Docstrings, Demo & GitHub Pages (`v0.5.0`) Tasks

> **For agentic workers:** Execute task-by-task via `task_queue.py` inside `.worktrees/feat-docs-site-and-pages`.

**Goal:** Deliver normalized repo hygiene, vocabulary/blueprint docs, 100% PEP 257 Google docstrings + AST API generator, deterministic `.cast`/`.gif` demo + STE80 README, Astro Starlight site + contract tests, GitHub Pages CI/CD, and `v0.5.0` release.
**Spec:** [specs/002-docs-site-and-pages/spec.md](./spec.md) (GitHub Issues `#3`–`#8`)

---

### Task 1: Normalize file modes, `.gitignore`, `CONTEXT.md`, and core blueprint

**Blocked by:** None
**GitHub Issue:** #3

- [ ] Normalize the 5 non-script files (`LICENSE`, `README.md`, `governor.example.toml`, `.gitignore`, `assets/hero.png`) to `0644`
- [ ] Add `site/node_modules/`, `site/dist/`, and `site/.astro/` to `.gitignore`
- [ ] Add concise `CONTEXT.md` vocabulary glossary and `docs/blueprints/README.md` core component blueprint
- [ ] Verify with `python3 -m unittest discover -s . -p 'test_*.py' -v` and commit atomically

---

### Task 2: Add PEP 257 Google docstrings to `governor.py` and `scripts/gen_api_docs.py`

**Blocked by:** Task 1
**GitHub Issue:** #4

- [ ] Add accurate, evidence-backed Google-style PEP 257 docstrings to all 61 public functions and classes in `governor.py` while preserving behavior 100%
- [ ] Resolve `ruff check governor.py` warnings without changing runtime behavior
- [ ] Create zero-dep stdlib generator `scripts/gen_api_docs.py` emitting `site/src/content/docs/reference/api.md`
- [ ] Verify with `ruff check governor.py`, `pdoc --docformat google`, and `python3 -m unittest discover -s . -p 'test_*.py' -v`, then commit atomically

---

### Task 3: Record deterministic `.cast` + `agg` terminal demo and polish `README.md` with 3 STE80 passes

**Blocked by:** Task 2
**GitHub Issue:** #5

- [ ] Record deterministic, fixture-backed asciinema v2 `.cast` demo (`governor status`, `governor verify --skip-tests`, `governor link`) in an isolated temp workspace with zero personal paths, secrets, or network calls -> `site/public/demos/governor-demo.cast`
- [ ] Render `site/public/demos/governor-demo.gif` using `agg --theme monokai --font-size 16`
- [ ] Validate `.cast` JSON lines and sanitize check, and write accessible transcript page `site/src/content/docs/guides/demo.md`
- [ ] Polish `README.md` with live site + ecosystem companion links and 3 STE80 passes checked with `ste_check.py`, then commit atomically

---

### Task 4: Scaffold Astro Starlight site under `site/` and add contract tests

**Blocked by:** Task 3
**GitHub Issue:** #6

- [ ] Scaffold `site/` (`package.json`, `tsconfig.json`, `src/content.config.ts`, `astro.config.mjs`, `src/assets/hero.png`, splash `index.mdx`, guides, architecture pages, generated `reference/api.md`)
- [ ] Run `python3 scripts/gen_api_docs.py`, `pnpm --dir site install`, and `pnpm --dir site build`
- [ ] Add contract test in `test_governor.py` checking `CONTEXT.md`, `docs/blueprints/README.md`, `site/astro.config.mjs`, `.github/workflows/pages.yml`, and docstring coverage on `governor.py`
- [ ] Commit atomically with `site/pnpm-lock.yaml`

---

### Task 5: Add GitHub Pages workflow, run full gate, merge to `main`, and tag `v0.5.0`

**Blocked by:** Task 4
**GitHub Issue:** #7

- [ ] Add least-privilege `.github/workflows/pages.yml`
- [ ] Run full gate: `python3 -m unittest discover -s . -p 'test_*.py' -v && ruff check governor.py && pnpm --dir site build`
- [ ] Commit atomically, fast-forward merge `feat/docs-site-and-pages` into `main`, remove worktree and branch, normalize main working-tree file modes (`0644`), re-run full gate on `main`, create annotated tag `v0.5.0`, and `git push origin main --tags`

---

### Task 6: Enable GitHub Pages, configure repo metadata & topics, and close issues

**Blocked by:** Task 5
**GitHub Issue:** #8

- [ ] Enable GitHub Pages (`build_type=workflow`) and trigger/verify `pages.yml`
- [ ] Update repository homepage (`https://averyfreeman.github.io/plugin-governor/`) and add 12 discovery topics
- [ ] Close GitHub Issues `#3`–`#8` citing commit SHA, `v0.5.0`, and live docs URL
