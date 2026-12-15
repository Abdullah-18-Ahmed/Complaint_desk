# plan.md — Complaint Desk

**Purpose:** the technical plan — stack, dependencies, environment, file layout and the key
technical decisions for each phase. Requirements live in `spec.md`; the build order lives in
`task.md`. No version numbers are pinned.

---

## 1. Stack

| Library | Role in this project |
|---|---|
| **LangChain** | Agents (`create_agent`), tools, runtime context (`ToolRuntime`), middleware, structured output (`response_format`), dynamic prompts |
| **LangGraph** | Triage graph (`StateGraph`), handoffs with `Command`, parallel nodes, reducers, interrupts |
| **langgraph-checkpoint-postgres** | `PostgresSaver` / `AsyncPostgresSaver` conversation memory |
| **Neon Postgres** (serverless) | All application tables plus checkpoint tables |
| **psycopg** (binary) | Postgres driver, parameterized queries |
| **python-dotenv** | Loads `.env` |
| **pydantic** | `DeskReply` output schema (ships with LangChain; verify import, do not add separately) |
| **langchain-openai** | Chat model, selected by the `MODEL` string |
| **FastAPI + uvicorn** | Custom browser chat UI, session, SSE streaming (vanilla JS, no build step) |

No other dependency may be added without explicit approval (see `AGENTS.md` C3).

---

## 2. Dependencies and setup

```powershell
uv add langchain langgraph "langchain[openai]" python-dotenv "psycopg[binary]" langgraph-checkpoint-postgres fastapi uvicorn
```

- Run through `uv run …`; never install globally.
- `pydantic` is transitive; confirm `from pydantic import BaseModel` works before declaring a need.
- No test framework is added: verification scripts are plain `uv run python <file>.py`.

---

## 3. Environment

- OS: Windows, shell: PowerShell 5.1.
- `.env` lives at the project root, is gitignored, and is never printed or committed.

| Key | Purpose |
|---|---|
| `DATABASE_URL` | Neon **direct** connection string, including everything after `?` |
| `OPENAI_API_KEY` | Model access |
| `MODEL` | The only place a model name appears (e.g. a provider-qualified model string) |
| `LANGSMITH_API_KEY` | LangSmith tracing for the demo (Step 15) |
| `LANGSMITH_TRACING` | Enables tracing (Step 15) |

Rules:

- A missing required value stops the app with one clear sentence, not a traceback.
- `MODEL` is read once at startup.

### Neon

- The project default branch is `production`; leave it untouched.
- Create a branch `dev` **with the current data**, disable "automatically delete branch after",
  and point `DATABASE_URL` at `dev`. All class work happens on `dev`.
- Use the **direct** connection (pooling off): checkpoint setup changes tables, which Neon
  documents for direct connections.

---

## 4. Planned file layout

Files are created only when their step needs them — no premature scaffolding (C9).

| File | Introduced at | Responsibility |
|---|---|---|
| `schema.sql` | before Step 2 | Five tables, checks, `one_open_ticket_per_category` (from the appendix) |
| `seed.sql` | before Step 2 | Sample data only (from the appendix) |
| `db.py` | Step 1 | Loads `.env`, exposes one connection factory, fails with a sentence if `DATABASE_URL` is missing |
| `check_db.py` | Step 1 | Prints server version and current database name |
| `counts.py` | Step 2 | Prints row counts per table |
| `context.py` | Step 6 | `DeskContext` dataclass |
| `tools.py` | Steps 5, 8, 11 | `check_outage`, `get_ticket_status`, `open_ticket`, `issue_credit` |
| `prompts.py` | Step 7 | `@dynamic_prompt` and the injectable clock |
| `agent.py` | Step 4 | Model configuration, agent creation, middleware composition, `DeskReply` |
| `graph.py` | Step 13 | Triage graph, routing, parallel prechecks |
| `app.py` | Step 15 | FastAPI app, session, SSE streaming, tracing |
| `static/` | Step 15 | `index.html`, `styles.css`, `app.js`: custom chat interface, no build step |
| `test_*.py` | per step | Verification scripts (injection, ownership, concurrency, memory, guardrail, credit, limits, graph, parallel) |

---

## 5. Technical plan by phase

### Phase 1 — database

- `db.py`: load `.env` once; a single `get_conn()` using `psycopg.connect(DATABASE_URL)`; if the
  value is missing, `SystemExit` with one sentence.
- `check_db.py`: two scalar queries — `select version()` and `select current_database()`.
- Apply `schema.sql` then `seed.sql` through a small runner that executes each file's text (static
  DDL/seed, not user input), or paste them in the Neon SQL Editor.
- `counts.py`: one `count(*)` per table, printed as a labelled list; expected 8 / 2 / 4 / 6 / 0.
- Branch work (Step 3) is console-driven; the only code change is pointing `DATABASE_URL` at `dev`.

### Phase 2 — agent and tools

- **Model:** `MODEL` read once; low temperature (0), a timeout (~30 s) and a retry count (~2).
  No model name anywhere in code.
- **Tools:** one parameterized query each (`%s`); `get_ticket_status` fetches the latest
  `ticket_events` row for the ticket with a subquery/order-by, scoped by `context.customer_id`.
- **Context:** `DeskContext(customer_id, channel)`; every invocation passes it; tools read it from
  `ToolRuntime`, never from arguments.
- **Dynamic prompt:** `prompts.py` reads the customer row (name, plan, area), any active outage in
  the area, and the local hour; before 9 am or at/after 9 pm the wording promises "tomorrow
  morning". Time comes from one patchable function so tests can fake it.
- **`open_ticket`:** explicit transaction — find active outage, insert `tickets`, insert first
  `ticket_events`, commit. On `UniqueViolation`, roll back and return the existing ticket id
  (same category). No second row, no crash.
- **Typed output:** `DeskReply` via `response_format`; `ticket_id`, `is_new`, `outage_eta` come from
  tool results, not the model's memory.
- **Memory:** `PostgresSaver` on the same `DATABASE_URL`; `.setup()` once; `thread_id` =
  `customer-<id>-<channel>`.

### Phase 3 — safety and control

- **Guardrail:** `before_agent` word-list check; off-topic returns a fixed reply with no model call.
- **PII:** `PIIMiddleware` redacts emails; a custom detector matches `12345-1234567-1` (CNIC).
- **Credits:** `issue_credit` verifies ticket ownership, caps at `monthly_fee`, writes
  `approved_by` (staff identity from the approval flow); gated by `HumanInTheLoopMiddleware`.
- **Limits:** `ModelCallLimitMiddleware` with a `run_limit` chosen in Step 12 and justified in the
  review report.
- **Tool errors:** `wrap_tool_call` catches database exceptions and returns a calm `ToolMessage`
  the model can use; no traceback reaches the customer.
- **Order:** guardrail first (can refuse before the model), then PII masking, then limits, then
  human approval around the credit tool, with error wrapping around tool execution. Exact
  composition is validated at Steps 10–12.

### Phase 4 — graph and browser

- **Graph:** `StateGraph(MessagesState, context_schema=DeskContext)`; state adds
  `facts: Annotated[list, operator.add]`. `triage` uses structured output and returns
  `Command(goto=…)`; `fault` and `billing` are agents with only their tools; `status` and `refuse`
  are plain functions and make no model call.
- **Parallel:** `check_outage` and `check_tickets` are plain nodes joined before `fault`; both
  append to `facts`.
- **Interrupt:** an approval pause in `billing` surfaces as `__interrupt__` and resumes with the
  staff decision.
- **Web app:** `GET /` serves the custom page; `POST /api/login` looks the phone up with a
  parameterized query, stores `customer_id` in a server-side session; unknown → polite refusal,
  no model call. `POST /api/chat` builds context, streams tokens as SSE with `astream`, uses
  `AsyncPostgresSaver`, and derives `thread_id` from the session id. Tracing is enabled by the
  LangSmith environment keys. On Windows, launch with `uv run python app.py`, which selects the
  event loop that psycopg's async mode needs.

---

## 6. Verification strategy

No test framework; scripts prove each step's acceptance check from `spec.md`:

| Script | Proves |
|---|---|
| `check_db.py` | FR-1 (version line; missing URL sentence) |
| `counts.py` | FR-2, FR-3 (row counts; `dev` vs `production`) |
| `test_injection.py` | FR-5 (injection string finds nothing; tables intact) |
| `test_ownership.py` | FR-6, NFR-4 (customer 3 vs 7 on ticket 1003) |
| `test_open_ticket.py` | FR-8 (new/reuse; one row for concurrent calls) |
| `test_memory.py` | FR-9 (restart, then recall the ticket) |
| `test_guardrail.py` | FR-10 (fixed reply, no `usage_metadata`, masked input) |
| `test_credit.py` | FR-11 (approve = 1 row, reject = 0, over-cap refused) |
| `test_limits.py` | FR-12 (broken query calm; `run_limit=1` ends politely) |
| `test_graph.py` | FR-13 (Mermaid; four messages, four nodes) |
| `test_parallel.py` | FR-14 (timing overlap; reducer error) |
| `app.py` (manual) | FR-15 (two windows, streaming, trace) |

---

## 7. Decisions and risks

- **No new dependencies.** pydantic is transitive; plain scripts instead of pytest; no formatter
  sweeps.
- **Clock injection without a library:** a module-level `now()` in `prompts.py` that tests replace.
- **SQL files are static, not user input:** they are executed as scripts; every query that carries
  a value is parameterized (NFR-2).
- **Unique violation handling** requires rollback before the follow-up lookup; documented in the
  step report, explained line by line.
- **`run_limit` and timeout values** are starting points; the final values and reasons go in the
  Step 12 report.
- **Blockers to expect:** missing `schema.sql` / `seed.sql` (create from the appendix first),
  missing LangSmith key (report `NOT VERIFIED`), no `dev` branch (Step 3).

---

## 8. Command cheat sheet

```powershell
uv run python check_db.py
uv run python counts.py
uv run python test_open_ticket.py
uv run python app.py
git status --short; git diff --stat; git log --oneline -5
```
