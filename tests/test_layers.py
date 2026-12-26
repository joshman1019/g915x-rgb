"""Layers, live data, lock keys and the pictures that show them."""

from __future__ import annotations

import json

import pytest

from g915x_rgb import metrics
from g915x_rgb.animation import ANIMATIONS, DT, AnimationConfig
from g915x_rgb.keyboard_layout import ALL_ADDRESSES, KEY_GROUPS
from g915x_rgb.layers import EffectPlayer, update_layers
from g915x_rgb.profile import AnimationProfile, LayerProfile, Profile, duplicate_profile
from g915x_rgb.renderer import Renderer

FKEYS = frozenset(k.address for k in KEY_GROUPS["fkeys"])
RED = dict.fromkeys(ALL_ADDRESSES, (200, 0, 0))


@pytest.fixture
def steady():
    """An effect that shows its primary color on every key."""
    def play(cfg):
        while True:
            yield dict.fromkeys(ALL_ADDRESSES, cfg.primary), DT
    ANIMATIONS["steady"] = ("test", play)
    yield lambda color, **kw: LayerProfile(AnimationProfile(name="steady", primary=color), **kw)
    del ANIMATIONS["steady"]


def test_layers_cover_or_add_light_on_their_keys(steady):
    player = EffectPlayer()
    none = AnimationProfile()
    frame = player.frame(RED, none, [steady((0, 0, 90), keys=FKEYS)], 0.0)
    assert {frame[a] for a in FKEYS} == {(0, 0, 90)}
    assert {frame[a] for a in set(ALL_ADDRESSES) - FKEYS} == {(200, 0, 0)}
    frame = player.frame(RED, none, [steady((90, 0, 90), add=True)], 0.0)
    assert set(frame.values()) == {(200, 0, 90)}
    assert set(RED.values()) == {(200, 0, 0)}


def test_editing_a_layer_does_not_start_it_again(steady):
    first = update_layers([], [steady((1, 1, 1)), LayerProfile(AnimationProfile(name="comet"))])
    second = update_layers(first, [steady((2, 2, 2)), LayerProfile(AnimationProfile(name="fire"))])
    assert second[0] is first[0] and second[1] is not first[1]


def test_the_keyboard_shows_layers_but_not_over_a_one_shot(steady):
    r = Renderer(None)
    r.set_base(RED)
    r.set_layers([steady((0, 50, 0), keys=FKEYS)])
    assert r._compose(0.0)[min(FKEYS)] == (0, 50, 0)
    r.play_one_shot("steady", AnimationConfig(primary=(9, 9, 9)))
    assert set(r._compose(0.0).values()) == {(9, 9, 9)}


def test_layers_are_saved_and_copied(home):
    p = Profile(name="A", layers=[
        LayerProfile(AnimationProfile(name="comet", speed=2.0), keys=FKEYS, add=True),
        LayerProfile(AnimationProfile(name="fire"))])
    assert Profile.load(p.save()).layers == p.layers
    copy = duplicate_profile(p, "B")
    copy.layers[0].add = False
    assert p.layers[0].add
    old = {k: v for k, v in p.to_dict().items() if k != "layers"}
    assert Profile.from_dict(old).layers == []


def test_a_bar_fills_its_keys_from_the_left(monkeypatch):
    for value, lit in ((0.0, 0), (0.5, 6), (1.0, 12)):
        monkeypatch.setattr("g915x_rgb.animation.memory_use", lambda value=value: value)
        frame = next(ANIMATIONS["memory"][1](AnimationConfig(keys=FKEYS)))[0]
        assert set(frame) == FKEYS
        assert abs(sum(max(c) > 0 for c in frame.values()) - lit) <= 1


def test_metrics_read_this_computer():
    assert 0 <= metrics.CpuLoad()() <= 1
    assert 0 < metrics.memory_use() < 1

    def broken():
        raise OSError
    assert metrics.Metric(broken)() == 0.0


def test_lock_keys_light_up_while_on(tmp_path, monkeypatch):
    from g915x_rgb import lock_keys
    from g915x_rgb.keyboard_layout import KEY_BY_NAME

    def light(name, product, on):
        (tmp_path / name / "device/id").mkdir(parents=True)
        (tmp_path / name / "device/id/vendor").write_text("046d\n")
        (tmp_path / name / "device/id/product").write_text(product)
        (tmp_path / name / "brightness").write_text(on)
    monkeypatch.setattr(lock_keys, "LEDS", tmp_path)
    light("input1::capslock", "c123", "1")          # another keyboard
    light("input2::capslock", "c359", "0")
    keys = lock_keys.LockKeys()
    keys.set_colors({"caps_lock_color": "ff0000", "num_lock_color": ""})
    assert keys.lit == {}
    (tmp_path / "input2::capslock/brightness").write_text("1")
    keys.poll()
    assert keys.lit == {KEY_BY_NAME["Caps"].address: (255, 0, 0)}
    (tmp_path / "input2::capslock/brightness").unlink()
    keys.poll()
    assert keys.lit == {}


def test_lock_colors_must_be_colors(home):
    from g915x_rgb.config import set_option
    assert set_option("caps_lock_color", "00ff00") and set_option("caps_lock_color", "")
    assert not set_option("caps_lock_color", "green")


def test_layers_are_edited_with_undo(editor):
    editor.addLayer()
    editor.setLayerArea(0, "fkeys")
    editor.setEffect("layer0", "name", "fire")
    layer = editor.profile["layers"][0]
    assert (layer["name"], layer["area"], layer["add"]) == ("fire", "fkeys", True)
    editor.setLayerArea(0, "selected")                  # nothing selected: unchanged
    assert editor.profile["layers"][0]["area"] == "fkeys"
    editor.keyClicked(4, False)
    editor.setLayerArea(0, "selected")
    assert (editor.profile["layers"][0]["area"], editor.profile["layers"][0]["count"]) == ("chosen", 1)
    for _ in range(10):
        editor.addLayer()
    assert len(editor.profile["layers"]) == editor.maxLayers
    while editor.profile["canUndo"]:
        editor.undo()
    assert editor.profile["layers"] == []


def test_a_thumbnail_moves_only_while_playing(editor):
    from g915x_rgb.thumbnail import Thumbnail
    t = Thumbnail()
    t.look = editor.profiles[0]["look"]
    assert set(t._frame.values()) == {(255, 0, 0)}
    t.playing = True
    assert not t._timer.isActive()                      # nothing moves in it
    t.look = editor.effectLook("ambient", "fire")
    assert t._timer.isActive() and json.loads(t.look)["ambient"]["name"] == "fire"
    t.playing = False
    assert not t._timer.isActive()
