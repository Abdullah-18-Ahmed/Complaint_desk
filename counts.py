from db import get_connection

TABLES = [
    ("customers", "select count(*) from customers"),
    ("outages", "select count(*) from outages"),
    ("tickets", "select count(*) from tickets"),
    ("ticket_events", "select count(*) from ticket_events"),
    ("credits", "select count(*) from credits"),
]


def main() -> None:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            for label, query in TABLES:
                cursor.execute(query)
                print(f"{label}: {cursor.fetchone()[0]}")


if __name__ == "__main__":
    main()
