"""The European layout, which is chosen when a program starts."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SCRIPT = """
import json
from g915x_rgb import animation, keyboard_layout as layout, reactive
names = {k.name: k for k in layout.G915X_KEYS}
addresses = layout.ALL_ADDRESSES
for a in layout.G915X_KEYS:             # no key lies over another
    for b in layout.G915X_KEYS:
        assert a is b or a.x + a.w <= b.x + .01 or b.x + b.w <= a.x + .01 \\
            or a.y + a.h <= b.y + .01 or b.y + b.h <= a.y + .01, (a.name, b.name)
assert len(set(addresses)) == len(addresses)
assert set(animation.ALL_KEYS) == set(addresses)
print(json.dumps([len(addresses), "\\\\" in names, sorted({"#", "<"} & set(names)),
                  reactive.EVDEV_TO_ADDR.get(86) == 0x61]))
"""


def keys(tmp_path, config):
    (tmp_path / "g915x-rgb").mkdir()
    (tmp_path / "g915x-rgb/config.json").write_text(config)
    src = Path(__file__).resolve().parent.parent / "src"
    result = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, env={
        **os.environ, "XDG_CONFIG_HOME": str(tmp_path), "PYTHONPATH": str(src)})
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_iso_has_a_key_more(tmp_path):
    from g915x_rgb.keyboard_layout import ALL_ADDRESSES
    count = len(ALL_ADDRESSES)
    assert keys(tmp_path, '{"options": {"layout": "iso"}}') == f'[{count + 1}, false, ["#", "<"], true]'


def test_ansi_is_the_default(tmp_path):
    from g915x_rgb.keyboard_layout import ALL_ADDRESSES
    assert keys(tmp_path, "{}") == f'[{len(ALL_ADDRESSES)}, true, [], false]'
