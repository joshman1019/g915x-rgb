"""Find the keys that produce a character or key name, using libxkbcommon.

A macro sends evdev key codes, but what a key types depends on the keyboard
layout. Given the layout the compositor uses, this finds the key and the
modifier keys (Shift, AltGr) that produce a keysym.
"""

from __future__ import annotations

import ctypes
from dataclasses import dataclass

XKB_KEYCODE_OFFSET = 8              # xkb key codes are evdev codes plus 8
XKB_KEYMAP_FORMAT_TEXT_V1 = 1
XKB_KEYSYM_CASE_INSENSITIVE = 1
XKB_MOD_INVALID = 0xFFFFFFFF

# Keys that set each modifier, by the modifier's name in the keymap.
_MODIFIER_KEYSYMS = {
    "Shift": "Shift_L", "Control": "Control_L", "Mod1": "Alt_L", "Alt": "Alt_L",
    "Mod4": "Super_L", "Super": "Super_L",
    "Mod5": "ISO_Level3_Shift", "LevelThree": "ISO_Level3_Shift",
    "Mod3": "ISO_Level5_Shift", "LevelFive": "ISO_Level5_Shift",
}
# Real keys to prefer when layouts also put a modifier on a placeholder key.
_PREFERRED_KEYS = {"ISO_Level3_Shift": 100}    # KEY_RIGHTALT, labelled AltGr


class _RuleNames(ctypes.Structure):
    _fields_ = [(name, ctypes.c_char_p)
                for name in ("rules", "model", "layout", "variant", "options")]


def _load():
    lib = ctypes.CDLL("libxkbcommon.so.0")
    p, u32 = ctypes.c_void_p, ctypes.c_uint32
    for name, res, args in [
        ("xkb_context_new", p, [ctypes.c_int]), ("xkb_context_unref", None, [p]),
        ("xkb_keymap_new_from_string", p, [p, ctypes.c_char_p, ctypes.c_int, ctypes.c_int]),
        ("xkb_keymap_new_from_names", p, [p, ctypes.POINTER(_RuleNames), ctypes.c_int]),
        ("xkb_keymap_unref", None, [p]),
        ("xkb_keymap_min_keycode", u32, [p]), ("xkb_keymap_max_keycode", u32, [p]),
        ("xkb_keymap_num_layouts_for_key", u32, [p, u32]),
        ("xkb_keymap_num_levels_for_key", u32, [p, u32, u32]),
        ("xkb_keymap_key_get_syms_by_level", ctypes.c_int,
         [p, u32, u32, u32, ctypes.POINTER(ctypes.POINTER(u32))]),
        ("xkb_keymap_key_get_mods_for_level", ctypes.c_size_t,
         [p, u32, u32, u32, ctypes.POINTER(u32), ctypes.c_size_t]),
        ("xkb_keymap_num_mods", u32, [p]),
        ("xkb_keymap_mod_get_index", u32, [p, ctypes.c_char_p]),
        ("xkb_keysym_from_name", u32, [ctypes.c_char_p, ctypes.c_int]),
        ("xkb_utf32_to_keysym", u32, [u32]),
    ]:
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = res, args
    return lib


_lib = None


def _xkb():
    global _lib
    if _lib is None:
        _lib = _load()
    return _lib


def keysym_for_char(char: str) -> int:
    """The keysym that types a character, or 0 if there is none."""
    if char == "\n":
        return keysym_from_name("Return")
    if char == "\t":
        return keysym_from_name("Tab")
    return _xkb().xkb_utf32_to_keysym(ord(char))


def keysym_from_name(name: str) -> int:
    """The keysym called name (such as "Escape" or "F5"), or 0 if there is none."""
    xkb = _xkb()
    return (xkb.xkb_keysym_from_name(name.encode(), 0)
            or xkb.xkb_keysym_from_name(name.encode(), XKB_KEYSYM_CASE_INSENSITIVE))


@dataclass(frozen=True)
class Stroke:
    """A key, and the modifier keys held while pressing it, as evdev codes."""
    key: int
    modifiers: tuple[int, ...] = ()


class Keymap:
    """A keyboard layout, for looking up which keys produce a keysym."""

    def __init__(self, handle: int, context: int) -> None:
        self._handle, self._context = handle, context
        self._modifier_keys = self._find_modifier_keys()

    @classmethod
    def from_string(cls, text: str) -> Keymap:
        """A keymap in xkb's text format, as the compositor sends it."""
        xkb = _xkb()
        context = xkb.xkb_context_new(0)
        handle = xkb.xkb_keymap_new_from_string(
            context, text.encode(), XKB_KEYMAP_FORMAT_TEXT_V1, 0)
        return cls._made(handle, context)

    @classmethod
    def from_names(cls, layout: str = "", variant: str = "") -> Keymap:
        """A keymap built from a layout name, such as "de"; empty means the default."""
        xkb = _xkb()
        context = xkb.xkb_context_new(0)
        names = _RuleNames(b"evdev", b"pc105", layout.encode() or None,
                           variant.encode() or None, None)
        return cls._made(xkb.xkb_keymap_new_from_names(context, ctypes.byref(names), 0),
                         context)

    @classmethod
    def _made(cls, handle: int | None, context: int) -> Keymap:
        if not handle:
            _xkb().xkb_context_unref(context)
            raise ValueError("not a usable keyboard layout")
        return cls(handle, context)

    def __del__(self) -> None:
        if _lib is not None and getattr(self, "_handle", None):
            _lib.xkb_keymap_unref(self._handle)
            _lib.xkb_context_unref(self._context)

    def stroke(self, keysym: int, group: int = 0) -> Stroke | None:
        """The key and modifiers that produce keysym in a layout group, if any."""
        found = self._find(keysym, group, levels=None)
        if found is None:
            return None
        key, mask_choices = found
        for mask in mask_choices:
            modifiers = self._modifiers_for(mask)
            if modifiers is not None:
                return Stroke(key, modifiers)
        return None

    # ---------- lookups ----------
    def _keys(self):
        xkb = _xkb()
        return range(xkb.xkb_keymap_min_keycode(self._handle),
                     xkb.xkb_keymap_max_keycode(self._handle) + 1)

    def _find(self, keysym: int, group: int, levels: int | None):
        """The first key with keysym, preferring lower levels: (evdev code, mod masks)."""
        if not keysym:
            return None
        xkb = _xkb()
        syms = ctypes.POINTER(ctypes.c_uint32)()
        level = 0
        while levels is None or level < levels:
            seen_level = False
            for key in self._keys():
                layouts = xkb.xkb_keymap_num_layouts_for_key(self._handle, key)
                if not layouts:
                    continue
                layout = group if group < layouts else 0
                if level >= xkb.xkb_keymap_num_levels_for_key(self._handle, key, layout):
                    continue
                seen_level = True
                count = xkb.xkb_keymap_key_get_syms_by_level(
                    self._handle, key, layout, level, ctypes.byref(syms))
                if count == 1 and syms[0] == keysym:
                    masks = (ctypes.c_uint32 * 8)()
                    n = xkb.xkb_keymap_key_get_mods_for_level(
                        self._handle, key, layout, level, masks, len(masks))
                    return key - XKB_KEYCODE_OFFSET, list(masks[:n])
            if not seen_level:
                return None
            level += 1
        return None

    def _find_modifier_keys(self) -> dict[int, int]:
        """Each modifier's bit, mapped to an evdev key that sets it."""
        xkb, keys = _xkb(), {}
        for name, keysym_name in _MODIFIER_KEYSYMS.items():
            index = xkb.xkb_keymap_mod_get_index(self._handle, name.encode())
            if index == XKB_MOD_INVALID or (1 << index) in keys:
                continue
            keysym = keysym_from_name(keysym_name)
            preferred = _PREFERRED_KEYS.get(keysym_name)
            if preferred is not None and self._key_has(preferred, keysym):
                keys[1 << index] = preferred
            elif (found := self._find(keysym, 0, levels=1)) is not None:
                keys[1 << index] = found[0]
        return keys

    def _key_has(self, key: int, keysym: int) -> bool:
        """Whether an evdev key produces keysym without modifiers."""
        syms = ctypes.POINTER(ctypes.c_uint32)()
        count = _xkb().xkb_keymap_key_get_syms_by_level(
            self._handle, key + XKB_KEYCODE_OFFSET, 0, 0, ctypes.byref(syms))
        return count == 1 and syms[0] == keysym

    def _modifiers_for(self, mask: int) -> tuple[int, ...] | None:
        """The keys that set every modifier in mask, or None if one has no key."""
        keys = []
        bit = 1
        while bit <= mask:
            if mask & bit:
                if bit not in self._modifier_keys:
                    return None     # such as Caps Lock: a held key can't set it
                keys.append(self._modifier_keys[bit])
            bit <<= 1
        return tuple(keys)
