from typing import Literal

from langchain_core.messages import AIMessage
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.types import Command
from pydantic import BaseModel

from agent import billing_agent, fault_agent, model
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


def triage(state: MessagesState, runtime) -> Command[Literal["fault", "billing", "status", "refuse"]]:
    decision = triage_model.invoke(
        [
            {"role": "system", "content": TRIAGE_PROMPT},
            {"role": "user", "content": state["messages"][-1].text},
        ]
    )
    return Command(goto=decision.route)


def status(state: MessagesState, runtime) -> dict:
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


def refuse(state: MessagesState, runtime) -> dict:
    return {"messages": [AIMessage(content=REFUSAL)]}


def build_graph(checkpointer=None):
    builder = StateGraph(MessagesState, context_schema=DeskContext)
    builder.add_node("triage", triage)
    builder.add_node("fault", fault_agent)
    builder.add_node("billing", billing_agent)
    builder.add_node("status", status)
    builder.add_node("refuse", refuse)
    builder.add_edge(START, "triage")
    return builder.compile(checkpointer=checkpointer)
