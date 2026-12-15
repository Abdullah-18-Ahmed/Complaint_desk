from datetime import datetime, time

from langchain.agents.middleware import ModelRequest, dynamic_prompt

from context import DeskContext
from db import get_connection

VISIT_START = time(9, 0)
VISIT_END = time(21, 0)

_forced_now: datetime | None = None


def set_clock(value: datetime | None) -> None:
    global _forced_now
    _forced_now = value


def desk_now() -> datetime:
    return _forced_now or datetime.now()


def customer_facts(customer_id: int):
    query = """
        select c.name, c.plan, c.area, c.monthly_fee, o.note, o.eta, tk.open_tickets
        from customers c
        left join lateral (
            select note, eta
            from outages
            where status = 'active' and area = c.area
            order by started_at desc
            limit 1
        ) o on true
        left join lateral (
            select string_agg(
                t.id::text || ' (' || t.category || ', ' || t.status || ')',
                '; ' order by t.id
            ) as open_tickets
            from tickets t
            where t.customer_id = c.id and t.status <> 'resolved'
        ) tk on true
        where c.id = %s
    """
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(query, (customer_id,))
            return cursor.fetchone()


def build_system_prompt(customer_id: int, now: datetime) -> str:
    facts = customer_facts(customer_id)
    if facts is None:
        return "You are the Sukoon Fiber complaint desk assistant."
    name, plan, area, monthly_fee, outage_note, outage_eta, open_tickets = facts

    if outage_note is None:
        outage_line = f"There is no active outage reported in {area}."
    elif outage_eta is None:
        outage_line = f"Active outage in {area}: {outage_note} No ETA yet."
    else:
        outage_line = (
            f"Active outage in {area}: {outage_note} "
            f"Estimated fix: {outage_eta:%Y-%m-%d %H:%M}."
        )

    if VISIT_START <= now.time() < VISIT_END:
        visit_line = "It is within visit hours; a technician can still visit today."
    else:
        visit_line = (
            "It is outside visit hours; if a visit is needed, "
            "promise the customer the next morning from 09:00."
        )

    return (
        "You are the Sukoon Fiber complaint desk assistant. "
        f"Customer: {name} (plan {plan}, area {area}). "
        f"Monthly fee: PKR {monthly_fee}. "
        f"{outage_line} "
        f"Current local time: {now:%A %H:%M}. "
        "Technician visit hours are 09:00-21:00. "
        f"{visit_line} "
        + (f"Open tickets: {open_tickets}. " if open_tickets else "")
        + "Stay on Sukoon Fiber topics: internet faults, speed, billing and tickets."
    )


@dynamic_prompt
def desk_prompt(request: ModelRequest[DeskContext]) -> str:
    return build_system_prompt(request.runtime.context.customer_id, desk_now())

@dynamic_prompt
def fault_prompt(request: ModelRequest[DeskContext]) -> str:
    prompt = build_system_prompt(request.runtime.context.customer_id, desk_now())
    facts = request.state.get("facts") or []
    if facts:
        prompt += " Facts from the system: " + " ".join(facts)
        prompt += " In your reply, name any open ticket numbers from these facts."
    prompt += (
        " When the customer reports an internet fault, you must call open_ticket first, "
        "without asking for permission or diagnostic details, then tell them the ticket number "
        "and any outage ETA."
    )
    return prompt


@dynamic_prompt
def billing_prompt(request: ModelRequest[DeskContext]) -> str:
    prompt = build_system_prompt(request.runtime.context.customer_id, desk_now())
    prompt += (
        " When the customer asks for a credit on an open ticket, call issue_credit "
        "with that ticket id and the amount they asked for; one month means their monthly fee."
    )
    return prompt
