import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from langchain.agents import create_agent
from langchain.agents.middleware import before_model

from agent import model
from context import DeskContext
from guardrails import REFUSAL, cnic_guard, email_guard, refuse_off_topic


@before_model
def show_request(state, runtime):
    print("model sees:", state["messages"][-1].text)
    return None


agent = create_agent(
    model=model,
    tools=[],
    middleware=[refuse_off_topic, email_guard, cnic_guard, show_request],
    context_schema=DeskContext,
)

off_topic = agent.invoke(
    {"messages": [{"role": "user", "content": "Who will win the cricket match tonight?"}]},
    context=DeskContext(customer_id=1),
)
messages = off_topic["messages"]
print("off-topic reply:", messages[-1].text)
print("fixed refusal:", messages[-1].text == REFUSAL)
print("usage metadata present:", any(getattr(message, "usage_metadata", None) for message in messages))
print("messages:", [type(message).__name__ for message in messages])

with_pii = agent.invoke(
    {
        "messages": [
            {
                "role": "user",
                "content": (
                    "My email is ahmed@example.com and my CNIC is 42101-0000001-1. "
                    "My internet is down."
                ),
            }
        ]
    },
    context=DeskContext(customer_id=1),
)
print("reply after pii:", with_pii["messages"][-1].text[:160])
