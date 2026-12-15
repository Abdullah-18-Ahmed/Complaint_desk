# AGENTS.md — Complaint Desk

Instructions for any AI coding agent (Claude Code, opencode, Copilot, etc.) working in this
repository. Read this file **fully** before touching anything. `Project_ref.txt` is the task sheet;
this file governs **how** we work on it.

---

## 1. What this project is

"Complaint Desk" — a chat assistant for Sukoon Fiber (fictional ISP). Built with LangChain,
LangGraph, Neon Postgres and Chainlit, in 15 steps. Theme:

> One fault, one ticket, and no money without a human.

Core rules that must never be broken:

- Every tool reads and writes the real database. No invented ticket numbers, statuses, ETAs or amounts.
- `one_open_ticket_per_category` is a **Postgres unique index**, not an `if` in Python.
- `customer_id` always comes from runtime context (`DeskContext`), never from a tool argument.
- Every SQL query is parameterized (`%s` with psycopg). No f-strings, `+` or `.format()` in SQL. Ever.
- Nothing is written to `credits` without human approval **and** the monthly-fee cap check.
- Secrets only in `.env` (gitignored). Never print or commit them.

---

## 2. The working style — one task at a time, always stop

This is the most important section. Do not batch tasks.

```
pick task -> do the task -> STOP -> report -> wait for approval -> commit -> mark [X] -> next task
```

### 2.1 One task per turn

- Work on exactly **one** task from the task board (Section 5) per turn.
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
3. Commit with the step number as the first words:
   `git commit -m "step 5: read-only tools with safe SQL"`
4. Run `git log --oneline -3` and include the new hash in your short reply.
5. Mark the task `[X]` in the task board **in the same commit** (see Section 5.1), then stop.

### 2.4 One commit per task, numbered

The `git log` is the progress report. One approved task = one commit. No empty commits, no
"wip", no squashed catch-up commits.

---

## 3. Hard constraints (non-negotiable)

| # | Rule |
|---|------|
| C1 | **No other repositories.** Do not clone, fetch, push to, or interact with any repo other than this project's own `origin`. No `git remote add` for third-party repos. |
| C2 | **Do not delete anything** in a repository created on GitHub for this project: no `git push --force`, no history rewrite, no `git reset --hard` on published commits, no branch/tag deletion, no `rm` of tracked files. If a revert is needed, use `git revert` and ask first. |
| C3 | **No unnecessary installs.** Only wheels that a step genuinely requires (see Section 4). Any new dependency needs explicit approval with the reason. Never install global tools; use `uv add`. |
| C4 | **Stay inside this folder.** All files, scripts, SQL, tests and temp work live under the project root. Going outside is allowed only when the build genuinely requires it (e.g. the package cache), and must be mentioned in the report. |
| C5 | **No secrets in chat, code, logs or commits.** `.env` stays gitignored. Never `cat .env`, never echo `DATABASE_URL` or `OPENAI_API_KEY`. |
| C6 | **Do not run destructive SQL** (`drop`, `truncate`, `delete`) against `production`. Class work happens on the Neon `dev` branch only. Ask before any `delete`. |
| C7 | **Do not change the schema** (`schema.sql`) or the seed to make a test pass. The database rules are the point of the project. |
| C8 | **Explainability.** The human must be able to explain every line. Prefer clear code over clever code; add no comment-free magic. Comments only where the human asks for them. |
| C9 | **No scope creep.** No extra features, refactors, formatting sweeps or dependency upgrades unless a task asks for them. |

If a request conflicts with the task sheet or these constraints, **stop and ask** — do not improvise.

---

## 4. Environment

- OS: Windows, shell: **PowerShell 5.1** (`;` to chain, no `&&`, no `cd` — use the workdir flag).
- Package manager: **uv**. Python: whatever `uv` pins in `pyproject.toml`.
- Stack: `langchain`, `langgraph`, `langchain[openai]`, `python-dotenv`,
  `psycopg[binary]`, `langgraph-checkpoint-postgres`, `chainlit`.
- `.env` keys: `DATABASE_URL`, `OPENAI_API_KEY`, `MODEL` (default `openai:gpt-5.4-mini`).
  A missing value must stop the app with **one clear sentence**, not a traceback.
- Neon: use the **direct** connection string (pooling off), keep everything after `?`.
  Work on the `dev` branch, never `production`.

Setup (one time, only if the project is not yet initialized):

```powershell
uv init complaint-desk; cd complaint-desk
uv add langchain langgraph "langchain[openai]" python-dotenv "psycopg[binary]" langgraph-checkpoint-postgres chainlit
git init
```

Useful commands:

```powershell
uv run python check_db.py
uv run python counts.py
uv run chainlit run app.py -w
git status --short; git diff --stat; git log --oneline -5
```

---

## 5. Task board

Work top to bottom. One task, one stop, one commit. Full details for each task are in
`Project_ref.txt` — including the exact "Done when" check, which is the acceptance test.

### Phase 1 — the database (0:00–0:25)

- [ ] **Step 1 — Connect to Neon.** `db.py` opens a psycopg connection from `DATABASE_URL`;
  `check_db.py` prints the server version and database name. Missing URL → one sentence, no traceback.
- [ ] **Step 2 — Create tables and load data.** Run `schema.sql` then `seed.sql`; `counts.py`
  prints 8 / 2 / 4 / 6 / 0 rows. Duplicate open ticket insert is rejected by the index.
- [ ] **Step 3 — A branch for class work.** Neon `dev` branch, `DATABASE_URL` points at it,
  delete ticket 1004 + its events on `dev` only; counts differ between `dev` and `production`.

### Phase 2 — the agent and its tools (0:25–1:00)

- [ ] **Step 4 — Model and empty agent.** Model string read from `MODEL` once at startup, low
  temperature, timeout, retries; `create_agent` with a short system prompt, no tools.
- [ ] **Step 5 — Read-only tools with safe SQL.** `check_outage(area)`, `get_ticket_status(ticket_id)`,
  both parameterized. Injection string finds nothing, tables intact.
- [ ] **Step 6 — Customer in runtime context.** `DeskContext(customer_id, channel)` passed on every
  run, read via `ToolRuntime`; ticket lookups scoped to the caller. No tool takes `customer_id`.
- [ ] **Step 7 — Dynamic prompt.** `@dynamic_prompt` with customer name, plan, area, active outage,
  field-visit hours (9am–9pm), injectable clock. Outside hours → "next morning", never "today".
- [ ] **Step 8 — Open a ticket, exactly once.** `open_ticket(category, summary)`: outage link, ticket
  + first event in one transaction, catch unique-violation and return the existing ticket.
  Typed `DeskReply` via `response_format`. Concurrent calls leave exactly one row.
- [ ] **Step 9 — Memory in Neon.** `PostgresSaver` on the same `DATABASE_URL`, `.setup()` once,
  one `thread_id` per customer conversation. Ticket number survives a restart.

### Phase 3 — safety and control (1:00–1:25)

- [ ] **Step 10 — Guardrails.** `before_agent` topic refusal (word list, zero model cost) and
  `PIIMiddleware` masking emails + CNIC `12345-1234567-1`. Proof: no `usage_metadata` on refusal.
- [ ] **Step 11 — No money without a human.** `issue_credit(ticket_id, amount)` capped at
  `monthly_fee`, writes `credits.approved_by`, gated by `HumanInTheLoopMiddleware`. Approve = 1 row,
  reject = 0 rows, over-cap refused even if approved.
- [ ] **Step 12 — Limits and failures.** `ModelCallLimitMiddleware` with a justified `run_limit`;
  `wrap_tool_call` turns DB errors into a calm `ToolMessage`. Broken query → calm sentence, app alive.

### Phase 4 — the graph and the browser (1:25–1:55)

- [ ] **Step 13 — Triage graph.** `StateGraph(MessagesState)` with `DeskContext`; `triage` routes via
  `Command(goto=...)` to `fault`, `billing`, `status` (plain Python, no LLM), `refuse`. Mermaid diagram
  + four messages hitting four different nodes.
- [ ] **Step 14 — Two checks at the same time.** Parallel `check_outage` + `check_tickets` nodes before
  `fault`, facts list with `operator.add` reducer, proven overlap via timing print.
- [ ] **Step 15 — Desk in a browser.** Chainlit app: phone-number lookup in plain Python, `customer_id`
  in the session, `AsyncPostgresSaver`, `astream`, `thread_id` from session id, LangSmith tracing on.

### Demo (1:55–2:00)

- [ ] Five demo messages behave as specified in `Project_ref.txt` (steps 1, 2, 3, 5 in the browser;
  4 in the terminal unless approval buttons were built).

### Cut list (only if behind, in this order)

Step 14 → Step 3 → Step 7. **Never cut Step 8 or Step 11.**

### 5.1 Marking a task done

- Change `- [ ]` to `- [X]` for that task only, after the human approves, in the same commit.
- Do not pre-tick, do not tick a task whose "Done when" check you have not shown passing.

---

## 6. Per-task definition of done

A task is done only when **all** of these hold:

1. The step's own **"Done when"** check from `Project_ref.txt` was run and passed (or honestly
   reported as NOT VERIFIED with the reason).
2. The non-functional requirements touched by the task still hold (Section 7).
3. The review report (Section 2.2) was delivered and the human approved.
4. The commit exists with the step number, and the task is marked `[X]`.

---

## 7. Non-functional requirements (apply to every task)

- **NFR-1 Secrets** — keys and `DATABASE_URL` only in `.env`, gitignored, never printed.
- **NFR-2 Safe SQL** — every query parameterized; no string-built SQL anywhere, including tests.
- **NFR-3 Truth** — all numbers/statuses/ETAs/amounts come from the DB on this run.
- **NFR-4 Ownership** — a customer reads/changes only their own tickets; scope from context.
- **NFR-5 Failure** — a tool returning bad input or a DB error returns a sentence; no tracebacks.
- **NFR-6 Privacy** — sample data only; CNIC and email masked before the model.
- **NFR-7 Progress** — one numbered commit per step.

---

## 8. Git rules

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
- No `push`, `force`, `revert`, tag or branch deletion unless the human explicitly asks first.

---

## 9. When something is unclear

- Re-read the relevant step in `Project_ref.txt`; the "Done when" line is the acceptance test.
- Prefer asking one precise question over making an assumption that touches the DB, secrets or git.
- If blocked (missing key, no DB, network), report the blocker in the STOP report and stop — do not
  invent a workaround that weakens a hard constraint.
