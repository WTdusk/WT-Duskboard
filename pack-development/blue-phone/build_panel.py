"""Production panel generator & migration script for Pedal Lab Factory Blue Phone.

Design language:
  - Deep cobalt powder-coated die-cast enclosure (`68 x 120 x 36 mm`, `edge=cast`, 5 mm corners, 2.8 mm bevel)
  - 2-spot flat silkscreen: warm ivory-cream (#f2e2ba, sat > 0.22 for makeInkWear)
    + vintage signal amber (#e8a030) with uniform REG_X/REG_Y registration offset
  - Clean 2x2 scalloped knobs (ivory cap + slate-navy skirt + deep navy pointer) evoking rotary dial contrast
  - Original mid-panel emblem: flat minimalist telephone handset silhouette + 10-hole rotary dial ring
    centering the machined LED bezel + radiating delay/reverb echo arcs
  - Preserves stable Pack ID `eqd-dispatch-master-circuit`, 4 host controls, and `DispatchMasterDSP.dll` byte-for-byte.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[2]
LEGACY_PACK = REPO_ROOT / "Pedal Pack" / "EarthQuaker Devices Dispatch Master (Circuit Model)"
TARGET_PACK = REPO_ROOT / "Pedal Pack" / "Blue Phone"
DEV_DIR = Path(__file__).resolve().parent
PREVIEW_ROOT = REPO_ROOT / "build" / "previews" / "blue-phone"

MAKE_ARTWORK = REPO_ROOT / "tools" / "make_panel_artwork.py"
PACK_TOOL = REPO_ROOT / "tools" / "pack_tool.py"
HOST_CHECK = REPO_ROOT / "build" / "PedalHostCheck_artefacts" / "Release" / "PedalHostCheck.exe"

BRAND_FONT = Path("C:/Windows/Fonts/GOTHICB.TTF")
LABEL_FONT = Path("C:/Windows/Fonts/arialbd.ttf")
MONO_FONT = Path("C:/Windows/Fonts/consolab.ttf")

# Enclosure & face constants (shared between visual.json and panel.json)
WIDTH_MM = 68.0
HEIGHT_MM = 120.0
DEPTH_MM = 36.0
CORNER_R_MM = 5.0
BEVEL_MM = 2.8

CW = 300.0
CH = round(CW * HEIGHT_MM / WIDTH_MM, 4)  # 529.4118

# Single-pass white silkscreen (no 2nd-color registration offset needed)
REG_X = 0.0
REG_Y = 0.0

# Top-left main light shadow offset (matches PedalHardwareRenderer.h)
SHADOW_DX = 1.3
SHADOW_DY = 2.8

# Classic EQD two-spot-color silkscreen palette on glacier-white powder coat (inspired by Snow Pile OD)
INK_WHITE = "#eff5fa"  # Crisp ice-white for labels & ticks inside the upper cobalt field
INK1 = "#14497a"       # Deep cobalt-navy primary ink (upper field, handset, dial, title)
INK2 = "#4fa3d9"       # Bright sky-blue 2nd spot ink (echo arcs, finger-stop, subtitle)

# Hardware layout (preserves exact native control IDs & labels)
KNOBS = [
    ("gain", "TIME", 0.270, 0.158, 0.228),
    ("aux1", "REPEATS", 0.730, 0.158, 0.228),
    ("mix", "MIX", 0.270, 0.365, 0.228),
    ("aux2", "REVERB", 0.730, 0.365, 0.228),
]
LED_POS = (0.500, 0.635)
STOMP_POS = (0.500, 0.798)
JACK_Y_NORM = 0.585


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


def build_visual_json() -> dict:
    return {
        "version": 1,
        "fidelity": "prototype",
        "dimensions_mm": [WIDTH_MM, HEIGHT_MM, DEPTH_MM],
        "bevel_mm": BEVEL_MM,
        "outline": rounded_rect_outline(WIDTH_MM, HEIGHT_MM, CORNER_R_MM, 16),
        "hardware": [
            {"id": kid, "label": lbl, "position": [x, y], "size": sz}
            for kid, lbl, x, y, sz in KNOBS
        ],
        "led": list(LED_POS),
        "stomp": list(STOMP_POS),
        "side_jacks": {"y": JACK_Y_NORM, "metal": "nickel"},
        "artwork": "visual/artwork.svg",
        "render": {
            "edge": "cast",
            "finish": "powder",
            "labels": "artwork",
            "seed": 48173,
            "grain": 0.20,
            "body_top": "#eff4f7",
            "body_bottom": "#dfe7ec",
            "silk": INK1,
            "knob_style": "scalloped",
            "knob_cap": "#f5f8fb",
            "knob_skirt": "#1d3247",
            "pointer": "#14497a",
            "led_color": "#58d4ff",
            "footswitch_style": "chrome",
            "footswitch_size": 0.200,
        },
    }


def build_panel_recipe() -> dict:
    shapes: list[dict] = []
    texts: list[dict] = []
    gradients: list[dict] = []

    # 1. Classic EQD two-tone upper cobalt-blue field (rounded inner-bevel top, gentle wave horizon bottom)
    upper_field_d = (
        "M 15.0 260.0 "
        "C 68.0 254.0, 112.0 268.0, 150.0 268.0 "
        "C 188.0 268.0, 232.0 254.0, 285.0 260.0 "
        "L 285.0 25.0 C 285.0 19.48, 280.52 15.0, 275.0 15.0 "
        "L 25.0 15.0 C 19.48 15.0, 15.0 19.48, 15.0 25.0 Z"
    )
    shapes.append({
        "tag": "path",
        "d": upper_field_d,
        "fill": INK1,
    })
    # Subtle 2nd-spot sky-blue acoustic wave ribbon along the lower horizon of the upper field
    wave_ribbon_d = (
        f"M {15.0 + REG_X:.2f} {263.5 + REG_Y:.2f} "
        f"C {68.0 + REG_X:.2f} {257.5 + REG_Y:.2f}, {112.0 + REG_X:.2f} {271.5 + REG_Y:.2f}, {150.0 + REG_X:.2f} {271.5 + REG_Y:.2f} "
        f"C {188.0 + REG_X:.2f} {271.5 + REG_Y:.2f}, {232.0 + REG_X:.2f} {257.5 + REG_Y:.2f}, {285.0 + REG_X:.2f} {263.5 + REG_Y:.2f}"
    )
    shapes.append({
        "tag": "path",
        "d": wave_ribbon_d,
        "fill": "none",
        "stroke": INK2,
        "stroke-width": "3.2",
        "stroke-linecap": "round",
    })

    # 2. Four knobs inside the upper cobalt field: crisp white scales & labels
    for kid, lbl, nx, ny, nsz in KNOBS:
        cx, cy = nx * CW, ny * CH
        r_knob = (nsz * CW) * 0.5  # 34.2
        for step in range(11):
            ang = -135.0 + step * 27.0
            if step in (0, 5, 10):
                is_max = step == 10
                dx = REG_X if is_max else 0.0
                dy = REG_Y if is_max else 0.0
                x0, y0 = polar(cx + dx, cy + dy, r_knob + 5.2, ang)
                x1, y1 = polar(cx + dx, cy + dy, r_knob + 11.2, ang)
                shapes.append({
                    "tag": "line",
                    "x1": f"{x0:.2f}",
                    "y1": f"{y0:.2f}",
                    "x2": f"{x1:.2f}",
                    "y2": f"{y1:.2f}",
                    "stroke": INK2 if is_max else INK_WHITE,
                    "stroke-width": "2.4" if is_max else "1.9",
                    "stroke-linecap": "round",
                })
            else:
                px, py = polar(cx, cy, r_knob + 8.0, ang)
                rad = 1.35 + (step / 10.0) * 0.95
                shapes.append({
                    "tag": "circle",
                    "cx": f"{px:.2f}",
                    "cy": f"{py:.2f}",
                    "r": f"{rad:.2f}",
                    "fill": INK_WHITE,
                })
        ly = cy + r_knob + 10.8
        texts.append({
            "font": "label",
            "text": lbl,
            "box": [cx - 42.0, ly, 84.0, 9.6],
            "fill": INK_WHITE,
            "tracking": 130,
        })

    # 3. Mid-panel original emblem on glacier-white lower half: vintage telephone handset + radiating echo arcs
    hx, hy = 150.0, 297.0
    handset_d = (
        # Top arch of handset handle
        f"M {hx - 54.0:.2f} {hy + 7.5:.2f} "
        f"C {hx - 52.0:.2f} {hy - 13.5:.2f}, {hx - 24.0:.2f} {hy - 21.0:.2f}, {hx:.2f} {hy - 21.0:.2f} "
        f"C {hx + 24.0:.2f} {hy - 21.0:.2f}, {hx + 52.0:.2f} {hy - 13.5:.2f}, {hx + 54.0:.2f} {hy + 7.5:.2f} "
        # Right receiver cup outer contour
        f"L {hx + 51.5:.2f} {hy + 14.0:.2f} "
        f"C {hx + 50.0:.2f} {hy + 17.5:.2f}, {hx + 45.5:.2f} {hy + 19.0:.2f}, {hx + 41.0:.2f} {hy + 18.0:.2f} "
        f"L {hx + 30.5:.2f} {hy + 15.2:.2f} "
        f"C {hx + 27.0:.2f} {hy + 14.2:.2f}, {hx + 25.5:.2f} {hy + 10.5:.2f}, {hx + 26.8:.2f} {hy + 6.5:.2f} "
        f"L {hx + 28.0:.2f} {hy + 2.5:.2f} "
        # Under-arch of handle
        f"C {hx + 19.5:.2f} {hy - 6.0:.2f}, {hx + 10.5:.2f} {hy - 8.5:.2f}, {hx:.2f} {hy - 8.5:.2f} "
        f"C {hx - 10.5:.2f} {hy - 8.5:.2f}, {hx - 19.5:.2f} {hy - 6.0:.2f}, {hx - 28.0:.2f} {hy + 2.5:.2f} "
        # Left receiver cup
        f"L {hx - 26.8:.2f} {hy + 6.5:.2f} "
        f"C {hx - 25.5:.2f} {hy + 10.5:.2f}, {hx - 27.0:.2f} {hy + 14.2:.2f}, {hx - 30.5:.2f} {hy + 15.2:.2f} "
        f"L {hx - 41.0:.2f} {hy + 18.0:.2f} "
        f"C {hx - 45.5:.2f} {hy + 19.0:.2f}, {hx - 50.0:.2f} {hy + 17.5:.2f}, {hx - 51.5:.2f} {hy + 14.0:.2f} Z"
    )
    shapes.append({
        "tag": "path",
        "d": handset_d,
        "fill": "none",
        "stroke": INK1,
        "stroke-width": "3.0",
        "stroke-linejoin": "round",
        "stroke-linecap": "round",
    })
    # Inner decorative acoustic highlight line along handle spine
    shapes.append({
        "tag": "path",
        "d": (
            f"M {hx - 31.0:.2f} {hy - 6.5:.2f} "
            f"C {hx - 18.0:.2f} {hy - 13.8:.2f}, {hx + 18.0:.2f} {hy - 13.8:.2f}, {hx + 31.0:.2f} {hy - 6.5:.2f}"
        ),
        "fill": "none",
        "stroke": INK1,
        "stroke-width": "1.3",
        "stroke-linecap": "round",
    })
    # Ear-cup speaker grille lines (3 tiny acoustic dots on each cup)
    for sign in (-1.0, 1.0):
        ex = hx + sign * 39.5
        ey = hy + 11.2
        for k in (-4.2, 0.0, 4.2):
            shapes.append({
                "tag": "circle",
                "cx": f"{ex + k:.2f}",
                "cy": f"{ey + sign * k * 0.22:.2f}",
                "r": "1.35",
                "fill": INK1,
            })

    # Radiating echo / ring arcs on left & right of handset (spot color #2 with registration offset)
    for side in (-1.0, 1.0):
        origin_x = hx + side * 56.0 + REG_X
        origin_y = hy - 2.0 + REG_Y
        for idx, (rad, sw) in enumerate([(11.5, 2.3), (18.5, 1.8), (25.5, 1.3)]):
            if side < 0:
                d_start, d_end = 236.0, 304.0
            else:
                d_start, d_end = 56.0, 124.0
            shapes.append({
                "tag": "path",
                "d": arc_path(origin_x, origin_y, rad, d_start, d_end),
                "fill": "none",
                "stroke": INK2,
                "stroke-width": f"{sw:.2f}",
                "stroke-linecap": "round",
            })

    # 4. Rotary dial ring centered directly around the status LED bezel
    led_cx, led_cy = LED_POS[0] * CW, LED_POS[1] * CH  # (150.0, 336.18)
    dial_outer_r = 31.5
    dial_hole_r = 22.2
    shapes.append({
        "tag": "circle",
        "cx": f"{led_cx:.2f}",
        "cy": f"{led_cy:.2f}",
        "r": f"{dial_outer_r:.2f}",
        "fill": "none",
        "stroke": INK1,
        "stroke-width": "1.6",
    })
    # 10 classic rotary finger holes spanning from 62 deg clockwise around to 332 deg (leaving finger-stop gap at ~108-145 deg?
    # Classic rotary dial: holes start near 45 deg (top-right) counter-clockwise over top to 255 deg (bottom-left),
    # finger stop sits at ~120 deg (bottom-right).
    for i in range(10):
        ang = 52.0 - i * 26.5  # 52 deg -> -186.5 deg (counter-clockwise across top & left)
        px, py = polar(led_cx, led_cy, dial_hole_r, ang)
        shapes.append({
            "tag": "circle",
            "cx": f"{px:.2f}",
            "cy": f"{py:.2f}",
            "r": "2.95",
            "fill": "none",
            "stroke": INK1,
            "stroke-width": "1.45",
        })
    # Finger-stop indicator wedge at ~118 deg in amber spot ink
    fs_x0, fs_y0 = polar(led_cx + REG_X, led_cy + REG_Y, dial_outer_r - 1.0, 118.0)
    fs_x1, fs_y1 = polar(led_cx + REG_X, led_cy + REG_Y, dial_hole_r - 3.5, 118.0)
    shapes.append({
        "tag": "line",
        "x1": f"{fs_x0:.2f}",
        "y1": f"{fs_y0:.2f}",
        "x2": f"{fs_x1:.2f}",
        "y2": f"{fs_y1:.2f}",
        "stroke": INK2,
        "stroke-width": "3.0",
        "stroke-linecap": "round",
    })

    # 5. Dark machined metal LED bezel (physical hardware shading, not ink)
    outer_r = 10.2
    gradients.append({
        "tag": "linearGradient",
        "id": "ledBezelGrad",
        "x1": "15%",
        "y1": "10%",
        "x2": "85%",
        "y2": "90%",
        "stops": [
            ["0%", "#707c8e", "1"],
            ["52%", "#323a46", "1"],
            ["100%", "#12151a", "1"],
        ],
    })
    shapes.extend([
        {
            "tag": "circle",
            "cx": f"{led_cx + SHADOW_DX:.2f}",
            "cy": f"{led_cy + SHADOW_DY:.2f}",
            "r": f"{outer_r + 0.6:.2f}",
            "fill": "#000000",
            "fill-opacity": "0.34",
        },
        {
            "tag": "circle",
            "cx": f"{led_cx:.2f}",
            "cy": f"{led_cy:.2f}",
            "r": f"{outer_r:.2f}",
            "fill": "url(#ledBezelGrad)",
        },
        {
            "tag": "circle",
            "cx": f"{led_cx:.2f}",
            "cy": f"{led_cy:.2f}",
            "r": f"{outer_r * 0.66:.2f}",
            "fill": "#14181e",
        },
    ])

    # 6. Bottom model wordmark (EQD two-tone style, matching Snow Pile OD)
    texts.append({
        "font": "brand",
        "text": "BLUE PHONE",
        "box": [32.0, 468.0, 236.0, 22.0],
        "fill": INK1,
        "tracking": 140,
    })
    texts.append({
        "font": "label",
        "text": "DELAY & REVERB",
        "box": [66.0 + REG_X, 496.0 + REG_Y, 168.0, 8.2],
        "fill": INK2,
        "tracking": 220,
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
    items = [("Before (0.1.2)", before_png), ("After (Blue Phone 0.1.3)", after_png)]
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
        ("Knobs & Scale", (int(w * 0.05), int(h * 0.04), int(w * 0.95), int(h * 0.49))),
        ("Handset, Dial & Side Jacks", (0, int(h * 0.42), w, int(h * 0.72))),
        ("Footswitch & Wordmark", (int(w * 0.05), int(h * 0.68), int(w * 0.95), int(h * 0.98))),
    ]
    rendered = []
    target_w = 520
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

    # 1. Capture before render if legacy directory still exists
    before_dir = PREVIEW_ROOT / "before"
    if LEGACY_PACK.exists() and not TARGET_PACK.exists():
        before_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run([str(HOST_CHECK), "--panel", str(LEGACY_PACK), str(before_dir)], check=True)
        dll_before = sha256_file(LEGACY_PACK / "runtime" / "windows-x64" / "DispatchMasterDSP.dll")
        LEGACY_PACK.rename(TARGET_PACK)
        print(f"Renamed: {LEGACY_PACK.name} -> {TARGET_PACK.name}")
    elif TARGET_PACK.exists():
        dll_before = sha256_file(TARGET_PACK / "runtime" / "windows-x64" / "DispatchMasterDSP.dll")
    else:
        raise FileNotFoundError(f"Neither {LEGACY_PACK} nor {TARGET_PACK} exists")

    # 2. Update pack.json (preserve stable id & native controls, bump pack_version 0.1.2 -> 0.1.3)
    pack_json_path = TARGET_PACK / "pack.json"
    pack_meta = json.loads(pack_json_path.read_text(encoding="utf-8-sig"))
    assert pack_meta["id"] == "eqd-dispatch-master-circuit"
    pack_meta["pack_version"] = "0.1.5"
    pack_meta["name"] = "Blue Phone"
    pack_meta["manufacturer"] = "Pedal Lab Factory"
    pack_meta["asset_rights"] = {
        "engine": "Independent circuit-informed real-time delay & reverb DSP by Pedal Lab Factory; no factory firmware.",
        "panel": "Original Blue Phone sky-blue white silkscreen panel artwork by Pedal Lab Factory.",
    }
    pack_json_path.write_text(json.dumps(pack_meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 3. Update Description.txt & LICENSE per open-source checklist template
    description_text = (
        "Blue Phone — Independent DSP Model by Pedal Lab Factory\n\n"
        "Modeled after / inspired by the circuit topology and sonic character of the EarthQuaker Devices Dispatch Master.\n"
        "This pack is an independent, non-official software implementation with original artwork and DSP code.\n"
        "It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.\n\n"
        "Controls:\n"
        "- Mix: Blends SPICE-informed analog dry path (-0.22 dB) with 10.72 kHz DAC-filtered wet signal.\n"
        "- Time: Delay line time.\n"
        "- Repeats: Delay feedback regeneration.\n"
        "- Reverb: Delay-into-reverb coupling and modulated stereo figure-eight diffusion tank depth.\n\n"
        "Factory FV-1 code, measured knob curves and hardware calibration are not included.\n\n"
        "说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 EarthQuaker Devices Dispatch Master，"
        "采用原创名称与天蓝色白字调度电话丝印面板设计，与原硬件厂商无任何官方关联或授权关系。\n"
    )
    (TARGET_PACK / "Description.txt").write_text(description_text, encoding="utf-8")

    license_text = (
        "Independent circuit-informed DSP and original panel implementation by Pedal Lab Factory for use with Pedal Lab.\n"
        "EarthQuaker Devices and Dispatch Master are referenced solely to describe the circuit topology and sonic inspiration.\n"
        "All third-party product names and trademarks belong to their respective owners.\n"
        "No factory firmware or source NAM captures are included in this runtime Pack.\n"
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
            "--font", f"mono={MONO_FONT}",
            "--output", str(visual_dir / "artwork.svg"),
        ],
        check=True,
    )

    # 5. Verify DLL byte-identity, render via PedalHostCheck --panel, regenerate thumbnail.png & checksums.json
    dll_after = sha256_file(TARGET_PACK / "runtime" / "windows-x64" / "DispatchMasterDSP.dll")
    assert dll_before == dll_after, f"DSP DLL changed unexpectedly: {dll_before} != {dll_after}"
    print(f"Verified DispatchMasterDSP.dll SHA-256 unchanged: {dll_after}")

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
