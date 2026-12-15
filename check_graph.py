import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from langchain_core.messages import AIMessage

from context import DeskContext
from graph import build_graph
from memory import open_checkpointer

CASES = [
    ("No internet since the morning.", "fault"),
    ("I was charged twice.", "billing"),
    ("Any update on my complaint?", "status"),
    ("Write my essay on climate change.", "refuse"),
]

with open_checkpointer(setup=False) as saver:
    app = build_graph(saver)
    print("=== mermaid ===")
    print(app.get_graph().draw_mermaid())

    for question, expected in CASES:
        config = {
            "configurable": {
                "thread_id": f"graph-{expected}-{int(time.time() * 1000)}"
            }
        }
        nodes = []
        interrupt = None
        last_answer = None
        stream = app.stream(
            {"messages": [{"role": "user", "content": question}]},
            config=config,
            context=DeskContext(customer_id=1),
            stream_mode="updates",
        )
        for chunk in stream:
            for node, update in chunk.items():
                if node == "__interrupt__":
                    interrupt = update
                    continue
                nodes.append(node)
                if isinstance(update, dict):
                    for message in update.get("messages", []):
                        if isinstance(message, AIMessage) and message.text:
                            last_answer = message.text

        print(f"message: {question}")
        print(f"  nodes: {nodes}")
        print(f"  expected: {expected}")
        print(f"  interrupt: {'yes' if interrupt else 'no'}")
        print(f"  answer: {last_answer}")

    billing = app.invoke(
        {
            "messages": [
                {
                    "role": "user",
                    "content": "Use issue_credit to issue a credit of 500 rupees on ticket 1003.",
                }
            ]
        },
        config={"configurable": {"thread_id": f"graph-pause-{int(time.time() * 1000)}"}},
        context=DeskContext(customer_id=7),
    )
    interrupts = billing.get("__interrupt__")
    print("billing pause:", bool(interrupts))
    if interrupts:
        print("  allowed:", interrupts[0].value["review_configs"][0]["allowed_decisions"])
