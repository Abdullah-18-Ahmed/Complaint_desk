from dataclasses import dataclass


@dataclass
class DeskContext:
    customer_id: int
    channel: str = "chat"


def thread_id(context: DeskContext) -> str:
    return f"customer-{context.customer_id}-{context.channel}"
