# Governor Standardized Workflow Directives (`v0.4.1`) Tasks

> **For agentic workers:** Use `task-runner:run-tasks` to implement this plan task-by-task.

**Goal:** Standardize `plugin-governor` on the fleet-wide `AGENTS.md`, `.gitignore`, and `specs/` workflow with automated contract test verification.
**Spec:** [specs/001-standardized-workflow-directives/spec.md](./spec.md) (GitHub Issues `#1`–`#2`)

---

### Task 1: Add standardized `AGENTS.md`, `.gitignore` updates, and workflow spec

**Blocked by:** None (can start immediately)
**GitHub Issue:** #1

- [x] **Step 1: Add `AGENTS.md` with Core Architecture, Verification Gates, and 6-step release workflow**
- [x] **Step 2: Update `.gitignore` to ignore `.worktrees/`, `.task-runner/`, and `.tokensave/`**
- [x] **Step 3: Create `specs/001-standardized-workflow-directives/{spec.md,tasks.md}`**
- [x] **Step 4: Run `python3 -m unittest discover -s . -p 'test_*.py' -v` and commit atomically**

---

### Task 2: Add specification & `AGENTS.md` contract test to `test_governor.py`

**Blocked by:** Task 1
**GitHub Issue:** #2

- [x] **Step 1: Add contract test in `test_governor.py` verifying `AGENTS.md`, `.gitignore`, and `specs/001-standardized-workflow-directives/`**
- [x] **Step 2: Run `python3 -m unittest discover -s . -p 'test_*.py' -v` to confirm green**
- [x] **Step 3: Commit atomically referencing `#2`**
