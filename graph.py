import time
from typing import Literal

from langchain_core.messages import AIMessage
from langgraph.graph import START, StateGraph
from langgraph.types import Command
from pydantic import BaseModel

from agent import DeskState, billing_agent, fault_agent, model
from context import DeskContext
from db import get_connection
from guardrails import REFUSAL

TRIAGE_PROMPT = (
    "You route messages for the Sukoon Fiber complaint desk. "
    "Read the customer's latest message and pick exactly one route.\n"
    "- fault: internet not working, no internet, slow speed, disconnects, outages, "
    "technician visits.\n"
    "- billing: bills, charges, double charges, refunds, credits.\n"
    "- status: asking for an update or status of an existing complaint or ticket.\n"
    "- refuse: anything else, including essays, news, and general chat.\n"
    "Reply with only the route."
)


class Route(BaseModel):
    route: Literal["fault", "billing", "status", "refuse"]


triage_model = model.with_structured_output(Route)


def triage(
    state: DeskState, runtime
) -> Command[Literal["check_outage", "check_tickets", "billing", "status", "refuse"]]:
    decision = triage_model.invoke(
        [
            {"role": "system", "content": TRIAGE_PROMPT},
            {"role": "user", "content": state["messages"][-1].text},
        ]
    )
    if decision.route == "fault":
        return Command(goto=["check_outage", "check_tickets"])
    return Command(goto=decision.route)


def check_outage(state: DeskState, runtime) -> dict:
    start = time.monotonic()
    time.sleep(1)
    customer_id = runtime.context.customer_id
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("select area from customers where id = %s", (customer_id,))
            area = cursor.fetchone()[0]
            cursor.execute(
                """
                select note, eta
                from outages
                where status = 'active' and area = %s
                order by started_at desc
                limit 1
                """,
                (area,),
            )
            row = cursor.fetchone()

    if row is None:
        fact = f"No active outage in {area}."
    else:
        note, eta = row
        if eta is None:
            fact = f"Active outage in {area}: {note} No ETA yet."
        else:
            fact = f"Active outage in {area}: {note} Estimated fix: {eta.isoformat()}."
    end = time.monotonic()
    print(f"check_outage {start:.3f} -> {end:.3f} ({end - start:.2f}s)")
    return {"facts": [fact]}


def check_tickets(state: DeskState, runtime) -> dict:
    start = time.monotonic()
    time.sleep(1)
    customer_id = runtime.context.customer_id
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, category, status
                from tickets
                where customer_id = %s and status <> 'resolved'
                order by id
                """,
                (customer_id,),
            )
            rows = cursor.fetchall()

    if not rows:
        fact = "No open tickets."
    else:
        listed = "; ".join(f"{ticket_id} ({category}, {status})" for ticket_id, category, status in rows)
        fact = f"Open tickets: {listed}."
    end = time.monotonic()
    print(f"check_tickets {start:.3f} -> {end:.3f} ({end - start:.2f}s)")
    return {"facts": [fact]}


def status(state: DeskState, runtime) -> dict:
    customer_id = runtime.context.customer_id
    query = """
        select id, category, status, summary
        from tickets
        where customer_id = %s and status <> 'resolved'
        order by id
    """
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, (customer_id,))
            rows = cursor.fetchall()

    if not rows:
        return {
            "messages": [
                AIMessage(content="You have no open complaints on your account right now.")
            ]
        }

    lines = [
        f"- Ticket {ticket_id} ({category}) is {status}. {summary}"
        for ticket_id, category, status, summary in rows
    ]
    return {
        "messages": [
            AIMessage(
                content="Here are your open complaints:\n" + "\n".join(lines)
            )
        ]
    }


def refuse(state: DeskState, runtime) -> dict:
    return {"messages": [AIMessage(content=REFUSAL)]}


def build_graph(checkpointer=None):
    builder = StateGraph(DeskState, context_schema=DeskContext)
    builder.add_node("triage", triage)
    builder.add_node("check_outage", check_outage)
    builder.add_node("check_tickets", check_tickets)
    builder.add_node("fault", fault_agent)
    builder.add_node("billing", billing_agent)
    builder.add_node("status", status)
    builder.add_node("refuse", refuse)
    builder.add_edge(START, "triage")
    builder.add_edge("check_outage", "fault")
    builder.add_edge("check_tickets", "fault")
    return builder.compile(checkpointer=checkpointer)
