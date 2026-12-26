"""Changes to the lighting at set times of the day."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta

from .config import CONFIG_DIR, write_json

logger = logging.getLogger("g915x.schedule")

SCHEDULE_PATH = CONFIG_DIR / "schedule.json"
TIME = re.compile(r"([01]?\d|2[0-3]):([0-5]\d)")
LIGHTS_OFF = 0
UNCHANGED = -1


def parse_time(text: str) -> str | None:
    """A time as HH:MM, or None if it is not one."""
    m = TIME.fullmatch(text.strip())
    return f"{int(m[1]):02d}:{m[2]}" if m else None


@dataclass
class Entry:
    time: str = "22:00"
    profile: str = ""               # "" leaves the profile unchanged
    brightness: int = UNCHANGED     # percent, LIGHTS_OFF or UNCHANGED

    def last(self, now: datetime) -> datetime:
        """When this was due most recently."""
        hour, minute = map(int, self.time.split(":"))
        due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        return due if due <= now else due - timedelta(days=1)


@dataclass
class Schedule:
    enabled: bool = False
    entries: list[Entry] = field(default_factory=list)      # by time
    # Everything due up to here is done, so that a change made since stays.
    done: datetime = datetime.min

    def due(self, now: datetime) -> list[Entry]:
        """What has become due since ``done``, oldest first."""
        if not self.enabled:
            return []
        found = [(when, i) for i, e in enumerate(self.entries) if (when := e.last(now)) > self.done]
        return [self.entries[i] for _when, i in sorted(found)]

    def sort(self) -> None:
        self.entries.sort(key=lambda e: e.time)

    def save(self) -> None:
        write_json(SCHEDULE_PATH, {
            "enabled": self.enabled, "done": self.done.isoformat(timespec="seconds"),
            "entries": [asdict(e) for e in self.entries]})

    @classmethod
    def load(cls) -> "Schedule":
        try:
            d = json.loads(SCHEDULE_PATH.read_text())
            entries = [Entry(parse_time(e["time"]) or "00:00", str(e.get("profile") or ""),
                             max(UNCHANGED, min(100, int(e.get("brightness", UNCHANGED)))))
                       for e in d.get("entries", [])]
            return cls(d.get("enabled") is True, entries, datetime.fromisoformat(d["done"]))
        except FileNotFoundError:
            return cls()
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            logger.warning("could not load the schedule: %s", e)
            return cls()
