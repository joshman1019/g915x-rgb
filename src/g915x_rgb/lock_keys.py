"""Light up Caps Lock and Num Lock in a color of their own while they are on."""

from __future__ import annotations

from pathlib import Path

from .backend import PRODUCT_ID, VENDOR_ID
from .keyboard_layout import KEY_BY_NAME
from .profile import RGB, _parse_hex

LEDS = Path("/sys/class/leds")
# The key, the name of its light, and the option that holds its color.
LOCKS = (("Caps", "capslock", "caps_lock_color"), ("NmLk", "numlock", "num_lock_color"))


def _find(light: str) -> Path | None:
    """Where the kernel shows one of this keyboard's own lights."""
    for led in LEDS.glob(f"*::{light}"):
        try:
            ids = [int((led / "device/id" / part).read_text(), 16)
                   for part in ("vendor", "product")]
        except (OSError, ValueError):
            continue
        if ids == [VENDOR_ID, PRODUCT_ID]:
            return led / "brightness"
    return None


class LockKeys:
    def __init__(self) -> None:
        self._colors: dict[str, tuple[int, RGB]] = {}   # by light: the key and its color
        self._paths: dict[str, Path | None] = {}
        self.lit: dict[int, RGB] = {}                   # replaced whole: another thread reads it

    def set_colors(self, options: dict) -> None:
        self._colors = {light: (KEY_BY_NAME[key].address, _parse_hex(options[option]))
                        for key, light, option in LOCKS if options[option]}
        self.poll()

    def poll(self) -> None:
        lit = {}
        for light, (address, color) in self._colors.items():
            path = self._paths.get(light) or _find(light)
            try:
                if path is not None and path.read_text().strip() != "0":
                    lit[address] = color
            except OSError:             # reconnected since: look again next time
                path = None
            self._paths[light] = path
        self.lit = lit
