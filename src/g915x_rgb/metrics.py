"""How busy and how warm the computer is, for the effects that show it."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

HWMON = Path("/sys/class/hwmon")
CPU_SENSORS = ("k10temp", "coretemp", "zenpower", "cpu_thermal")
COOL, HOT = 30.0, 95.0              # shown as an empty and a full bar, in °C
READ_SECONDS = 1.0


def _cpu_times() -> tuple[int, int]:
    """Time spent working, and all time, since the computer started."""
    with open("/proc/stat") as f:
        times = [int(v) for v in f.readline().split()[1:9]]
    return sum(times) - times[3] - times[4], sum(times)


class CpuLoad:
    """The load since it was last asked; the first time, since the computer started."""

    def __init__(self) -> None:
        self._last = (0, 0)

    def __call__(self) -> float:
        now = _cpu_times()
        busy, total = (a - b for a, b in zip(now, self._last))
        self._last = now
        return busy / total if total > 0 else 0.0


def memory_use() -> float:
    with open("/proc/meminfo") as f:
        sizes = {name: int(rest.split()[0]) for name, rest in (line.split(":") for line in f)}
    return 1 - sizes["MemAvailable"] / sizes["MemTotal"]


def cpu_temperature() -> float:
    for sensor in sorted(HWMON.glob("hwmon*")):
        if (sensor / "name").read_text().strip() in CPU_SENSORS:
            degrees = int((sensor / "temp1_input").read_text()) / 1000
            return (degrees - COOL) / (HOT - COOL)
    return 0.0


class Metric:
    """A value from 0 to 1 that is read once a second, and shown moving in between."""

    def __init__(self, read: Callable[[], float]) -> None:
        self._read = read
        self._next_read = 0.0
        self._target = 0.0
        self._value: float | None = None

    def __call__(self) -> float:
        now = time.monotonic()
        if now >= self._next_read:
            self._next_read = now + READ_SECONDS
            try:
                self._target = max(0.0, min(1.0, self._read()))
            except (OSError, ValueError, KeyError, IndexError):
                self._target = 0.0          # this computer does not say
        if self._value is None:
            self._value = self._target
        self._value += (self._target - self._value) * 0.15
        return self._value
