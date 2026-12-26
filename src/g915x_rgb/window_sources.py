"""Reports the active window, on each desktop that can tell.

* KWin (KDE Plasma 5 and 6) runs a small script that calls the service.
* Hyprland and Sway report changes on a socket of their own.
"""

from __future__ import annotations

import json
import logging
import os
import socket
import struct
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from gi.repository import GLib

logger = logging.getLogger("g915x.window_sources")

WindowChanged = Callable[[str, str], None]      # application class, title


class WindowSource(Protocol):
    def start(self) -> bool: ...
    def stop(self) -> None: ...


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


class _SocketSource:
    """Reads events from a socket on the main loop."""

    def __init__(self, path: Path | None, changed: WindowChanged) -> None:
        self._path = path
        self._changed = changed
        self._socket: socket.socket | None = None
        self._watch = 0
        self._buffer = b""

    def start(self) -> bool:
        if self._path is None:
            logger.warning("the desktop's socket was not found")
            return False
        try:
            self._socket = self._connect(self._path)
            self._subscribe(self._socket)
        except (OSError, ValueError) as e:
            logger.warning("cannot follow the active window: %s", e)
            self.stop()
            return False
        self._socket.setblocking(False)
        self._watch = GLib.io_add_watch(
            self._socket.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, self._ready)
        return True

    def stop(self) -> None:
        if self._watch:
            GLib.source_remove(self._watch)
            self._watch = 0
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    @staticmethod
    def _connect(path: Path) -> socket.socket:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(2)
        try:
            s.connect(str(path))
        except OSError:
            s.close()
            raise
        return s

    def _ready(self, _fd, _condition) -> bool:
        try:
            data = self._socket.recv(65536)
        except BlockingIOError:
            return True
        except OSError:
            data = b""
        if not data:
            logger.info("the desktop closed its socket")
            self._watch = 0             # returning False removes it
            self.stop()
            return False
        self._buffer += data
        try:
            self._read_events()
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            logger.warning("unreadable event: %s", e)
        return True

    def _subscribe(self, s: socket.socket) -> None:
        """Ask for events if needed, and report the window that is active now."""
        raise NotImplementedError

    def _read_events(self) -> None:
        """Take whole events from the buffer."""
        raise NotImplementedError


class HyprlandSource(_SocketSource):
    def _subscribe(self, s: socket.socket) -> None:
        # Every client gets all events; requests go to the socket next to it.
        with self._connect(self._path.with_name(".socket.sock")) as request:
            request.sendall(b"j/activewindow")
            reply = b"".join(iter(lambda: request.recv(65536), b""))
        window = json.loads(reply)
        if window:
            self._changed(window.get("class", ""), window.get("title", ""))

    def _read_events(self) -> None:
        while b"\n" in self._buffer:
            line, self._buffer = self._buffer.split(b"\n", 1)
            event, _, data = line.decode(errors="replace").partition(">>")
            # Sent for a new title of the active window too.
            if event == "activewindow":
                win_class, _, title = data.partition(",")
                if win_class or title:
                    self._changed(win_class, title)


class SwaySource(_SocketSource):
    """Speaks the i3 IPC protocol: a header with the length and type, then JSON."""

    MAGIC = b"i3-ipc"
    HEADER = struct.Struct("=6sII")
    SUBSCRIBE, GET_TREE = 2, 4
    WINDOW_EVENT = 0x80000003

    def _send(self, s: socket.socket, kind: int, payload: bytes = b"") -> None:
        s.sendall(self.HEADER.pack(self.MAGIC, len(payload), kind) + payload)

    def _messages(self):
        """Whole messages in the buffer, as type and content."""
        while len(self._buffer) >= self.HEADER.size:
            magic, length, kind = self.HEADER.unpack_from(self._buffer)
            if magic != self.MAGIC:
                self._buffer = b""
                raise ValueError("not an i3 IPC message")
            end = self.HEADER.size + length
            if len(self._buffer) < end:
                return
            payload, self._buffer = self._buffer[self.HEADER.size:end], self._buffer[end:]
            yield kind, json.loads(payload)

    def _subscribe(self, s: socket.socket) -> None:
        self._send(s, self.GET_TREE)
        self._send(s, self.SUBSCRIBE, b'["window"]')
        waiting = {self.GET_TREE, self.SUBSCRIBE}
        while waiting:
            data = s.recv(65536)
            if not data:
                raise OSError("the connection was closed")
            self._buffer += data
            for kind, content in self._messages():
                waiting.discard(kind)
                if kind == self.GET_TREE and (window := self._focused(content)):
                    self._report(window)
                elif kind == self.WINDOW_EVENT:
                    self._event(content)

    def _focused(self, node: dict) -> dict | None:
        if node.get("focused"):
            return node if node.get("pid") else None    # an empty workspace has none
        for child in (*node.get("nodes", ()), *node.get("floating_nodes", ())):
            if found := self._focused(child):
                return found
        return None

    def _report(self, window: dict) -> None:
        old = window.get("window_properties") or {}     # applications that use X11
        self._changed(window.get("app_id") or old.get("class") or "", window.get("name") or "")

    def _event(self, content: dict) -> None:
        window = content["container"]
        if content["change"] == "focus" or (content["change"] == "title" and window.get("focused")):
            self._report(window)

    def _read_events(self) -> None:
        for kind, content in self._messages():
            if kind == self.WINDOW_EVENT:
                self._event(content)


def detect_compositor() -> str:
    """The desktop: "kwin", "hyprland", "sway" or "unknown"."""
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    for part, name in (("kde", "kwin"), ("hyprland", "hyprland"), ("sway", "sway")):
        if part in desktop:
            return name
    return "unknown"


def _newest(pattern: str) -> Path | None:
    """The socket made last: services do not always get the variable that names it."""
    found = Path(os.environ.get("XDG_RUNTIME_DIR", "/nonexistent")).glob(pattern)
    return max(found, key=lambda p: p.stat().st_mtime, default=None)


def window_source(changed: WindowChanged) -> WindowSource | None:
    """What reports the active window here, if anything can."""
    desktop = detect_compositor()
    if desktop == "kwin":
        return KWinSource(Path(__file__).resolve().parent / "kwin_active_window.js")
    if desktop == "hyprland":
        instance = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") or "*"
        return HyprlandSource(_newest(f"hypr/{instance}/.socket2.sock"), changed)
    if desktop == "sway":
        path = os.environ.get("SWAYSOCK")
        return SwaySource(Path(path) if path else _newest("sway-ipc.*.sock"), changed)
    return None
