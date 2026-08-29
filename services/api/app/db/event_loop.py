import sys
from asyncio import AbstractEventLoop, SelectorEventLoop
from selectors import SelectSelector


def create_database_event_loop() -> AbstractEventLoop:
    """Create a psycopg-compatible event loop on Windows."""
    if sys.platform == "win32":
        return SelectorEventLoop(SelectSelector())

    from asyncio import new_event_loop

    return new_event_loop()
