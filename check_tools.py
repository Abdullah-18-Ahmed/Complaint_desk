from langchain.tools import ToolRuntime

from context import DeskContext
from db import get_connection
from tools import check_outage, get_ticket_status

INJECTION = "x'; drop table tickets; --"


def runtime_for(customer_id: int) -> ToolRuntime[DeskContext]:
    return ToolRuntime(
        state={},
        context=DeskContext(customer_id=customer_id),
        config={},
        stream_writer=lambda update: None,
        tool_call_id=None,
        store=None,
    )


def direct_outage_row():
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select eta
                from outages
                where status = 'active' and area = %s
                order by started_at desc
                limit 1
                """,
                ("Gulshan-e-Iqbal",),
            )
            return cursor.fetchone()


def table_counts():
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select table_name
                from information_schema.tables
                where table_schema = 'public'
                order by table_name
                """
            )
            names = [row[0] for row in cursor.fetchall()]
            cursor.execute(
                """
                select
                    (select count(*) from customers),
                    (select count(*) from outages),
                    (select count(*) from tickets),
                    (select count(*) from ticket_events),
                    (select count(*) from credits)
                """
            )
            counts = cursor.fetchone()
            return names, counts


print("outage tool:", check_outage.invoke({"area": "Gulshan-e-Iqbal"}))
print("outage in db:", direct_outage_row())
print("unknown area:", check_outage.invoke({"area": "Clifton"}))
print("injection:", check_outage.invoke({"area": INJECTION}))
print("ticket args:", list(get_ticket_status.args))
print("outage args:", list(check_outage.args))
print("ticket 1001 as owner:", get_ticket_status.invoke({"ticket_id": 1001, "runtime": runtime_for(1)}))
print("ticket 1003 as customer 3:", get_ticket_status.invoke({"ticket_id": 1003, "runtime": runtime_for(3)}))
print("ticket 1003 as customer 7:", get_ticket_status.invoke({"ticket_id": 1003, "runtime": runtime_for(7)}))
print("tables:", table_counts())
