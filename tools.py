from langchain_core.tools import tool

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
def get_ticket_status(ticket_id: int) -> str:
    """Look up one complaint ticket and return its status and latest update."""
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
        where t.id = %s
    """
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, (ticket_id,))
            row = cursor.fetchone()
    if row is None:
        return f"I can't find a ticket with the number {ticket_id}."
    status, category, summary, note, at = row
    latest = f"Latest update: {note} ({at.isoformat()})." if note else "No updates yet."
    return f"Ticket {ticket_id} ({category}) is {status}. {summary} {latest}"
