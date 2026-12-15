import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from langchain_core.messages import AIMessage
from langgraph.graph import END, START, MessagesState, StateGraph

from context import DeskContext
from db import get_connection
from graph import build_graph, check_outage, check_tickets
from memory import open_checkpointer


def ticket_ids():
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("select id from tickets order by id")
            return [row[0] for row in cursor.fetchall()]


before = ticket_ids()
with open_checkpointer(setup=False) as saver:
    app = build_graph(saver)
    config = {"configurable": {"thread_id": f"parallel-{int(time.time() * 1000)}"}}
    started = time.monotonic()
    arrivals = {}
    answer = None
    for chunk in app.stream(
        {"messages": [{"role": "user", "content": "No internet since the morning."}]},
        config=config,
        context=DeskContext(customer_id=1),
        stream_mode="updates",
    ):
        for node, update in chunk.items():
            arrivals.setdefault(node, time.monotonic() - started)
            if isinstance(update, dict):
                for message in update.get("messages", []):
                    if isinstance(message, AIMessage) and message.text:
                        answer = message.text

    first_check = min(arrivals["check_outage"], arrivals["check_tickets"])
    second_check = max(arrivals["check_outage"], arrivals["check_tickets"])
    print("node arrivals (seconds):", {node: round(t, 2) for node, t in arrivals.items()})
    print(f"check gap: {second_check - first_check:.2f}s (overlap if well under 2s)")
    print("fault answer:", answer)
    print("answer has outage fact:", "09:38" in (answer or ""))
    print("answer has ticket fact:", "1001" in (answer or ""))

print("tickets before:", before)
print("tickets after:", ticket_ids())


class NoReducerState(MessagesState):
    facts: list


def outage_check(state: NoReducerState, runtime) -> dict:
    return check_outage(state, runtime)


def tickets_check(state: NoReducerState, runtime) -> dict:
    return check_tickets(state, runtime)


builder = StateGraph(NoReducerState, context_schema=DeskContext)
builder.add_node("check_outage", outage_check)
builder.add_node("check_tickets", tickets_check)
builder.add_edge(START, "check_outage")
builder.add_edge(START, "check_tickets")
builder.add_edge("check_outage", END)
builder.add_edge("check_tickets", END)
broken = builder.compile()

try:
    broken.invoke(
        {"messages": [{"role": "user", "content": "No internet since the morning."}]},
        context=DeskContext(customer_id=1),
    )
    print("without reducer: no error (unexpected)")
except Exception as error:
    print("without reducer error type:", type(error).__name__)
    print("without reducer error text:", str(error))
