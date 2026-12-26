#!/usr/bin/env python3
"""
Generate high-DPI PNG layout images for all 11 layers of
keyboards/crkbd/keymaps/rhruiz4 directly by preprocessing keymap.c.
"""

from __future__ import annotations

import math
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

def get_repo_root() -> Path:
    out = subprocess.check_output(["qmk", "config", "user.overlay_dir"], text=True)
    for line in out.splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() == "user.overlay_dir":
            value = value.strip()
            if value and value != "None":
                return Path(value).expanduser().resolve()
    raise RuntimeError(
        f"Could not determine repo root from `qmk config user.overlay_dir`: {out!r}"
    )


REPO_ROOT = get_repo_root()
KEYMAP_DIR = REPO_ROOT / "keyboards/crkbd/keymaps/rhruiz4"
OUT_DIR = KEYMAP_DIR / "layouts"

# ---------------------------------------------------------------------------
# Fonts (with automatic glyph fallback so no tofu boxes ever appear)
# ---------------------------------------------------------------------------
FONT_SANS_BOLD = "/Library/Fonts/SF-Compact-Rounded-Bold.otf"
FONT_SANS_SEMI = "/Library/Fonts/SF-Compact-Rounded-Semibold.otf"
FONT_SANS_MED = "/Library/Fonts/SF-Compact-Rounded-Medium.otf"
FONT_SANS_REG = "/Library/Fonts/SF-Pro-Display-Regular.otf"
FONT_MONO = "/System/Library/Fonts/SFNSMono.ttf"
FONT_SYMBOLS = "/System/Library/Fonts/Apple Symbols.ttf"
FONT_MENLO = "/System/Library/Fonts/Menlo.ttc"

_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
_NOTDEF_CACHE: dict[tuple[str, int], bytes] = {}
_GLYPH_OK_CACHE: dict[tuple[str, str], bool] = {}


def load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    key = (path, size)
    if key not in _FONT_CACHE:
        _FONT_CACHE[key] = ImageFont.truetype(path, size)
    return _FONT_CACHE[key]


def font_has_glyph(path: str, ch: str) -> bool:
    if ord(ch) < 128:
        return True
    key = (path, ch)
    if key not in _GLYPH_OK_CACHE:
        f = load_font(path, 32)
        nf_key = (path, 32)
        if nf_key not in _NOTDEF_CACHE:
            _NOTDEF_CACHE[nf_key] = bytes(f.getmask("\uffff"))
        b = bytes(f.getmask(ch))
        _GLYPH_OK_CACHE[key] = len(b) > 0 and b != _NOTDEF_CACHE[nf_key]
    return _GLYPH_OK_CACHE[key]


def pick_font_for_char(ch: str, primary: str, size: int) -> ImageFont.FreeTypeFont:
    for candidate in (primary, FONT_SANS_SEMI, FONT_SYMBOLS, FONT_MENLO):
        if font_has_glyph(candidate, ch):
            return load_font(candidate, size)
    return load_font(primary, size)


def measure_text_runs(text: str, primary: str, size: int) -> tuple[float, list[tuple[str, ImageFont.FreeTypeFont, float]]]:
    runs: list[tuple[str, ImageFont.FreeTypeFont, float]] = []
    total = 0.0
    i = 0
    while i < len(text):
        f = pick_font_for_char(text[i], primary, size)
        j = i + 1
        while j < len(text) and pick_font_for_char(text[j], primary, size) is f:
            j += 1
        seg = text[i:j]
        w = f.getlength(seg)
        runs.append((seg, f, w))
        total += w
        i = j
    return total, runs


def draw_text_centered(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    text: str,
    primary: str,
    size: int,
    fill: tuple[int, int, int, int],
    optical_self: bool = False,
) -> None:
    if not text:
        return
    total_w, runs = measure_text_runs(text, primary, size)
    x = cx - total_w / 2.0
    pf = load_font(primary, size)
    ascent, descent = pf.getmetrics()
    if optical_self and len(runs) == 1:
        seg, f, _ = runs[0]
        bb = f.getbbox(seg)
        if bb and (bb[3] - bb[1]) > 0:
            y = cy - (bb[1] + bb[3]) / 2.0
            draw.text((x, y), seg, font=f, fill=fill)
            return
    hb = pf.getbbox("H")
    if hb:
        y = cy - (hb[1] + hb[3]) / 2.0
    else:
        y = cy - (ascent - descent) / 2.0
    for seg, f, w in runs:
        # Center fallback glyph vertically relative to primary cap-height
        if f is not pf:
            fhb = f.getbbox(seg)
            if fhb and hb:
                dy = (hb[1] + hb[3]) / 2.0 - (fhb[1] + fhb[3]) / 2.0
            else:
                fascent, _ = f.getmetrics()
                dy = ascent - fascent
        else:
            dy = 0.0
        draw.text((x, y + dy), seg, font=f, fill=fill)
        x += w


# ---------------------------------------------------------------------------
# Color helpers
# ---------------------------------------------------------------------------
def hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def rgba(rgb: tuple[int, int, int], a: int = 255) -> tuple[int, int, int, int]:
    return (rgb[0], rgb[1], rgb[2], a)


def mix(c1: tuple[int, int, int], c2: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


# Theme palette (dark anodized slate + actual accents from users/rhruiz/colors.h)
BG = hex_rgb("#0e1117")
PLATE_BG = hex_rgb("#141923")
PLATE_BORDER = hex_rgb("#242c3d")
CAP_BASE = hex_rgb("#222836")
CAP_TOP_HI = hex_rgb("#353f54")
CAP_SHADOW = hex_rgb("#07090d")
TEXT_MAIN = hex_rgb("#eef2f8")
TEXT_DIM = hex_rgb("#94a3b8")
TEXT_MUTED = hex_rgb("#5b667a")

LAYER_META = {
    "_QWER":    (0,  "QWERTY",                  "Default base layer · Home-row mods enabled",                           "#cbd5e1"),
    "_CODH":    (1,  "Colemak Mod-D",           "Alternate base layer (DH left, Colemak right) · Switch via Config",      "#5eead4"),
    "_GAME":    (2,  "Game",                    "QWERTY without home-row mods · Toggle via Config (TG_GAME)",             "#f472b6"),
    "_GAMELWR": (3,  "Game Lower",              "Numbers, F1–F5, arrow keys · Hold/tap OSL(GLWR) from Game",            "#22d3ee"),
    "_LWR":     (4,  "Lower",                   "Symbols & programming macros · Hold MO(LWR) (left thumb middle)",        "#0ffffb"),
    "_RSE":     (5,  "Raise",                   "Numbers & navigation · Hold MO(RSE) (right thumb middle)",               "#ff8000"),
    "_AUG":     (6,  "Adjust (Tri-layer)",      "Extended nav, media & macros · Hold Lower + Raise simultaneously",       "#4ade80"),
    "_CFG":     (7,  "Config",                  "RGB, base layout, OS nav, bootloader · Toggle from Adjust (TG_CFG)",     "#c084fc"),
    "_NUM":     (8,  "Numpad & Mouse (Right)",  "Right-hand numpad & left-hand mouse · Toggle top inner right key",       "#f97316"),
    "_NUML":    (9,  "Numpad & Mouse (Left)",   "Left-hand numpad & right-hand mouse · Toggle top inner left key",        "#fb923c"),
    "_FUNC":    (10, "Function Keys",           "F1–F12 & sticky modifiers · One-shot OSL(FUNC) from Raise",              "#47a7ed"),
}

# Category accent colors
CAT_COLORS = {
    "normal": (CAP_BASE, CAP_TOP_HI, TEXT_MAIN, TEXT_DIM),
    "mod":    (hex_rgb("#1c2230"), hex_rgb("#323c52"), hex_rgb("#d6deeb"), hex_rgb("#8e9cb3")),
    "macro":  (hex_rgb("#1e2138"), hex_rgb("#6366f1"), hex_rgb("#dbe2ff"), hex_rgb("#9ca7e8")),
    "nav":    (hex_rgb("#172630"), hex_rgb("#38bdf8"), hex_rgb("#daf2ff"), hex_rgb("#7dc9ee")),
    "media":  (hex_rgb("#281e2c"), hex_rgb("#e879f9"), hex_rgb("#f7dcff"), hex_rgb("#cc8cd9")),
    "rgb":    (hex_rgb("#261c36"), hex_rgb("#a855f7"), hex_rgb("#ebd8ff"), hex_rgb("#c496f0")),
    "mouse":  (hex_rgb("#1a2538"), hex_rgb("#60a5fa"), hex_rgb("#dceaff"), hex_rgb("#8ab8f5")),
    "danger": (hex_rgb("#3a151c"), hex_rgb("#f43f5e"), hex_rgb("#ffd1d9"), hex_rgb("#f58ea0")),
    "accent": (hex_rgb("#1d2a2d"), hex_rgb("#2dd4bf"), hex_rgb("#ccfbf1"), hex_rgb("#7ddbd0")),
    "trans":  (hex_rgb("#131720"), hex_rgb("#222a3a"), hex_rgb("#434e63"), hex_rgb("#353e50")),
    "none":   (hex_rgb("#10141c"), hex_rgb("#1e2533"), hex_rgb("#3d475a"), hex_rgb("#333c4d")),
    "empty":  (hex_rgb("#11151d"), hex_rgb("#1b212e"), hex_rgb("#2e3748"), hex_rgb("#2e3748")),
}


@dataclass
class KeySpec:
    tap: str = ""
    hold: str = ""
    sub: str = ""         # secondary/shifted/win line
    cat: str = "normal"   # key category
    accent: Optional[str] = None  # override accent hex (for layer keys)
    mono: bool = False
    icon: Optional[str] = None    # custom vector icon name
    badge: str = ""       # tiny top-right badge (e.g., "TG", "MO", "OSL", "LT")
    shifted: str = ""     # tiny top-left or top line for shifted macro


# ---------------------------------------------------------------------------
# Keycode display map
# ---------------------------------------------------------------------------
def parse_keycode(raw: str) -> KeySpec:
    raw = raw.strip()
    if raw == "__EMPTY__":
        return KeySpec(cat="empty")
    if raw == "_______" or raw == "KC_TRNS":
        return KeySpec(tap="▽", cat="trans")
    if raw == "KC_NO":
        return KeySpec(tap="×", cat="none")

    # Simple direct map
    SIMPLE: dict[str, KeySpec] = {
        "KC_TAB":   KeySpec(tap="⇥", sub="Tab", cat="mod"),
        "KC_BSPC":  KeySpec(tap="⌫", sub="Bksp", cat="mod"),
        "KC_DEL":   KeySpec(tap="⌦", sub="Del", cat="mod"),
        "KC_ENT":   KeySpec(tap="⏎", sub="Enter", cat="mod"),
        "KC_ENTER": KeySpec(tap="⏎", sub="Enter", cat="mod"),
        "KC_ESC":   KeySpec(tap="⎋", sub="Esc", cat="mod"),
        "KC_SPACE": KeySpec(tap="␣", sub="Space", cat="mod"),
        "KC_SPC":   KeySpec(tap="␣", sub="Space", cat="mod"),
        "KC_LSFT":  KeySpec(tap="⇧", sub="Shift", cat="mod"),
        "KC_RSFT":  KeySpec(tap="⇧", sub="Shift", cat="mod"),
        "KC_LGUI":  KeySpec(tap="⌘", sub="GUI", cat="mod"),
        "KC_RGUI":  KeySpec(tap="⌘", sub="GUI", cat="mod"),
        "KC_LALT":  KeySpec(tap="⌥", sub="Alt", cat="mod"),
        "KC_RALT":  KeySpec(tap="⌥", sub="Alt", cat="mod"),
        "KC_LCTL":  KeySpec(tap="⌃", sub="Ctrl", cat="mod"),
        "KC_RCTL":  KeySpec(tap="⌃", sub="Ctrl", cat="mod"),
        "KC_CAPS":  KeySpec(tap="⇪", sub="Caps", cat="mod"),
        "CW_TOGG":  KeySpec(tap="Caps", sub="Word", cat="accent"),
        "KC_NUM":   KeySpec(tap="Num", sub="Lock", cat="mod"),
        "KC_INS":   KeySpec(tap="Ins", cat="mod"),
        "KC_PSCR":  KeySpec(tap="PrtSc", cat="mod"),
        "KC_SCRL":  KeySpec(tap="ScrLk", cat="mod"),
        "KC_PAUS":  KeySpec(tap="Pause", cat="mod"),
        "KC_LEFT":  KeySpec(tap="←", cat="nav"),
        "KC_DOWN":  KeySpec(tap="↓", cat="nav"),
        "KC_UP":    KeySpec(tap="↑", cat="nav"),
        "KC_RGHT":  KeySpec(tap="→", cat="nav"),
        "KC_PGUP":  KeySpec(tap="PgUp", sub="Page ↑", cat="nav"),
        "KC_PGDN":  KeySpec(tap="PgDn", sub="Page ↓", cat="nav"),
        # Punctuation / symbols
        "KC_SCLN":  KeySpec(tap=";", sub=":"),
        "KC_QUOT":  KeySpec(tap="'", sub='"'),
        "KC_DQUO":  KeySpec(tap='"'),
        "KC_COMM":  KeySpec(tap=",", sub="<"),
        "KC_DOT":   KeySpec(tap=".", sub=">"),
        "KC_SLSH":  KeySpec(tap="/", sub="?"),
        "KC_BSLS":  KeySpec(tap="\\"),
        "KC_GRV":   KeySpec(tap="`"),
        "KC_TILD":  KeySpec(tap="~"),
        "KC_EXLM":  KeySpec(tap="!"),
        "KC_AT":    KeySpec(tap="@"),
        "KC_HASH":  KeySpec(tap="#"),
        "KC_DLR":   KeySpec(tap="$"),
        "KC_PERC":  KeySpec(tap="%"),
        "KC_CIRC":  KeySpec(tap="^"),
        "KC_AMPR":  KeySpec(tap="&"),
        "KC_ASTR":  KeySpec(tap="*"),
        "KC_LPRN":  KeySpec(tap="("),
        "KC_RPRN":  KeySpec(tap=")"),
        "KC_LCBR":  KeySpec(tap="{"),
        "KC_RCBR":  KeySpec(tap="}"),
        "KC_LBRC":  KeySpec(tap="["),
        "KC_RBRC":  KeySpec(tap="]"),
        "KC_MINS":  KeySpec(tap="-"),
        "KC_PLUS":  KeySpec(tap="+"),
        "KC_EQL":   KeySpec(tap="="),
        "KC_UNDS":  KeySpec(tap="_"),
        "KC_PIPE":  KeySpec(tap="|"),
        "KC_COLN":  KeySpec(tap=":"),
        "KC_LT":    KeySpec(tap="<"),
        "KC_GT":    KeySpec(tap=">"),
        "KC_QUES":  KeySpec(tap="?"),
        # Special consumer / globe
        "KC_GLBE":  KeySpec(icon="globe", sub="Globe", cat="mod"),
        # Macros (from users/rhruiz/macros.c)
        "KC_PDIR":  KeySpec(tap="../", cat="macro", mono=True, badge="M"),
        "KC_EPIP":  KeySpec(tap="|>", shifted="{||}", sub="Elixir pipe", cat="macro", mono=True, badge="M"),
        "KC_FARW":  KeySpec(tap="=>", shifted="<>", sub="Fat arrow", cat="macro", mono=True, badge="M"),
        "KC_ARRW":  KeySpec(tap="->", shifted="<-", sub="Arrow", cat="macro", mono=True, badge="M"),
        "KC_TQUO":  KeySpec(tap="```", sub="Code fence", cat="macro", mono=True, badge="M"),
        "KC_K8S":   KeySpec(tap="kubectl", sub="macro", cat="macro", mono=True, badge="M"),
        "KC_GRET":  KeySpec(tap="Olar!", sub="Greeting", cat="macro", badge="M"),
        "KC_MAKE":  KeySpec(tap="qmk", sub="⇧flash · ⌃j8", cat="macro", badge="M"),
        # Copy/Paste dual key (from nav_keys.c)
        "KC_CCCP":  KeySpec(tap="Paste", hold="Copy", cat="nav", badge="T/H"),
        # OS-aware navigation keys (from users/rhruiz/nav_keys.c)
        "KC_CTAB":  KeySpec(tap="App", sub="⌘⇥ / ⌥⇥", cat="nav"),
        "NV_NWIN":  KeySpec(tap="Win", sub="⌘` / ⌥`", cat="nav"),
        "NV_TAP":   KeySpec(tap="Prev Tab", sub="⌘{ / ^PgU", cat="nav"),
        "NV_TAN":   KeySpec(tap="Next Tab", sub="⌘} / ^PgD", cat="nav"),
        "NV_BCK":   KeySpec(tap="Back", sub="⌘[ / ⌥←", cat="nav"),
        "NV_FWD":   KeySpec(tap="Fwd", sub="⌘] / ⌥→", cat="nav"),
        "NV_DELW":  KeySpec(tap="Del Wd", sub="⌥⌫ / ^⌫", cat="nav"),
        "NV_SCSH":  KeySpec(tap="Shot", sub="⇧⌘3 / ⇧Prt", cat="nav"),
        "NV_WSCH":  KeySpec(tap="WinShot", sub="⇧⌘4 / Prt", cat="nav"),
        "NV_BOL":   KeySpec(tap="Start", sub="⌘← / Home", cat="nav"),
        "NV_EOL":   KeySpec(tap="End", sub="⌘→ / End", cat="nav"),
        "NV_SCTP":  KeySpec(tap="Top", sub="⌘↑ / Home", cat="nav"),
        "NV_SCBT":  KeySpec(tap="Bottom", sub="⌘↓ / End", cat="nav"),
        "NV_WLFT":  KeySpec(tap="Wd ←", sub="⌥← / ^←", cat="nav"),
        "NV_WRGH":  KeySpec(tap="Wd →", sub="⌥→ / ^→", cat="nav"),
        # Mod + key combos
        "LSFT(KC_TAB)":          KeySpec(tap="⇧⇥", sub="Prev focus", cat="nav"),
        "LSFT(KC_LCTL)":         KeySpec(tap="⇧⌃", sub="S-Ctrl", cat="mod"),
        "LALT(LSFT(KC_SPACE))":  KeySpec(tap="⌥⇧␣", sub="Launcher", cat="nav"),
        # Media keys
        "KC_MUTE":  KeySpec(icon="mute", sub="Mute", cat="media"),
        "KC_VOLD":  KeySpec(icon="vold", sub="Vol −", cat="media"),
        "KC_VOLU":  KeySpec(icon="volu", sub="Vol +", cat="media"),
        "KC_EJCT":  KeySpec(tap="⏏", sub="Eject", cat="media"),
        "KC_MRWD":  KeySpec(icon="rew", sub="Prev", cat="media"),
        "KC_MFFD":  KeySpec(icon="ffw", sub="Next", cat="media"),
        "KC_MPLY":  KeySpec(icon="play", sub="Play", cat="media"),
        # RGB / OLED / Config
        "UG_TOGG":  KeySpec(tap="RGB", sub="Toggle", cat="rgb"),
        "UG_NEXT":  KeySpec(tap="Mode", sub="Next", cat="rgb"),
        "UG_SATU":  KeySpec(tap="Sat +", cat="rgb"),
        "UG_VALU":  KeySpec(tap="Val +", cat="rgb"),
        "UG_HUEU":  KeySpec(tap="Hue +", cat="rgb"),
        "RM_SPDU":  KeySpec(tap="Spd +", sub="RGB", cat="rgb"),
        "RM_SPDD":  KeySpec(tap="Spd −", sub="RGB", cat="rgb"),
        "KC_OLBR":  KeySpec(tap="OLED", sub="Bright ±", cat="rgb"),
        "KC_LAYO":  KeySpec(tap="Layout", sub="Cycle", cat="accent"),
        "KC_LAY0":  KeySpec(tap="QWER", sub="Base 0", cat="accent", accent=LAYER_META["_QWER"][3]),
        "KC_LAY1":  KeySpec(tap="CODH", sub="Base 1", cat="accent", accent=LAYER_META["_CODH"][3]),
        "KC_NOS":   KeySpec(tap="OS Nav", sub="Mac/Win", cat="accent"),
        "QK_BOOT":  KeySpec(tap="BOOT", sub="Flash", cat="danger"),
        # Mouse keys
        "MS_UP":    KeySpec(tap="↑", sub="Mouse", cat="mouse"),
        "MS_DOWN":  KeySpec(tap="↓", sub="Mouse", cat="mouse"),
        "MS_LEFT":  KeySpec(tap="←", sub="Mouse", cat="mouse"),
        "MS_RGHT":  KeySpec(tap="→", sub="Mouse", cat="mouse"),
        "MS_WHLU":  KeySpec(tap="Whl ↑", cat="mouse"),
        "MS_WHLD":  KeySpec(tap="Whl ↓", cat="mouse"),
        "MS_BTN1":  KeySpec(tap="Btn 1", sub="Left clk", cat="mouse"),
        "MS_BTN2":  KeySpec(tap="Btn 2", sub="Right clk", cat="mouse"),
        # Tri-layer thumbs
        "TL_LOWR":  KeySpec(tap="LWR", hold="Hold", cat="layer", accent=LAYER_META["_LWR"][3], badge="MO"),
        "TL_UPPR":  KeySpec(tap="RSE", hold="Hold", cat="layer", accent=LAYER_META["_RSE"][3], badge="MO"),
    }
    if raw in SIMPLE:
        return SIMPLE[raw]

    # Single letters & digits
    m = re.fullmatch(r"KC_([A-Z0-9])", raw)
    if m:
        return KeySpec(tap=m.group(1))

    # Function keys
    m = re.fullmatch(r"KC_(F\d+)", raw)
    if m:
        return KeySpec(tap=m.group(1), cat="accent", accent=LAYER_META["_FUNC"][3])

    # Layer Toggle / OSL / MO
    m = re.fullmatch(r"(TG|OSL|MO)\((_\w+)\)", raw)
    if m:
        kind, lname = m.group(1), m.group(2)
        short = {
            "_QWER": "QWER", "_CODH": "CODH", "_GAME": "GAME",
            "_GAMELWR": "GLWR", "_LWR": "LWR", "_RSE": "RSE",
            "_AUG": "AUG", "_CFG": "CFG", "_NUM": "NUM",
            "_NUML": "NUML", "_FUNC": "FUNC",
        }[lname]
        sub = {"TG": "Toggle", "OSL": "One-shot", "MO": "Hold"}[kind]
        return KeySpec(tap=short, sub=sub, cat="layer", accent=LAYER_META[lname][3], badge=kind)

    # Layer-Tap LT(_LAYER, KC_KEY)
    m = re.fullmatch(r"LT\((_\w+),\s*(\w+)\)", raw)
    if m:
        lname, kraw = m.group(1), m.group(2)
        tap_spec = parse_keycode(kraw)
        short = {"_LWR": "LWR", "_RSE": "RSE", "_CFG": "CFG", "_NUM": "NUM"}.get(lname, lname[1:])
        return KeySpec(tap=tap_spec.tap, hold=short, cat="layer", accent=LAYER_META[lname][3], badge="LT")

    # Mod-Tap e.g. LCTL_T(KC_A), LSFT_T(KC_SPACE)
    m = re.fullmatch(r"(LCTL|RCTL|LSFT|RSFT|LALT|RALT|LGUI|RGUI)_T\((\w+)\)", raw)
    if m:
        mod_sym = {
            "LCTL": "⌃", "RCTL": "⌃",
            "LSFT": "⇧", "RSFT": "⇧",
            "LALT": "⌥", "RALT": "⌥",
            "LGUI": "⌘", "RGUI": "⌘",
        }[m.group(1)]
        tap_spec = parse_keycode(m.group(2))
        cat = "mod" if m.group(2) in ("KC_ESC", "KC_SPACE", "KC_ENTER", "KC_BSPC", "KC_TAB") else "normal"
        return KeySpec(tap=tap_spec.tap, hold=mod_sym, cat=cat)

    return KeySpec(tap=raw.replace("KC_", ""))


# ---------------------------------------------------------------------------
# Preprocess keymap.c with clang -E (compiler-exact macro expansion!)
# ---------------------------------------------------------------------------
def load_layers_from_source() -> dict[str, dict[str, list[str]]]:
    stub = r"""
#define HOME_ROW_MODS
#define TRI_LAYER_ENABLE
#define LAYOUT_split_3x6_3(a0,a1,a2,a3,a4,a5,b0,b1,b2,b3,b4,b5,a6,a7,a8,a9,a10,a11,b6,b7,b8,b9,b10,b11,a12,a13,a14,a15,a16,a17,b12,b13,b14,b15,b16,b17,t0,t1,t2,t3,t4,t5) \
  ROW0_L[a0,a1,a2,a3,a4,a5,__EMPTY__] ROW0_R[__EMPTY__,b0,b1,b2,b3,b4,b5] \
  ROW1_L[a6,a7,a8,a9,a10,a11,__EMPTY__] ROW1_R[__EMPTY__,b6,b7,b8,b9,b10,b11] \
  ROW2_L[a12,a13,a14,a15,a16,a17] ROW2_R[b12,b13,b14,b15,b16,b17] \
  THM_L[t0,t1,t2] THM_R[t3,t4,t5]
#define LAYOUT_split_3x6_3_ex2(a0,a1,a2,a3,a4,a5,ex0,ex1,b0,b1,b2,b3,b4,b5,a6,a7,a8,a9,a10,a11,ex2,ex3,b6,b7,b8,b9,b10,b11,a12,a13,a14,a15,a16,a17,b12,b13,b14,b15,b16,b17,t0,t1,t2,t3,t4,t5) \
  ROW0_L[a0,a1,a2,a3,a4,a5,ex0] ROW0_R[ex1,b0,b1,b2,b3,b4,b5] \
  ROW1_L[a6,a7,a8,a9,a10,a11,ex2] ROW1_R[ex3,b6,b7,b8,b9,b10,b11] \
  ROW2_L[a12,a13,a14,a15,a16,a17] ROW2_R[b12,b13,b14,b15,b16,b17] \
  THM_L[t0,t1,t2] THM_R[t3,t4,t5]
"""
    wh = (REPO_ROOT / "users/rhruiz/layouts/wrappers.h").read_text().replace("#pragma once", "")
    kh = (
        (REPO_ROOT / "users/rhruiz/layouts/keys.h")
        .read_text()
        .replace("#pragma once", "")
        .replace('#include "quantum/quantum_keycodes.h"', "")
    )
    kc = (KEYMAP_DIR / "keymap.c").read_text()
    m = re.search(r"(#define REVERSE_FIVE.*?)\n#if defined\(RGB_MATRIX_ENABLE\)", kc, re.S)
    assert m, "Could not locate keymaps[] block in keymap.c"
    src = stub + "\n" + wh + "\n" + kh + "\n" + m.group(1)
    out = subprocess.check_output(["clang", "-E", "-P", "-x", "c", "-"], input=src, text=True)
    arr = re.search(r"keymaps\[\]\[MATRIX_ROWS\]\[MATRIX_COLS\] = \{(.*)\};", out, re.S)
    assert arr, "Could not locate expanded keymaps[] array"

    layers: dict[str, dict[str, list[str]]] = {}
    for layer_m in re.finditer(r"\[(_\w+)\]\s*=\s*(ROW0_L\[.*?THM_R\[[^\]]*\])", arr.group(1), re.S):
        name = layer_m.group(1)
        body = re.sub(r"\s+", " ", layer_m.group(2))
        sections: dict[str, list[str]] = {}
        for sec, content in re.findall(r"(ROW\d_[LR]|THM_[LR])\[([^\]]*)\]", body):
            items = [x.strip() for x in re.split(r",(?![^(]*\))", content)]
            sections[sec] = items
        layers[name] = sections
    return layers


# ---------------------------------------------------------------------------
# Vector icons for media & globe (crisp at any scale)
# ---------------------------------------------------------------------------
def draw_icon(draw: ImageDraw.ImageDraw, icon: str, cx: float, cy: float, r: float, color: tuple[int, int, int, int]) -> None:
    sw = max(2, int(round(r * 0.16)))
    if icon == "globe":
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=color, width=sw)
        draw.ellipse((cx - r * 0.46, cy - r, cx + r * 0.46, cy + r), outline=color, width=sw)
        draw.line((cx - r, cy, cx + r, cy), fill=color, width=sw)
        draw.line((cx - r * 0.85, cy - r * 0.48, cx + r * 0.85, cy - r * 0.48), fill=color, width=max(1, sw - 1))
        draw.line((cx - r * 0.85, cy + r * 0.48, cx + r * 0.85, cy + r * 0.48), fill=color, width=max(1, sw - 1))
    elif icon in ("mute", "vold", "volu"):
        # Speaker cone shifted slightly left
        sx = cx - r * 0.25 if icon != "mute" else cx - r * 0.2
        poly = [
            (sx - r * 0.55, cy - r * 0.32),
            (sx - r * 0.15, cy - r * 0.32),
            (sx + r * 0.28, cy - r * 0.72),
            (sx + r * 0.28, cy + r * 0.72),
            (sx - r * 0.15, cy + r * 0.32),
            (sx - r * 0.55, cy + r * 0.32),
        ]
        draw.polygon(poly, fill=color)
        if icon == "mute":
            dx = sx + r * 0.68
            d = r * 0.32
            draw.line((dx - d, cy - d, dx + d, cy + d), fill=color, width=sw)
            draw.line((dx - d, cy + d, dx + d, cy - d), fill=color, width=sw)
        else:
            draw.arc((sx - r * 0.05, cy - r * 0.45, sx + r * 0.75, cy + r * 0.45), -50, 50, fill=color, width=sw)
            if icon == "volu":
                draw.arc((sx - r * 0.25, cy - r * 0.78, sx + r * 1.05, cy + r * 0.78), -50, 50, fill=color, width=sw)
    elif icon == "play":
        # Play triangle + pause bars
        tri = [(cx - r * 0.82, cy - r * 0.62), (cx - r * 0.82, cy + r * 0.62), (cx + r * 0.08, cy)]
        draw.polygon(tri, fill=color)
        bw = r * 0.22
        draw.rounded_rectangle((cx + r * 0.22, cy - r * 0.60, cx + r * 0.22 + bw, cy + r * 0.60), radius=bw * 0.3, fill=color)
        draw.rounded_rectangle((cx + r * 0.60, cy - r * 0.60, cx + r * 0.60 + bw, cy + r * 0.60), radius=bw * 0.3, fill=color)
    elif icon == "rew":
        t1 = [(cx, cy - r * 0.56), (cx, cy + r * 0.56), (cx - r * 0.82, cy)]
        t2 = [(cx + r * 0.82, cy - r * 0.56), (cx + r * 0.82, cy + r * 0.56), (cx, cy)]
        draw.polygon(t1, fill=color)
        draw.polygon(t2, fill=color)
    elif icon == "ffw":
        t1 = [(cx - r * 0.82, cy - r * 0.56), (cx - r * 0.82, cy + r * 0.56), (cx, cy)]
        t2 = [(cx, cy - r * 0.56), (cx, cy + r * 0.56), (cx + r * 0.82, cy)]
        draw.polygon(t1, fill=color)
        draw.polygon(t2, fill=color)


# ---------------------------------------------------------------------------
# Keycap rendering (drawn flat on small transparent canvas, then rotated)
# ---------------------------------------------------------------------------
def draw_dashed_rounded_rect(
    draw: ImageDraw.ImageDraw,
    box: tuple[float, float, float, float],
    radius: float,
    color: tuple[int, int, int, int],
    width: int,
    dash: int,
    gap: int,
) -> None:
    x0, y0, x1, y1 = box
    # Draw straight dashed segments along sides; corner arcs solid faint
    def dashed_line(p0, p1):
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        dist = math.hypot(dx, dy)
        pos = 0.0
        while pos < dist:
            end = min(dist, pos + dash)
            sx = p0[0] + dx * (pos / dist)
            sy = p0[1] + dy * (pos / dist)
            ex = p0[0] + dx * (end / dist)
            ey = p0[1] + dy * (end / dist)
            draw.line((sx, sy, ex, ey), fill=color, width=width)
            pos += dash + gap

    dashed_line((x0 + radius, y0), (x1 - radius, y0))
    dashed_line((x0 + radius, y1), (x1 - radius, y1))
    dashed_line((x0, y0 + radius), (x0, y1 - radius))
    dashed_line((x1, y0 + radius), (x1, y1 - radius))
    d = radius * 2
    draw.arc((x0, y0, x0 + d, y0 + d), 180, 270, fill=color, width=width)
    draw.arc((x1 - d, y0, x1, y0 + d), 270, 360, fill=color, width=width)
    draw.arc((x0, y1 - d, x0 + d, y1), 90, 180, fill=color, width=width)
    draw.arc((x1 - d, y1 - d, x1, y1), 0, 90, fill=color, width=width)


def render_keycap(spec: KeySpec, w_px: int, h_px: int, S: int) -> Image.Image:
    pad = int(0.14 * w_px)
    cw, ch = w_px + pad * 2, h_px + pad * 2
    img = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x0, y0 = pad, pad
    x1, y1 = pad + w_px, pad + h_px
    r = int(0.14 * min(w_px, h_px))
    u = min(w_px, h_px)

    # Resolve colors
    if spec.cat == "layer" and spec.accent:
        acc = hex_rgb(spec.accent)
        fill = mix(CAP_BASE, acc, 0.22)
        border = mix(acc, (255, 255, 255), 0.12)
        fg = mix(acc, (255, 255, 255), 0.45)
        sub_fg = mix(acc, (255, 255, 255), 0.25)
    elif spec.accent and spec.cat == "accent":
        acc = hex_rgb(spec.accent)
        fill = mix(CAP_BASE, acc, 0.15)
        border = mix(acc, CAP_TOP_HI, 0.30)
        fg = mix(acc, (255, 255, 255), 0.55)
        sub_fg = mix(acc, TEXT_DIM, 0.45)
    else:
        fill, border, fg, sub_fg = CAT_COLORS.get(spec.cat, CAT_COLORS["normal"])

    if spec.cat == "empty":
        draw_dashed_rounded_rect(
            d, (x0 + 2 * S, y0 + 2 * S, x1 - 2 * S, y1 - 2 * S),
            r, rgba(border, 120), width=max(1, int(1.2 * S)), dash=4 * S, gap=4 * S
        )
        return img

    if spec.cat == "trans":
        d.rounded_rectangle((x0, y0, x1, y1), radius=r, fill=rgba(fill, 190))
        draw_dashed_rounded_rect(
            d, (x0 + 1 * S, y0 + 1 * S, x1 - 1 * S, y1 - 1 * S),
            r, rgba(border, 175), width=max(1, int(1.3 * S)), dash=5 * S, gap=4 * S
        )
        draw_text_centered(d, cw / 2, ch / 2, "▽", FONT_SYMBOLS, int(u * 0.26), rgba(fg, 165))
        return img

    if spec.cat == "none":
        d.rounded_rectangle((x0, y0, x1, y1), radius=r, fill=rgba(fill, 230), outline=rgba(border, 170), width=max(1, int(1.2 * S)))
        draw_text_centered(d, cw / 2, ch / 2, "×", FONT_SANS_MED, int(u * 0.28), rgba(fg, 170))
        return img

    # Drop shadow / skirt
    shadow_off = int(3.2 * S)
    d.rounded_rectangle((x0, y0 + shadow_off, x1, y1 + shadow_off), radius=r, fill=rgba(CAP_SHADOW, 170))

    # Outer skirt edge (slightly darker)
    skirt_col = mix(fill, (0, 0, 0), 0.32)
    d.rounded_rectangle((x0, y0, x1, y1), radius=r, fill=rgba(skirt_col), outline=rgba(border, 220), width=max(1, int(1.5 * S)))

    # Keycap dish (top surface shifted slightly up for tactile 3D look)
    inset_x = int(u * 0.04)
    inset_top = int(u * 0.03)
    inset_bot = int(u * 0.075)
    dish_r = max(4, r - inset_x)
    dish_col = mix(fill, (255, 255, 255), 0.04)
    d.rounded_rectangle(
        (x0 + inset_x, y0 + inset_top, x1 - inset_x, y1 - inset_bot),
        radius=dish_r,
        fill=rgba(dish_col),
    )

    # Subtle top specular line
    spec_line_col = mix(border, (255, 255, 255), 0.25)
    d.line((x0 + dish_r + inset_x, y0 + inset_top + 1, x1 - dish_r - inset_x, y0 + inset_top + 1), fill=rgba(spec_line_col, 70), width=max(1, int(1.0 * S)))

    cx = cw / 2.0
    dish_cy = (y0 + inset_top + y1 - inset_bot) / 2.0
    dish_h = (y1 - inset_bot) - (y0 + inset_top)

    # Optional tiny corner badge (e.g. TG / MO / OSL / LT / M)
    if spec.badge:
        bf = int(u * 0.125)
        bw, _ = measure_text_runs(spec.badge, FONT_SANS_BOLD, bf)
        bx = x1 - inset_x - bw / 2 - u * 0.055
        by = y0 + inset_top + u * 0.105
        badge_col = mix(border, (255, 255, 255), 0.25) if spec.cat == "layer" else sub_fg
        draw_text_centered(d, bx, by, spec.badge, FONT_SANS_BOLD, bf, rgba(badge_col, 200))

    # Optional shifted macro top label (pushed slightly below badge row)
    if spec.shifted:
        sf = int(u * 0.135)
        draw_text_centered(d, cx - (u * 0.04 if spec.badge else 0), y0 + inset_top + dish_h * 0.25, f"⇧ {spec.shifted}", FONT_MONO, sf, rgba(sub_fg, 225))

    # Custom vector icon
    if spec.icon:
        iy = dish_cy - dish_h * 0.11 if spec.sub else dish_cy
        draw_icon(d, spec.icon, cx, iy, u * 0.19, rgba(fg))
        if spec.sub:
            draw_text_centered(d, cx, dish_cy + dish_h * 0.26, spec.sub, FONT_SANS_MED, int(u * 0.155), rgba(sub_fg))
        return img

    # Choose tap font size dynamically to fit comfortably
    tap_font = FONT_MONO if spec.mono else FONT_SANS_BOLD
    tlen = len(spec.tap)
    is_small_punct = spec.tap in ("`", "'", '"', ",", ".", "~", "-", "_", "^", "```")
    if tlen <= 1:
        tap_sz = int(u * (0.48 if spec.tap in ("`", "'", '"', "^", "~", "-", "_") else 0.39))
    elif tlen == 2:
        tap_sz = int(u * 0.32)
    elif spec.tap == "```":
        tap_sz = int(u * 0.34)
    elif tlen == 3:
        tap_sz = int(u * 0.255)
    elif tlen == 4:
        tap_sz = int(u * 0.225)
    elif tlen <= 6:
        tap_sz = int(u * 0.195)
    else:
        tap_sz = int(u * 0.165)

    max_w = (w_px - inset_x * 2) * 0.86
    while tap_sz > int(u * 0.11):
        tw, _ = measure_text_runs(spec.tap, tap_font, tap_sz)
        if tw <= max_w:
            break
        tap_sz -= max(1, S)

    # Layout vertical positions cleanly based on what slots are populated
    if spec.hold and spec.shifted:
        tap_y = dish_cy + dish_h * 0.04
        hold_y = dish_cy + dish_h * 0.33
        draw_text_centered(d, cx, tap_y, spec.tap, tap_font, tap_sz, rgba(fg), optical_self=is_small_punct)
        draw_text_centered(d, cx, hold_y, spec.hold, FONT_SANS_SEMI, int(u * 0.18), rgba(sub_fg))
    elif spec.hold:
        tap_y = dish_cy - dish_h * 0.14
        hold_y = dish_cy + dish_h * 0.24
        draw_text_centered(d, cx, tap_y, spec.tap, tap_font, tap_sz, rgba(fg), optical_self=is_small_punct)
        hold_sz = int(u * 0.23) if len(spec.hold) == 1 else int(u * 0.155)
        hold_col = mix(border, (255, 255, 255), 0.30) if spec.cat == "layer" else hex_rgb("#94a3b8")
        # Draw subtle divider line between tap and hold on dual keys
        d.line((cx - u * 0.16, dish_cy + dish_h * 0.06, cx + u * 0.16, dish_cy + dish_h * 0.06), fill=rgba(border, 110), width=max(1, int(1.0 * S)))
        draw_text_centered(d, cx, hold_y, spec.hold, FONT_SANS_SEMI, hold_sz, rgba(hold_col))
    elif spec.sub and spec.shifted:
        tap_y = dish_cy + dish_h * 0.07
        sub_y = dish_cy + dish_h * 0.34
        draw_text_centered(d, cx, tap_y, spec.tap, tap_font, tap_sz, rgba(fg), optical_self=is_small_punct)
        sub_sz = int(u * 0.125)
        while sub_sz > int(u * 0.095):
            sw, _ = measure_text_runs(spec.sub, FONT_SANS_MED, sub_sz)
            if sw <= max_w:
                break
            sub_sz -= max(1, S)
        draw_text_centered(d, cx, sub_y, spec.sub, FONT_SANS_MED, sub_sz, rgba(sub_fg, 220))
    elif spec.sub:
        tap_y = dish_cy - dish_h * 0.11
        sub_y = dish_cy + dish_h * 0.23
        if spec.badge:
            tap_y += dish_h * 0.04
            sub_y += dish_h * 0.04
        draw_text_centered(d, cx, tap_y, spec.tap, tap_font, tap_sz, rgba(fg), optical_self=is_small_punct)
        sub_sz = int(u * 0.15)
        while sub_sz > int(u * 0.10):
            sw, _ = measure_text_runs(spec.sub, FONT_SANS_MED, sub_sz)
            if sw <= max_w * 1.04:
                break
            sub_sz -= max(1, S)
        draw_text_centered(d, cx, sub_y, spec.sub, FONT_SANS_MED, sub_sz, rgba(sub_fg, 230))
    else:
        tap_y = dish_cy + (dish_h * 0.04 if spec.badge else 0)
        draw_text_centered(d, cx, tap_y, spec.tap, tap_font, tap_sz, rgba(fg), optical_self=is_small_punct)

    return img


# ---------------------------------------------------------------------------
# Corne rev4.1 physical layout geometry (in key units 'u')
# ---------------------------------------------------------------------------
@dataclass
class KeyPlacement:
    cx: float
    cy: float
    w: float
    h: float
    angle: float  # degrees clockwise in PIL (note PIL rotate is CCW, so negate)
    section: str
    index: int


def build_corne_geometry() -> tuple[list[KeyPlacement], float, float]:
    # Column staggers (matching Corne rev4.1 ergonomic stagger)
    stagger_l = [0.42, 0.42, 0.16, 0.0, 0.16, 0.30, 0.30]
    total_half_w = 7.0  # 6 main cols + 1 extra inner ex2 col
    center_gap = 1.65
    total_w = total_half_w * 2 + center_gap

    keys: list[KeyPlacement] = []

    # Main rows (left & right)
    for row in range(3):
        sec_l = f"ROW{row}_L"
        sec_r = f"ROW{row}_R"
        ncols = 7 if row < 2 else 6
        for c in range(ncols):
            # Left half
            lx = c + 0.5
            ly = row + stagger_l[c] + 0.5
            keys.append(KeyPlacement(lx, ly, 0.91, 0.91, 0.0, sec_l, c))

            # Right half (mirror across total_w / 2)
            # In preprocessed data, ROW{r}_R[0] is inner ex2 (for r<2), or index col (for r=2)
            if row < 2:
                rx_col = c  # 0=innermost ex2, 6=outermost pinky
                rx = total_half_w + center_gap + c + 0.5
                ry = row + stagger_l[6 - c] + 0.5
            else:
                rx_col = c  # 0=index col (aligned with col 5 mirrored = x=half+gap+1.5)
                rx = total_half_w + center_gap + 1 + c + 0.5
                ry = row + stagger_l[5 - c] + 0.5
            keys.append(KeyPlacement(rx, ry, 0.91, 0.91, 0.0, sec_r, rx_col))

    # Thumb cluster (left half, curved ergonomic fan — clear of row 2)
    thumbs_l = [
        (3.85, 3.82, 0.91, 0.91, 0.0),    # THM_L[0]
        (4.86, 3.98, 0.91, 0.91, 12.0),   # THM_L[1]
        (5.96, 4.30, 0.91, 1.38, 24.0),   # THM_L[2] (1.5u vertical thumb key)
    ]
    for i, (cx, cy, w, h, ang) in enumerate(thumbs_l):
        keys.append(KeyPlacement(cx, cy, w, h, ang, "THM_L", i))
        # Mirror right thumb (index 2=innermost, 1=middle, 0=outermost)
        r_idx = 2 - i
        keys.append(KeyPlacement(total_w - cx, cy, w, h, -ang, "THM_R", r_idx))

    total_h = 5.25
    return keys, total_w, total_h


def draw_half_plate(draw: ImageDraw.ImageDraw, ox: float, oy: float, U: float, total_w: float, side: str, accent: tuple[int, int, int], S: int) -> None:
    """Draw subtle rounded PCB silhouette behind each split half."""
    def pt(x: float, y: float) -> tuple[float, float]:
        if side == "R":
            x = total_w - x
        return (ox + x * U, oy + y * U)

    outline_pts = [
        pt(-0.22, 0.25),
        pt(2.05, 0.02),
        pt(3.00, -0.22),
        pt(4.15, -0.10),
        pt(5.25, 0.08),
        pt(7.22, 0.08),
        pt(7.22, 2.52),
        pt(6.62, 2.58),
        pt(6.28, 3.35),
        pt(6.98, 3.85),
        pt(6.42, 5.24),
        pt(5.26, 4.82),
        pt(4.42, 4.60),
        pt(3.22, 4.50),
        pt(3.15, 3.70),
        pt(-0.22, 3.62),
    ]
    draw.polygon(outline_pts, fill=rgba(PLATE_BG), outline=rgba(PLATE_BORDER))
    # Thick crisp border pass
    for i in range(len(outline_pts)):
        draw.line((outline_pts[i], outline_pts[(i + 1) % len(outline_pts)]), fill=rgba(PLATE_BORDER), width=max(2, int(1.6 * S)))
    # Subtle glowing inner accent bar along the inner edge
    bar_pts = [pt(7.16, 0.45), pt(7.16, 2.15)]
    draw.line(bar_pts, fill=rgba(accent, 140), width=max(2, int(2.6 * S)))


# ---------------------------------------------------------------------------
# Full single-layer image renderer
# ---------------------------------------------------------------------------
def render_layer(layer_name: str, sections: dict[str, list[str]], scale_out: int = 1) -> Image.Image:
    S = 2  # 2x supersampling for crisp anti-aliased rendering
    U = 84 * S
    keys, kb_w_u, kb_h_u = build_corne_geometry()

    pad_x = 58 * S
    header_h = 98 * S
    footer_h = 62 * S
    pad_top_kb = 24 * S
    pad_bot_kb = 22 * S

    W = int(kb_w_u * U + pad_x * 2)
    H = int(header_h + pad_top_kb + kb_h_u * U + pad_bot_kb + footer_h)

    img = Image.new("RGBA", (W, H), rgba(BG))
    draw = ImageDraw.Draw(img)

    idx, title, subtitle, accent_hex = LAYER_META[layer_name]
    accent_rgb = hex_rgb(accent_hex)

    # Top accent hairline across the entire card
    draw.rectangle((0, 0, W, 4 * S), fill=rgba(accent_rgb, 215))

    # Header: layer pill badge
    pill_x0 = pad_x
    pill_y0 = 26 * S
    pill_txt = f"LAYER {idx}"
    pf_sz = 14 * S
    pw, _ = measure_text_runs(pill_txt, FONT_SANS_BOLD, pf_sz)
    pill_w = pw + 24 * S
    pill_h = 28 * S
    draw.rounded_rectangle(
        (pill_x0, pill_y0, pill_x0 + pill_w, pill_y0 + pill_h),
        radius=14 * S,
        fill=rgba(mix(BG, accent_rgb, 0.22)),
        outline=rgba(accent_rgb, 190),
        width=max(1, int(1.3 * S)),
    )
    draw_text_centered(draw, pill_x0 + pill_w / 2, pill_y0 + pill_h / 2, pill_txt, FONT_SANS_BOLD, pf_sz, rgba(mix(accent_rgb, (255, 255, 255), 0.35)))

    # Title next to pill
    tx = pill_x0 + pill_w + 16 * S
    tf = load_font(FONT_SANS_BOLD, 30 * S)
    draw.text((tx, 20 * S), title, font=tf, fill=rgba(TEXT_MAIN))

    # Subtitle
    sf = load_font(FONT_SANS_REG, 16 * S)
    draw.text((pad_x, 64 * S), subtitle, font=sf, fill=rgba(TEXT_DIM))

    # Right-aligned keyboard tag
    tag_txt = f"crkbd/rev4_1/standard  ·  rhruiz4  ·  {layer_name}"
    tag_f = load_font(FONT_MONO, 13 * S)
    tag_w = tag_f.getlength(tag_txt)
    draw.text((W - pad_x - tag_w, 34 * S), tag_txt, font=tag_f, fill=rgba(TEXT_MUTED))

    # Subtle divider under header
    draw.line((pad_x, header_h, W - pad_x, header_h), fill=rgba(PLATE_BORDER, 200), width=max(1, S))

    # Keyboard plates
    ox = pad_x
    oy = header_h + pad_top_kb
    draw_half_plate(draw, ox, oy, U, kb_w_u, "L", accent_rgb, S)
    draw_half_plate(draw, ox, oy, U, kb_w_u, "R", accent_rgb, S)

    # Center split indicator (tiny subtle dot + layer name)
    center_x = ox + (kb_w_u / 2.0) * U
    draw_text_centered(draw, center_x, oy + 1.55 * U, layer_name, FONT_MONO, 15 * S, rgba(accent_rgb, 115))

    # Place every keycap
    for kp in keys:
        raw_kc = sections[kp.section][kp.index]
        spec = parse_keycode(raw_kc)
        w_px = int(round(kp.w * U))
        h_px = int(round(kp.h * U))
        cap = render_keycap(spec, w_px, h_px, S)
        if kp.angle != 0.0:
            # PIL rotate is CCW for positive angles; we want CW positive
            cap = cap.rotate(-kp.angle, resample=Image.Resampling.BICUBIC, expand=True)
        px = int(round(ox + kp.cx * U - cap.width / 2.0))
        py = int(round(oy + kp.cy * U - cap.height / 2.0))
        img.alpha_composite(cap, (px, py))

    # Footer legend bar
    fy_line = H - footer_h
    draw.line((pad_x, fy_line, W - pad_x, fy_line), fill=rgba(PLATE_BORDER, 200), width=max(1, S))
    fy_mid = fy_line + footer_h / 2.0

    legend_items = [
        (hex_rgb("#0ffffb"), "Layer"),
        (hex_rgb("#6366f1"), "Macro (M)"),
        (hex_rgb("#38bdf8"), "OS-Aware Nav"),
        (hex_rgb("#e879f9"), "Media"),
        (hex_rgb("#a855f7"), "RGB / OLED"),
        (hex_rgb("#60a5fa"), "Mouse"),
        (hex_rgb("#434e63"), "▽ Transparent"),
        (hex_rgb("#2e3748"), "× Disabled"),
    ]
    lx = pad_x
    lf_sz = 13 * S
    for col, label in legend_items:
        sw = 11 * S
        draw.rounded_rectangle((lx, fy_mid - sw / 2, lx + sw, fy_mid + sw / 2), radius=3 * S, fill=rgba(mix(CAP_BASE, col, 0.45)), outline=rgba(col, 220), width=max(1, S))
        lx += sw + 7 * S
        lw, _ = measure_text_runs(label, FONT_SANS_MED, lf_sz)
        draw_text_centered(draw, lx + lw / 2, fy_mid, label, FONT_SANS_MED, lf_sz, rgba(TEXT_DIM))
        lx += lw + 22 * S

    # Right-aligned OS note
    os_note = "⌃ & ⌘ swap on Linux/Win · Tap/Hold separated by line"
    nw, _ = measure_text_runs(os_note, FONT_SANS_REG, 12.5 * S)
    draw_text_centered(draw, W - pad_x - nw / 2, fy_mid, os_note, FONT_SANS_REG, 12.5 * S, rgba(TEXT_MUTED))

    # Downsample 2x -> 1x (or keep 2x if requested) for razor-sharp antialiasing
    if scale_out == 1:
        return img.resize((W // 2, H // 2), Image.Resampling.LANCZOS).convert("RGB")
    return img.convert("RGB")


def build_overview(rendered: list[tuple[str, Image.Image]]) -> Image.Image:
    """Create a 2-column cheat-sheet poster containing all 11 layers."""
    cols = 2
    rows = math.ceil(len(rendered) / cols)
    sample_w, sample_h = rendered[0][1].size
    # Scale each tile comfortably
    tile_w = 1080
    tile_h = int(round(sample_h * (tile_w / sample_w)))
    gap = 28
    pad = 40
    header_h = 96

    W = pad * 2 + cols * tile_w + (cols - 1) * gap
    H = pad * 2 + header_h + rows * tile_h + (rows - 1) * gap

    sheet = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(sheet)

    draw.text((pad, pad + 6), "Corne v4.1 (rhruiz4) — All Keymap Layers", font=load_font(FONT_SANS_BOLD, 40), fill=TEXT_MAIN)
    draw.text((pad, pad + 58), "crkbd/rev4_1/standard  ·  11 layers  ·  Generated directly from keymap.c & users/rhruiz/layouts/", font=load_font(FONT_SANS_REG, 20), fill=TEXT_DIM)

    for i, (lname, im) in enumerate(rendered):
        r = i // cols
        c = i % cols
        # Center the last odd tile nicely
        if len(rendered) % cols == 1 and i == len(rendered) - 1:
            x = (W - tile_w) // 2
        else:
            x = pad + c * (tile_w + gap)
        y = pad + header_h + r * (tile_h + gap)
        tile = im.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        # Subtle card border
        draw.rounded_rectangle((x - 2, y - 2, x + tile_w + 2, y + tile_h + 2), radius=10, outline=PLATE_BORDER, width=2)
        sheet.paste(tile, (x, y))

    return sheet


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    layers = load_layers_from_source()
    order = ["_QWER", "_CODH", "_GAME", "_GAMELWR", "_LWR", "_RSE", "_AUG", "_CFG", "_NUM", "_NUML", "_FUNC"]
    rendered: list[tuple[str, Image.Image]] = []

    for lname in order:
        assert lname in layers, f"Missing layer {lname}!"
        idx = LAYER_META[lname][0]
        slug = lname.lstrip("_").lower()
        out_path = OUT_DIR / f"{idx:02d}_{slug}.png"
        im = render_layer(lname, layers[lname], scale_out=1)
        im.save(out_path, optimize=True)
        rendered.append((lname, im))
        print(f"Saved {out_path.relative_to(REPO_ROOT)}  ({im.width}x{im.height})")

    overview = build_overview(rendered)
    ov_path = OUT_DIR / "all_layers.png"
    overview.save(ov_path, optimize=True)
    print(f"Saved {ov_path.relative_to(REPO_ROOT)}  ({overview.width}x{overview.height})")


if __name__ == "__main__":
    main()
