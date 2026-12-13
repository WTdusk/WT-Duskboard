"""Generate 3 original `edge=cast` appearance concepts for Pedal Lab Factory BB-1 Drive.

Renders each concept through the production PedalHostCheck --panel pipeline
into `build/previews/bb-1-drive-concepts/` without modifying the live pack in
`Pedal Pack/Marshall Blues Breaker (Circuit Model)`.
"""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_PACK = REPO_ROOT / "Pedal Pack" / "Marshall Blues Breaker (Circuit Model)"
MAKE_ARTWORK = REPO_ROOT / "tools" / "make_panel_artwork.py"
PACK_TOOL = REPO_ROOT / "tools" / "pack_tool.py"
HOST_CHECK = REPO_ROOT / "build" / "PedalHostCheck_artefacts" / "Release" / "PedalHostCheck.exe"

BRAND_FONT = Path("C:/Windows/Fonts/GOTHICB.TTF")
LABEL_FONT = Path("C:/Windows/Fonts/arialbd.ttf")

# Spot-color #2 silkscreen registration offset (~0.16 mm in 300-unit face space)
REG_X = 0.45
REG_Y = -0.30

# Top-left main light shadow direction (matches PedalHardwareRenderer.h)
SHADOW_DX = 1.3
SHADOW_DY = 2.8


def rounded_rect_outline(width_mm: float, height_mm: float, corner_r_mm: float = 5.0, segs: int = 16) -> list[list[float]]:
    """Build normalized [0..1] die-cast enclosure polygon with 16 segments per corner."""
    rx = corner_r_mm / width_mm
    ry = corner_r_mm / height_mm
    corners = [
        (1.0 - rx, ry, -math.pi / 2.0, 0.0),            # top-right
        (1.0 - rx, 1.0 - ry, 0.0, math.pi / 2.0),       # bottom-right
        (rx, 1.0 - ry, math.pi / 2.0, math.pi),         # bottom-left
        (rx, ry, math.pi, 3.0 * math.pi / 2.0),         # top-left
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
    """Convert angle in degrees (0 = 12 o'clock, clockwise positive) to canvas coords."""
    rad = math.radians(deg_from_top - 90.0)
    return cx + r * math.cos(rad), cy + r * math.sin(rad)


def arc_path(cx: float, cy: float, r: float, deg_start: float, deg_end: float) -> str:
    x0, y0 = polar(cx, cy, r, deg_start)
    x1, y1 = polar(cx, cy, r, deg_end)
    large = 1 if abs(deg_end - deg_start) > 180.0 else 0
    return f"M {x0:.2f} {y0:.2f} A {r:.2f} {r:.2f} 0 {large} 1 {x1:.2f} {y1:.2f}"


def led_bezel_shapes(cx: float, cy: float, outer_r: float, dark_ring: str, light_ring: str) -> tuple[list[dict], list[dict]]:
    """Physical machined LED bezel with top-left light shading and cast shadow."""
    gid = f"ledBezel_{int(round(cx))}_{int(round(cy))}"
    gradients = [
        {
            "tag": "linearGradient",
            "id": gid,
            "x1": "15%",
            "y1": "10%",
            "x2": "85%",
            "y2": "90%",
            "stops": [
                ["0%", light_ring, "1"],
                ["52%", dark_ring, "1"],
                ["100%", "#111317", "1"],
            ],
        }
    ]
    shapes = [
        {
            "tag": "circle",
            "cx": f"{cx + SHADOW_DX:.2f}",
            "cy": f"{cy + SHADOW_DY:.2f}",
            "r": f"{outer_r + 0.6:.2f}",
            "fill": "#000000",
            "fill-opacity": "0.34",
        },
        {
            "tag": "circle",
            "cx": f"{cx:.2f}",
            "cy": f"{cy:.2f}",
            "r": f"{outer_r:.2f}",
            "fill": f"url(#{gid})",
        },
        {
            "tag": "circle",
            "cx": f"{cx:.2f}",
            "cy": f"{cy:.2f}",
            "r": f"{outer_r * 0.66:.2f}",
            "fill": "#14161a",
        },
    ]
    return gradients, shapes


def side_jack_arrows(canvas_w: float, jack_y: float, ink1: str, ink2: str) -> tuple[list[dict], list[dict]]:
    """Subtle IN (right) and OUT (left) silkscreen markers aligned with side jacks."""
    shapes: list[dict] = []
    texts: list[dict] = []
    # Right side = IN, Left side = OUT (standard guitar pedal signal flow R -> L)
    # Small triangle pointing inward on right, outward on left
    r_tip = canvas_w - 15.0
    r_base = canvas_w - 9.0
    shapes.append({
        "tag": "path",
        "d": f"M {r_tip:.2f} {jack_y:.2f} L {r_base:.2f} {jack_y - 3.2:.2f} L {r_base:.2f} {jack_y + 3.2:.2f} Z",
        "fill": ink2,
    })
    l_tip = 9.0
    l_base = 15.0
    shapes.append({
        "tag": "path",
        "d": f"M {l_tip:.2f} {jack_y:.2f} L {l_base:.2f} {jack_y - 3.2:.2f} L {l_base:.2f} {jack_y + 3.2:.2f} Z",
        "fill": ink2,
    })
    texts.append({
        "font": "label",
        "text": "IN",
        "box": [canvas_w - 35.0, jack_y - 4.2, 17.0, 8.4],
        "fill": ink1,
        "tracking": 60,
    })
    texts.append({
        "font": "label",
        "text": "OUT",
        "box": [18.0, jack_y - 4.2, 23.0, 8.4],
        "fill": ink1,
        "tracking": 50,
    })
    return shapes, texts


# ---------------------------------------------------------------------------
# Concept A: British Studio Charcoal & Brass (Classic British Console)
# ---------------------------------------------------------------------------
def build_concept_a() -> dict[str, Any]:
    w_mm, h_mm, d_mm = 74.0, 122.0, 36.0
    cw = 300.0
    ch = round(cw * h_mm / w_mm, 4)  # 494.5946

    ink1 = "#f0e2b8"  # Warm vintage cream (sat > 0.22 for makeInkWear)
    ink2 = "#d9a441"  # Burnished British brass-gold

    knobs = [
        ("gain", "GAIN", 0.210, 0.210, 0.212),
        ("tone", "TONE", 0.500, 0.210, 0.212),
        ("aux1", "VOLUME", 0.790, 0.210, 0.212),
    ]
    led_pos = (0.500, 0.468)
    stomp_pos = (0.500, 0.835)
    jack_y_norm = 0.468

    visual = {
        "version": 1,
        "fidelity": "prototype",
        "dimensions_mm": [w_mm, h_mm, d_mm],
        "bevel_mm": 2.6,
        "outline": rounded_rect_outline(w_mm, h_mm, 5.0, 16),
        "hardware": [
            {"id": kid, "label": lbl, "position": [x, y], "size": sz}
            for kid, lbl, x, y, sz in knobs
        ],
        "led": list(led_pos),
        "stomp": list(stomp_pos),
        "side_jacks": {"y": jack_y_norm, "metal": "brass"},
        "artwork": "visual/artwork.svg",
        "render": {
            "edge": "cast",
            "finish": "crinkle",
            "labels": "artwork",
            "seed": 5101,
            "grain": 0.28,
            "body_top": "#25272c",
            "body_bottom": "#1e2025",
            "silk": ink1,
            "knob_style": "knurled",
            "knob_cap": "#23252a",
            "knob_skirt": "#131519",
            "pointer": "#f0d48a",
            "led_color": "#ffaa2b",
            "footswitch_style": "brass",
            "footswitch_size": 0.190,
        },
    }

    shapes: list[dict] = []
    texts: list[dict] = []
    gradients: list[dict] = []

    # Outer brass studio-console hairline border (broken cleanly at IN/OUT jack zone)
    bx, by, bw, bh = 13.0, 16.0, cw - 26.0, ch - 32.0
    jy = jack_y_norm * ch
    gap_top, gap_bot = jy - 16.0, jy + 16.0
    # Upper U-frame (left jack-gap -> top-left -> top-right -> right jack-gap)
    shapes.append({
        "tag": "path",
        "d": (
            f"M {bx + REG_X:.2f} {gap_top + REG_Y:.2f} "
            f"L {bx + REG_X:.2f} {by + 9.0 + REG_Y:.2f} "
            f"Q {bx + REG_X:.2f} {by + REG_Y:.2f} {bx + 9.0 + REG_X:.2f} {by + REG_Y:.2f} "
            f"L {bx + bw - 9.0 + REG_X:.2f} {by + REG_Y:.2f} "
            f"Q {bx + bw + REG_X:.2f} {by + REG_Y:.2f} {bx + bw + REG_X:.2f} {by + 9.0 + REG_Y:.2f} "
            f"L {bx + bw + REG_X:.2f} {gap_top + REG_Y:.2f}"
        ),
        "fill": "none",
        "stroke": ink2,
        "stroke-width": "1.35",
    })
    # Lower U-frame (left jack-gap -> bottom-left -> bottom-right -> right jack-gap)
    shapes.append({
        "tag": "path",
        "d": (
            f"M {bx + REG_X:.2f} {gap_bot + REG_Y:.2f} "
            f"L {bx + REG_X:.2f} {by + bh - 9.0 + REG_Y:.2f} "
            f"Q {bx + REG_X:.2f} {by + bh + REG_Y:.2f} {bx + 9.0 + REG_X:.2f} {by + bh + REG_Y:.2f} "
            f"L {bx + bw - 9.0 + REG_X:.2f} {by + bh + REG_Y:.2f} "
            f"Q {bx + bw + REG_X:.2f} {by + bh + REG_Y:.2f} {bx + bw + REG_X:.2f} {by + bh - 9.0 + REG_Y:.2f} "
            f"L {bx + bw + REG_X:.2f} {gap_bot + REG_Y:.2f}"
        ),
        "fill": "none",
        "stroke": ink2,
        "stroke-width": "1.35",
    })
    # Control bay divider bar beneath knobs
    bay_y = 186.0
    shapes.append({
        "tag": "line",
        "x1": f"{bx + 10.0 + REG_X:.2f}",
        "y1": f"{bay_y + REG_Y:.2f}",
        "x2": f"{bx + bw - 10.0 + REG_X:.2f}",
        "y2": f"{bay_y + REG_Y:.2f}",
        "stroke": ink2,
        "stroke-width": "1.2",
    })

    # Top micro-header inside frame
    texts.append({
        "font": "label",
        "text": "BRITISH LOW-GAIN OVERDRIVE",
        "box": [42.0, 27.0, 216.0, 8.8],
        "fill": ink2,
        "tracking": 120,
    })

    # Knob scales + labels
    for kid, lbl, nx, ny, nsz in knobs:
        cx, cy = nx * cw, ny * ch
        r_knob = (nsz * cw) * 0.5
        r_arc = r_knob + 6.2
        shapes.append({
            "tag": "path",
            "d": arc_path(cx, cy, r_arc, -135.0, 135.0),
            "fill": "none",
            "stroke": ink1,
            "stroke-width": "1.1",
            "stroke-linecap": "round",
        })
        for step in range(11):
            ang = -135.0 + step * 27.0
            is_major = step in (0, 5, 10)
            r0 = r_arc + 0.4
            r1 = r_arc + (5.2 if is_major else 3.2)
            x0, y0 = polar(cx, cy, r0, ang)
            x1, y1 = polar(cx, cy, r1, ang)
            if is_major:
                shapes.append({
                    "tag": "line",
                    "x1": f"{x0 + REG_X:.2f}",
                    "y1": f"{y0 + REG_Y:.2f}",
                    "x2": f"{x1 + REG_X:.2f}",
                    "y2": f"{y1 + REG_Y:.2f}",
                    "stroke": ink2,
                    "stroke-width": "1.6",
                    "stroke-linecap": "round",
                })
            else:
                shapes.append({
                    "tag": "line",
                    "x1": f"{x0:.2f}",
                    "y1": f"{y0:.2f}",
                    "x2": f"{x1:.2f}",
                    "y2": f"{y1:.2f}",
                    "stroke": ink1,
                    "stroke-width": "1.0",
                    "stroke-linecap": "round",
                })
        # Label below knob
        texts.append({
            "font": "label",
            "text": lbl,
            "box": [cx - 38.0, cy + r_knob + 22.0, 76.0, 11.5],
            "fill": ink1,
            "tracking": 110,
        })

    # LED machined brass bezel
    led_cx, led_cy = led_pos[0] * cw, led_pos[1] * ch
    g_led, s_led = led_bezel_shapes(led_cx, led_cy, 10.5, "#8f6f35", "#e2c37c")
    gradients.extend(g_led)
    shapes.extend(s_led)

    # Side jack arrows
    s_jk, t_jk = side_jack_arrows(cw, jack_y_norm * ch, ink1, ink2)
    shapes.extend(s_jk)
    texts.extend(t_jk)

    # Center-mid emblem: geometric amp-grille horizontal slats + bold BB-1 / DRIVE
    emblem_y = 274.0
    for i in range(4):
        sy = emblem_y + i * 7.5
        # Left slats
        shapes.append({
            "tag": "line",
            "x1": f"{30.0 + REG_X:.2f}",
            "y1": f"{sy + REG_Y:.2f}",
            "x2": f"{74.0 + REG_X:.2f}",
            "y2": f"{sy + REG_Y:.2f}",
            "stroke": ink2,
            "stroke-width": "2.2",
            "stroke-linecap": "round",
        })
        # Right slats
        shapes.append({
            "tag": "line",
            "x1": f"{cw - 74.0 + REG_X:.2f}",
            "y1": f"{sy + REG_Y:.2f}",
            "x2": f"{cw - 30.0 + REG_X:.2f}",
            "y2": f"{sy + REG_Y:.2f}",
            "stroke": ink2,
            "stroke-width": "2.2",
            "stroke-linecap": "round",
        })

    texts.append({
        "font": "brand",
        "text": "BB-1",
        "box": [80.0, emblem_y - 6.0, 140.0, 36.0],
        "fill": ink1,
        "tracking": 90,
    })
    # Subtle brass underline & DRIVE subtitle
    shapes.append({
        "tag": "rect",
        "x": f"{104.0 + REG_X:.2f}",
        "y": f"{emblem_y + 35.5 + REG_Y:.2f}",
        "width": "92.0",
        "height": "2.4",
        "fill": ink2,
    })
    texts.append({
        "font": "brand",
        "text": "DRIVE",
        "box": [92.0, emblem_y + 44.0, 116.0, 16.0],
        "fill": ink2,
        "tracking": 260,
    })

    # Footer
    texts.append({
        "font": "label",
        "text": "PEDAL LAB FACTORY",
        "box": [66.0, ch - 36.5, 168.0, 8.8],
        "fill": ink1,
        "tracking": 140,
    })

    return {
        "key": "concept-a",
        "title": "A: British Studio (Charcoal Crinkle + Brass)",
        "visual": visual,
        "panel": {
            "canvas": [cw, ch],
            "gradients": gradients,
            "shapes": shapes,
            "texts": texts,
        },
    }


# ---------------------------------------------------------------------------
# Concept B: Midnight Cobalt Tactical Instrument (Hardcore Code-Name Style)
# ---------------------------------------------------------------------------
def build_concept_b() -> dict[str, Any]:
    w_mm, h_mm, d_mm = 72.0, 120.0, 36.0
    cw = 300.0
    ch = round(cw * h_mm / w_mm, 4)  # 500.0

    ink1 = "#bfe0f7"  # Cool ice-tint white (sat > 0.22)
    ink2 = "#eb6a34"  # Signal vermilion-orange

    # 2-over-1 triangle: GAIN top-left, VOLUME top-right, TONE lower-center
    knobs = [
        ("gain", "GAIN", 0.255, 0.188, 0.236),
        ("aux1", "VOLUME", 0.745, 0.188, 0.236),
        ("tone", "TONE", 0.500, 0.376, 0.236),
    ]
    led_pos = (0.500, 0.550)
    stomp_pos = (0.500, 0.842)
    jack_y_norm = 0.550

    visual = {
        "version": 1,
        "fidelity": "prototype",
        "dimensions_mm": [w_mm, h_mm, d_mm],
        "bevel_mm": 2.8,
        "outline": rounded_rect_outline(w_mm, h_mm, 5.0, 16),
        "hardware": [
            {"id": kid, "label": lbl, "position": [x, y], "size": sz}
            for kid, lbl, x, y, sz in knobs
        ],
        "led": list(led_pos),
        "stomp": list(stomp_pos),
        "side_jacks": {"y": jack_y_norm, "metal": "nickel"},
        "artwork": "visual/artwork.svg",
        "render": {
            "edge": "cast",
            "finish": "powder",
            "labels": "artwork",
            "seed": 5202,
            "grain": 0.22,
            "body_top": "#1c2d48",
            "body_bottom": "#15233a",
            "silk": ink1,
            "knob_style": "fluted",
            "knob_cap": "#1a1d24",
            "knob_skirt": "#0f1116",
            "pointer": "#eef4fa",
            "led_color": "#38d4ff",
            "footswitch_style": "chrome",
            "footswitch_size": 0.195,
        },
    }

    shapes: list[dict] = []
    texts: list[dict] = []
    gradients: list[dict] = []

    # Top industrial serial bar
    shapes.append({
        "tag": "line",
        "x1": "20.0",
        "y1": "24.0",
        "x2": "280.0",
        "y2": "24.0",
        "stroke": ink1,
        "stroke-width": "1.1",
    })
    shapes.append({
        "tag": "rect",
        "x": f"{20.0 + REG_X:.2f}",
        "y": f"{15.5 + REG_Y:.2f}",
        "width": "18.0",
        "height": "5.0",
        "fill": ink2,
    })
    texts.append({
        "font": "label",
        "text": "UNIT // BB-1",
        "box": [44.0, 13.5, 92.0, 8.2],
        "fill": ink1,
        "tracking": 100,
        "align": "left",
    })
    texts.append({
        "font": "label",
        "text": "CH-01",
        "box": [232.0, 13.5, 48.0, 8.2],
        "fill": ink2,
        "tracking": 90,
    })

    # Progressive dot-and-arc knob scales
    for kid, lbl, nx, ny, nsz in knobs:
        cx, cy = nx * cw, ny * ch
        r_knob = (nsz * cw) * 0.5
        r_dots = r_knob + 10.0
        for step in range(9):
            ang = -135.0 + step * 33.75
            px, py = polar(cx, cy, r_dots, ang)
            rad = 1.4 + (step / 8.0) * 1.4
            is_accent = (kid == "gain" and step >= 7) or step == 4
            shapes.append({
                "tag": "circle",
                "cx": f"{px + (REG_X if is_accent else 0.0):.2f}",
                "cy": f"{py + (REG_Y if is_accent else 0.0):.2f}",
                "r": f"{rad:.2f}",
                "fill": ink2 if is_accent else ink1,
            })
        # Crisp label box below each knob
        ly = cy + r_knob + 14.5
        texts.append({
            "font": "label",
            "text": lbl,
            "box": [cx - 38.0, ly, 76.0, 10.8],
            "fill": ink1,
            "tracking": 120,
        })

    # LED bezel (dark gunmetal)
    led_cx, led_cy = led_pos[0] * cw, led_pos[1] * ch
    g_led, s_led = led_bezel_shapes(led_cx, led_cy, 10.5, "#303642", "#677285")
    gradients.extend(g_led)
    shapes.extend(s_led)

    # Side jack arrows
    s_jk, t_jk = side_jack_arrows(cw, jack_y_norm * ch, ink1, ink2)
    shapes.extend(s_jk)
    texts.extend(t_jk)

    # Lower-mid hardcore model block (y = 304..372)
    block_y = 304.0
    # Left orange vertical accent bar
    shapes.append({
        "tag": "rect",
        "x": f"{24.0 + REG_X:.2f}",
        "y": f"{block_y + REG_Y:.2f}",
        "width": "6.5",
        "height": "58.0",
        "fill": ink2,
    })
    texts.append({
        "font": "brand",
        "text": "BB-1",
        "box": [40.0, block_y - 2.0, 134.0, 38.0],
        "fill": ink1,
        "tracking": 70,
        "align": "left",
    })
    texts.append({
        "font": "brand",
        "text": "DRIVE",
        "box": [182.0, block_y + 11.0, 94.0, 22.0],
        "fill": ink2,
        "tracking": 140,
        "align": "left",
    })
    shapes.append({
        "tag": "line",
        "x1": "40.0",
        "y1": f"{block_y + 42.0:.2f}",
        "x2": "276.0",
        "y2": f"{block_y + 42.0:.2f}",
        "stroke": ink1,
        "stroke-width": "1.2",
    })
    texts.append({
        "font": "label",
        "text": "LOW-GAIN OVERDRIVE",
        "box": [40.0, block_y + 48.0, 160.0, 9.5],
        "fill": ink1,
        "tracking": 110,
        "align": "left",
    })

    # Subtle diagonal technical hash ticks on lower-left corner near footswitch
    for i in range(5):
        hx = 24.0 + i * 8.5
        shapes.append({
            "tag": "line",
            "x1": f"{hx + REG_X:.2f}",
            "y1": f"{434.0 + REG_Y:.2f}",
            "x2": f"{hx + 5.5 + REG_X:.2f}",
            "y2": f"{422.0 + REG_Y:.2f}",
            "stroke": ink2,
            "stroke-width": "2.2",
        })

    # Footer
    texts.append({
        "font": "label",
        "text": "PEDAL LAB FACTORY",
        "box": [66.0, ch - 26.0, 168.0, 8.8],
        "fill": ink1,
        "tracking": 140,
    })

    return {
        "key": "concept-b",
        "title": "B: Midnight Cobalt (Tactical Instrument)",
        "visual": visual,
        "panel": {
            "canvas": [cw, ch],
            "gradients": gradients,
            "shapes": shapes,
            "texts": texts,
        },
    }


# ---------------------------------------------------------------------------
# Concept C: Bead-Blasted Silver & British Racing Green (Roadster Gauge)
# ---------------------------------------------------------------------------
def build_concept_c() -> dict[str, Any]:
    w_mm, h_mm, d_mm = 76.0, 120.0, 36.0
    cw = 300.0
    ch = round(cw * h_mm / w_mm, 4)  # 473.6842

    ink1 = "#184534"  # British racing green (sat 0.65)
    ink2 = "#c83b2b"  # Vintage signal vermilion (sat 0.78)

    # Gentle roadster gauge arch: TONE slightly raised at center
    knobs = [
        ("gain", "GAIN", 0.215, 0.258, 0.222),
        ("tone", "TONE", 0.500, 0.178, 0.222),
        ("aux1", "VOLUME", 0.785, 0.258, 0.222),
    ]
    led_pos = (0.500, 0.455)
    stomp_pos = (0.500, 0.838)
    jack_y_norm = 0.455

    visual = {
        "version": 1,
        "fidelity": "prototype",
        "dimensions_mm": [w_mm, h_mm, d_mm],
        "bevel_mm": 2.6,
        "outline": rounded_rect_outline(w_mm, h_mm, 5.0, 16),
        "hardware": [
            {"id": kid, "label": lbl, "position": [x, y], "size": sz}
            for kid, lbl, x, y, sz in knobs
        ],
        "led": list(led_pos),
        "stomp": list(stomp_pos),
        "side_jacks": {"y": jack_y_norm, "metal": "nickel"},
        "artwork": "visual/artwork.svg",
        "render": {
            "edge": "cast",
            "finish": "bead",
            "labels": "artwork",
            "seed": 5303,
            "grain": 0.24,
            "body_top": "#cfd4d9",
            "body_bottom": "#c0c6cc",
            "silk": ink1,
            "knob_style": "scalloped",
            "knob_cap": "#1a241f",
            "knob_skirt": "#0f1512",
            "pointer": "#f2ece0",
            "led_color": "#e0322b",
            "footswitch_style": "chrome",
            "footswitch_size": 0.184,
        },
    }

    shapes: list[dict] = []
    texts: list[dict] = []
    gradients: list[dict] = []

    # Subtle twin racing-green corner ticks (instrument faceplate feel)
    for cx0, cy0, sx, sy in [(20, 20, 1, 1), (cw - 20, 20, -1, 1), (20, ch - 20, 1, -1), (cw - 20, ch - 20, -1, -1)]:
        shapes.append({
            "tag": "path",
            "d": f"M {cx0} {cy0 + 12 * sy} L {cx0} {cy0} L {cx0 + 12 * sx} {cy0}",
            "fill": "none",
            "stroke": ink1,
            "stroke-width": "1.6",
        })

    # Tachometer-style knob scales (with vermilion redline on GAIN 8-10)
    for kid, lbl, nx, ny, nsz in knobs:
        cx, cy = nx * cw, ny * ch
        r_knob = (nsz * cw) * 0.5
        r_arc = r_knob + 7.2
        if kid == "gain":
            shapes.append({
                "tag": "path",
                "d": arc_path(cx, cy, r_arc, -135.0, 48.0),
                "fill": "none",
                "stroke": ink1,
                "stroke-width": "1.4",
            })
            shapes.append({
                "tag": "path",
                "d": arc_path(cx + REG_X, cy + REG_Y, r_arc, 54.0, 135.0),
                "fill": "none",
                "stroke": ink2,
                "stroke-width": "2.8",
            })
        else:
            shapes.append({
                "tag": "path",
                "d": arc_path(cx, cy, r_arc, -135.0, 135.0),
                "fill": "none",
                "stroke": ink1,
                "stroke-width": "1.3",
            })
        for step in range(11):
            ang = -135.0 + step * 27.0
            is_red = kid == "gain" and step >= 8
            is_major = step in (0, 5, 10)
            r0 = r_arc + 0.5
            r1 = r_arc + (5.2 if is_major else 3.0)
            x0, y0 = polar(cx, cy, r0, ang)
            x1, y1 = polar(cx, cy, r1, ang)
            ox = REG_X if is_red else 0.0
            oy = REG_Y if is_red else 0.0
            shapes.append({
                "tag": "line",
                "x1": f"{x0 + ox:.2f}",
                "y1": f"{y0 + oy:.2f}",
                "x2": f"{x1 + ox:.2f}",
                "y2": f"{y1 + oy:.2f}",
                "stroke": ink2 if is_red else ink1,
                "stroke-width": "1.7" if (is_major or is_red) else "1.1",
                "stroke-linecap": "round",
            })
        # Label below knob
        texts.append({
            "font": "label",
            "text": lbl,
            "box": [cx - 38.0, cy + r_knob + 19.5, 76.0, 11.0],
            "fill": ink1,
            "tracking": 100,
        })

    # LED dark machined bezel
    led_cx, led_cy = led_pos[0] * cw, led_pos[1] * ch
    g_led, s_led = led_bezel_shapes(led_cx, led_cy, 10.2, "#393e46", "#8c939c")
    gradients.extend(g_led)
    shapes.extend(s_led)

    # Side jack arrows
    s_jk, t_jk = side_jack_arrows(cw, jack_y_norm * ch, ink1, ink2)
    shapes.extend(s_jk)
    texts.extend(t_jk)

    # Mid-zone double-ruled racing pill cartouche for BB-1 DRIVE
    cart_x, cart_y, cart_w, cart_h = 34.0, 252.0, cw - 68.0, 78.0
    shapes.append({
        "tag": "rect",
        "x": f"{cart_x:.2f}",
        "y": f"{cart_y:.2f}",
        "width": f"{cart_w:.2f}",
        "height": f"{cart_h:.2f}",
        "rx": "14.0",
        "ry": "14.0",
        "fill": "none",
        "stroke": ink1,
        "stroke-width": "2.2",
    })
    shapes.append({
        "tag": "rect",
        "x": f"{cart_x + 4.5 + REG_X:.2f}",
        "y": f"{cart_y + 4.5 + REG_Y:.2f}",
        "width": f"{cart_w - 9.0:.2f}",
        "height": f"{cart_h - 9.0:.2f}",
        "rx": "10.0",
        "ry": "10.0",
        "fill": "none",
        "stroke": ink2,
        "stroke-width": "1.1",
    })
    texts.append({
        "font": "brand",
        "text": "BB-1",
        "box": [66.0, cart_y + 11.0, 168.0, 35.0],
        "fill": ink1,
        "tracking": 110,
    })
    texts.append({
        "font": "brand",
        "text": "DRIVE",
        "box": [92.0, cart_y + 52.0, 116.0, 14.5],
        "fill": ink2,
        "tracking": 280,
    })

    # Compact spec line below cartouche
    texts.append({
        "font": "label",
        "text": "BRITISH OVERDRIVE",
        "box": [72.0, cart_y + cart_h + 9.0, 156.0, 8.8],
        "fill": ink1,
        "tracking": 140,
    })

    # Footer
    texts.append({
        "font": "label",
        "text": "PEDAL LAB FACTORY",
        "box": [66.0, ch - 26.0, 168.0, 8.8],
        "fill": ink1,
        "tracking": 140,
    })

    return {
        "key": "concept-c",
        "title": "C: Bead-Blasted Silver & Racing Green (Roadster Gauge)",
        "visual": visual,
        "panel": {
            "canvas": [cw, ch],
            "gradients": gradients,
            "shapes": shapes,
            "texts": texts,
        },
    }


def write_checksums(pack_dir: Path) -> None:
    entries: dict[str, str] = {}
    for p in sorted(pack_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(pack_dir).as_posix()
        if rel == "checksums.json":
            continue
        entries[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    (pack_dir / "checksums.json").write_text(
        json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def render_concept(spec: dict[str, Any], out_root: Path) -> Path:
    key = spec["key"]
    pack_dir = out_root / f"pack-{key}"
    if pack_dir.exists():
        shutil.rmtree(pack_dir)
    shutil.copytree(SOURCE_PACK, pack_dir)

    # Update pack metadata for preview
    pack_json_path = pack_dir / "pack.json"
    pack_meta = json.loads(pack_json_path.read_text(encoding="utf-8-sig"))
    pack_meta["name"] = "BB-1 Drive"
    pack_meta["manufacturer"] = "Pedal Lab Factory"
    pack_json_path.write_text(json.dumps(pack_meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Write visual.json
    visual_dir = pack_dir / "visual"
    (visual_dir / "visual.json").write_text(
        json.dumps(spec["visual"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    # Write recipe outside pack and compile SVG
    recipe_path = out_root / f"{key}-panel.json"
    recipe_path.write_text(json.dumps(spec["panel"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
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

    write_checksums(pack_dir)
    subprocess.run([sys.executable, str(PACK_TOOL), "validate", str(pack_dir)], check=True)

    render_dir = out_root / f"render-{key}"
    render_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(HOST_CHECK), "--panel", str(pack_dir), str(render_dir)], check=True)
    return render_dir / "front-2x.png"


def compose_lineup(items: list[tuple[str, Path]], out_path: Path) -> None:
    target_h = 720
    imgs = []
    for title, p in items:
        im = Image.open(p).convert("RGBA")
        w = int(round(im.width * target_h / im.height))
        imgs.append((title, im.resize((w, target_h), Image.Resampling.LANCZOS)))

    pad_x = 36
    pad_top = 64
    pad_bot = 36
    total_w = sum(im.width for _, im in imgs) + pad_x * (len(imgs) + 1)
    total_h = target_h + pad_top + pad_bot

    # Warm dark wood-toned backdrop
    canvas = Image.new("RGBA", (total_w, total_h), (48, 38, 30, 255))
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype(str(LABEL_FONT), 20)
    except OSError:
        font = ImageFont.load_default()

    x = pad_x
    for title, im in imgs:
        bbox = draw.textbbox((0, 0), title, font=font)
        tw = bbox[2] - bbox[0]
        draw.text((x + (im.width - tw) / 2, 22), title, fill=(238, 232, 220, 255), font=font)
        canvas.alpha_composite(im, (x, pad_top))
        x += im.width + pad_x

    canvas.save(out_path)
    print(f"Saved lineup preview: {out_path}")


def main() -> None:
    out_root = REPO_ROOT / "build" / "previews" / "bb-1-drive-concepts"
    out_root.mkdir(parents=True, exist_ok=True)

    concepts = [build_concept_a(), build_concept_b(), build_concept_c()]
    rendered: list[tuple[str, Path]] = []
    for spec in concepts:
        img_path = render_concept(spec, out_root)
        rendered.append((spec["title"], img_path))

    compose_lineup(rendered, out_root / "bb1-concepts-lineup.png")


if __name__ == "__main__":
    main()
