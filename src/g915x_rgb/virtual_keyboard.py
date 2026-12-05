"""Send key presses to the desktop through the RemoteDesktop portal and libei.

The portal asks the person once for permission to control the keyboard and
returns a restore token, so later sessions start without asking. Each token
works once, so the new one is saved every time. Everything runs on the GLib
main loop: portal replies and libei events arrive as callbacks, never by waiting.

A session opens when a macro first needs it and closes after a quiet minute.
"""

from __future__ import annotations

import ctypes
import itertools
import logging
import mmap
import os
from collections import deque
from typing import Callable

import dbus
from gi.repository import GLib

from .config import get_portal_token, set_portal_token
from .macros import KeyEvent
from .xkb import Keymap

logger = logging.getLogger("g915x.virtual_keyboard")

PORTAL = "org.freedesktop.portal.Desktop"
PORTAL_PATH = "/org/freedesktop/portal/desktop"
REMOTE_DESKTOP = "org.freedesktop.portal.RemoteDesktop"
KEYBOARD_DEVICE = 1             # portal device type
PERSIST_UNTIL_REVOKED = 2       # portal persist_mode
RESPONSE_CANCELLED = 1          # the person declined the permission prompt

IDLE_SECONDS = 60               # close the session after this long unused
EVENT_INTERVAL_MS = 3           # between key events, so applications keep up

# Permission states, as shown on the G keys page.
ASKING, GRANTED, DENIED, UNAVAILABLE = "asking", "granted", "denied", "unavailable"

# libei 1.6 (libei.h)
_EVENT_DISCONNECT, _EVENT_SEAT_ADDED = 2, 3
_EVENT_DEVICE_ADDED, _EVENT_DEVICE_REMOVED = 5, 6
_EVENT_DEVICE_PAUSED, _EVENT_DEVICE_RESUMED, _EVENT_KEYBOARD_MODIFIERS = 7, 8, 9
_CAP_KEYBOARD = 1 << 2
_KEYMAP_TYPE_XKB = 1

# A plan turns the keyboard's layout and layout group into key events.
Plan = Callable[[Keymap, int], list[KeyEvent]]


def _load_libei():
    lib = ctypes.CDLL("libei.so.1")
    p, u32, u64, i = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint64, ctypes.c_int
    for name, res, args in [
        ("ei_new_sender", p, [p]), ("ei_unref", p, [p]),
        ("ei_configure_name", None, [p, ctypes.c_char_p]),
        ("ei_setup_backend_fd", i, [p, i]), ("ei_get_fd", i, [p]),
        ("ei_dispatch", None, [p]), ("ei_get_event", p, [p]), ("ei_now", u64, [p]),
        ("ei_event_get_type", i, [p]), ("ei_event_unref", p, [p]),
        ("ei_event_get_seat", p, [p]), ("ei_event_get_device", p, [p]),
        ("ei_event_keyboard_get_xkb_group", u32, [p]),
        ("ei_device_ref", p, [p]), ("ei_device_unref", p, [p]),
        ("ei_device_has_capability", ctypes.c_bool, [p, i]),
        ("ei_device_keyboard_get_keymap", p, [p]),
        ("ei_keymap_get_type", i, [p]), ("ei_keymap_get_fd", i, [p]),
        ("ei_keymap_get_size", ctypes.c_size_t, [p]),
        ("ei_device_start_emulating", None, [p, u32]), ("ei_device_stop_emulating", None, [p]),
        ("ei_device_frame", None, [p, u64]),
        ("ei_device_keyboard_key", None, [p, u32, ctypes.c_bool]),
    ]:
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = res, args
    lib.ei_seat_bind_capabilities.restype = None     # variadic, NULL-terminated
    return lib


class VirtualKeyboard:
    """Types key events into the focused window, once the person allows it."""

    def __init__(self, bus: dbus.Bus, on_access: Callable[[str], None]) -> None:
        self._bus = bus
        self._on_access = on_access
        self.access = ""
        self._plans: deque[Plan] = deque()
        self._events: deque[KeyEvent] = deque()
        self._tokens = itertools.count()
        self._opening = False
        self._session = ""
        self._lib = None
        self._ei = None
        self._watch = 0
        self._device = None
        self._ready = False
        self._sequence = 0
        self._keymap: Keymap | None = None
        self._group = 0
        self._sending = 0
        self._idle = 0

    # ---------- public ----------
    def prepare(self) -> None:
        """Open a session now, asking for permission if needed, without typing."""
        self._open()

    def send(self, plan: Plan) -> None:
        """Type plan's key events as soon as the keyboard is ready."""
        if self.access == DENIED:
            logger.info("macro skipped: typing is not allowed")
            return
        self._plans.append(plan)
        if self._ready:
            self._run_plans()
        else:
            self._open()

    def retry(self) -> None:
        """Ask for permission again after it was declined."""
        if self.access in (DENIED, UNAVAILABLE):
            self._set_access("")
        self._open()

    def close(self) -> None:
        """End the session; the next macro opens a new one."""
        for source in (self._watch, self._sending, self._idle):
            if source:
                GLib.source_remove(source)
        self._watch = self._sending = self._idle = 0
        if self._device is not None:
            self._lib.ei_device_unref(self._device)
            self._device = None
        if self._ei is not None:
            self._lib.ei_unref(self._ei)
            self._ei = None
        if self._session:
            try:
                self._bus.get_object(PORTAL, self._session).Close(
                    dbus_interface="org.freedesktop.portal.Session",
                    reply_handler=lambda: None, error_handler=lambda _e: None)
            except dbus.DBusException:
                pass
            self._session = ""
        self._ready = self._opening = False
        self._events.clear()

    # ---------- portal ----------
    def _set_access(self, access: str) -> None:
        if access != self.access:
            self.access = access
            self._on_access(access)

    def _open(self) -> None:
        if self._opening or self._session or self.access == DENIED:
            return
        self._opening = True
        if not get_portal_token():
            self._set_access(ASKING)
        self._request("CreateSession", [], {"session_handle_token": self._token()},
                      self._session_created)

    def _token(self) -> str:
        return f"g915x_rgb_{os.getpid()}_{next(self._tokens)}"

    def _request(self, method: str, args: list, options: dict, done) -> None:
        """Call a portal method; done(results) runs when its Request responds."""
        token = self._token()
        sender = self._bus.get_unique_name()[1:].replace(".", "_")
        path = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"

        def response(code, results) -> None:
            match.remove()
            if code == RESPONSE_CANCELLED:
                self._failed(DENIED, f"{method}: permission declined")
            elif code != 0:
                self._failed(UNAVAILABLE, f"{method}: portal response {code}")
            else:
                done(results)

        def error(e) -> None:
            match.remove()
            self._failed(UNAVAILABLE, e)

        match = self._bus.add_signal_receiver(
            response, "Response", "org.freedesktop.portal.Request", PORTAL, path)
        try:
            portal = self._bus.get_object(PORTAL, PORTAL_PATH)
            getattr(portal, method)(
                *args, dbus.Dictionary({**options, "handle_token": token}, signature="sv"),
                dbus_interface=REMOTE_DESKTOP, reply_handler=lambda _path: None,
                error_handler=error)
        except dbus.DBusException as e:
            error(e)

    def _session_created(self, results) -> None:
        self._session = str(results["session_handle"])
        options = {"types": dbus.UInt32(KEYBOARD_DEVICE),
                   "persist_mode": dbus.UInt32(PERSIST_UNTIL_REVOKED)}
        if token := get_portal_token():
            options["restore_token"] = token
        self._request("SelectDevices", [self._session], options, self._devices_selected)

    def _devices_selected(self, _results) -> None:
        self._request("Start", [self._session, ""], {}, self._started)

    def _started(self, results) -> None:
        if token := results.get("restore_token"):
            try:
                set_portal_token(str(token))
            except OSError as e:
                logger.warning("could not save the typing permission: %s", e)
        if not int(results.get("devices", 0)) & KEYBOARD_DEVICE:
            self._failed(DENIED, "the keyboard was not allowed")
            return
        try:
            self._bus.get_object(PORTAL, PORTAL_PATH).ConnectToEIS(
                self._session, dbus.Dictionary({}, signature="sv"),
                dbus_interface=REMOTE_DESKTOP,
                reply_handler=lambda fd: self._connect(fd.take()),
                error_handler=lambda e: self._failed(UNAVAILABLE, e))
        except dbus.DBusException as e:
            self._failed(UNAVAILABLE, e)

    def _failed(self, access: str, reason) -> None:
        logger.warning("typing unavailable: %s", reason)
        self._plans.clear()
        self.close()
        self._set_access(access)

    # ---------- libei ----------
    def _connect(self, fd: int) -> None:
        try:
            self._lib = self._lib or _load_libei()
        except OSError as e:
            os.close(fd)
            self._failed(UNAVAILABLE, e)
            return
        self._ei = self._lib.ei_new_sender(None)
        self._lib.ei_configure_name(self._ei, b"G915 X Lighting")
        if self._lib.ei_setup_backend_fd(self._ei, fd) != 0:
            self._failed(UNAVAILABLE, "libei could not use the portal's connection")
            return
        self._watch = GLib.io_add_watch(self._lib.ei_get_fd(self._ei),
                                        GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self._dispatch)

    def _dispatch(self, _fd, condition) -> bool:
        if condition & (GLib.IO_HUP | GLib.IO_ERR):
            self._watch = 0
            self.close()
            return False
        lib = self._lib
        lib.ei_dispatch(self._ei)
        while event := lib.ei_get_event(self._ei):
            kind = lib.ei_event_get_type(event)
            if kind == _EVENT_SEAT_ADDED:
                lib.ei_seat_bind_capabilities(ctypes.c_void_p(lib.ei_event_get_seat(event)),
                                              ctypes.c_int(_CAP_KEYBOARD), ctypes.c_void_p(None))
            elif kind == _EVENT_DEVICE_ADDED and self._device is None:
                device = lib.ei_event_get_device(event)
                if lib.ei_device_has_capability(device, _CAP_KEYBOARD):
                    self._device = lib.ei_device_ref(device)
                    self._keymap = self._read_keymap(device)
            elif kind == _EVENT_DEVICE_RESUMED and self._device is not None:
                self._ready = True
                self._opening = False
                self._set_access(GRANTED)
                self._run_plans()
            elif kind == _EVENT_DEVICE_PAUSED:
                self._ready = False
            elif kind == _EVENT_KEYBOARD_MODIFIERS:
                self._group = lib.ei_event_keyboard_get_xkb_group(event)
            elif kind in (_EVENT_DEVICE_REMOVED, _EVENT_DISCONNECT):
                lib.ei_event_unref(event)
                self._watch = 0
                self.close()
                return False
            lib.ei_event_unref(event)
        return True

    def _read_keymap(self, device) -> Keymap:
        """The layout KWin uses, or the default layout if it doesn't say."""
        lib = self._lib
        keymap = lib.ei_device_keyboard_get_keymap(device)
        if keymap and lib.ei_keymap_get_type(keymap) == _KEYMAP_TYPE_XKB:
            size = lib.ei_keymap_get_size(keymap)
            try:
                with mmap.mmap(lib.ei_keymap_get_fd(keymap), size,
                               prot=mmap.PROT_READ) as data:
                    return Keymap.from_string(data[:size].rstrip(b"\0").decode())
            except (OSError, ValueError) as e:
                logger.warning("could not read the keyboard layout: %s", e)
        return Keymap.from_names()

    # ---------- typing ----------
    def _run_plans(self) -> None:
        while self._plans:
            plan = self._plans.popleft()
            try:
                self._events.extend(plan(self._keymap, self._group))
            except ValueError as e:
                logger.warning("macro skipped: %s", e)
        if self._events and not self._sending:
            self._sequence += 1
            self._lib.ei_device_start_emulating(self._device, self._sequence)
            self._sending = GLib.timeout_add(EVENT_INTERVAL_MS, self._send_next)
        self._wait_idle()

    def _send_next(self) -> bool:
        if not self._ready or not self._events:
            self._lib.ei_device_stop_emulating(self._device)
            self._lib.ei_dispatch(self._ei)
            self._sending = 0
            self._wait_idle()
            return False
        key, pressed = self._events.popleft()
        self._lib.ei_device_keyboard_key(self._device, key, pressed)
        self._lib.ei_device_frame(self._device, self._lib.ei_now(self._ei))
        self._lib.ei_dispatch(self._ei)
        return True

    def _wait_idle(self) -> None:
        if self._idle:
            GLib.source_remove(self._idle)

        def idle() -> bool:
            self._idle = 0
            if not self._sending:
                self.close()
            return False

        self._idle = GLib.timeout_add_seconds(IDLE_SECONDS, idle)
