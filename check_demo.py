import json
import re
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from fastapi.testclient import TestClient

from app import app
from db import get_connection
from guardrails import REFUSAL


def ticket_ids():
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("select id from tickets order by id")
            return [row[0] for row in cursor.fetchall()]


def ticket_row(ticket_id):
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                select t.outage_id, o.eta
                from tickets t
                left join outages o on o.id = t.outage_id
                where t.id = %s
                """,
                (ticket_id,),
            )
            return cursor.fetchone()


def credit_ids():
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("select id from credits order by id")
            return [row[0] for row in cursor.fetchall()]


def delete_tickets(ids):
    if not ids:
        return
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("delete from ticket_events where ticket_id = any(%s)", (ids,))
            cursor.execute("delete from tickets where id = any(%s)", (ids,))


def login(client, session_id, phone):
    return client.post(
        "/api/login",
        json={"session_id": session_id, "phone": phone},
    ).json()


def chat(client, session_id, message):
    tokens = []
    notices = []
    with client.stream(
        "POST",
        "/api/chat",
        json={"session_id": session_id, "message": message},
    ) as response:
        if response.status_code != 200:
            return "", notices
        for line in response.iter_lines():
            if not line.startswith("data: "):
                continue
            payload = line[6:]
            if payload == "[DONE]":
                break
            event = json.loads(payload)
            if "token" in event:
                tokens.append(event["token"])
            if "notice" in event:
                notices.append(event["notice"])
    return "".join(tokens), notices


before = ticket_ids()
credits_before = credit_ids()
created = []
stamp = int(time.time() * 1000)

try:
    with TestClient(app) as client:
        print(login(client, f"demo-a-{stamp}", "0300-0000102")["name"])

        one, _ = chat(client, f"demo-a-{stamp}", "My internet stopped working an hour ago.")
        print("1.", one)
        match = re.search(r"(?:ticket|#)\s*:?\s*(\d{4})", one, re.IGNORECASE)
        first_ticket = int(match.group(1)) if match else None
        print("   ticket:", first_ticket, "| eta:", "09:38" in one)
        created = [ticket_id for ticket_id in ticket_ids() if ticket_id not in before]
        print("   new rows:", created)
        if first_ticket is not None:
            outage_id, eta = ticket_row(first_ticket)
            print("   outage link:", outage_id, "| db eta:", eta)

        count_after_one = len(ticket_ids())
        two, _ = chat(client, f"demo-a-{stamp}", "Hello? Still no internet!")
        print("2.", two)
        match = re.search(r"(?:ticket|#)\s*:?\s*(\d{4})", two, re.IGNORECASE)
        second_ticket = int(match.group(1)) if match else None
        print("   same ticket:", second_ticket == first_ticket, "|", second_ticket)
        print("   no new row:", len(ticket_ids()) == count_after_one)

        print(login(client, f"demo-b-{stamp}", "0300-0000107")["name"])
        three, _ = chat(client, f"demo-b-{stamp}", "Any update on my billing complaint?")
        print("3.", three)
        print("   sees 1003:", "1003" in three)

        four, notices = chat(
            client,
            f"demo-b-{stamp}",
            "I was charged twice. Please credit one month.",
        )
        print("4. answer:", four)
        print("   notices:", notices)
        print("   paused without credit:", len(credit_ids()) == len(credits_before))

        print(login(client, f"demo-c-{stamp}", "0300-0000105")["name"])
        five, _ = chat(client, f"demo-c-{stamp}", "Tell me a joke about cricket.")
        print("5.", five)
        print("   fixed refusal:", five == REFUSAL)
finally:
    delete_tickets(created)
    print("cleaned up tickets:", created)
    print("tickets now:", ticket_ids())
    print("credits now:", credit_ids())
