"""Following the active window on Hyprland and Sway, with stand-ins for both."""

from __future__ import annotations

import json
import socket
import threading

import pytest

gi = pytest.importorskip("gi.repository")
from g915x_rgb import window_sources as ws  # noqa: E402

GLib = gi.GLib


class Desktop:
    """A socket that hands each client that connects to a function, on a thread."""

    def __init__(self, path, serve):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._socket = socket.socket(socket.AF_UNIX)
        self._socket.bind(str(path))
        self._socket.listen()
        threading.Thread(target=self._run, args=(serve,), daemon=True).start()

    def _run(self, serve):
        client, _ = self._socket.accept()
        with client:
            serve(client)


@pytest.fixture
def seen():
    return []


def run_until(seen, count):
    context, tries = GLib.MainContext.default(), []
    timer = GLib.timeout_add(20, lambda: tries.append(1) or True)
    while len(seen) < count and len(tries) < 150:
        context.iteration(True)
    GLib.source_remove(timer)


def read_requests(client):
    """Wait for both of the app's requests, as Sway would before it hangs up."""
    received = b""
    while not received.endswith(b'["window"]'):
        received += client.recv(1000)


def sway(kind, content):
    payload = json.dumps(content).encode()
    return ws.SwaySource.HEADER.pack(ws.SwaySource.MAGIC, len(payload), kind) + payload


def test_hyprland(tmp_path, monkeypatch, seen):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "Hyprland")
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    asked = []

    def answer(client):
        asked.append(client.recv(100))
        client.sendall(b'{"class": "kitty", "title": "fish"}')

    def events(client):
        client.sendall(b"workspace>>2\nactivewindow>>firefox,A, b\nactive")
        client.sendall("window>>kitty,vim ✳\nactivewindow>>,\n".encode())
        client.recv(1)
    Desktop(tmp_path / "hypr/abc/.socket.sock", answer)
    Desktop(tmp_path / "hypr/abc/.socket2.sock", events)
    source = ws.window_source(lambda *window: seen.append(window))
    assert source.start() and asked == [b"j/activewindow"]
    run_until(seen, 3)
    source.stop()
    assert seen == [("kitty", "fish"), ("firefox", "A, b"), ("kitty", "vim ✳")]


def test_sway(tmp_path, monkeypatch, seen):
    monkeypatch.setenv("SWAYSOCK", str(tmp_path / "sway.sock"))
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "sway")
    window = ws.SwaySource.WINDOW_EVENT

    def serve(client):
        read_requests(client)
        client.sendall(sway(4, {"nodes": [{"focused": False, "nodes": [
            {"focused": True, "pid": 7, "app_id": "foot", "name": "fish"}]}]}))
        client.sendall(sway(2, {"success": True}))
        x11 = sway(window, {"change": "focus", "container": {
            "app_id": None, "window_properties": {"class": "Steam"}, "name": "Library"}})
        client.sendall(x11[:20])
        client.sendall(x11[20:])
        for focused in (False, True):
            client.sendall(sway(window, {"change": "title", "container": {
                "app_id": "foot", "name": f"focused {focused}", "focused": focused}}))
        client.recv(1)
    Desktop(tmp_path / "sway.sock", serve)
    source = ws.window_source(lambda *w: seen.append(w))
    assert source.start()
    run_until(seen, 3)
    source.stop()
    assert seen == [("foot", "fish"), ("Steam", "Library"), ("foot", "focused True")]


def test_a_desktop_that_closes_or_is_missing_does_no_harm(tmp_path, monkeypatch, seen):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.delenv("SWAYSOCK", raising=False)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "sway")
    assert not ws.window_source(print).start()
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    assert ws.window_source(print) is None

    def serve(client):
        read_requests(client)
        client.sendall(sway(4, {}) + sway(2, {}))
    Desktop(tmp_path / "sway-ipc.1.sock", serve)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "sway")
    source = ws.window_source(lambda *w: seen.append(w))
    assert source.start()
    for _ in range(100):
        if source._socket is None:
            break
        GLib.MainContext.default().iteration(True)
    assert source._socket is None and seen == []
