"""Per-window profile auto-switching.

Provides:

* :class:`AutoSwitchRules` — file-backed list of (matcher → profile and G keys) rules,
  evaluated top-to-bottom for each active-window event.
* :class:`KWinSource` — installs a small KWin JS script that reports
  active-window changes to the daemon over D-Bus.

Only KWin (KDE Plasma 5/6) is supported; elsewhere the rules do nothing.
"""

from __future__ import annotations

import fnmatch
import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import CONFIG_DIR, write_json
from .gkey_actions import DEFAULT_SET

logger = logging.getLogger("g915x.auto_switch")

RULES_PATH = CONFIG_DIR / "auto_switch.json"
DEFAULT_TRANSITION = "fade"
CATCH_ALL = (".*", "^.*$", "*", ".+")


# =====================================================================
# Rules
# =====================================================================

@dataclass
class Rule:
    """A single auto-switch rule.

    At least one of ``class_regex`` or ``title_contains`` must be set;
    both must match (when present) for the rule to apply.
    """

    profile: str                        # "" leaves the lighting unchanged
    class_regex: str | None = None
    title_contains: str | None = None
    transition: str | None = None       # overrides the default transition
    gkeys: str = DEFAULT_SET            # the G-key set to use, or NO_SET

    def matches(self, win_class: str, title: str) -> bool:
        if self.class_regex is not None:
            if not class_pattern(self.class_regex).search(win_class):
                return False
        if self.title_contains is not None:
            if self.title_contains.lower() not in title.lower():
                return False
        return self.class_regex is not None or self.title_contains is not None

    def to_dict(self) -> dict:
        d: dict = {"profile": self.profile}
        if self.class_regex is not None:
            d["class_regex"] = self.class_regex
        if self.title_contains is not None:
            d["title_contains"] = self.title_contains
        if self.transition is not None:
            d["transition"] = self.transition
        if self.gkeys != DEFAULT_SET:
            d["gkeys"] = self.gkeys
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Rule":
        return cls(
            profile=d.get("profile") or "",
            class_regex=d.get("class_regex"),
            title_contains=d.get("title_contains"),
            transition=d.get("transition"),
            gkeys=d.get("gkeys", DEFAULT_SET),
        )


def class_pattern(text: str) -> re.Pattern:
    """A regular expression, or a wildcard pattern such as ``*konsole*``."""
    try:
        return re.compile(text, re.IGNORECASE)
    except re.error:
        return re.compile(fnmatch.translate(text), re.IGNORECASE)


@dataclass
class AutoSwitchRules:
    enabled: bool = False
    transition: str = DEFAULT_TRANSITION
    rules: list[Rule] = field(default_factory=list)
    fallback: str | None = None         # profile for windows no rule matches
    fallback_transition: str = DEFAULT_TRANSITION

    def match(self, win_class: str, title: str) -> Rule | None:
        for rule in self.rules:
            if rule.matches(win_class, title):
                return rule
        return None

    def move(self, index: int, to: int) -> None:
        """Change a rule's place; the first rule that matches wins."""
        self.rules.insert(to, self.rules.pop(index))

    def rename_profile(self, old: str, new: str) -> bool:
        """Follow a renamed profile; whether anything pointed to it."""
        used = [r for r in self.rules if r.profile == old]
        for rule in used:
            rule.profile = new
        is_fallback = self.fallback == old
        if is_fallback:
            self.fallback = new
        return bool(used) or is_fallback

    def remove_profiles(self, names: set[str]) -> bool:
        """Drop the rules and fallback for these profiles; whether there were any.

        A rule that also chooses a G-key set stays, for its G keys alone.
        """
        used = [r for r in self.rules if r.profile in names]
        is_fallback = self.fallback in names
        changed = bool(used) or is_fallback
        self.rules = [r for r in self.rules
                      if r.profile not in names or r.gkeys != DEFAULT_SET]
        for rule in used:
            rule.profile = ""
        if is_fallback:
            self.fallback = None
        return changed

    def replace_set(self, old: str, new: str) -> bool:
        """Use another G-key set in place of one renamed or removed; whether any rule did."""
        used = [r for r in self.rules if r.gkeys == old]
        for rule in used:
            rule.gkeys = new
        return bool(used)

    def to_dict(self) -> dict:
        return {
            "enabled": self.enabled,
            "transition": self.transition,
            "rules": [r.to_dict() for r in self.rules],
            "fallback": self.fallback,
            "fallback_transition": self.fallback_transition,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "AutoSwitchRules":
        rules = [Rule.from_dict(r) for r in d.get("rules", [])]
        fallback = d.get("fallback") or None
        if "fallback" not in d and rules and rules[-1].title_contains is None \
                and rules[-1].class_regex in CATCH_ALL:
            # Older files ended with a catch-all rule instead.
            fallback = rules.pop().profile
        transition = d.get("transition", DEFAULT_TRANSITION)
        return cls(
            enabled=bool(d.get("enabled", False)),
            transition=transition,
            rules=rules,
            fallback=fallback,
            fallback_transition=d.get("fallback_transition", transition),
        )

    def save(self) -> None:
        write_json(RULES_PATH, self.to_dict())

    @classmethod
    def load(cls) -> "AutoSwitchRules":
        if not RULES_PATH.exists():
            return cls()
        try:
            with open(RULES_PATH) as f:
                return cls.from_dict(json.load(f))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            logger.warning("could not load auto-switch rules from %s: %s", RULES_PATH, e)
            return cls()


# =====================================================================
# Active window source
# =====================================================================

class KWinSource:
    """Installs a KWin script that pushes active-window changes via DBus.

    The KWin script calls ``org.g915xrgb.Controller.OnActiveWindowChanged``
    whenever the active window or its title changes.
    """

    def __init__(self, script_path: Path) -> None:
        self._script_path = script_path
        self._script_id: int | None = None

    def start(self) -> bool:
        if not self._script_path.exists():
            logger.warning("KWin script missing: %s", self._script_path)
            return False

        try:
            import dbus
        except ImportError:
            logger.warning("dbus-python not available; auto-switch disabled")
            return False

        try:
            bus = dbus.SessionBus()
            scripting = bus.get_object("org.kde.KWin", "/Scripting")
            iface = dbus.Interface(scripting, "org.kde.kwin.Scripting")
            iface.unloadScript(str(self._script_path))  # left over from a crash
            self._script_id = int(iface.loadScript(str(self._script_path)))
            iface.start()
            logger.info("KWin auto-switch script loaded (id=%s)", self._script_id)
            return True
        except dbus.DBusException as e:
            logger.warning("KWin scripting unavailable: %s", e)
            return False

    def stop(self) -> None:
        if self._script_id is None:
            return
        try:
            import dbus
            bus = dbus.SessionBus()
            scripting = bus.get_object("org.kde.KWin", "/Scripting")
            iface = dbus.Interface(scripting, "org.kde.kwin.Scripting")
            try:
                iface.unloadScript(str(self._script_path))
            except Exception:
                pass
        except Exception:
            pass
        self._script_id = None


def detect_compositor() -> str:
    """Return a short identifier for the running compositor."""
    import os
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if "kde" in desktop:
        return "kwin"
    if "hyprland" in desktop:
        return "hyprland"
    if "sway" in desktop:
        return "sway"
    if "gnome" in desktop:
        return "gnome"
    return "unknown"


def find_kwin_script() -> Path | None:
    """The KWin script that ships inside this Python package."""
    candidates = [Path(__file__).resolve().parent / "kwin_active_window.js"]
    for p in candidates:
        if p.exists():
            return p
    return None
