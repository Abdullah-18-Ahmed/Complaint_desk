import threading
from concurrent.futures import ThreadPoolExecutor

from langchain.tools import ToolRuntime

from context import DeskContext
from db import get_connection
from tools import open_ticket


def runtime_for(customer_id: int) -> ToolRuntime[DeskContext]:
    return ToolRuntime(
        state={},
        context=DeskContext(customer_id=customer_id),
        config={},
        stream_writer=lambda update: None,
        tool_call_id=None,
        store=None,
    )


def ticket_count() -> int:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("select count(*) from tickets")
            return cursor.fetchone()[0]


def open_ticket_ids(customer_id: int) -> list[int]:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id from tickets
                where customer_id = %s and status <> 'resolved'
                """,
                (customer_id,),
            )
            return [row[0] for row in cursor.fetchall()]


def outage_for_area(area: str):
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select id, eta from outages
                where status = 'active' and area = %s
                order by started_at desc
                limit 1
                """,
                (area,),
            )
            return cursor.fetchone()


def linked_outage(ticket_id: int):
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "select outage_id from tickets where id = %s",
                (ticket_id,),
            )
            return cursor.fetchone()[0]


def delete_ticket(ticket_id: int) -> None:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "delete from ticket_events where ticket_id = %s",
                (ticket_id,),
            )
            cursor.execute(
                "delete from tickets where id = %s",
                (ticket_id,),
            )


assert open_ticket_ids(2) == [], "customer 2 already has an open ticket"
assert open_ticket_ids(6) == [], "customer 6 already has an open ticket"

created: list[int] = []
try:
    before = ticket_count()
    print("tickets before:", before)

    outage_id, eta = outage_for_area("Gulshan-e-Iqbal")
    print("active outage:", outage_id, eta.isoformat())

    second = open_ticket.invoke(
        {
            "category": "no_internet",
            "summary": "My internet is down.",
            "runtime": runtime_for(2),
        }
    )
    print("customer 2:", second)
    print("eta matches db:", second["outage_eta"] == eta.isoformat())
    print("linked outage:", linked_outage(second["ticket_id"]))
    if second["is_new"]:
        created.append(second["ticket_id"])

    first = open_ticket.invoke(
        {
            "category": "no_internet",
            "summary": "My internet is down.",
            "runtime": runtime_for(1),
        }
    )
    print("customer 1:", first)
    print("rows after customer 1:", ticket_count())

    barrier = threading.Barrier(2)

    def race():
        barrier.wait()
        return open_ticket.invoke(
            {
                "category": "no_internet",
                "summary": "Concurrent request.",
                "runtime": runtime_for(6),
            }
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: race(), range(2)))

    print("concurrent results:", results)
    print("new count:", sum(1 for result in results if result["is_new"]))
    print("same ticket:", len({result["ticket_id"] for result in results}) == 1)
    print("rows after race:", ticket_count())
    for result in results:
        if result["is_new"]:
            created.append(result["ticket_id"])
finally:
    for ticket_id in created:
        delete_ticket(ticket_id)
    print("cleaned up:", created)
    print("tickets after cleanup:", ticket_count())
