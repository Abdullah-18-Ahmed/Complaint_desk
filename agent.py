import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model

load_dotenv(override=True)

MODEL = os.getenv("MODEL")
if not MODEL:
    raise SystemExit("MODEL is not set. Put the model string in .env and try again.")

SYSTEM_PROMPT = (
    "You are the Sukoon Fiber complaint desk assistant. "
    "You help customers with internet outages and billing complaints."
)

model = init_chat_model(MODEL, temperature=0, timeout=30, max_retries=2)

agent = create_agent(model=model, tools=[], system_prompt=SYSTEM_PROMPT)
