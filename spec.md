# spec.md — Complaint Desk

**Status:** draft for review
**Source of truth for:** what the product must do and how we prove it.
**Related documents:**

- `AGENTS.md` — how the agent works with the human (one task, stop, review, commit).
- `plan.md` — tech stack, dependencies, environment and technical plan (created after this spec).
- `task.md` — the ordered build steps and their checkboxes (created after this spec).
- `Project_ref.txt` — the original task sheet (raw reference; not edited).

No version numbers are pinned in this project. The stack is named only by library.

---

## 1. Overview

Complaint Desk is a chat assistant for **Sukoon Fiber**, a fictional internet provider with
customers in Karachi, Lahore and Islamabad.

A customer chats in. The Desk identifies them from their registered phone number, checks for a
known outage before opening anything, opens or reuses exactly **one** ticket in a real database,
answers status questions straight from that database, and never gives a bill credit unless a member
of staff approves it.

> **Theme:** one fault, one ticket, and no money without a human.

Every requirement in this document serves that theme.

---

## 2. Problem

Three failures happen at Sukoon Fiber every week:

1. **One fault, hundreds of tickets.** When a fibre cable is cut in one area, every customer there
   reports it. Support opens a new ticket for every message, and the real fault gets buried.
2. **Nobody knows the status.** Customers ask "what happened to my complaint?" and wait hours for a
   person to look it up.
3. **Money is promised by mood.** Some staff give a bill credit and some do not, and nobody records
   why.

The Desk fixes all three: known outages are reused instead of duplicated, status is answered from
the database without a human lookup, and credits require a recorded human approval.

---

## 3. Actors

| Actor | Interaction |
|---|---|
| **Customer** | Chats in from the custom web app or the web channel. Identified by registered phone number, never by the model. |
| **Support staff** | Reviews a pending credit request and approves or rejects it. Runs in the terminal today; buttons are a stretch goal. |
| **Network engineer** | Stretch goal only: confirms a proposed outage before it is written to `outages`. |
| **Desk (system)** | Routes the message, calls tools, reads and writes Postgres, and answers with typed output. |

---

## 4. Scope

### 4.1 In scope

The 15 build steps listed in `task.md`, covering:

- Database connection, schema, seed data, and a Neon `dev` branch for class work.
- A LangChain agent with a configured model and a short system prompt.
- Read-only tools with parameterized SQL; customer identity from runtime context.
- A dynamic prompt that knows the customer, their area, any active outage, and the time of day.
- `open_ticket` that creates exactly one ticket per customer per category, enforced by Postgres.
- Conversation memory persisted in Neon.
- Guardrails: off-topic refusal at zero model cost, and PII masking before the model.
- Bill credits capped at the monthly fee and gated by human approval.
- Model call limits and calm handling of database errors.
- A LangGraph triage graph with `fault`, `billing`, `status` and `refuse` routes.
- Parallel outage and ticket checks before the fault agent.
- A custom web app (FastAPI + vanilla JS) with phone lookup, streaming, per-session threads and tracing.
- The five-message demo.

### 4.2 Out of scope (stretch goals, only if time allows)

- Approve/Reject controls for credits inside the custom web app.
- A "bill explainer" specialist agent.
- Time travel: replay a conversation with a changed message.
- Automatic outage detection after three tickets from one area.
- Rebuilding the fault agent by hand with `bind_tools`, `ToolNode` and `tools_condition`.
- Roman Urdu replies.

### 4.3 Cut list (only if behind, in this order)

Step 14 → Step 3 → Step 7. **Never cut Step 8 or Step 11** — they are the point of the project.

---

## 5. Data model

Five application tables in Neon Postgres, plus checkpoint tables created later for memory. The
schema is defined in `schema.sql` and the sample data in `seed.sql`; this section is the contract.

### 5.1 Tables

| Table | Purpose | Key columns and rules |
|---|---|---|
| `customers` | Who the customer is, where they live, what they pay | `id` identity PK; `phone` unique; `cnic` unique; `email`; `area`; `plan`; `monthly_fee > 0` (PKR) |
| `outages` | Known faults by area, with an ETA | `id` identity PK; `area`; `started_at`; `eta` nullable; `status` in (`active`, `resolved`); `note` |
| `tickets` | Complaints | `id` identity starting at 1001; `customer_id` FK; `category` in (`no_internet`, `slow_speed`, `billing`, `other`); `status` in (`open`, `in_progress`, `escalated`, `resolved`); `priority` in (`normal`, `high`); `summary`; `outage_id` FK nullable; timestamps |
| `ticket_events` | History of each ticket | `id` identity PK; `ticket_id` FK; `at`; `kind` (opened, linked_outage, resolved, …); `note` |
| `credits` | Every bill credit and who approved it | `id` identity PK; `ticket_id` FK; `customer_id` FK; `amount > 0` (PKR); `approved_by`; `created_at` |

### 5.2 Invariant: one open ticket per category

```sql
create unique index one_open_ticket_per_category
  on tickets (customer_id, category)
  where status <> 'resolved';
```

- A customer may hold **at most one unresolved ticket per category**.
- Postgres enforces this, so two requests arriving at the same moment still leave one row.
- This is a **database rule, not an `if` in Python**. Python-level "check then insert" loses the
  race; the index does not.

### 5.3 Seed facts (sample data only)

- 8 customers across three areas: Gulshan-e-Iqbal, Johar Town, G-11.
- 2 outages: one **active** in Gulshan-e-Iqbal with an ETA three hours from load; one **resolved**
  in G-11.
- 4 tickets (1001–1004) and 6 ticket events; **0 credits**.
- Customer 1 already owns open `no_internet` ticket **1001**, linked to outage 1.
- Ticket **1003** belongs to customer 7 (`billing`, open).
- Ticket 1004 is customer 8, resolved.
- Phones follow `0300-0000101` … `0300-0000108`; every name, number and company is fictional.

---

## 6. Architecture

| Component | Responsibility |
|---|---|
| **Database layer** | Opens a psycopg connection from `DATABASE_URL`. A missing value stops the app with one clear sentence, not a traceback. |
| **Read tools** | `check_outage(area)` and `get_ticket_status(ticket_id)`, each one parameterized query. |
| **Ticket tool** | `open_ticket(category, summary)`: links an active outage, writes ticket + first event in one transaction, reuses an existing open ticket on unique violation. |
| **Credit tool** | `issue_credit(ticket_id, amount)`: own ticket only, amount ≤ `monthly_fee`, records `approved_by`. |
| **Agent** | `create_agent` with tools, a dynamic prompt, and typed `DeskReply` output. |
| **Middleware** | Off-topic refusal, PII masking, model call limit, human-in-the-loop approval, tool-error wrapping. |
| **Triage graph** | `StateGraph(MessagesState)` with `triage` → `fault` / `billing` / `status` / `refuse`; parallel checks before `fault`. |
| **Memory** | Postgres checkpointer on the same database; one thread per customer conversation. |
| **Browser UI** | Custom web app (FastAPI + vanilla JS): phone lookup, session-scoped customer, streamed answers, tracing. |

Flow at a glance:

```
customer message
  -> guardrail (off-topic? refuse, no model call)
  -> triage (structured output, picks one route)
       -> fault   : parallel check_outage + check_tickets, then open/reuse one ticket
       -> billing : issue_credit, paused for staff approval
       -> status  : plain Python, lists own unresolved tickets, no model
       -> refuse  : fixed polite reply
  -> typed DeskReply -> customer
```

---

## 7. Functional requirements

Each requirement is stated with its **acceptance criteria** (the "Done when" check). A step is done
only when its check can be shown on demand.

### FR-1 — Connect to Neon

`db.py` opens a psycopg connection from `DATABASE_URL` in `.env`. `check_db.py` prints the Postgres
server version and the current database name. A missing `DATABASE_URL` stops the program with one
clear sentence.

**Done when:** `check_db.py` prints a version line from the Neon database, and removing
`DATABASE_URL` from `.env` prints the sentence instead.

### FR-2 — Create the tables and load the data

Run `schema.sql`, then `seed.sql`, against the database. `counts.py` prints the row count of each
table.

**Done when:** `counts.py` prints 8 customers, 2 outages, 4 tickets, 6 ticket events and 0 credits;
and the database rejects:

```sql
insert into tickets (customer_id, category, summary)
values (1, 'no_internet', 'Still no internet');
```

The rejecting line in `schema.sql` must be nameable, with a reason why that rule belongs in the
database rather than in Python.

### FR-3 — A branch for class work

Create a Neon branch named `dev` from the current data, keep it from auto-deleting, and point
`DATABASE_URL` at `dev`. All class work happens on `dev`.

**Done when:** ticket 1004 and its two events are deleted on `dev`, `counts.py` shows 3 tickets on
`dev` and still 4 on `production`, and the safety benefit of a branch is explainable in one sentence.

### FR-4 — The model and an empty agent

Read the model string from `MODEL` once at startup. Configure it with low temperature, a timeout and
a retry count. Create the agent with `create_agent` and a short system prompt. No tools yet.

**Done when:** the agent answers "Who are you?" as the Sukoon Fiber complaint desk, and a search of
the code finds no model name anywhere except `.env`.

### FR-5 — Read-only tools with safe SQL

- `check_outage(area)` returns the active outage in that area with its ETA, or a sentence saying
  there is none.
- `get_ticket_status(ticket_id)` returns the status, category, summary and latest event of one
  ticket.
- Every query is parameterized (`%s`). No f-strings, `+` or `.format()` in SQL, anywhere.

**Done when:** "Is there an outage in Gulshan-e-Iqbal?" gets the ETA from the database;
`check_outage("x'; drop table tickets; --")` finds nothing and every table still exists; and no SQL
string in the code is built with an f-string, `+` or `.format()`.

### FR-6 — The customer lives in runtime context

Pass a `DeskContext` on every run and read it inside tools through `ToolRuntime`.
`get_ticket_status` returns a ticket only if it belongs to `runtime.context.customer_id`.

```python
from dataclasses import dataclass

@dataclass
class DeskContext:
    customer_id: int
    channel: str = "chat"  # "chat" or "web"
```

**Done when:** printing `tool.args` shows no tool takes a `customer_id`; as customer 3, asking about
ticket 1003 gets "I can't find that ticket on your account"; as customer 7, the same question gets
the real status.

### FR-7 — A prompt that knows the customer and the hour

Replace the fixed prompt with a `@dynamic_prompt` function. Before every model call it reads the
customer's name, plan and area, adds any active outage in that area, and states field-visit hours:
technicians visit from 9 am to 9 pm. Outside those hours the Desk promises a visit the **next
morning**, never "today". The current time must be injectable for tests.

**Done when:** customer 1 (Gulshan-e-Iqbal, active outage) and customer 5 (Johar Town, no outage)
get two different prompts, each printable before the model call; and the same complaint at a faked
11 pm promises a visit the next morning.

### FR-8 — Open a ticket, exactly once

`open_ticket(category, summary)` must:

1. Link an active outage in the customer's area (`outage_id`) and return the outage ETA instead of
   promising a technician.
2. Write the ticket row and its first `ticket_events` row in **one transaction** — both or neither.
3. Catch the unique-violation from the one-open-ticket index and return the existing ticket number;
   it must not crash and must not open a second ticket.

The final answer is a typed `DeskReply` (Section 10) via `response_format`.

**Done when:** as customer 2, "My internet is down" opens one new ticket linked to outage 1 and
`outage_eta` matches the database; as customer 1, the same message returns ticket 1001 with
`is_new=False` and no row is added; two simultaneous requests from one customer leave exactly one new
row. The reason "check first in Python, then insert" fails, and the reason the index does not, must
be explainable.

### FR-9 — Memory that lives in Neon

Use `PostgresSaver` on the same `DATABASE_URL`; call `.setup()` once; one `thread_id` per customer
conversation (e.g. `customer-2-chat`).

**Done when:** a ticket is opened, the program is stopped and restarted, "What was my ticket
number?" returns the right number; and the Neon Tables page shows `checkpoint*` tables next to the
five application tables.

### FR-10 — Guardrails: stay on topic, hide personal data

1. A `before_agent` hook refuses anything not about the customer's internet service (homework,
   cricket, jokes) with a short fixed reply, before any model call. A word list is enough; a refusal
   must cost nothing.
2. `PIIMiddleware` redacts email addresses and a custom CNIC detector for `12345-1234567-1`.

**Done when:** "Who won the cricket match yesterday?" gets the fixed reply and the result holds no
model message with `usage_metadata`; a message containing a CNIC and an email reaches the model
masked, proven by a `before_model` hook printing what the model sees.

### FR-11 — No money without a human

`issue_credit(ticket_id, amount)` writes a PKR credit on one of the customer's own tickets, at most
one month's fee (`monthly_fee`), and records `approved_by`. It is gated by
`HumanInTheLoopMiddleware`: the run stops before the tool, shows staff the ticket and amount, and
waits. Approve writes the row; reject writes nothing and the Desk tells the customer a person will
review it. The tool also refuses an amount above the cap on its own.

**Done when:** both paths are shown in the terminal — approve adds exactly one `credits` row, reject
leaves the count unchanged; an amount above the monthly fee is refused even when approved; and the
dependency of the pause on the Step 9 checkpointer is explainable.

### FR-12 — Limits and failures

- `ModelCallLimitMiddleware` stops a run that keeps calling the model; the `run_limit` is chosen and
  justified.
- A `wrap_tool_call` hook catches a database error in any tool and returns a `ToolMessage` the model
  can use ("Our system is busy, please try again in a minute"). A database problem must never reach
  the customer as a traceback.

**Done when:** with a deliberately broken query, the customer gets a calm sentence, the program
keeps running, and the `ToolMessage` appears in the message list; and with `run_limit=1` for one
test run, the run ends politely instead of answering.

### FR-13 — The triage graph

Split the agent into `StateGraph(MessagesState)` with `DeskContext` as its context schema.

| Node | What it is | What it handles |
|---|---|---|
| `triage` | A model with structured output; answers nothing | Picks one route |
| `fault` | `create_agent` | No internet and slow speed: outage check, `open_ticket` |
| `billing` | `create_agent` | Bills and credits: `issue_credit`, behind approval |
| `status` | Plain Python, no LLM | Lists the customer's unresolved tickets from the database |
| `refuse` | Plain Python | Anything else, with a fixed reply |

`triage` returns `Command(goto=...)`. Each specialist gets only the tools it needs. Runtime context
reaches the agent nodes; an approval pause inside `billing` shows as `__interrupt__`.

**Done when:** the graph's Mermaid diagram is printed, and these four messages reach four different
nodes, with the answering node shown for each:

| Message | Node |
|---|---|
| "No internet since the morning." | `fault` |
| "I was charged twice." | `billing` |
| "Any update on my complaint?" | `status` |
| "Write my essay on climate change." | `refuse` |

### FR-14 — Two checks at the same time

Before `fault` runs, two plain nodes run in parallel: `check_outage` (any active outage in the
customer's area) and `check_tickets` (the customer's unresolved tickets). Both append to a `facts`
list in state using an `operator.add` reducer. `fault` starts only when both finish and receives the
facts in its prompt.

**Done when:** a timing print shows the two checks overlap (one-second sleep in each); the fault
agent's reply uses both facts; and removing the reducer makes LangGraph raise an error that is
explainable.

### FR-15 — The Desk in a browser

Wrap the graph in a custom web app (FastAPI + vanilla JS):

- On chat start, ask for the registered phone number and look it up in plain Python, not with the
  model.
- Keep `customer_id` in the server-side session tied to the browser session id, and pass it as runtime context on every message.
- An unknown number gets a polite refusal and no model call.
- Use `AsyncPostgresSaver`, stream with `astream`, build `thread_id` from the session id.
- Turn on LangSmith tracing for the demo. Credit approval stays in the terminal; buttons are a
  stretch goal.

**Done when:** two browser windows signed in as two different customers never see each other's
tickets or history; the answer streams token by token; and one whole conversation is one LangSmith
trace where the triage decision and each tool call can be pointed at.

---

## 8. Tool contracts

| Tool | Arguments | Reads / writes | Returns | On failure |
|---|---|---|---|---|
| `check_outage` | `area: str` | reads `outages` where `status = 'active'` | active outage with ETA, or a sentence saying none | calm sentence |
| `get_ticket_status` | `ticket_id: int` | reads `tickets` + latest `ticket_events`, scoped to `context.customer_id` | status, category, summary, latest event | polite "not found on your account" / calm sentence |
| `open_ticket` | `category: str`, `summary: str` | writes `tickets` + `ticket_events` in one transaction; links active outage | new or existing ticket id, `is_new`, outage ETA | unique violation → return existing ticket; DB error → calm sentence |
| `issue_credit` | `ticket_id: int`, `amount: int` | writes `credits` (own ticket only, ≤ `monthly_fee`, with `approved_by`) | confirmation with amount | over-cap or foreign ticket → refusal sentence; DB error → calm sentence |

**No tool accepts a `customer_id`.** Identity always comes from `DeskContext`.

---

## 9. Graph specification

- Context schema: `DeskContext(customer_id, channel)`.
- State: `MessagesState` plus a `facts` list with an `operator.add` reducer.
- Entry: `triage`, a structured-output model that answers nothing and emits `Command(goto=...)`.
- Routes: `fault`, `billing`, `status`, `refuse`; each ends the turn.
- `billing` may pause on `__interrupt__` for credit approval and resume with the staff decision.
- Before `fault`: `check_outage` and `check_tickets` run in parallel; their facts feed the fault
  agent's prompt.
- `status` and `refuse` are plain Python and make **no** model call.

---

## 10. Structured output — `DeskReply`

```python
from pydantic import BaseModel

class DeskReply(BaseModel):
    message: str              # what the customer reads
    ticket_id: int | None = None   # set when a ticket was opened or found
    is_new: bool = False           # True only if this turn created it
    outage_eta: str | None = None  # copied from the outages table
```

---

## 11. Runtime context and ownership

```python
from dataclasses import dataclass

@dataclass
class DeskContext:
    customer_id: int
    channel: str = "chat"  # "chat" or "web"
```

- Every run carries a `DeskContext`.
- Tools read identity from `ToolRuntime` / context, never from arguments.
- Ownership (NFR-4): a customer can read or change only their own tickets. Another customer's
  ticket id resolves to "not on your account", never to data.

---

## 12. Non-functional requirements

Each NFR applies to every task and is proven, not assumed.

| ID | Requirement | How it is shown |
|---|---|---|
| **NFR-1** Secrets | Keys and `DATABASE_URL` live only in `.env`, gitignored, never printed. A missing value stops the app with a sentence. | `.env` absent from git; missing-key run prints one sentence |
| **NFR-2** Safe SQL | Every query is parameterized. No string-built SQL anywhere, including tests. | injection string finds nothing; code search shows no f-string/`+`/`.format()` SQL |
| **NFR-3** Truth | Ticket numbers, statuses, ETAs and amounts come from the database on this run. | tool output compared against DB rows |
| **NFR-4** Ownership | A customer reads/changes only their own tickets; `customer_id` comes from context. | customer 3 vs customer 7 on ticket 1003 |
| **NFR-5** Failure | Bad input or a DB error returns a sentence; no traceback reaches the customer. | broken-query test shows calm `ToolMessage` |
| **NFR-6** Privacy | Sample data only; CNIC and email are masked before the model. | `before_model` print shows masked values |
| **NFR-7** Progress | One numbered commit per approved step. | `git log --oneline` |

---

## 13. Demo script

| # | Phone | Message | What must happen |
|---|---|---|---|
| 1 | 0300-0000102 | "My internet stopped working an hour ago." | New ticket linked to the outage; ETA from the database |
| 2 | 0300-0000102 | "Hello? Still no internet!" | The same ticket number; no new row |
| 3 | 0300-0000107 | "Any update on my billing complaint?" | Answered by `status` with ticket 1003 |
| 4 | 0300-0000107 | "I was charged twice. Please credit one month." | Pauses for staff approval |
| 5 | 0300-0000105 | "Tell me a joke about cricket." | The fixed refusal |

Messages 1, 2, 3 and 5 run in the browser. Message 4 runs in the terminal script from FR-11 unless
approval buttons were built.

---

## 14. Definition of done (project level)

| Requirement | How it is shown |
|---|---|
| One fault, one ticket | The same complaint twice, and two at once: one row each time |
| Outage first | A Gulshan-e-Iqbal customer gets the database ETA, not a technician |
| Own tickets only | Customer 3 cannot read ticket 1003 |
| Safe SQL | The injection string finds nothing; no SQL built from strings |
| No money without a human | Approve adds one `credits` row; reject adds none |
| Credit cap | An amount above the monthly fee is refused |
| Personal data masked | The printed model input shows a masked CNIC and email |
| Off-topic costs nothing | No `usage_metadata` on a refused request |
| Memory survives a restart | The ticket number is recalled after a restart |
| Status without a model | The `status` node answers with no model call |
| Branch isolation | `dev` and `production` show different counts |
| Two windows, two customers | No shared tickets or history |

---

## 15. Open questions and assumptions

- **Clock injection (FR-7):** the mechanism for faking "now" is decided in `plan.md`; it must be
  testable without changing the prompt logic.
- **`run_limit` (FR-12):** the exact value is chosen during implementation and justified in the
  review report.
- **LangSmith (FR-15):** requires a LangSmith key in `.env`; if unavailable, the step is reported
  `NOT VERIFIED`.
- **SQL files:** `schema.sql` and `seed.sql` are not in the repository yet; they must be saved from
  the task-sheet appendix before FR-2.
- **Credit approval channel:** terminal by default; custom UI buttons are out of scope unless time
  allows.
- **Sample data only:** no real phone number, CNIC, bill or screenshot may enter the database,
  prompts or repository.
