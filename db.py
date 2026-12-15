import os

import psycopg
from dotenv import load_dotenv

MISSING_URL_MESSAGE = (
    "DATABASE_URL is not set. Put your Neon connection string in .env and try again."
)


def get_database_url() -> str:
    load_dotenv()
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise SystemExit(MISSING_URL_MESSAGE)
    return database_url


def get_connection() -> psycopg.Connection:
    return psycopg.connect(get_database_url())
