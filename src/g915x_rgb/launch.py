"""Start the commands of G keys."""

from __future__ import annotations

import logging
import os
import subprocess

logger = logging.getLogger("g915x.launch")


def launch(command: str) -> None:
    """Run a shell command that keeps running if the lighting service stops."""
    args = ["sh", "-c", command]
    if os.path.exists(f"{os.environ.get('XDG_RUNTIME_DIR')}/systemd/private"):
        # As a child of this service it would be stopped along with it.
        args = ["systemd-run", "--user", "--collect", "--quiet", "--", *args]
    try:
        subprocess.Popen(args, start_new_session=True, stdin=subprocess.DEVNULL)
    except OSError as e:
        logger.warning("could not run a G key's command: %s", e)
