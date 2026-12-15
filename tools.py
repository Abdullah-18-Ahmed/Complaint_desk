import psycopg
from langchain.tools import ToolRuntime, tool

from context import DeskContext
from db import get_connection


@tool
def check_outage(area: str) -> str:
    """Look up the active internet outage in a customer area and return its ETA."""
    query = """
        select note, eta
        from outages
        where status = 'active' and area = %s
        order by started_at desc
        limit 1
    """
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, (area,))
            row = cursor.fetchone()
    if row is None:
        return f"There is no active outage reported in {area}."
    note, eta = row
    if eta is None:
        return f"There is an active outage in {area}: {note} No ETA yet."
    return f"There is an active outage in {area}: {note} Estimated fix: {eta.isoformat()}."


@tool
def get_ticket_status(ticket_id: int, runtime: ToolRuntime[DeskContext]) -> str:
    """Look up one of the customer's own complaint tickets and return its status and latest update."""
    query = """
        select t.status, t.category, t.summary, e.note, e.at
        from tickets t
        left join lateral (
            select note, at
            from ticket_events
            where ticket_id = t.id
            order by at desc, id desc
            limit 1
        ) e on true
        where t.id = %s and t.customer_id = %s
    """
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, (ticket_id, runtime.context.customer_id))
            row = cursor.fetchone()
    if row is None:
        return "I can't find that ticket on your account."
    status, category, summary, note, at = row
    latest = f"Latest update: {note} ({at.isoformat()})." if note else "No updates yet."
    return f"Ticket {ticket_id} ({category}) is {status}. {summary} {latest}"


@tool
def open_ticket(
    category: str,
    summary: str,
    runtime: ToolRuntime[DeskContext],
) -> dict:
    """Open a complaint ticket for the customer, linking any active outage in their area.

    The category must be one of: no_internet, slow_speed, billing.
    """
    customer_id = runtime.context.customer_id
    text = category.lower()
    if "bill" in text or "charge" in text or "refund" in text or "credit" in text:
        category = "billing"
    elif "slow" in text or "speed" in text:
        category = "slow_speed"
    else:
        category = "no_internet"

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "select area from customers where id = %s",
                (customer_id,),
            )
            area_row = cursor.fetchone()
            if area_row is None:
                return {
                    "ticket_id": None,
                    "is_new": False,
                    "outage_eta": None,
                    "message": "I can't find your account.",
                }
            area = area_row[0]

            cursor.execute(
                """
                select id, eta
                from outages
                where status = 'active' and area = %s
                order by started_at desc
                limit 1
                """,
                (area,),
            )
            outage_row = cursor.fetchone()
            outage_id = outage_row[0] if outage_row else None
            eta = outage_row[1] if outage_row else None

            try:
                cursor.execute(
                    """
                    insert into tickets (customer_id, category, summary, outage_id)
                    values (%s, %s, %s, %s)
                    returning id
                    """,
                    (customer_id, category, summary, outage_id),
                )
                ticket_id = cursor.fetchone()[0]
                cursor.execute(
                    """
                    insert into ticket_events (ticket_id, kind, note)
                    values (%s, 'opened', 'Opened by chat.')
                    """,
                    (ticket_id,),
                )
                is_new = True
            except psycopg.errors.UniqueViolation:
                connection.rollback()
                cursor.execute(
                    """
                    select id, outage_id
                    from tickets
                    where customer_id = %s and category = %s and status <> 'resolved'
                    """,
                    (customer_id, category),
                )
                existing_id, existing_outage_id = cursor.fetchone()
                ticket_id = existing_id
                is_new = False
                eta = None
                if existing_outage_id is not None:
                    cursor.execute(
                        "select eta from outages where id = %s",
                        (existing_outage_id,),
                    )
                    eta_row = cursor.fetchone()
                    eta = eta_row[0] if eta_row else None

    return {
        "ticket_id": ticket_id,
        "is_new": is_new,
        "outage_eta": eta.isoformat() if eta else None,
    }


@tool
def issue_credit(
    ticket_id: int,
    amount: int,
    runtime: ToolRuntime[DeskContext],
) -> str:
    """Issue a refund credit on one of the customer's own tickets, up to one month's fee."""
    customer_id = runtime.context.customer_id

    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select c.monthly_fee
                from tickets t
                join customers c on c.id = t.customer_id
                where t.id = %s and t.customer_id = %s
                """,
                (ticket_id, customer_id),
            )
            row = cursor.fetchone()
            if row is None:
                return "I can't find that ticket on your account."

            monthly_fee = row[0]
            if amount <= 0:
                return "The credit amount must be a positive number."
            if amount > monthly_fee:
                return (
                    f"That amount is above your monthly fee of PKR {monthly_fee}, "
                    "so I can't approve it."
                )

            cursor.execute(
                """
                insert into credits (ticket_id, customer_id, amount, approved_by)
                values (%s, %s, %s, %s)
                returning id
                """,
                (ticket_id, customer_id, amount, "staff"),
            )
            credit_id = cursor.fetchone()[0]

    return f"Credit {credit_id} of PKR {amount} approved for ticket {ticket_id}."
