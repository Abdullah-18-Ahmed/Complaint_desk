# task.md — Complaint Desk build order

**Purpose:** the ordered build steps. One checkbox per turn; requirements and acceptance checks are
in `spec.md` (the linked FR); stack, files and technical decisions are in `plan.md`.

Rules of use (see `AGENTS.md` for the full process):

- Do **one** step per turn, then stop and report.
- A step's acceptance check is its FR "Done when" in `spec.md` — show it passing.
- Commit only after approval, message `step <N>: <short lowercase description>`.
- Mark the step `[X]` **in the same commit**.
- Never tick a step whose check was not shown passing.

---

## Phase 1 — the database

- [X] **Step 1 — Connect to Neon** (FR-1)
  `db.py` (connection factory from `DATABASE_URL`), `check_db.py` (version + database name).
  *Done when:* version line prints; removing `DATABASE_URL` prints one sentence.

- [X] **Step 2 — Create the tables and load the data** (FR-2)
  Add `schema.sql` and `seed.sql` from the appendix; run both; `counts.py`.
  *Done when:* counts print 8 / 2 / 4 / 6 / 0, and the duplicate open ticket insert is rejected.

- [X] **Step 3 — A branch for class work** (FR-3)
  Create Neon `dev` branch with data, disable auto-delete, point `DATABASE_URL` at `dev`.
  *Done when:* 1004 + its events deleted on `dev`; `counts.py` shows 3 on `dev`, 4 on `production`.

---

## Phase 2 — the agent and its tools

- [X] **Step 4 — The model and an empty agent** (FR-4)
  `agent.py`: model from `MODEL`, low temperature, timeout, retries; `create_agent`, short prompt.
  *Done when:* "Who are you?" answers as the complaint desk; no model name in code.

- [X] **Step 5 — Read-only tools with safe SQL** (FR-5)
  `tools.py`: `check_outage(area)`, `get_ticket_status(ticket_id)`; parameterized only.
  *Done when:* ETA comes from the DB; injection string finds nothing; tables intact.

- [X] **Step 6 — The customer lives in runtime context** (FR-6)
  `context.py`: `DeskContext`; tools read it through `ToolRuntime`; ticket scoped to customer.
  *Done when:* no tool takes `customer_id`; customer 3 cannot read 1003; customer 7 can.

- [X] **Step 7 — A prompt that knows the customer and the hour** (FR-7)
  `prompts.py`: `@dynamic_prompt` with name, plan, area, active outage, visit hours, fakeable clock.
  *Done when:* customers 1 and 5 get different prompts; faked 11 pm promises next morning.

- [X] **Step 8 — Open a ticket, exactly once** (FR-8)
  `open_ticket(category, summary)`: outage link, ticket + event in one transaction, reuse on
  unique violation; typed `DeskReply`.
  *Done when:* customer 2 opens one ticket with the DB ETA; customer 1 gets 1001, `is_new=False`;
  concurrent calls leave one row.

- [X] **Step 9 — Memory that lives in Neon** (FR-9)
  `PostgresSaver` on the same DB, `.setup()` once, one `thread_id` per customer conversation.
  *Done when:* ticket number is recalled after a restart; `checkpoint*` tables visible.

---

## Phase 3 — safety and control

- [X] **Step 10 — Guardrails: stay on topic, hide personal data** (FR-10)
  `before_agent` refusal (word list, zero model cost); `PIIMiddleware` email redaction + CNIC
  detector.
  *Done when:* cricket question gets the fixed reply with no `usage_metadata`; CNIC/email reach
  the model masked (proven by a `before_model` print).

- [X] **Step 11 — No money without a human** (FR-11)
  `issue_credit(ticket_id, amount)`: own ticket, ≤ `monthly_fee`, `approved_by`;
  `HumanInTheLoopMiddleware`.
  *Done when:* approve adds exactly one row; reject adds none; over-cap refused even if approved.

- [X] **Step 12 — Limits and failures** (FR-12)
  `ModelCallLimitMiddleware` with a justified `run_limit`; `wrap_tool_call` returns a calm
  `ToolMessage` on DB errors.
  *Done when:* broken query → calm sentence, app alive, `ToolMessage` present; `run_limit=1` ends
  politely.

---

## Phase 4 — the graph and the browser

- [X] **Step 13 — The triage graph** (FR-13)
  `graph.py`: `StateGraph(MessagesState)` with `DeskContext`; `triage` → `Command(goto=…)`;
  `fault`, `billing`, `status`, `refuse`.
  *Done when:* Mermaid diagram prints; four messages reach four different nodes.

- [X] **Step 14 — Two checks at the same time** (FR-14)
  Parallel `check_outage` + `check_tickets` before `fault`; `facts` list with `operator.add`.
  *Done when:* timing print shows overlap; reply uses both facts; removing the reducer errors.

- [X] **Step 15 — The Desk in a browser** (FR-15)
  `app.py`: FastAPI + custom HTML/JS UI, phone lookup in plain Python, server session
  `customer_id`, `AsyncPostgresSaver`, SSE streaming via `astream`, `thread_id` from session,
  LangSmith tracing.
  *Done when:* two windows, two customers, no shared data; tokens stream; one conversation = one
  trace.

---

## Demo

- [X] **Final demo** (`spec.md` §13)
  Message 1 (0300-0000102): new ticket linked to the outage + DB ETA.
  Message 2 (same): same ticket, no new row.
  Message 3 (0300-0000107): `status` answers with ticket 1003.
  Message 4 (same): pauses for staff approval (terminal unless buttons were built).
  Message 5 (0300-0000105): fixed refusal.
  *Done when:* all five behave as specified; 1, 2, 3, 5 in the browser.

---

## Cut list (only if behind, in this order)

1. Step 14
2. Step 3
3. Step 7

**Never cut Step 8 or Step 11.**

---

## Marking convention

- Pending: `- [ ]`
- Done and approved: `- [X]`
- A step is marked only after its acceptance check passed and the human approved the commit.
