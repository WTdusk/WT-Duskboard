"""Production panel generator & migration script for Pedal Lab Factory BB-1 Drive.

Finalized Design: Concept B — Midnight Cobalt (Tactical Instrument)
  - 72 x 120 x 36 mm die-cast enclosure (`edge=cast`, `finish=powder`, 5 mm corners, 2.8 mm bevel)
  - Midnight cobalt powder coat (#1c2d48 -> #15233a)
  - 2-over-1 triangle knob layout (GAIN top-left, VOLUME top-right, TONE lower-center)
  - Fluted dark knobs, nickel side jacks, dark machined LED bezel + cyan LED, chrome 3PDT
  - 2-spot silkscreen: ice-tint white (#bfe0f7) + signal vermilion-orange (#eb6a34) with REG_X/REG_Y offset
  - Preserves stable Pack ID `marshall-blues-breaker-circuit`, host controls, and `BluesBreakerDSP.dll` byte-for-byte.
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
LEGACY_PACK = REPO_ROOT / "Pedal Pack" / "Marshall Blues Breaker (Circuit Model)"
TARGET_PACK = REPO_ROOT / "Pedal Pack" / "BB-1 Drive"
DEV_DIR = Path(__file__).resolve().parent
PREVIEW_ROOT = REPO_ROOT / "build" / "previews" / "bb-1-drive"

MAKE_ARTWORK = REPO_ROOT / "tools" / "make_panel_artwork.py"
PACK_TOOL = REPO_ROOT / "tools" / "pack_tool.py"
HOST_CHECK = REPO_ROOT / "build" / "PedalHostCheck_artefacts" / "Release" / "PedalHostCheck.exe"

BRAND_FONT = Path("C:/Windows/Fonts/GOTHICB.TTF")
LABEL_FONT = Path("C:/Windows/Fonts/arialbd.ttf")

# Enclosure & face constants (shared between visual.json and panel.json)
WIDTH_MM = 72.0
HEIGHT_MM = 120.0
DEPTH_MM = 36.0
CORNER_R_MM = 5.0
BEVEL_MM = 2.8

CW = 300.0
CH = round(CW * HEIGHT_MM / WIDTH_MM, 4)  # 500.0

# Spot-color #2 silkscreen registration offset (~0.16 mm in 300-unit face space)
REG_X = 0.45
REG_Y = -0.30

# Top-left main light shadow offset (matches PedalHardwareRenderer.h)
SHADOW_DX = 1.3
SHADOW_DY = 2.8

INK1 = "#bfe0f7"  # Cool ice-tint white (HSV saturation > 0.22 for makeInkWear)
INK2 = "#5ba8e8"  # Cohesive sky-cobalt blue accent (replaces clashing orange)

KNOBS = [
    ("gain", "GAIN", 0.255, 0.188, 0.236),
    ("aux1", "VOLUME", 0.745, 0.188, 0.236),
    ("tone", "TONE", 0.500, 0.376, 0.236),
]
LED_POS = (0.500, 0.550)
STOMP_POS = (0.500, 0.842)
JACK_Y_NORM = 0.550


def rounded_rect_outline(width_mm: float, height_mm: float, corner_r_mm: float = 5.0, segs: int = 16) -> list[list[float]]:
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
            "seed": 5202,
            "grain": 0.22,
            "body_top": "#1c2d48",
            "body_bottom": "#15233a",
            "silk": INK1,
            "knob_style": "fluted",
            "knob_cap": "#1a1d24",
            "knob_skirt": "#0f1116",
            "pointer": "#eef4fa",
            "led_color": "#38d4ff",
            "footswitch_style": "chrome",
            "footswitch_size": 0.195,
        },
    }


def build_panel_recipe() -> dict:
    shapes: list[dict] = []
    texts: list[dict] = []
    gradients: list[dict] = []

    # Progressive dot scales and labels for the 3 knobs
    for kid, lbl, nx, ny, nsz in KNOBS:
        cx, cy = nx * CW, ny * CH
        r_knob = (nsz * CW) * 0.5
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
                "fill": INK2 if is_accent else INK1,
            })
        ly = cy + r_knob + 14.5
        texts.append({
            "font": "label",
            "text": lbl,
            "box": [cx - 38.0, ly, 76.0, 10.8],
            "fill": INK1,
            "tracking": 120,
        })

    # Dark gunmetal LED bezel (physical hardware shading, not ink)
    led_cx, led_cy = LED_POS[0] * CW, LED_POS[1] * CH
    outer_r = 10.5
    gradients.append({
        "tag": "linearGradient",
        "id": "ledBezelGrad",
        "x1": "15%",
        "y1": "10%",
        "x2": "85%",
        "y2": "90%",
        "stops": [
            ["0%", "#677285", "1"],
            ["52%", "#303642", "1"],
            ["100%", "#111317", "1"],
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
            "fill": "#14161a",
        },
    ])

    # Clean centered model identity block (no IN/OUT, no horizontal divider, no slashes, no Pedal Lab footer)
    block_y = 312.0
    texts.append({
        "font": "brand",
        "text": "BB-1 DRIVE",
        "box": [24.0, block_y, 252.0, 26.0],
        "fill": INK1,
        "tracking": 110,
    })
    texts.append({
        "font": "label",
        "text": "LOW-GAIN OVERDRIVE",
        "box": [40.0, block_y + 34.0, 220.0, 9.2],
        "fill": INK2,
        "tracking": 160,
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
    target_h = 680
    items = [("Before (0.1.1)", before_png), ("After (BB-1 Drive 0.1.2)", after_png)]
    imgs = []
    for label, p in items:
        im = Image.open(p).convert("RGBA")
        w = int(round(im.width * target_h / im.height))
        imgs.append((label, im.resize((w, target_h), Image.Resampling.LANCZOS)))

    pad_x = 40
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


def main() -> None:
    PREVIEW_ROOT.mkdir(parents=True, exist_ok=True)

    # 1. Capture before render if legacy directory still exists
    before_dir = PREVIEW_ROOT / "before"
    if LEGACY_PACK.exists() and not TARGET_PACK.exists():
        before_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run([str(HOST_CHECK), "--panel", str(LEGACY_PACK), str(before_dir)], check=True)
        dll_before = sha256_file(LEGACY_PACK / "runtime" / "windows-x64" / "BluesBreakerDSP.dll")
        LEGACY_PACK.rename(TARGET_PACK)
        print(f"Renamed: {LEGACY_PACK.name} -> {TARGET_PACK.name}")
    elif TARGET_PACK.exists():
        dll_before = sha256_file(TARGET_PACK / "runtime" / "windows-x64" / "BluesBreakerDSP.dll")
    else:
        raise FileNotFoundError(f"Neither {LEGACY_PACK} nor {TARGET_PACK} exists")

    # 2. Update pack.json (preserve stable id & native controls, bump pack_version 0.1.1 -> 0.1.2)
    pack_json_path = TARGET_PACK / "pack.json"
    pack_meta = json.loads(pack_json_path.read_text(encoding="utf-8-sig"))
    pack_meta["pack_version"] = "0.1.3"
    pack_meta["name"] = "BB-1 Drive"
    pack_meta["manufacturer"] = "Pedal Lab Factory"
    pack_meta["asset_rights"] = {
        "engine": "Independent SPICE-calibrated C++17 circuit-level real-time DSP by Pedal Lab Factory.",
        "panel": "Original BB-1 Drive Midnight Cobalt tactical instrument silkscreen panel artwork by Pedal Lab Factory.",
    }
    pack_json_path.write_text(json.dumps(pack_meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # 3. Update Description.txt & LICENSE per open-source checklist template
    description_text = (
        "BB-1 Drive — Independent DSP Model by Pedal Lab Factory\n\n"
        "Modeled after / inspired by the circuit topology and sonic character of the Marshall Blues Breaker.\n"
        "This pack is an independent, non-official software implementation with original artwork and DSP code.\n"
        "It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.\n\n"
        "Controls:\n"
        "- Gain: Dual TL072 overdrive stage with two pairs of feedback clipping diodes for transparent British breakup.\n"
        "- Tone: Loaded passive tone network shaping upper-mid presence and treble sheen.\n"
        "- Volume: Output level control.\n\n"
        "Calibrated offline against ngspice 47 simulations (zero audio-thread allocations).\n\n"
        "说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 Marshall Blues Breaker，"
        "采用原创名称与午夜靛蓝仪器丝印面板设计，与原硬件厂商无任何官方关联或授权关系。\n"
    )
    (TARGET_PACK / "Description.txt").write_text(description_text, encoding="utf-8")

    license_text = (
        "Independent C++17 circuit-level DSP and original panel implementation by Pedal Lab Factory for use with Pedal Lab.\n"
        "Marshall and Blues Breaker are referenced solely to describe the circuit topology and sonic inspiration.\n"
        "All third-party product names and trademarks belong to their respective owners.\n"
        "No source NAM captures are included in this runtime Pack.\n"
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
    dll_after = sha256_file(TARGET_PACK / "runtime" / "windows-x64" / "BluesBreakerDSP.dll")
    assert dll_before == dll_after, f"DSP DLL changed unexpectedly: {dll_before} != {dll_after}"
    print(f"Verified BluesBreakerDSP.dll SHA-256 unchanged: {dll_after}")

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

    # 6. Compose before/after comparison if before render exists
    before_2x = before_dir / "front-2x.png"
    after_2x = after_dir / "front-2x.png"
    if before_2x.exists() and after_2x.exists():
        compose_before_after(before_2x, after_2x, PREVIEW_ROOT / "before-after.png")


if __name__ == "__main__":
    main()
