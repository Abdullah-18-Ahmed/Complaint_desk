import re

from langchain.agents.middleware import AgentState, PIIMiddleware, before_agent
from langchain_core.messages import AIMessage

REFUSAL = (
    "I can only help with Sukoon Fiber internet, speed, billing and complaint "
    "questions. Please ask me about your connection or your ticket."
)

OFF_TOPIC_PATTERN = re.compile(
    r"\b(cricket|football|movie|songs?|recipe|politics)\b",
    re.IGNORECASE,
)


@before_agent(can_jump_to=["end"])
def refuse_off_topic(state: AgentState, runtime) -> dict | None:
    messages = state.get("messages") or []
    if not messages:
        return None
    if OFF_TOPIC_PATTERN.search(messages[-1].text):
        return {"messages": [AIMessage(content=REFUSAL)], "jump_to": "end"}
    return None


email_guard = PIIMiddleware("email", strategy="redact", apply_to_input=True)

cnic_guard = PIIMiddleware(
    "cnic",
    strategy="redact",
    detector=r"\d{5}-\d{7}-\d",
    apply_to_input=True,
)

guardrails = [refuse_off_topic, email_guard, cnic_guard]
