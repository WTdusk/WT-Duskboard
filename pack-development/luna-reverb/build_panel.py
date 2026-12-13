"""Production panel generator & migration script for Pedal Lab Factory Luna Reverb.

Original design language ("Lunar Phase Astrolabe"):
  - Deep lunar indigo powder-coated die-cast enclosure (`72 x 124 x 38 mm`, `edge=cast`,
    5 mm corners, 2.8 mm bevel, nickel side jacks at y=0.558).
  - 2-spot flat silkscreen:
      * INK1: Cool lunar silver-white (`#dde6f4`) for primary typography, orbital rings,
              scale ticks, and mode legend.
      * INK2: Warm starlight gold (`#dfb668`) with uniform screenprint registration offset
              (`REG_X = 0.52`, `REG_Y = -0.34`) for the central crescent emblem, full-moon
              phase node, accent ticks, and subtitle.
  - 5 scalloped knobs (lunar-pewter cap + obsidian fluted skirt + midnight pointer) in a
    3-over-2 constellation flanking a centered 3-way metal toggle (`DARK` / `RISE` / `DREAM`).
  - Dual chrome 3PDT footswitches (`BYPASS` + momentary `SUSTAIN`) with matching machined
    LED bezels (`enabled` warm lunar gold, `param1` moonbeam ice-blue).
  - Preserves stable Pack ID `walrus-slo-dsp`, all 8 native controls (including secondary
    host-automatable `param2` Mod Shape), and `SloDSP.dll` byte-for-byte.
"""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[2]
LEGACY_PACK = REPO_ROOT / "Pedal Pack" / "Walrus Audio Slö [DSP Model]"
TARGET_PACK = REPO_ROOT / "Pedal Pack" / "Luna Reverb"
DEV_DIR = Path(__file__).resolve().parent
PREVIEW_ROOT = REPO_ROOT / "build" / "previews" / "luna-reverb"

MAKE_ARTWORK = REPO_ROOT / "tools" / "make_panel_artwork.py"
PACK_TOOL = REPO_ROOT / "tools" / "pack_tool.py"
HOST_CHECK = REPO_ROOT / "build" / "PedalHostCheck_artefacts" / "Release" / "PedalHostCheck.exe"

BRAND_FONT = Path("C:/Windows/Fonts/GOTHICB.TTF")
LABEL_FONT = Path("C:/Windows/Fonts/arialbd.ttf")

# Enclosure & face constants (shared between visual.json and panel.json)
WIDTH_MM = 72.0
HEIGHT_MM = 124.0
DEPTH_MM = 38.0
CORNER_R_MM = 5.0
BEVEL_MM = 2.8

CW = 300.0
CH = round(CW * HEIGHT_MM / WIDTH_MM, 4)  # 516.6667

# Uniform 2nd-color screenprint registration offset (~0.13 mm)
REG_X = 0.52
REG_Y = -0.34

# Shared top-left main light shadow offset (matches PedalHardwareRenderer.h)
SHADOW_DX = 1.3
SHADOW_DY = 2.8

# 2-spot silkscreen inks
INK1 = "#dde6f4"  # Cool lunar silver-white
INK2 = "#dfb668"  # Warm starlight gold

# Hardware layout (exact native control IDs & labels preserved)
KNOB_SIZE = 0.208  # ~15.0 mm real diameter on 72 mm enclosure
KNOBS = [
    ("gain", "DECAY", 0.200, 0.148, KNOB_SIZE),
    ("tone", "FILTER", 0.500, 0.148, KNOB_SIZE),
    ("mix", "MIX", 0.800, 0.148, KNOB_SIZE),
    ("aux1", "X", 0.200, 0.345, KNOB_SIZE),
    ("aux2", "DEPTH", 0.800, 0.345, KNOB_SIZE),
]

# 3-way Mode toggle: UITheme draws the metal lever in the left 45% of its box,
# so lever center is at (h.x - 0.275 * h.size). To place lever at cx_lever = 0.448:
TOGGLE_LEVER_CX = 0.448
TOGGLE_CY = 0.345
TOGGLE_SIZE = 0.285
TOGGLE_BOX_X = round(TOGGLE_LEVER_CX + 0.275 * TOGGLE_SIZE, 6)  # 0.526375

# Dual chrome 3PDT footswitches (~14.0 mm nut on 72 mm enclosure)
FOOTSWITCH_SIZE = 0.194
BYPASS_POS = (0.275, 0.868)
SUSTAIN_POS = (0.725, 0.868)

# Dual LEDs above footswitches
LED_BYPASS_POS = (0.275, 0.732)
LED_SUSTAIN_POS = (0.725, 0.732)
LED_BYPASS_COLOR = "#f5e2a8"   # Warm lunar gold
LED_SUSTAIN_COLOR = "#8ce2ff"  # Moonbeam ice-blue

JACK_Y_NORM = 0.558


def rounded_rect_outline(
    width_mm: float, height_mm: float, corner_r_mm: float = 5.0, segs: int = 16
) -> list[list[float]]:
    rx = corner_r_mm / width_mm
    ry = corner_r_mm / height_mm
    corners = [
        (1.0 - rx, ry, -math.pi / 2.0, 0.0),
        (1.0 - rx, 1.0 - ry, 0.0, math.pi / 2.0),
        (rx, 1.0 - ry, math.pi / 2.0, math.pi),
        (rx, ry, math.pi, 3.0 * math.pi / 2.0),
    ]
    pts: list[list[float]] = []
    for cx, cy, a0, a1 in corners:
        for i in range(segs + 1):
            a = a0 + (a1 - a0) * (i / segs)
            x = max(0.0, min(1.0, cx + rx * math.cos(a)))
            y = max(0.0, min(1.0, cy + ry * math.sin(a)))
            pts.append([round(x, 6), round(y, 6)])
    return pts


def polar(cx: float, cy: float, r: float, deg_from_top: float) -> tuple[float, float]:
    rad = math.radians(deg_from_top - 90.0)
    return cx + r * math.cos(rad), cy + r * math.sin(rad)


def arc_path(cx: float, cy: float, r: float, deg_start: float, deg_end: float) -> str:
    x0, y0 = polar(cx, cy, r, deg_start)
    x1, y1 = polar(cx, cy, r, deg_end)
    large_arc = 1 if abs(deg_end - deg_start) > 180.0 else 0
    sweep = 1 if deg_end >= deg_start else 0
    return f"M {x0:.2f} {y0:.2f} A {r:.2f} {r:.2f} 0 {large_arc} {sweep} {x1:.2f} {y1:.2f}"


def star4_path(cx: float, cy: float, r_outer: float, r_inner: float) -> str:
    """Crisp 4-point astrolabe star path."""
    pts: list[tuple[float, float]] = []
    for i in range(8):
        ang = i * 45.0
        r = r_outer if i % 2 == 0 else r_inner
        pts.append(polar(cx, cy, r, ang))
    parts = [f"M {pts[0][0]:.2f} {pts[0][1]:.2f}"]
    for px, py in pts[1:]:
        parts.append(f"L {px:.2f} {py:.2f}")
    parts.append("Z")
    return " ".join(parts)


def crescent_path(cx: float, cy: float, r: float, cutout_dx: float, cutout_dy: float, r_cut: float) -> str:
    """Exact two-circle geometric crescent path (outer circle minus offset inner circle)."""
    d = math.hypot(cutout_dx, cutout_dy)
    if d <= abs(r - r_cut) or d >= r + r_cut:
        raise ValueError("Invalid crescent circle intersection geometry")
    a = (r * r - r_cut * r_cut + d * d) / (2.0 * d)
    h = math.sqrt(max(0.0, r * r - a * a))
    ux, uy = cutout_dx / d, cutout_dy / d
    xm = cx + a * ux
    ym = cy + a * uy
    x1 = xm + h * (-uy)
    y1 = ym + h * ux
    x2 = xm - h * (-uy)
    y2 = ym - h * ux
    # Outer circle major arc wraps away from the cutout center; inner circle cuts back cleanly.
    return (
        f"M {x1:.2f} {y1:.2f} "
        f"A {r:.2f} {r:.2f} 0 1 1 {x2:.2f} {y2:.2f} "
        f"A {r_cut:.2f} {r_cut:.2f} 0 0 0 {x1:.2f} {y1:.2f} Z"
    )


def lune_phase_path(cx: float, cy: float, r: float, side: str = "right") -> str:
    """Clean waxing/waning crescent lune guaranteed 100% inside circle (cx, cy, r)."""
    rx_inner = r * 0.48
    if side == "right":
        return (
            f"M {cx:.2f} {cy - r:.2f} "
            f"A {r:.2f} {r:.2f} 0 0 1 {cx:.2f} {cy + r:.2f} "
            f"A {rx_inner:.2f} {r:.2f} 0 0 0 {cx:.2f} {cy - r:.2f} Z"
        )
    return (
        f"M {cx:.2f} {cy - r:.2f} "
        f"A {r:.2f} {r:.2f} 0 0 0 {cx:.2f} {cy + r:.2f} "
        f"A {rx_inner:.2f} {r:.2f} 0 0 1 {cx:.2f} {cy - r:.2f} Z"
    )


def rotated_ellipse_path(cx: float, cy: float, rx: float, ry: float, deg: float, segs: int = 72) -> str:
    """Sampled closed path for a tilted ellipse (100% compatible with LunaSVG & make_panel_artwork)."""
    rad_rot = math.radians(deg)
    cos_r, sin_r = math.cos(rad_rot), math.sin(rad_rot)
    cmds: list[str] = []
    for i in range(segs):
        t = 2.0 * math.pi * i / segs
        lx = rx * math.cos(t)
        ly = ry * math.sin(t)
        px = cx + lx * cos_r - ly * sin_r
        py = cy + lx * sin_r + ly * cos_r
        cmds.append(f"{'M' if i == 0 else 'L'} {px:.2f} {py:.2f}")
    cmds.append("Z")
    return " ".join(cmds)


def build_visual_json() -> dict:
    hardware = [
        {"id": kid, "label": lbl, "position": [x, y], "size": sz}
        for kid, lbl, x, y, sz in KNOBS
    ]
    hardware.append({
        "id": "mode",
        "label": "Mode",
        "position": [TOGGLE_BOX_X, TOGGLE_CY],
        "size": TOGGLE_SIZE,
        "style": "toggle3",
    })
    hardware.append({
        "id": "param1",
        "label": "Sustain",
        "position": list(SUSTAIN_POS),
        "size": FOOTSWITCH_SIZE,
        "style": "footswitch",
        "momentary": True,
    })

    return {
        "version": 1,
        "fidelity": "prototype",
        "dimensions_mm": [WIDTH_MM, HEIGHT_MM, DEPTH_MM],
        "bevel_mm": BEVEL_MM,
        "outline": rounded_rect_outline(WIDTH_MM, HEIGHT_MM, CORNER_R_MM, 16),
        "hardware": hardware,
        "stomp": list(BYPASS_POS),
        "stomp_diameter_mm": 14.0,
        "led": list(LED_BYPASS_POS),
        "leds": [
            {
                "position": list(LED_BYPASS_POS),
                "color": LED_BYPASS_COLOR,
                "bind": "enabled",
            },
            {
                "position": list(LED_SUSTAIN_POS),
                "color": LED_SUSTAIN_COLOR,
                "bind": "param1",
            },
        ],
        "side_jacks": {"y": JACK_Y_NORM, "metal": "nickel"},
        "artwork": "visual/artwork.svg",
        "render": {
            "edge": "cast",
            "finish": "powder",
            "labels": "artwork",
            "seed": 61907,
            "grain": 0.19,
            "body_top": "#1e223d",
            "body_bottom": "#15182e",
            "silk": INK1,
            "knob_style": "scalloped",
            "knob_cap": "#dce2ec",
            "knob_skirt": "#12141c",
            "pointer": "#141828",
            "led_color": LED_BYPASS_COLOR,
            "footswitch_style": "chrome",
            "footswitch_size": FOOTSWITCH_SIZE,
        },
    }


def add_led_bezel(
    shapes: list[dict], gradients: list[dict], grad_prefix: str, cx: float, cy: float
) -> None:
    """Machined dark-chrome LED bezel with top-left key-light shadow."""
    outer_id = f"{grad_prefix}Outer"
    inner_id = f"{grad_prefix}Inner"
    gradients.extend([
        {
            "tag": "linearGradient",
            "id": outer_id,
            "x1": "15%",
            "y1": "10%",
            "x2": "85%",
            "y2": "90%",
            "stops": [
                ["0%", "#b8c0cc", "1"],
                ["42%", "#565e6d", "1"],
                ["100%", "#1c2029", "1"],
            ],
        },
        {
            "tag": "linearGradient",
            "id": inner_id,
            "x1": "15%",
            "y1": "10%",
            "x2": "85%",
            "y2": "90%",
            "stops": [
                ["0%", "#141720", "1"],
                ["100%", "#646d7a", "1"],
            ],
        },
    ])
    shapes.append({
        "tag": "circle",
        "cx": f"{cx + SHADOW_DX:.2f}",
        "cy": f"{cy + SHADOW_DY:.2f}",
        "r": "10.8",
        "fill": "#090a14",
        "fill-opacity": "0.48",
    })
    shapes.append({
        "tag": "circle",
        "cx": f"{cx:.2f}",
        "cy": f"{cy:.2f}",
        "r": "10.6",
        "fill": f"url(#{outer_id})",
    })
    shapes.append({
        "tag": "circle",
        "cx": f"{cx:.2f}",
        "cy": f"{cy:.2f}",
        "r": "7.9",
        "fill": f"url(#{inner_id})",
    })
    shapes.append({
        "tag": "circle",
        "cx": f"{cx:.2f}",
        "cy": f"{cy:.2f}",
        "r": "6.4",
        "fill": "#0c0e16",
    })


def build_panel_recipe() -> dict:
    shapes: list[dict] = []
    texts: list[dict] = []
    gradients: list[dict] = []

    # 1. Top celestial starlight decoration (zenith star + flanking stars & stardust dots)
    shapes.append({
        "tag": "path",
        "d": star4_path(150.0 + REG_X, 20.5 + REG_Y, 5.6, 1.4),
        "fill": INK2,
    })
    for sx, sy, ro, ri, is_gold in (
        (106.0, 21.0, 3.6, 0.95, False),
        (194.0, 21.0, 3.6, 0.95, False),
        (54.0, 20.5, 4.2, 1.1, True),
        (246.0, 20.5, 4.2, 1.1, True),
    ):
        dx = REG_X if is_gold else 0.0
        dy = REG_Y if is_gold else 0.0
        shapes.append({
            "tag": "path",
            "d": star4_path(sx + dx, sy + dy, ro, ri),
            "fill": INK2 if is_gold else INK1,
        })
    for dx_p, dy_p, r_d, is_gold in (
        (129.0, 19.0, 1.2, False),
        (171.0, 19.0, 1.2, False),
        (82.0, 22.5, 1.35, True),
        (218.0, 22.5, 1.35, True),
        (32.0, 22.0, 1.15, False),
        (268.0, 22.0, 1.15, False),
    ):
        ox = REG_X if is_gold else 0.0
        oy = REG_Y if is_gold else 0.0
        shapes.append({
            "tag": "circle",
            "cx": f"{dx_p + ox:.2f}",
            "cy": f"{dy_p + oy:.2f}",
            "r": f"{r_d:.2f}",
            "fill": INK2 if is_gold else INK1,
        })

    # 2. Five knobs: clean minimalist labels only (no outer scale ticks)
    for kid, lbl, nx, ny, nsz in KNOBS:
        cx, cy = nx * CW, ny * CH
        r_knob = (nsz * CW) * 0.5  # 31.2
        ly = cy + r_knob + 6.5
        texts.append({
            "font": "label",
            "text": lbl,
            "box": [cx - 36.0, ly, 72.0, 8.2],
            "fill": INK1,
            "tracking": 120,
        })

    # 3. Central 3-way Mode toggle legend (DARK / RISE / DREAM)
    tcx = TOGGLE_LEVER_CX * CW
    tcy = TOGGLE_CY * CH
    shapes.append({
        "tag": "circle",
        "cx": f"{tcx:.2f}",
        "cy": f"{tcy:.2f}",
        "r": "15.2",
        "fill": "none",
        "stroke": INK1,
        "stroke-width": "0.9",
    })
    for idx, dy_off in enumerate((-15.5, 0.0, 15.5)):
        dot_x = tcx - 21.0
        dot_y = tcy + dy_off
        if idx == 1:
            shapes.append({
                "tag": "circle",
                "cx": f"{dot_x + REG_X:.2f}",
                "cy": f"{dot_y + REG_Y:.2f}",
                "r": "2.1",
                "fill": INK2,
            })
        else:
            shapes.append({
                "tag": "circle",
                "cx": f"{dot_x:.2f}",
                "cy": f"{dot_y:.2f}",
                "r": "1.6",
                "fill": "none",
                "stroke": INK1,
                "stroke-width": "1.1",
            })

    for m_lbl, dy_off in (("DARK", -15.5), ("RISE", 0.0), ("DREAM", 15.5)):
        my = tcy + dy_off
        shapes.append({
            "tag": "line",
            "x1": f"{tcx + 16.5:.2f}",
            "y1": f"{my:.2f}",
            "x2": f"{tcx + 21.0:.2f}",
            "y2": f"{my:.2f}",
            "stroke": INK1,
            "stroke-width": "1.2",
            "stroke-linecap": "round",
        })
        texts.append({
            "font": "label",
            "text": m_lbl,
            "box": [tcx + 23.2, my - 3.3, 34.0, 6.6],
            "fill": INK1,
            "tracking": 55,
            "align": "left",
        })

    texts.append({
        "font": "label",
        "text": "MODE",
        "box": [150.0 - 28.0, tcy + 36.6, 56.0, 8.2],
        "fill": INK1,
        "tracking": 140,
    })

    # 4. Mid-panel signature emblem: Lunar Phase Astrolabe (clean starry sides, no IN/OUT markings)
    ax, ay = 150.0, 293.0

    # Concentric astrolabe orbital rings
    shapes.append({
        "tag": "circle",
        "cx": f"{ax:.2f}",
        "cy": f"{ay:.2f}",
        "r": "51.0",
        "fill": "none",
        "stroke": INK1,
        "stroke-width": "1.35",
    })
    shapes.append({
        "tag": "circle",
        "cx": f"{ax:.2f}",
        "cy": f"{ay:.2f}",
        "r": "42.0",
        "fill": "none",
        "stroke": INK1,
        "stroke-width": "0.85",
        "stroke-dasharray": "3.0 4.2",
    })
    shapes.append({
        "tag": "circle",
        "cx": f"{ax:.2f}",
        "cy": f"{ay:.2f}",
        "r": "29.5",
        "fill": "none",
        "stroke": INK1,
        "stroke-width": "1.05",
    })

    # Degree ticks around full 360-degree outer astrolabe ring
    for deg in range(0, 360, 15):
        is_cardinal = deg % 90 == 0
        is_major = deg % 45 == 0
        r0 = 51.0
        r1 = 57.0 if is_cardinal else (55.0 if is_major else 53.4)
        x0, y0 = polar(ax, ay, r0, deg)
        x1, y1 = polar(ax, ay, r1, deg)
        shapes.append({
            "tag": "line",
            "x1": f"{x0:.2f}",
            "y1": f"{y0:.2f}",
            "x2": f"{x1:.2f}",
            "y2": f"{y1:.2f}",
            "stroke": INK1,
            "stroke-width": "1.5" if is_cardinal else ("1.15" if is_major else "0.85"),
            "stroke-linecap": "round",
        })

    # Tilted ecliptic orbital ring (INK2 gold + registration offset)
    shapes.append({
        "tag": "path",
        "d": rotated_ellipse_path(ax + REG_X, ay + REG_Y, 58.0, 19.5, -22.0),
        "fill": "none",
        "stroke": INK2,
        "stroke-width": "1.25",
    })

    # Central geometric crescent moon cradling the companion star (INK2 gold + registration offset)
    shapes.append({
        "tag": "path",
        "d": crescent_path(ax - 1.5 + REG_X, ay + 1.0 + REG_Y, 19.5, 8.8, -5.2, 16.5),
        "fill": INK2,
    })
    # Companion 4-point star nestled in the hollow of the crescent
    shapes.append({
        "tag": "path",
        "d": star4_path(ax + 9.2, ay - 5.8, 5.8, 1.4),
        "fill": INK1,
    })

    # Flanking constellation stars & dots
    for sx, sy, ro, ri, is_gold in (
        (ax - 76.0, ay - 28.0, 5.2, 1.3, True),
        (ax + 78.0, ay - 24.0, 4.6, 1.2, False),
        (ax - 84.0, ay + 24.0, 3.8, 1.0, False),
        (ax + 82.0, ay + 28.0, 5.0, 1.3, True),
    ):
        dx = REG_X if is_gold else 0.0
        dy = REG_Y if is_gold else 0.0
        shapes.append({
            "tag": "path",
            "d": star4_path(sx + dx, sy + dy, ro, ri),
            "fill": INK2 if is_gold else INK1,
        })

    for dx_p, dy_p, r_d, is_gold in (
        (ax - 64.0, ay - 41.0, 1.4, False),
        (ax - 95.0, ay - 14.0, 1.2, False),
        (ax + 65.0, ay - 39.0, 1.5, True),
        (ax + 96.0, ay - 11.0, 1.2, False),
        (ax - 70.0, ay + 39.0, 1.5, True),
        (ax + 69.0, ay + 41.0, 1.3, False),
    ):
        ox = REG_X if is_gold else 0.0
        oy = REG_Y if is_gold else 0.0
        shapes.append({
            "tag": "circle",
            "cx": f"{dx_p + ox:.2f}",
            "cy": f"{dy_p + oy:.2f}",
            "r": f"{r_d:.2f}",
            "fill": INK2 if is_gold else INK1,
        })

    # 5-phase lunar sequence along lower orbital baseline (y = 355.5)
    py_phases = 355.5
    phase_xs = [ax - 52.0, ax - 26.0, ax, ax + 26.0, ax + 52.0]
    shapes.append({
        "tag": "line",
        "x1": f"{phase_xs[0] - 8.0:.2f}",
        "y1": f"{py_phases:.2f}",
        "x2": f"{phase_xs[-1] + 8.0:.2f}",
        "y2": f"{py_phases:.2f}",
        "stroke": INK1,
        "stroke-width": "0.75",
        "stroke-opacity": "0.55",
    })
    # Phase 0: New moon (empty ring)
    shapes.append({
        "tag": "circle",
        "cx": f"{phase_xs[0]:.2f}",
        "cy": f"{py_phases:.2f}",
        "r": "4.2",
        "fill": "#191c34",
        "stroke": INK1,
        "stroke-width": "1.2",
    })
    # Phase 1: Waxing crescent (clean lune inside ring)
    shapes.append({
        "tag": "circle",
        "cx": f"{phase_xs[1]:.2f}",
        "cy": f"{py_phases:.2f}",
        "r": "4.2",
        "fill": "#191c34",
        "stroke": INK1,
        "stroke-width": "1.0",
    })
    shapes.append({
        "tag": "path",
        "d": lune_phase_path(phase_xs[1], py_phases, 4.1, "right"),
        "fill": INK1,
    })
    # Phase 2: Full moon (warm gold)
    shapes.append({
        "tag": "circle",
        "cx": f"{phase_xs[2] + REG_X:.2f}",
        "cy": f"{py_phases + REG_Y:.2f}",
        "r": "4.8",
        "fill": INK2,
    })
    # Phase 3: Waning crescent (clean lune inside ring)
    shapes.append({
        "tag": "circle",
        "cx": f"{phase_xs[3]:.2f}",
        "cy": f"{py_phases:.2f}",
        "r": "4.2",
        "fill": "#191c34",
        "stroke": INK1,
        "stroke-width": "1.0",
    })
    shapes.append({
        "tag": "path",
        "d": lune_phase_path(phase_xs[3], py_phases, 4.1, "left"),
        "fill": INK1,
    })
    # Phase 4: New moon (empty ring)
    shapes.append({
        "tag": "circle",
        "cx": f"{phase_xs[4]:.2f}",
        "cy": f"{py_phases:.2f}",
        "r": "4.2",
        "fill": "#191c34",
        "stroke": INK1,
        "stroke-width": "1.2",
    })

    # 5. Dual LED bezels & central LUNA title block
    led_bx, led_by = LED_BYPASS_POS[0] * CW, LED_BYPASS_POS[1] * CH
    led_sx, led_sy = LED_SUSTAIN_POS[0] * CW, LED_SUSTAIN_POS[1] * CH
    add_led_bezel(shapes, gradients, "ledBypass", led_bx, led_by)
    add_led_bezel(shapes, gradients, "ledSustain", led_sx, led_sy)

    for lx, ly in ((led_bx, led_by), (led_sx, led_sy)):
        shapes.append({
            "tag": "circle",
            "cx": f"{lx:.2f}",
            "cy": f"{ly:.2f}",
            "r": "14.2",
            "fill": "none",
            "stroke": INK1,
            "stroke-width": "0.85",
            "stroke-opacity": "0.65",
        })

    texts.append({
        "font": "brand",
        "text": "LUNA",
        "box": [150.0 - 44.0, led_by - 11.5, 88.0, 17.5],
        "fill": INK1,
        "tracking": 280,
    })
    texts.append({
        "font": "label",
        "text": "AMBIENT REVERB",
        "box": [150.0 - 48.0 + REG_X, led_by + 9.0 + REG_Y, 96.0, 6.2],
        "fill": INK2,
        "tracking": 180,
    })

    # 6. Dual footswitch labels & framing arcs
    sw_bx, sw_by = BYPASS_POS[0] * CW, BYPASS_POS[1] * CH
    sw_sx, sw_sy = SUSTAIN_POS[0] * CW, SUSTAIN_POS[1] * CH

    texts.append({
        "font": "label",
        "text": "BYPASS",
        "box": [sw_bx - 34.0, 403.5, 68.0, 7.6],
        "fill": INK1,
        "tracking": 140,
    })
    texts.append({
        "font": "label",
        "text": "SUSTAIN",
        "box": [sw_sx - 34.0, 403.5, 68.0, 7.6],
        "fill": INK1,
        "tracking": 140,
    })

    return {
        "canvas": [CW, CH],
        "gradients": gradients,
        "shapes": shapes,
        "texts": texts,
    }


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_checksums(pack_dir: Path) -> None:
    entries: dict[str, str] = {}
    for p in sorted(pack_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(pack_dir).as_posix()
        if rel == "checksums.json":
            continue
        entries[rel] = sha256_file(p)
    (pack_dir / "checksums.json").write_text(
        json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def compose_before_after(before_png: Path, after_png: Path, out_path: Path) -> None:
    target_h = 720
    items = [("Before (0.1.2)", before_png), ("After (Luna Reverb 0.1.3)", after_png)]
    imgs = []
    for label, p in items:
        im = Image.open(p).convert("RGBA")
        w = int(round(im.width * target_h / im.height))
        imgs.append((label, im.resize((w, target_h), Image.Resampling.LANCZOS)))

    pad_x = 44
    pad_top = 60
    pad_bot = 36
    total_w = sum(im.width for _, im in imgs) + pad_x * (len(imgs) + 1)
    total_h = target_h + pad_top + pad_bot

    canvas = Image.new("RGBA", (total_w, total_h), (48, 38, 30, 255))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype(str(LABEL_FONT), 20)
    except OSError:
        font = ImageFont.load_default()

    x = pad_x
    for label, im in imgs:
        bbox = draw.textbbox((0, 0), label, font=font)
        tw = bbox[2] - bbox[0]
        draw.text((x + (im.width - tw) / 2, 20), label, fill=(238, 232, 220, 255), font=font)
        canvas.alpha_composite(im, (x, pad_top))
        x += im.width + pad_x

    canvas.save(out_path)
    print(f"Saved before/after comparison: {out_path}")


def compose_details(after_2x: Path, out_path: Path) -> None:
    im = Image.open(after_2x).convert("RGBA")
    w, h = im.size
    crops = [
        ("Knobs, Scale & Mode Toggle", (int(w * 0.04), int(h * 0.02), int(w * 0.96), int(h * 0.46))),
        ("Lunar Phase Astrolabe & Side Jacks", (0, int(h * 0.42), w, int(h * 0.72))),
        ("Dual LEDs, LUNA Title & Footswitches", (int(w * 0.04), int(h * 0.67), int(w * 0.96), int(h * 0.99))),
    ]
    rendered = []
    target_w = 540
    for title, box in crops:
        c = im.crop(box)
        ch = int(round(c.height * target_w / c.width))
        rendered.append((title, c.resize((target_w, ch), Image.Resampling.LANCZOS)))

    pad = 24
    title_h = 32
    total_w = target_w + pad * 2
    total_h = sum(c.height + title_h + pad for _, c in rendered) + pad
    canvas = Image.new("RGBA", (total_w, total_h), (42, 34, 28, 255))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype(str(LABEL_FONT), 18)
    except OSError:
        font = ImageFont.load_default()

    y = pad
    for title, c in rendered:
        draw.text((pad, y + 4), title, fill=(240, 232, 215, 255), font=font)
        canvas.alpha_composite(c, (pad, y + title_h))
        y += title_h + c.height + pad

    canvas.save(out_path)
    print(f"Saved detail crops: {out_path}")


def main() -> None:
    PREVIEW_ROOT.mkdir(parents=True, exist_ok=True)
    DEV_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Capture before render if legacy directory still exists, then migrate directory
    before_dir = PREVIEW_ROOT / "before"
    if LEGACY_PACK.exists() and not TARGET_PACK.exists():
        before_dir.mkdir(parents=True, exist_ok=True)
        # Copy to an ASCII-only staging dir so PedalHostCheck's ANSI argv handles "Slö" cleanly
        before_stage = PREVIEW_ROOT / "_before_stage"
        if before_stage.exists():
            shutil.rmtree(before_stage)
        shutil.copytree(LEGACY_PACK, before_stage)
        try:
            subprocess.run([str(HOST_CHECK), "--panel", str(before_stage), str(before_dir)], check=True)
        finally:
            shutil.rmtree(before_stage, ignore_errors=True)
        dll_before = sha256_file(LEGACY_PACK / "runtime" / "windows-x64" / "SloDSP.dll")
        LEGACY_PACK.rename(TARGET_PACK)
        print(f"Renamed: {LEGACY_PACK.name} -> {TARGET_PACK.name}")
    elif TARGET_PACK.exists():
        dll_before = sha256_file(TARGET_PACK / "runtime" / "windows-x64" / "SloDSP.dll")
    else:
        raise FileNotFoundError(f"Neither {LEGACY_PACK} nor {TARGET_PACK} exists")

    # 2. Update pack.json (preserve stable id & all 8 native controls, bump pack_version 0.1.2 -> 0.1.3)
    pack_json_path = TARGET_PACK / "pack.json"
    pack_meta = json.loads(pack_json_path.read_text(encoding="utf-8-sig"))
    assert pack_meta["id"] == "walrus-slo-dsp"
    pack_meta["pack_version"] = "0.1.4"
    pack_meta["name"] = "Luna Reverb"
    pack_meta["manufacturer"] = "Pedal Lab Factory"
    pack_meta["asset_rights"] = {
        "engine": (
            "Independent C++17 DSP implementation by Pedal Lab Factory; stereo ambient tank "
            "topology informed by Jon Dattorro (JAES 1997) and Faust reverbs.lib jpverb "
            "(MIT License, Julian Parker & Till Bovermann)."
        ),
        "panel": (
            "Original Luna Reverb Lunar Phase Astrolabe cast-enclosure vector artwork "
            "by Pedal Lab Factory; no third-party trademarks or artwork."
        ),
    }
    pack_json_path.write_text(json.dumps(pack_meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 3. Update Description.txt & LICENSE per open-source checklist template
    description_text = (
        "Luna Reverb — Independent Multi-Texture Ambient Reverb by Pedal Lab Factory (0.1.4)\n\n"
        "Modeled after / inspired by the ambient reverb architecture and sonic character of the Walrus Audio Slö.\n"
        "This pack is an independent, non-official software implementation with original artwork and DSP code.\n"
        "It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.\n\n"
        "Stereo figure-8 modulated ambient reverb tank featuring three signature texture modes:\n"
        "- Dark: Adds a warm -1 octave sub-octave voice into the reverb feedback trail (X = sub level).\n"
        "- Rise: Envelope-following auto-swell reverb for cinematic bowed pads (X = swell attack time).\n"
        "- Dream: Lush ambient pad with Sustain Latch freeze and stereo vibrato (X = vibrato depth).\n"
        "Includes Filter damping, Mix (dry to 100% wet), Depth, momentary Sustain/Latch, and Bypass Trails.\n"
        "Secondary hardware layer parameter Mod Shape (Sine / Warp / Sink) is exposed as a host-automatable\n"
        "control without adding non-hardware front-panel knobs. Supports 8-768 kHz.\n\n"
        "Independent C++17 DSP by Pedal Lab Factory; tank topology informed by Jon Dattorro (JAES 1997)\n"
        "and Faust reverbs.lib jpverb (MIT License, Julian Parker & Till Bovermann).\n\n"
        "说明：本单块为 Pedal Lab Factory 独立实现的开源算法建模单块，音色与混响拓扑参考自 Walrus Audio Slö，"
        "采用原创名称与极夜月相星盘双专色路径丝印面板设计，与原硬件厂商无任何官方关联或授权关系。\n"
    )
    (TARGET_PACK / "Description.txt").write_text(description_text, encoding="utf-8")

    license_text = (
        "Independent C++17 DSP and original panel implementation by Pedal Lab Factory for use with Pedal Lab.\n"
        "Walrus Audio and Slö are referenced solely to describe the sonic inspiration.\n"
        "All third-party product names and trademarks belong to their respective owners.\n\n"
        "Third-Party Notices:\n"
        "Topology reference: Faust reverbs.lib `jpverb` (MIT License)\n"
        "Authors: Julian Parker, Till Bovermann\n"
        "Source: https://github.com/grame-cncm/faustlibraries/blob/master/reverbs.lib\n"
        "License: MIT License\n\n"
        "Permission is hereby granted, free of charge, to any person obtaining a copy of this software\n"
        "and associated documentation files (the \"Software\"), to deal in the Software without\n"
        "restriction, including without limitation the rights to use, copy, modify, merge, publish,\n"
        "distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom\n"
        "the Software is furnished to do so, subject to the following conditions:\n"
        "The above copyright notice and this permission notice shall be included in all copies or\n"
        "substantial portions of the Software.\n"
        "THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED.\n"
    )
    (TARGET_PACK / "LICENSE").write_text(license_text, encoding="utf-8")

    # 4. Write visual.json & compile font-independent visual/artwork.svg
    visual_dir = TARGET_PACK / "visual"
    (visual_dir / "visual.json").write_text(
        json.dumps(build_visual_json(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    recipe_path = DEV_DIR / "panel.json"
    recipe_path.write_text(json.dumps(build_panel_recipe(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    subprocess.run(
        [
            sys.executable,
            str(MAKE_ARTWORK),
            str(recipe_path),
            "--font", f"brand={BRAND_FONT}",
            "--font", f"label={LABEL_FONT}",
            "--output", str(visual_dir / "artwork.svg"),
        ],
        check=True,
    )

    # 5. Verify DLL byte-identity, render via PedalHostCheck --panel, regenerate thumbnail.png & checksums.json
    dll_after = sha256_file(TARGET_PACK / "runtime" / "windows-x64" / "SloDSP.dll")
    assert dll_before == dll_after, f"DSP DLL changed unexpectedly: {dll_before} != {dll_after}"
    print(f"Verified SloDSP.dll SHA-256 unchanged: {dll_after}")

    after_dir = PREVIEW_ROOT / "panel"
    after_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(HOST_CHECK), "--panel", str(TARGET_PACK), str(after_dir)], check=True)

    im = Image.open(after_dir / "front-1x.png").convert("RGBA")
    bbox = im.getbbox()
    if bbox:
        pad = 6
        im = im.crop((
            max(0, bbox[0] - pad),
            max(0, bbox[1] - pad),
            min(im.width, bbox[2] + pad),
            min(im.height, bbox[3] + pad),
        ))
    im.save(TARGET_PACK / "thumbnail.png")

    write_checksums(TARGET_PACK)
    subprocess.run([sys.executable, str(PACK_TOOL), "validate", str(TARGET_PACK)], check=True)

    # 6. Compose before/after & detail previews
    before_2x = before_dir / "front-2x.png"
    after_2x = after_dir / "front-2x.png"
    if before_2x.exists() and after_2x.exists():
        compose_before_after(before_2x, after_2x, PREVIEW_ROOT / "before-after.png")
    if after_2x.exists():
        compose_details(after_2x, PREVIEW_ROOT / "details.png")


if __name__ == "__main__":
    main()
