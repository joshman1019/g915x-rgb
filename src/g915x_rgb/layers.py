"""Effects drawn over each other: a background, and layers on some or all keys."""

from __future__ import annotations

from collections.abc import Iterable

from .animation import ANIMATIONS, AnimationConfig, AnimationSource, Frame
from .profile import AnimationProfile, LayerProfile


def effect_config(effect: AnimationProfile) -> AnimationConfig:
    return AnimationConfig(primary=effect.primary, secondary=effect.secondary,
                           speed=effect.speed, intensity=effect.intensity)


class Layer:
    """One playing effect, on its keys."""

    def __init__(self, profile: LayerProfile) -> None:
        self.name = profile.effect.name
        self._source = AnimationSource(self.name, effect_config(profile.effect))
        self.update(profile)

    def update(self, profile: LayerProfile) -> None:
        """Change its settings without starting over."""
        effect, cfg = profile.effect, self._source.cfg
        cfg.primary, cfg.secondary = effect.primary, effect.secondary
        cfg.speed, cfg.intensity = effect.speed, effect.intensity
        cfg.keys, self._add = profile.keys, profile.add

    def draw(self, frame: Frame, now: float) -> None:
        """Draw over a frame: covering its colors, or adding light to them."""
        keys = self._source.cfg.keys
        for a, color in self._source.frame(now).items():
            if a in frame and (keys is None or a in keys):
                frame[a] = tuple(map(max, frame[a], color)) if self._add else color


def update_layers(playing: list[Layer], profiles: Iterable[LayerProfile]) -> list[Layer]:
    """Layers for these profiles, going on with those that already play the same effect."""
    result = []
    for i, profile in enumerate(p for p in profiles if p.effect.name in ANIMATIONS):
        if i < len(playing) and playing[i].name == profile.effect.name:
            playing[i].update(profile)
            result.append(playing[i])
        else:
            result.append(Layer(profile))
    return result


class EffectPlayer:
    """Draws a background effect with its layers, for pictures on screen."""

    def __init__(self) -> None:
        self._layers: list[Layer] = []

    def frame(self, colors: Frame, background: AnimationProfile,
              layers: Iterable[LayerProfile], now: float) -> Frame:
        frame = dict(colors)
        self._layers = update_layers(self._layers, [LayerProfile(background), *layers])
        for layer in self._layers:
            layer.draw(frame, now)
        return frame

    def restart(self) -> None:
        self._layers = []
