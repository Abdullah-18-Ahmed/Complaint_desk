import os
from typing import Annotated
import operator

import psycopg
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    HumanInTheLoopMiddleware,
    ModelCallLimitMiddleware,
    after_agent,
)
from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, RemoveMessage, ToolMessage
from langgraph.graph import MessagesState
from pydantic import BaseModel

from context import DeskContext
from guardrails import guardrails
from prompts import billing_prompt, desk_prompt, fault_prompt
from tools import check_outage, issue_credit, open_ticket

BUSY_MESSAGE = "Our system is busy, please try again in a minute."
POLITE_MESSAGE = "Sorry, this is taking longer than expected. Please try again in a moment."

load_dotenv(override=True)


class DeskState(MessagesState):
    facts: Annotated[list[str], operator.add]


class DeskReply(BaseModel):
    message: str
    ticket_id: int | None = None
    is_new: bool = False
    outage_eta: str | None = None

MODEL = os.getenv("MODEL")
if not MODEL:
    raise SystemExit("MODEL is not set. Put the model string in .env and try again.")

SYSTEM_PROMPT = (
    "You are the Sukoon Fiber complaint desk assistant. "
    "You help customers with internet outages and billing complaints."
)

model = init_chat_model(MODEL, temperature=0, timeout=30, max_retries=2)


class SafeToolCalls(AgentMiddleware):
    def wrap_tool_call(self, request, handler):
        try:
            return handler(request)
        except psycopg.Error:
            return ToolMessage(
                content=BUSY_MESSAGE,
                tool_call_id=request.tool_call["id"],
                status="error",
            )

    async def awrap_tool_call(self, request, handler):
        try:
            return await handler(request)
        except psycopg.Error:
            return ToolMessage(
                content=BUSY_MESSAGE,
                tool_call_id=request.tool_call["id"],
                status="error",
            )


call_limit = ModelCallLimitMiddleware(run_limit=8, exit_behavior="end")


@after_agent
def calm_limit(state, runtime):
    last = state["messages"][-1]
    if isinstance(last, AIMessage) and "Model call limits exceeded" in last.text:
        return {"messages": [RemoveMessage(id=last.id), AIMessage(content=POLITE_MESSAGE)]}
    return None


safe_tool_calls = SafeToolCalls()

credit_gate = HumanInTheLoopMiddleware(
    interrupt_on={
        "issue_credit": {"allowed_decisions": ["approve", "reject"]},
    }
)

agent = create_agent(model=model, tools=[], system_prompt=SYSTEM_PROMPT)

fault_agent = create_agent(
    model=model,
    tools=[check_outage, open_ticket],
    middleware=[*guardrails, fault_prompt, call_limit, safe_tool_calls],
    state_schema=DeskState,
    context_schema=DeskContext,
)

billing_agent = create_agent(
    model=model,
    tools=[issue_credit],
    middleware=[*guardrails, billing_prompt, call_limit, safe_tool_calls, credit_gate],
    context_schema=DeskContext,
)
