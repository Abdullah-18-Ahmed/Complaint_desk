import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from langchain.agents import create_agent

from agent import model
from context import DeskContext, thread_id
from db import get_connection
from memory import open_checkpointer
from prompts import desk_prompt
from tools import get_ticket_status

mode = sys.argv[1]
context = DeskContext(customer_id=1)
config = {"configurable": {"thread_id": thread_id(context)}}

with open_checkpointer(setup=(mode == "write")) as saver:
    agent = create_agent(
        model=model,
        tools=[get_ticket_status],
        middleware=[desk_prompt],
        context_schema=DeskContext,
        checkpointer=saver,
    )
    if mode == "write":
        question = "Look up ticket 1001 with the get_ticket_status tool and tell me its status."
    else:
        question = "Which ticket number did I ask about a moment ago? Reply with just the number."
    result = agent.invoke(
        {"messages": [{"role": "user", "content": question}]},
        context=context,
        config=config,
    )
    answer = result["messages"][-1].text
    print(f"{mode} answer:", answer)
    if mode == "read":
        print("recalled 1001:", "1001" in answer)

with get_connection() as connection:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            select table_name
            from information_schema.tables
            where table_schema = 'public' and table_name like 'checkpoint%'
            order by table_name
            """
        )
        names = [row[0] for row in cursor.fetchall()]
        print("checkpoint tables:", names)
        if {"checkpoints", "checkpoint_blobs", "checkpoint_writes"} <= set(names):
            cursor.execute(
                """
                select
                    (select count(*) from checkpoints),
                    (select count(*) from checkpoint_blobs),
                    (select count(*) from checkpoint_writes)
                """
            )
            print("rows (checkpoints, blobs, writes):", cursor.fetchone())
