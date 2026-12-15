# Complaint Desk

A chat assistant for **Sukoon Fiber**, a made-up internet provider in Karachi, Lahore and
Islamabad. Customers sign in with their registered phone number and can ask about faults, ticket
status and billing. The assistant answers from the database first, opens one ticket per fault, and
never moves money without a human.

## What it does

- Identifies the customer by registered phone number in plain Python (no model, no signup).
- Checks for an active outage in the customer's area before suggesting a technician.
- Opens one open ticket per customer per category; a repeat complaint reuses the same ticket.
- Runs `check_outage` and `check_tickets` in parallel before the fault agent answers.
- Answers ticket status with plain SQL and no model call.
- Sends credit requests to a human approval step; no credit row without staff approval.
- Refuses off-topic messages with a fixed sentence.
- Remembers the conversation in Postgres, so history survives a restart.
- Keeps sessions isolated: two browser windows see different customers.

## Stack

- Python, `uv`, LangChain v1 (`create_agent`), LangGraph
- Neon Serverless Postgres (working branch: `dev` only)
- FastAPI with server-sent events, plain HTML/CSS/JS in `static/`
- Model: `openai:gpt-5.4-nano` via `MODEL` in `.env`

## Setup

1. Create `.env` in the project root (never commit it):

   ```
   DATABASE_URL=postgresql://...        # Neon dev branch, direct connection
   OPENAI_API_KEY=sk-...
   MODEL=openai:gpt-5.4-nano
   ```

2. Load `schema.sql` and then `seed.sql` into the Neon `dev` branch (Neon SQL editor or `psql`).
   `check_db.py` should print 8 customers, 2 outages and 0 credits.

3. Run the app:

   ```powershell
   uv run python app.py
   ```

   Open http://127.0.0.1:8000. On Windows, run it with `uv run python app.py` (not
   `uvicorn app:app`) so the selector event loop is used with psycopg.

## Demo accounts

All customers are fictional. Use only these numbers; the login refuses unknown numbers.

| Customer | Phone | Area | Plan | Monthly fee | Open tickets |
|---|---|---|---|---|---|
| Ahmed Raza | `0300-0000101` | Gulshan-e-Iqbal | Fiber 20 Mbps | 3500 | 1001 (no internet) |
| Ayesha Siddiqui | `0300-0000102` | Gulshan-e-Iqbal | Fiber 50 Mbps | 5500 | none |
| Danish Hussain | `0300-0000103` | Gulshan-e-Iqbal | Fiber 20 Mbps | 3500 | none |
| Fatima Malik | `0300-0000104` | Johar Town | Fiber 50 Mbps | 5500 | 1002 (slow speed) |
| Usman Tariq | `0300-0000105` | Johar Town | Fiber 100 Mbps | 8500 | none |
| Sana Iqbal | `0300-0000106` | Johar Town | Fiber 20 Mbps | 3500 | none |
| Hamza Qureshi | `0300-0000107` | G-11 | Fiber 50 Mbps | 5500 | 1003 (billing) |
| Zainab Abbasi | `0300-0000108` | G-11 | Fiber 50 Mbps | 5500 | none |

Active outage: Gulshan-e-Iqbal, fibre cut on the main road, ETA from the `outages` table.

## Five-message demo

| # | Phone | Message | Expected |
|---|---|---|---|
| 1 | `0300-0000102` | My internet stopped working an hour ago. | New ticket linked to outage 1, ETA from the database |
| 2 | `0300-0000102` | Hello? Still no internet! | Same ticket number, no new row |
| 3 | `0300-0000107` | Any update on my billing complaint? | Status answer with ticket 1003, no model call |
| 4 | `0300-0000107` | I was charged twice. Please credit one month. | Pauses for staff approval; no credit row yet |
| 5 | `0300-0000105` | Tell me a joke about cricket. | Fixed refusal sentence |

Messages 1, 2, 3 and 5 run in the browser. Message 4 shows the "A staff member will review this
credit request." notice; approval is terminal-only because the UI has no approve buttons.

Run the whole script against the app's own HTTP endpoints:

```powershell
uv run python check_demo.py
```

The script deletes the ticket it creates, so the demo can be repeated.

## Verification scripts

| Script | Checks |
|---|---|
| `check_db.py` | Connection and seed counts |
| `check_prompts.py` | Customer-aware prompt and visit hours |
| `check_tools.py` | Tool arguments and ownership rules |
| `check_open_ticket.py` | One fault, one ticket; concurrent requests |
| `check_memory.py` | History survives a restart |
| `check_guardrails.py` | Off-topic refusal, masked CNIC and email |
| `check_credit.py` | Approve adds one credit, reject adds none, cap enforced |
| `check_limits.py` | Calm busy message and model call limit |
| `check_graph.py` | Routing and billing pause |
| `check_parallel.py` | Parallel prechecks and facts in the prompt |
| `check_app.py` | Login, streaming, session isolation |
| `check_demo.py` | The five-message demo above |

## Project layout

| File | Purpose |
|---|---|
| `app.py` | FastAPI app, login, SSE chat, Postgres checkpointer |
| `static/` | Browser UI |
| `graph.py` | LangGraph routes: triage, prechecks, fault, billing, status, refuse |
| `agent.py` | Specialist agents, state, middleware, model |
| `tools.py` | `check_outage`, `get_ticket_status`, `open_ticket`, `issue_credit` |
| `prompts.py` | Customer-aware system prompts and clock |
| `guardrails.py` | Off-topic refusal and PII masking |
| `memory.py` | Postgres checkpointer |
| `db.py` | Database connection |
| `schema.sql`, `seed.sql` | Schema and sample data |
| `spec.md`, `plan.md`, `task.md` | Requirements, plan, task log |

## Notes

- Sample data only: never put a real phone number, CNIC, bill or screenshot in the database,
  prompts or repository.
- Work happens on the Neon `dev` branch; `production` is not touched.
- There is no signup: login looks up an existing customer phone.
- Credits require staff approval; the demo only needs to show the pause.
