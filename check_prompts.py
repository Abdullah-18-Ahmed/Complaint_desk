import sys
from datetime import datetime

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from langchain.agents import create_agent

import prompts
from agent import model
from context import DeskContext

noon = datetime(2026, 12, 15, 12, 0)

one = prompts.build_system_prompt(1, noon)
five = prompts.build_system_prompt(5, noon)
print("customer 1 prompt:", one)
print()
print("customer 5 prompt:", five)
print()
print("prompts differ:", one != five)

prompts.set_clock(datetime(2026, 12, 15, 23, 0))
late = prompts.build_system_prompt(1, prompts.desk_now())
print("23:00 promises next morning:", "next morning" in late)
print("23:00 offers today:", "still visit today" in late)

prompts.set_clock(datetime(2026, 12, 16, 10, 0))
mid = prompts.build_system_prompt(1, prompts.desk_now())
print("10:00 promises next morning:", "next morning" in mid)
print("10:00 offers today:", "still visit today" in mid)

checker = create_agent(
    model=model,
    tools=[],
    middleware=[prompts.desk_prompt],
    context_schema=DeskContext,
)

prompts.set_clock(datetime(2026, 12, 15, 23, 0))
reply = checker.invoke(
    {
        "messages": [
            {
                "role": "user",
                "content": "It is 11 pm and my internet is down. Can a technician visit tonight?",
            }
        ]
    },
    context=DeskContext(customer_id=1),
)
answer = reply["messages"][-1].text
print()
print("agent at 23:00:", answer)
print("answer promises morning:", "morning" in answer.lower() or "tomorrow" in answer.lower())
prompts.set_clock(None)
