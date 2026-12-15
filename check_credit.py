import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from langchain.agents import create_agent
from langgraph.types import Command

from agent import credit_gate, model
from context import DeskContext
from db import get_connection
from memory import open_checkpointer
from tools import issue_credit

context = DeskContext(customer_id=7)


def credit_ids():
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("select id from credits order by id")
            return [row[0] for row in cursor.fetchall()]


def credit_rows(ids):
    if not ids:
        return []
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, ticket_id, amount, approved_by
                from credits where id = any(%s)
                order by id
                """,
                (ids,),
            )
            return cursor.fetchall()


def delete_credits(ids):
    if not ids:
        return
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("delete from credits where id = any(%s)", (ids,))


def start(agent, question, label):
    config = {"configurable": {"thread_id": f"credit-{label}-{int(time.time() * 1000)}"}}
    result = agent.invoke(
        {"messages": [{"role": "user", "content": question}]},
        context=context,
        config=config,
    )
    interrupts = result.get("__interrupt__")
    print(f"[{label}] interrupts:", len(interrupts) if interrupts else 0)
    if interrupts:
        print(f"[{label}] request:", interrupts[0].value)
    return config


def finish(agent, config, decision, label):
    result = agent.invoke(
        Command(resume={"decisions": [decision]}),
        context=context,
        config=config,
    )
    print(f"[{label}] answer:", result["messages"][-1].text)
    for message in result["messages"]:
        if type(message).__name__ == "ToolMessage":
            print(f"[{label}] tool message:", message.text)
    return result


before = credit_ids()
print("credits before:", before)

created = []
try:
    with open_checkpointer(setup=False) as saver:
        agent = create_agent(
            model=model,
            tools=[issue_credit],
            middleware=[credit_gate],
            context_schema=DeskContext,
            checkpointer=saver,
        )

        approve_config = start(
            agent,
            "Use the issue_credit tool to issue a credit of 1000 rupees on ticket 1003.",
            "approve",
        )
        finish(agent, approve_config, {"type": "approve"}, "approve")
        after_approve = credit_ids()
        created = [credit_id for credit_id in after_approve if credit_id not in before]
        print("credits after approve:", after_approve)
        print("approved rows:", credit_rows(created))

        reject_config = start(
            agent,
            "Use the issue_credit tool to issue a credit of 500 rupees on ticket 1003.",
            "reject",
        )
        finish(agent, reject_config, {"type": "reject", "message": "Not approved."}, "reject")
        print("credits after reject:", credit_ids())

        cap_config = start(
            agent,
            "Use the issue_credit tool to issue a credit of 6000 rupees on ticket 1003.",
            "cap",
        )
        finish(agent, cap_config, {"type": "approve"}, "cap")
        print("credits after over-cap:", credit_ids())
finally:
    delete_credits(created)
    print("cleaned up:", created)
    print("credits after cleanup:", credit_ids())
