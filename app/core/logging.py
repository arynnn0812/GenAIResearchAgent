"""Logging setup: one consistent format for the whole app.

Use `logger = logging.getLogger(__name__)` in each module. `__name__` becomes
e.g. `app.api.routes.health`, so every log line shows which file it came from.
"""

import logging


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        force=True,  # replace any handlers set up earlier (e.g. by uvicorn reload)
    )
    # Third-party libraries can be chatty. httpx (used by the Qdrant client)
    # logs every HTTP call at INFO, which buries our own logs.
    logging.getLogger("httpx").setLevel(logging.WARNING)
