from __future__ import annotations

import logging
import sys

_HANDLER_NAME = "domino_player_console"


def configure_console_logging(level: int = logging.INFO) -> None:
    """Attach one plain-text stdout handler to the application logger (idempotent)."""
    app_logger = logging.getLogger("domino_player")
    app_logger.setLevel(level)
    if any(handler.get_name() == _HANDLER_NAME for handler in app_logger.handlers):
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.set_name(_HANDLER_NAME)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    app_logger.addHandler(handler)
