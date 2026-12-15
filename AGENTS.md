# AGENTS.md — Complaint Desk

Rules for any AI coding agent (Claude Code, opencode, Copilot, etc.) working in this repository.
This file governs **how we work**. It contains no product requirements and no build steps.

---

## 1. Read first

Before touching anything, read, in order:

1. `spec.md` — what the product must do and how each requirement is proven.
2. `plan.md` — tech stack, dependencies, environment and technical plan.
3. `task.md` — the ordered build steps and their checkboxes.

`Project_ref.txt` is the original task sheet: raw reference, never edited. If the documents
disagree, `spec.md` wins for requirements, `task.md` wins for order, and this file wins for process.

---

## 2. The working style — one task at a time, always stop

This is the most important section. Do not batch tasks.

```
pick task -> do the task -> STOP -> report -> wait for approval -> commit -> mark [X] -> next task
```

### 2.1 One task per turn

- Work on exactly **one** task from `task.md` per turn.
- Never start the next task, and never "while I'm here" extra work, in the same turn.
- If a task is too big to finish cleanly, split it, report the split, and stop.

### 2.2 STOP after every task — mandatory

When the task's work is finished, **stop and do not continue**. End your turn with a review report
in exactly this shape:

```
TASK: <number and name>
STATUS: ready for review

WHAT I DID
- <file>: <what changed and why>
- <file>: <what changed and why>

DOES IT WORK
- <command run / check performed>: <actual output or result>
- <not verified>: <say so honestly, and why>

HOW YOU CAN CHECK
- <exact command or browser step for the human>

RISKS / NOTES
- <anything the human should know, or "none">

NEXT (only after you approve): <task number and name>
```

Rules for this report:

- Never claim something works unless you actually ran the check and saw it pass.
- If a test cannot be run (no DB, no API key), say `NOT VERIFIED` and explain — do not guess.
- Then **wait**. Do not commit, do not edit more files, do not start the next task.
- Approval words: "approved", "go", "continue", "next", "ok". Anything else — especially a
  question or a correction — means do not proceed; answer/fix instead.

### 2.3 Commit only after approval

After (and only after) the human approves:

1. Show what will be committed: `git status --short` and `git diff --stat`.
2. Stage only the files that belong to that task: `git add <file> <file>` (never `git add -A`
   blindly; never stage `.env`).
3. Mark the task `[X]` in `task.md` **in the same commit** (only if its acceptance check passed).
4. Commit with the step number as the first words:
   `git commit -m "step 5: read-only tools with safe SQL"`.
5. Push the commit to this project's own `origin` (standing instruction from the human).
6. Run `git log --oneline -3` and include the new hash in your short reply, then stop.

### 2.4 One commit per task, numbered

The `git log` is the progress report. One approved task = one commit. No empty commits, no "wip",
no squashed catch-up commits.

---

## 3. Hard constraints (non-negotiable)

| # | Rule |
|---|------|
| C1 | **No other repositories.** Do not clone, fetch, push to, or interact with any repo other than this project's own `origin`. No `git remote add` for third-party repos. |
| C2 | **Do not delete anything** in a repository created on GitHub for this project: no `git push --force`, no history rewrite, no `git reset --hard` on published commits, no branch/tag deletion, no `rm` of tracked files. If a revert is needed, use `git revert` and ask first. |
| C3 | **No unnecessary installs.** Only dependencies that a step genuinely requires (see `plan.md`). Any new dependency needs explicit approval with the reason. Never install global tools; use `uv add`. |
| C4 | **Stay inside this folder.** All files, scripts, SQL, tests and temp work live under the project root. Going outside is allowed only when the build genuinely requires it (e.g. the package cache), and must be mentioned in the report. |
| C5 | **No secrets in chat, code, logs or commits.** `.env` stays gitignored. Never `cat .env`, never echo `DATABASE_URL` or `OPENAI_API_KEY`. |
| C6 | **Do not run destructive SQL** (`drop`, `truncate`, `delete`) against `production`. Class work happens on the Neon `dev` branch only. Ask before any `delete`. |
| C7 | **Do not change the schema** (`schema.sql`) or the seed to make a test pass. The database rules are the point of the project. |
| C8 | **Explainability.** The human must be able to explain every line. Prefer clear code over clever code; add no comment-free magic. Comments only where the human asks for them. |
| C9 | **No scope creep.** No extra features, refactors, formatting sweeps or dependency upgrades unless a task asks for them. |

If a request conflicts with `spec.md`, `task.md` or these constraints, **stop and ask** — do not
improvise.

---

## 4. Operating conventions

- OS: Windows, shell: **PowerShell 5.1** (`;` to chain, no `&&`, no `cd` — use the workdir flag).
- Package manager: **uv**. Python: whatever `uv` pins in `pyproject.toml`.
- Run project commands with `uv run …`; never activate or install into a global interpreter.
- Keep every artifact inside the project root; the package cache is the only routine exception.
- Stack, dependencies, `.env` key names and file layout are defined in `plan.md` — do not restate
  them here and do not add to them without approval.

---

## 5. Per-task definition of done

A task is done only when **all** of these hold:

1. The task's own acceptance check from `spec.md` (its "Done when") was run and passed — or honestly
   reported as `NOT VERIFIED` with the reason.
2. The NFRs touched by the task (see `spec.md` §12) still hold.
3. The review report (Section 2.2) was delivered and the human approved.
4. The commit exists with the step number, and the task is marked `[X]` in `task.md`.

---

## 6. Git rules

```powershell
git status --short
git diff --stat
git add db.py check_db.py
git commit -m "step 1: connect to Neon"
git log --oneline -5
```

- Commit message format: `step <N>: <short lowercase description>`.
- One approved task = one commit. Never commit unapproved work.
- Never commit: `.env`, `__pycache__/`, `.venv/`, `.chainlit/`, logs, screenshots with real data.
- Ensure `.gitignore` contains `.env` before the first commit.
- Push only this project's own `origin`, after every approved task (standing instruction).
- No `force`, `revert`, tag or branch deletion unless the human explicitly asks first.

---

## 7. When something is unclear

- Re-read the relevant requirement in `spec.md`; the "Done when" line is the acceptance test.
- Prefer asking one precise question over making an assumption that touches the DB, secrets or git.
- If blocked (missing key, no DB, network), report the blocker in the STOP report and stop — do not
  invent a workaround that weakens a hard constraint.
