"""Tells the first start after a login from later restarts and reconnections."""

from __future__ import annotations

import logging
import os
from pathlib import Path

logger = logging.getLogger("g915x.login")

RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}")
MARKER_PATH = RUNTIME_DIR / "g915x-rgb.login"


def first_since_login() -> bool:
    """True once per login, however often the service starts again.

    The marker names the session, since its directory can outlive a quick
    logout. The system clears that directory when it shuts down.
    """
    session = os.environ.get("XDG_SESSION_ID", "")
    try:
        if MARKER_PATH.read_text() == session:
            return False
    except (OSError, ValueError):
        pass        # none yet, or unreadable: replaced below
    try:
        MARKER_PATH.write_text(session)
    except OSError as e:
        logger.warning("could not remember this login: %s", e)
    return True
