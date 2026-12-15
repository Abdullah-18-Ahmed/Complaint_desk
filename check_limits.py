import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
from langchain.tools import tool
from langchain_core.messages import ToolMessage

from agent import BUSY_MESSAGE, POLITE_MESSAGE, calm_limit, model, safe_tool_calls
from context import DeskContext
from db import get_connection
from tools import check_outage


@tool
def broken_lookup(ticket_id: int) -> str:
    """Look up a ticket in the broken test table."""
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("select id from broken_table_for_test")
    return "never"


broken_agent = create_agent(
    model=model,
    tools=[broken_lookup],
    middleware=[safe_tool_calls],
)

result = broken_agent.invoke(
    {
        "messages": [
            {
                "role": "user",
                "content": "Use broken_lookup for ticket 1001 and tell me what it returned.",
            }
        ]
    }
)
tool_messages = [message for message in result["messages"] if isinstance(message, ToolMessage)]
print("app alive after db error: True")
print("tool messages:", [(message.text, message.status) for message in tool_messages])
print("calm tool message present:", any(message.text == BUSY_MESSAGE for message in tool_messages))
print("answer:", result["messages"][-1].text)

limited_agent = create_agent(
    model=model,
    tools=[check_outage],
    middleware=[
        ModelCallLimitMiddleware(run_limit=1, exit_behavior="end"),
        calm_limit,
    ],
    context_schema=DeskContext,
)

limited = limited_agent.invoke(
    {
        "messages": [
            {
                "role": "user",
                "content": "Use check_outage for Gulshan-e-Iqbal and tell me the ETA.",
            }
        ]
    },
    context=DeskContext(customer_id=1),
)
print("run_limit=1 message types:", [type(message).__name__ for message in limited["messages"]])
print("run_limit=1 last message:", limited["messages"][-1].text)
print("run_limit=1 polite:", limited["messages"][-1].text == POLITE_MESSAGE)
print(
    "run_limit=1 no technical text:",
    all("Model call limits exceeded" not in message.text for message in limited["messages"]),
)
