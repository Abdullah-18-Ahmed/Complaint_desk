import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain.chat_models import init_chat_model
from pydantic import BaseModel

load_dotenv(override=True)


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

credit_gate = HumanInTheLoopMiddleware(
    interrupt_on={
        "issue_credit": {"allowed_decisions": ["approve", "reject"]},
    }
)

agent = create_agent(model=model, tools=[], system_prompt=SYSTEM_PROMPT)
