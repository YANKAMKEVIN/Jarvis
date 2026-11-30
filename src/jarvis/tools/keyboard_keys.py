"""Key tables for KeyboardTools: allowed keys and hotkeys, macOS key codes and aliases."""

from __future__ import annotations

SAFE_KEYS = {
    "enter",
    "escape",
    "tab",
    "space",
    "arrow_up",
    "arrow_down",
    "arrow_left",
    "arrow_right",
}


SAFE_HOTKEYS = {
    ("command", "a"),
    ("command", "c"),
    ("command", "v"),
    ("command", "z"),
    ("command", "shift", "z"),
    ("command", "f"),
    ("command", "s"),
}


KEY_CODES = {
    "enter": 36,
    "escape": 53,
    "tab": 48,
    "space": 49,
    "arrow_up": 126,
    "arrow_down": 125,
    "arrow_left": 123,
    "arrow_right": 124,
    # backspace is intentionally absent from SAFE_KEYS, so it is never reachable
    # through the generic press_key/validate_key path. Its key code lives here
    # only for the restricted delete_backward primitive below.
    "backspace": 51,
}


KEY_ALIASES = {
    "enter": "enter",
    "return": "enter",
    "retour": "enter",
    "entree": "enter",
    "escape": "escape",
    "esc": "escape",
    "echap": "escape",
    "tab": "tab",
    "tabulation": "tab",
    "space": "space",
    "espace": "space",
    "arrowup": "arrow_up",
    "arrow_up": "arrow_up",
    "up": "arrow_up",
    "haut": "arrow_up",
    "fleche_haut": "arrow_up",
    "arrowdown": "arrow_down",
    "arrow_down": "arrow_down",
    "down": "arrow_down",
    "bas": "arrow_down",
    "fleche_bas": "arrow_down",
    "arrowleft": "arrow_left",
    "arrow_left": "arrow_left",
    "left": "arrow_left",
    "gauche": "arrow_left",
    "fleche_gauche": "arrow_left",
    "arrowright": "arrow_right",
    "arrow_right": "arrow_right",
    "right": "arrow_right",
    "droite": "arrow_right",
    "fleche_droite": "arrow_right",
}


HOTKEY_KEY_ALIASES = {
    **KEY_ALIASES,
    "a": "a",
    "c": "c",
    "v": "v",
    "z": "z",
    "f": "f",
    "s": "s",
    "q": "q",
    "w": "w",
    "delete": "delete",
    "del": "delete",
    "backspace": "backspace",
    "suppr": "delete",
}


MODIFIER_ALIASES = {
    "cmd": "command",
    "commande": "command",
    "command": "command",
    "ctrl": "control",
    "control": "control",
    "option": "option",
    "alt": "option",
    "shift": "shift",
    "maj": "shift",
}
