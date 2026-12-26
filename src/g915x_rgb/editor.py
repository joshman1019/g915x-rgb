"""State behind the interface: profiles, selection, undo and previews."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot

from .animation import LIVE_EFFECTS, RGB, _lerp, get_animation_choices
from .config import (
    get_last_profile, get_options, get_recent_colors, is_setup_done, set_recent_colors,
)
from .daemon_proxy import DaemonProxy
from .gkeys_editor import GKeysEditor
from .history import History
from .keyboard_layout import (
    ALL_ADDRESSES, G915X_KEYS, KEY_BY_ADDRESS, KEY_GROUPS, LAYOUT, neighbor,
)
from .login_service import LoginService
from .profile import (
    AnimationProfile, LayerProfile, Profile, create_default_profile, duplicate_profile, free_name,
    load_all_profiles_with_errors, save_order, _parse_hex, _rgb_to_hex,
)
from .profile_files import read_profiles, write_profiles
from .rules_editor import RulesEditor
from .schedule_editor import ScheduleEditor
from .screen_keyboard import BLACK, KeyModel, ScreenKeyboard, css_color
from .setup import Setup
from .starters import starters
from .transitions import get_transition_choices
from .tray import TraySetting

GROUP_LABELS = {
    "keys": "Main keys", "fkeys": "F keys", "modifiers": "Modifiers", "arrows": "Arrows",
    "numeric": "Numpad", "functions": "Functions", "gkeys": "G keys",
    "multimedia": "Media", "indicators": "Indicators", "logo": "Logo",
}
TYPING = [("", "Off"), ("glow", "Glow"), ("ripple", "Ripple"),
          ("starburst", "Starburst"), ("heat", "Heat")]

MAX_LAYERS = 4      # each one lowers the keyboard's frame rate
MAX_RECENT = 8      # colors to choose again


class Editor(QObject):
    profilesChanged = Signal()
    profileChanged = Signal()
    selectionChanged = Signal()
    statusChanged = Signal()
    optionsChanged = Signal()
    recentColorsChanged = Signal()
    message = Signal(str)
    profileDeleted = Signal(str)

    def __init__(self, parent=None, daemon=None) -> None:
        super().__init__(parent)
        self._profiles: list[Profile] = []
        self._index = 0
        self._history = History()
        # The last deleted profile, its place, and how to bring back what pointed to it.
        self._deleted: tuple[Profile, int, list[Callable[[], None]]] | None = None
        self._cursor = G915X_KEYS[0]            # where the arrow keys move from
        self._options = get_options()
        self._recent = get_recent_colors()[:MAX_RECENT]
        self._status: dict = {}
        self._screen = ScreenKeyboard(lambda: self._p, self)
        self._keys = self._screen.model

        self._push = QTimer(self, singleShot=True, interval=80)
        self._push.timeout.connect(self._send_preview)

        self._daemon = daemon if daemon is not None else DaemonProxy(self)
        self._daemon.status.connect(self._on_status)
        self._daemon.switched.connect(self._on_switched)
        self._daemon.start()

        self._gkeys = GKeysEditor(self._daemon, lambda: {p.name for p in self._profiles}, self)
        self._rules = RulesEditor(self._daemon, self)
        self._schedule = ScheduleEditor(self._daemon, self)
        self._gkeys.setReplaced.connect(self._rules.replace_set)
        self._login = LoginService(self)
        self._login.started.connect(self._daemon.refresh)

        self._load_profiles()
        # The service may have made the default profile before the first run.
        first_run = not is_setup_done() and {p.name for p in self._profiles} <= {"Default"}
        self._setup = Setup(first_run, self)
        self._tray = TraySetting(self)
        for part in (self._gkeys, self._rules, self._schedule, self._login, self._setup, self._tray):
            part.message.connect(self.message)
        self._login.query()

    # ---------- loading ----------
    def _load_profiles(self) -> None:
        result = load_all_profiles_with_errors()
        self._profiles = result.profiles
        if not self._profiles:
            profile = create_default_profile()
            profile.save()
            self._profiles = [profile]
        for p in self._profiles:
            self._history.mark_saved(p)
        last = get_last_profile()
        self._index = next((i for i, p in enumerate(self._profiles) if p.name == last), 0)
        if result.errors:
            names = ", ".join(path.name for path, _ in result.errors)
            QTimer.singleShot(0, lambda: self.message.emit(f"Could not read: {names}"))
        self._refresh()

    @property
    def _p(self) -> Profile:
        return self._profiles[self._index]

    def _refresh(self) -> None:
        self.profilesChanged.emit()
        self.profileChanged.emit()
        self._screen.refresh()

    # ---------- editing ----------
    def _begin(self, what: str) -> None:
        self._history.begin(self._p, what)

    def _edited(self) -> None:
        self._refresh()
        self._push.start()

    @Slot()
    def undo(self) -> None:
        if self._history.undo(self._p):
            self._edited()

    @Slot()
    def redo(self) -> None:
        if self._history.redo(self._p):
            self._edited()

    @Slot(result=bool)
    def save(self) -> bool:
        p = self._p
        old = self._history.saved_name(p)
        try:
            p.save()
        except OSError as e:
            self.message.emit(f"Could not save: {e.strerror or e}")
            return False

        if old and old != p.name:
            self._gkeys.rename_profile(old, p.name)
            self._rules.rename_profile(old, p.name)
            self._schedule.rename_profile(old, p.name)
            if self._options["lock_profile"] == old:
                self.setOption("lock_profile", p.name)

        self._history.mark_saved(p)
        if old != p.name:
            self._store_order()
        self._push.stop()
        self._daemon.apply(p.name)
        self._refresh()
        return True

    @Slot(result=bool)
    def saveAll(self) -> bool:
        current = self._index
        ok = True
        for i, p in enumerate(self._profiles):
            if self._history.is_dirty(p):
                self._index = i
                ok = self.save() and ok
        self._index = current
        if not self._history.is_dirty(self._p):
            self._daemon.apply(self._p.name)
        self._refresh()
        return ok

    @Slot()
    def discardAll(self) -> None:
        """Take back every unsaved change, and drop profiles that were never saved."""
        selected = self._p
        kept = [p for p in self._profiles if self._history.saved_name(p)]
        if not kept:                    # there is always one profile
            return
        for p in kept:
            self._history.revert(p)
        self._profiles = kept
        self._index = kept.index(selected) if selected in kept else 0
        self._show_selected()

    @Slot()
    def windowClosed(self) -> None:
        """Stop drawing and previewing while only the tray icon is left."""
        self._push.stop()
        self._screen.set_shown(False)
        self._daemon.stop_preview()

    def window_shown(self) -> None:
        self._screen.set_shown(True)

    def _send_preview(self) -> None:
        self._daemon.preview(json.dumps(self._p.to_dict()))

    # ---------- profiles ----------
    @Slot(int)
    def selectProfile(self, index: int) -> None:
        if 0 <= index < len(self._profiles) and index != self._index:
            self._index = index
            self._show_selected("fade")

    def _show_selected(self, transition: str = "") -> None:
        """Show the selected profile here and on the keyboard, unsaved edits included."""
        self._push.stop()
        if self._history.is_dirty(self._p):
            self._send_preview()
        else:
            self._daemon.apply(self._p.name, transition)
        self._refresh()

    def _free_name(self, name: str, ignore: Profile | None = None) -> str:
        return free_name(name, (p.name for p in self._profiles if p is not ignore))

    def _insert(self, index: int, p: Profile) -> None:
        self._profiles.insert(index, p)
        self._index = index

    @Slot(str, result=str)
    def freeName(self, name: str) -> str:
        """The name, with a number if another profile has it."""
        return self._free_name(name)

    @Slot()
    @Slot(str, str)
    def addProfile(self, name: str = "", starter: str = "Plain") -> None:
        """Add a profile that starts with a ready-made look."""
        p = starters()[starter]
        p.name = self._free_name(name.strip() or "New profile")
        self._insert(len(self._profiles), p)
        self._edited()

    @Slot()
    @Slot(str)
    def duplicateProfile(self, name: str = "") -> None:
        name = name.strip() or f"{self._p.name} copy"
        self._insert(self._index + 1, duplicate_profile(self._p, self._free_name(name)))
        self._edited()

    @Slot(QUrl)
    def importProfiles(self, url: QUrl) -> None:
        """Add and save the profiles in a file, and show the first of them."""
        try:
            found = read_profiles(Path(url.toLocalFile()))
        except (OSError, ValueError) as e:
            self.message.emit(f"Could not import: {getattr(e, 'strerror', None) or e}")
            return
        first = len(self._profiles)
        for p in found:
            p.name = self._free_name(p.name)
            del p.layers[MAX_LAYERS:]
            try:
                p.save()
            except OSError as e:
                self.message.emit(f"Could not save: {e.strerror or e}")
                break
            self._history.mark_saved(p)
            self._profiles.append(p)
        if len(self._profiles) > first:
            self._store_order()
            self._index = first
            self._show_selected("fade")

    @Slot(QUrl, bool)
    def exportProfiles(self, url: QUrl, every: bool) -> None:
        """Write the selected profile, or every one, as shown here."""
        path = Path(url.toLocalFile())
        if not path.suffix:
            path = path.with_suffix(".json")
        try:
            write_profiles(path, self._profiles if every else [self._p])
        except OSError as e:
            self.message.emit(f"Could not export: {e.strerror or e}")
        else:
            self.message.emit(f"Exported to {path.name}")

    @Slot(int, int)
    def moveProfile(self, index: int, to: int) -> None:
        places = range(len(self._profiles))
        if index == to or index not in places or to not in places:
            return
        selected = self._p
        self._profiles.insert(to, self._profiles.pop(index))
        self._index = self._profiles.index(selected)
        self._store_order()
        self._refresh()

    def _store_order(self) -> None:
        try:
            save_order([name for p in self._profiles if (name := self._history.saved_name(p))])
        except OSError as e:
            self.message.emit(f"Could not save the order: {e.strerror or e}")

    @Slot(str)
    def renameProfile(self, name: str) -> None:
        name = name.strip()
        if name and name != self._p.name:
            self._begin("name")
            self._p.name = self._free_name(name, self._p)
            self._edited()

    def _names(self, p: Profile) -> set[str]:
        """The names that point to a profile: its own, and the saved one if renamed since."""
        return {p.name, self._history.saved_name(p) or p.name}

    @Slot(result="QVariantMap")
    def profileUses(self) -> dict:
        """What deleting the selected profile would also change."""
        names = self._names(self._p)
        return {
            "rules": self._rules.patterns_for(names, with_gkeys=False),
            "gkeyRules": self._rules.patterns_for(names, with_gkeys=True),
            "gkeys": self._gkeys.keys_for(names),
            "times": self._schedule.times_for(names),
            "fallback": self._rules.fallback in names,
            "lock": (self._options["lock_action"] == "profile"
                     and self._options["lock_profile"] in names),
        }

    def _forget_lock_profile(self, names: set[str]) -> Callable[[], None]:
        """Stop showing these profiles when locked; call the result to bring it back."""
        profile, action = self._options["lock_profile"], self._options["lock_action"]
        if profile not in names:
            return lambda: None
        if action == "profile":
            self.setOption("lock_action", "off")
        self.setOption("lock_profile", "")
        cleared = dict(self._options)

        def restore() -> None:
            if all(self._options[o] == cleared[o] for o in ("lock_profile", "lock_action")):
                self.setOption("lock_profile", profile)
                self.setOption("lock_action", action)
        return restore

    @Slot()
    def deleteProfile(self) -> None:
        """Delete the selected profile, and whatever points to it; see undoDelete."""
        if len(self._profiles) < 2:
            return
        p = self._p
        try:
            p.delete()
        except OSError as e:
            self.message.emit(f"Could not delete: {e.strerror or e}")
            return
        if self._deleted is not None:
            self._history.forget(self._deleted[0])
        names = self._names(p)
        self._deleted = (p, self._index, [part(names) for part in (
            self._rules.forget_profiles, self._gkeys.forget_profiles,
            self._schedule.forget_profiles,
            self._forget_lock_profile)])
        self._profiles.remove(p)
        self._index = min(self._index, len(self._profiles) - 1)
        self._show_selected()
        self.profileDeleted.emit(p.name)

    @Slot()
    def undoDelete(self) -> None:
        """Bring back the last deleted profile, and what pointed to it."""
        if self._deleted is None:
            return
        p, index, restore = self._deleted
        if self._free_name(p.name) != p.name:
            self.message.emit(f"There is another profile named {p.name} now")
            return
        if saved := self._history.saved_version(p):
            try:
                p.restore(saved)
            except OSError as e:
                self.message.emit(f"Could not restore: {e.strerror or e}")
                return
        self._deleted = None
        self._insert(min(index, len(self._profiles)), p)
        self._show_selected()
        for part in restore:
            part()

    # ---------- selection and colors ----------
    def _select(self, addresses: set[int]) -> None:
        self._keys.selection = addresses
        self._keys.refresh(KeyModel.CHOSEN)
        self.selectionChanged.emit()

    @Slot(int, bool)
    def keyClicked(self, address: int, add: bool) -> None:
        """Select only this key, or add it to the selection or take it out."""
        if self._screen.page == "typing":
            self._screen.press(address)
        elif self._screen.page == "gkeys":
            self._gkeys.select(address)
        elif self._screen.page == "colors":
            self._cursor = KEY_BY_ADDRESS[address]
            self._select(self._keys.selection ^ {address} if add else {address})

    @Slot(int, int, bool)
    def moveSelection(self, dx: int, dy: int, add: bool) -> None:
        """Select the next key in a direction, starting from the last one used."""
        if self._screen.page != "colors":
            return
        if self._keys.selection:
            self._cursor = neighbor(self._cursor, dx, dy)
        address = self._cursor.address
        self._select(self._keys.selection | {address} if add else {address})

    @Slot(float, float, float, float, bool)
    def selectArea(self, x1, y1, x2, y2, add) -> None:
        if self._screen.page != "colors":
            return
        inside = {k.address for k in G915X_KEYS
                  if x1 <= k.x + k.w / 2 <= x2 and y1 <= k.y + k.h / 2 <= y2}
        self._select(self._keys.selection | inside if add else inside)

    @Slot(str)
    def selectGroup(self, group: str) -> None:
        self._select({k.address for k in KEY_GROUPS.get(group, [])})

    @Slot()
    def selectAll(self) -> None:
        self._select(set(ALL_ADDRESSES))

    @Slot()
    def clearSelection(self) -> None:
        self._select(set())

    @Slot(str)
    def fill(self, color: str) -> None:
        if not self._keys.selection:
            return
        rgb = _parse_hex(color)
        self._remember_colors(rgb)
        self._paint("fill", dict.fromkeys(self._keys.selection, rgb))

    def _paint(self, what: str, colors: dict[int, RGB]) -> None:
        """Color keys, setting a group itself where all of it gets one color."""
        self._begin(what)
        left = dict(colors)
        for group, keys in KEY_GROUPS.items():
            members = {k.address for k in keys}
            if members <= left.keys() and len({left[a] for a in members}) == 1:
                for a in members:
                    self._p.group_colors[group] = left.pop(a)
                    self._p.key_colors.pop(a, None)
        self._p.key_colors.update(left)
        self._edited()

    def _remember_colors(self, *used: RGB) -> None:
        colors = list(dict.fromkeys((*map(_rgb_to_hex, used), *self._recent)))[:MAX_RECENT]
        if colors != self._recent:
            self._recent = colors
            try:
                set_recent_colors(colors)
            except OSError:
                pass                    # only a convenience, and still there until closing
            self.recentColorsChanged.emit()

    @Slot(str, str, str)
    def blend(self, first: str, second: str, direction: str) -> None:
        """Blend two colors over the selection: "across", "down" or "outward"."""
        chosen = [KEY_BY_ADDRESS[a] for a in self._keys.selection]
        if not chosen:
            return
        c1, c2 = _parse_hex(first), _parse_hex(second)
        self._remember_colors(c1, c2)
        xs = [k.x + k.w / 2 for k in chosen]
        ys = [k.y + k.h / 2 for k in chosen]
        if direction == "outward":
            cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            places = [math.hypot(x - cx, y - cy) for x, y in zip(xs, ys)]
        else:
            places = ys if direction == "down" else xs
        low, span = min(places), max(max(places) - min(places), 0.001)
        self._paint("blend", {k.address: _lerp(c1, c2, (place - low) / span)
                              for k, place in zip(chosen, places)})

    @Slot(float)
    def scaleBrightness(self, factor: float) -> None:
        """Make the selected keys brighter or darker, each in its own color."""
        def scale(color: RGB) -> RGB:
            # Less where a part would pass its limit, so that the hue stays.
            f = min(factor, 255 / max(*color, 1))
            return tuple(round(v * f) for v in color)
        if self._keys.selection:
            self._paint("brightness", {a: scale(self._p.get_effective_color(a))
                                       for a in self._keys.selection})

    @Slot()
    def selectSameColor(self) -> None:
        """Select every key that has a color of the selected ones."""
        colors = self._p.get_all_key_colors()
        wanted = {colors[a] for a in self._keys.selection}
        self._select({a for a, color in colors.items() if color in wanted})

    @Slot()
    def resetToGroup(self) -> None:
        if any(a in self._p.key_colors for a in self._keys.selection):
            self._begin("reset")
            for a in self._keys.selection:
                self._p.key_colors.pop(a, None)
            self._edited()

    # ---------- effects ----------
    def _slots(self) -> dict:
        p = self._p
        return {"ambient": p.ambient, "startup": p.startup, "reactive": p.reactive,
                **{f"layer{i}": layer.effect for i, layer in enumerate(p.layers)}}

    @Slot()
    def addLayer(self) -> None:
        """Add an effect over the others; it adds light, so what is below still shows."""
        if len(self._p.layers) < MAX_LAYERS:
            self._begin("layers")
            self._p.layers.append(LayerProfile(AnimationProfile(name="comet"), add=True))
            self._edited()

    @Slot(int)
    def removeLayer(self, index: int) -> None:
        if 0 <= index < len(self._p.layers):
            self._begin("layers")
            del self._p.layers[index]
            self._edited()

    @Slot(int, bool)
    def setLayerAdds(self, index: int, add: bool) -> None:
        """Whether a layer adds light to what is below, or covers it."""
        if self._p.layers[index].add != add:
            self._begin("layers")
            self._p.layers[index].add = add
            self._edited()

    @Slot(int, str)
    def setLayerArea(self, index: int, area: str) -> None:
        """Show a layer on "all" keys, on a key group or on the "selected" keys."""
        if area == "selected":
            keys = frozenset(self._keys.selection)
        else:
            keys = None if area == "all" else frozenset(k.address for k in KEY_GROUPS[area])
        if keys != self._p.layers[index].keys and (keys is None or keys):
            self._begin("layers")
            self._p.layers[index].keys = keys
            self._edited()

    @Slot(str, str, result=str)
    def effectLook(self, slot: str, effect: str) -> str:
        """What a picture of an effect should show, in the colors of a slot."""
        colors = self._slots().get(slot, self._p.ambient)
        return json.dumps(Profile(name="", ambient=AnimationProfile(
            name=effect, primary=colors.primary, secondary=colors.secondary)).to_dict())

    @Slot(str, str, "QVariant")
    def setEffect(self, slot: str, field: str, value) -> None:
        target = self._slots().get(slot)
        if target is None or not hasattr(target, field):
            return
        if field in ("primary", "secondary", "color"):
            value = _parse_hex(value)
        elif field in ("speed", "intensity"):
            value = max(0.05, min(3.0, float(value)))
        else:
            value = str(value)
        if getattr(target, field) == value:
            return
        self._begin(f"{slot}.{field}")
        setattr(target, field, value)
        self._edited()

    @Slot()
    def previewStartup(self) -> None:
        """Play the effect at login once, on the keyboard and on screen."""
        if self._push.isActive():       # a late edit would cut the effect off
            self._push.stop()
            self._send_preview()
        self._daemon.preview_startup(json.dumps(self._p.startup.to_dict()))
        self._screen.play_startup()

    # ---------- service ----------
    def _on_status(self, status: dict) -> None:
        self._status = status
        self.statusChanged.emit()
        # Other programs and G keys change options too.
        options = {k: v for k, v in status.get("options", {}).items() if k in self._options}
        if {**self._options, **options} != self._options:
            self._options.update(options)
            self.optionsChanged.emit()

    def _on_switched(self, name: str, reason: str) -> None:
        # Follow automatic switches, but never away from unsaved work.
        if (reason.startswith("window:") or reason in ("gkey", "command", "schedule")) and not self._history.is_dirty(self._p):
            for i, p in enumerate(self._profiles):
                if p.name == name and i != self._index:
                    self._index = i
                    self._refresh()
                    break

    @Slot(str, "QVariant")
    def setOption(self, name: str, value) -> None:
        if isinstance(self._options.get(name), bool):
            value = bool(value)
        elif isinstance(self._options.get(name), int):
            value = int(value)
        self._options[name] = value
        self._daemon.set_option(name, json.dumps(value))
        self.optionsChanged.emit()

    @Slot(str)
    def setLayout(self, layout: str) -> None:
        """Choose the keyboard's layout; this window uses it when opened again."""
        self.setOption("layout", layout)
        self._daemon.restart()

    def shutdown(self) -> None:
        self.windowClosed()

    # ---------- properties ----------
    def _get_profiles(self):
        out = []
        for p in self._profiles:
            out.append({"name": p.name, "look": json.dumps(p.to_dict()),
                        "dirty": self._history.is_dirty(p)})
        return out

    def _get_profile(self):
        def anim(a):
            return {"name": a.name, "primary": css_color(a.primary), "secondary": css_color(a.secondary),
                    "speed": a.speed, "intensity": a.intensity}
        def area(keys):
            if keys is None:
                return "all"
            return next((g for g, members in KEY_GROUPS.items()
                         if keys == {k.address for k in members}), "chosen")
        p = self._p
        return {
            "layers": [{**anim(x.effect), "add": x.add, "area": area(x.keys),
                        "count": len(x.keys or ())} for x in p.layers],
            "name": p.name, "index": self._index, "dirty": self._history.is_dirty(p),
            "canUndo": self._history.can_undo(p), "canRedo": self._history.can_redo(p),
            "ambient": anim(p.ambient), "startup": anim(p.startup),
            "reactive": {"effect": p.reactive.effect, "color": css_color(p.reactive.color),
                         "intensity": p.reactive.intensity},
            "groups": [{"id": g, "label": label, "count": len(KEY_GROUPS[g]),
                        "color": css_color(p.group_colors.get(g, BLACK))}
                       for g, label in GROUP_LABELS.items()],
        }

    def _get_selection(self):
        chosen = self._keys.selection
        first = next((a for a in ALL_ADDRESSES if a in chosen), None)
        color = self._p.get_effective_color(first) if first is not None else (255, 255, 255)
        return {"count": len(chosen), "color": css_color(color)}

    screen = Property(QObject, lambda self: self._screen, constant=True)
    gkeys = Property(QObject, lambda self: self._gkeys, constant=True)
    rules = Property(QObject, lambda self: self._rules, constant=True)
    schedule = Property(QObject, lambda self: self._schedule, constant=True)
    login = Property(QObject, lambda self: self._login, constant=True)
    setup = Property(QObject, lambda self: self._setup, constant=True)
    tray = Property(QObject, lambda self: self._tray, constant=True)
    effects = Property("QVariantList", lambda self: [
        {"id": n, "label": d.split(" — ")[0] if n in LIVE_EFFECTS else n.capitalize(),
         "detail": d.split("—")[-1].strip(), "live": n in LIVE_EFFECTS}
        for n, d in get_animation_choices()], constant=True)
    starters = Property("QVariantList", lambda self: [
        {"name": name, "look": json.dumps(p.to_dict())} for name, p in starters().items()],
        constant=True)
    recentColors = Property("QStringList", lambda self: [f"#{c}" for c in self._recent],
                            notify=recentColorsChanged)
    # What the keys on screen were made for.
    shownLayout = Property(str, lambda self: LAYOUT, constant=True)
    maxLayers = Property(int, lambda self: MAX_LAYERS, constant=True)
    typingEffects = Property("QVariantList", lambda self: [
        {"id": i, "label": label} for i, label in TYPING], constant=True)
    transitions = Property("QVariantList", lambda self: [
        {"id": n, "label": n.replace("_", " ").capitalize()}
        for n, _ in get_transition_choices()], constant=True)
    profiles = Property("QVariantList", _get_profiles, notify=profilesChanged)
    profile = Property("QVariantMap", _get_profile, notify=profileChanged)
    selection = Property("QVariantMap", _get_selection, notify=selectionChanged)
    status = Property("QVariantMap", lambda self: self._status, notify=statusChanged)
    options = Property("QVariantMap", lambda self: dict(self._options), notify=optionsChanged)
    anyDirty = Property(bool, lambda self: any(map(self._history.is_dirty, self._profiles)),
                        notify=profilesChanged)
