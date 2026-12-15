from db import get_connection


def main() -> None:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute("select version()")
            version = cursor.fetchone()[0]
            cursor.execute("select current_database()")
            database = cursor.fetchone()[0]

    print(f"Postgres server: {version}")
    print(f"Database: {database}")


if __name__ == "__main__":
    main()
