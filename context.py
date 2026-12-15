from dataclasses import dataclass


@dataclass
class DeskContext:
    customer_id: int
    channel: str = "chat"
