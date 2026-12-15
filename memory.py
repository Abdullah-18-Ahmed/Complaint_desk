from contextlib import contextmanager

from langgraph.checkpoint.postgres import PostgresSaver

from db import get_database_url


@contextmanager
def open_checkpointer(setup: bool = False):
    with PostgresSaver.from_conn_string(get_database_url()) as saver:
        if setup:
            saver.setup()
        yield saver
