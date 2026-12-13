"""Unified standardized (制式) visual & panel generator for the Pedal Lab Factory IRIS series.

All 5 IRIS pedals share the exact same die-cast 68 x 118 x 36 mm enclosure,
1-over-2 prism knob triangle, nickel side jacks, optical aperture LED ring,
chrome 3PDT footswitch, and 2-spot-color silkscreen architecture.

Each model only varies its rainbow powder-coat color, 2-ink palette, LED color,
model designation, subtitle, and knob labels.

Usage:
    python pack-development/iris-series/build_iris_panel.py lemon-od --output build/previews/iris-lemon-od-preview --source-pack "Pedal Pack/BOSS SD-1 Super OverDrive"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
MAKE_ARTWORK = REPO_ROOT / "tools" / "make_panel_artwork.py"
PACK_TOOL = REPO_ROOT / "tools" / "pack_tool.py"
HOST_CHECK = REPO_ROOT / "build" / "PedalHostCheck_artefacts" / "Release" / "PedalHostCheck.exe"

LEGACY_FOLDERS = {
    "lemon-od": "BOSS SD-1 Super OverDrive",
    "blue-od": "BOSS BD-2 Blues Driver",
    "gold-od": "BOSS OD-3 OverDrive",
    "orange-ds": "BOSS DS-1 Distortion",
    "green-tr": "BOSS TR-2 Tremolo (Preview)",
}

# ---------------------------------------------------------------------------
# Standardized IRIS Enclosure & Hardware Geometry (mm & 300-unit face space)
# ---------------------------------------------------------------------------
WIDTH_MM = 68.0
HEIGHT_MM = 118.0
DEPTH_MM = 36.0
CORNER_R_MM = 5.0
BEVEL_MM = 2.6

CANVAS_W = 300.0
CANVAS_H = round(CANVAS_W * HEIGHT_MM / WIDTH_MM, 4)  # 520.5882

# Spot-color #2 silkscreen registration offset (~0.18 mm in 300-unit face space)
REG_X = 0.50
REG_Y = -0.35

# Normalized hardware centers (shared between visual.json and panel.json)
# 1-over-2 upright prism triangle:
#   top-center: tone (TONE / WAVE)
#   bottom-left: aux1 (LEVEL / RATE)
#   bottom-right: gain (DRIVE / GAIN / DIST / DEPTH)
KNOB_SIZE_NORM = 0.255  # 17.34 mm real diameter
KNOB_POS = {
    "tone": (0.500, 0.180),
    "aux1": (0.255, 0.328),
    "gain": (0.745, 0.328),
}

JACK_Y_NORM = 0.492
LED_POS = (0.500, 0.728)
STOMP_POS = (0.500, 0.860)
FOOTSWITCH_SIZE_NORM = 0.205  # 13.94 mm real 3PDT hex nut

# ---------------------------------------------------------------------------
# IRIS Series Model Definitions (5-pedal Rainbow Lineup)
# ---------------------------------------------------------------------------
IRIS_MODELS = {
    "lemon-od": {
        "pack_id": "boss-sd1-circuit",
        "name": "IRIS Lemon OD",
        "model_tag": "LEMON OD",
        "code": "IR-01",
        "subtitle": "ASYMMETRIC OVERDRIVE",
        "reference": "BOSS SD-1 Super OverDrive",
        "effect_types": ["Overdrive"],
        "body_top": "#edd13b",
        "body_bottom": "#e2c32c",
        "ink1": "#1b242c",
        "ink2": "#6e5a10",
        "knob_cap": "#1c1f24",
        "knob_skirt": "#111317",
        "pointer": "#f4f0e4",
        "led_color": "#ff3a24",
        "grain": 0.20,
        "seed": 4101,
        "labels": {"aux1": "LEVEL", "tone": "TONE", "gain": "DRIVE"},
    },
    "blue-od": {
        "pack_id": "boss-bd2-circuit",
        "name": "IRIS Blue OD",
        "model_tag": "BLUE OD",
        "code": "IR-02",
        "subtitle": "DISCRETE BLUES OVERDRIVE",
        "reference": "BOSS BD-2 Blues Driver",
        "effect_types": ["Overdrive"],
        "body_top": "#215c99",
        "body_bottom": "#1a4d84",
        "ink1": "#edf4fa",
        "ink2": "#7cc4eb",
        "knob_cap": "#1a1d22",
        "knob_skirt": "#101216",
        "pointer": "#f4f0e4",
        "led_color": "#38d8ff",
        "grain": 0.20,
        "seed": 4102,
        "labels": {"aux1": "LEVEL", "tone": "TONE", "gain": "GAIN"},
    },
    "gold-od": {
        "pack_id": "boss-od3-circuit",
        "name": "IRIS Gold OD",
        "model_tag": "GOLD OD",
        "code": "IR-03",
        "subtitle": "DUAL-STAGE OVERDRIVE",
        "reference": "BOSS OD-3 OverDrive",
        "effect_types": ["Overdrive"],
        "body_top": "#dca22b",
        "body_bottom": "#cd9220",
        "ink1": "#241c14",
        "ink2": "#7a5310",
        "knob_cap": "#1c1f24",
        "knob_skirt": "#111317",
        "pointer": "#f4f0e4",
        "led_color": "#ff7a1a",
        "grain": 0.20,
        "seed": 4103,
        "labels": {"aux1": "LEVEL", "tone": "TONE", "gain": "DRIVE"},
    },
    "orange-ds": {
        "pack_id": "boss-ds1-circuit",
        "name": "IRIS Orange DS",
        "model_tag": "ORANGE DS",
        "code": "IR-04",
        "subtitle": "HARD-CLIP DISTORTION",
        "reference": "BOSS DS-1 Distortion",
        "effect_types": ["Distortion"],
        "body_top": "#e56722",
        "body_bottom": "#d45818",
        "ink1": "#1c1816",
        "ink2": "#f5efe2",
        "knob_cap": "#1c1f24",
        "knob_skirt": "#111317",
        "pointer": "#f4f0e4",
        "led_color": "#ff2d24",
        "grain": 0.20,
        "seed": 4104,
        "labels": {"aux1": "LEVEL", "tone": "TONE", "gain": "DIST"},
    },
    "green-tr": {
        "pack_id": "boss-tr2-circuit",
        "name": "IRIS Green TR",
        "model_tag": "GREEN TR",
        "code": "IR-05",
        "subtitle": "ANALOG OPTICAL TREMOLO",
        "reference": "BOSS TR-2 Tremolo",
        "effect_types": ["Tremolo"],
        "body_top": "#2d9466",
        "body_bottom": "#248056",
        "ink1": "#eef7f2",
        "ink2": "#8ee0b8",
        "knob_cap": "#1a1d22",
        "knob_skirt": "#101216",
        "pointer": "#f4f0e4",
        "led_color": "#ffe066",
        "grain": 0.20,
        "seed": 4105,
        "labels": {"aux1": "RATE", "tone": "WAVE", "gain": "DEPTH"},
    },
}


def make_rounded_outline(w_mm: float, h_mm: float, r_mm: float, segs: int = 16) -> list[list[float]]:
    """Generate a smooth 16-segment-per-corner normalized die-cast enclosure outline."""
    rx = r_mm / w_mm
    ry = r_mm / h_mm
    corners = [
        (1.0 - rx, ry, -math.pi / 2.0, 0.0),              # top-right
        (1.0 - rx, 1.0 - ry, 0.0, math.pi / 2.0),         # bottom-right
        (rx, 1.0 - ry, math.pi / 2.0, math.pi),           # bottom-left
        (rx, ry, math.pi, 1.5 * math.pi),                 # top-left
    ]
    pts: list[list[float]] = []
    for cx, cy, a0, a1 in corners:
        for i in range(segs + 1):
            t = a0 + (a1 - a0) * (i / segs)
            x = round(cx + rx * math.cos(t), 5)
            y = round(cy + ry * math.sin(t), 5)
            pts.append([max(0.0, min(1.0, x)), max(0.0, min(1.0, y))])
    return pts


def build_visual_json(spec: dict) -> dict:
    """Build visual.json using edge=cast strict top-down recipe."""
    hardware = []
    for ctrl_id in ("aux1", "tone", "gain"):
        px, py = KNOB_POS[ctrl_id]
        hardware.append({
            "id": ctrl_id,
            "label": spec["labels"][ctrl_id],
            "position": [round(px, 4), round(py, 4)],
            "size": KNOB_SIZE_NORM,
        })
    return {
        "version": 1,
        "fidelity": "prototype",
        "dimensions_mm": [WIDTH_MM, HEIGHT_MM, DEPTH_MM],
        "bevel_mm": BEVEL_MM,
        "outline": make_rounded_outline(WIDTH_MM, HEIGHT_MM, CORNER_R_MM, segs=16),
        "hardware": hardware,
        "stomp": [STOMP_POS[0], STOMP_POS[1]],
        "led": [LED_POS[0], LED_POS[1]],
        "side_jacks": {
            "y": JACK_Y_NORM,
            "metal": "nickel",
        },
        "artwork": "visual/artwork.svg",
        "render": {
            "finish": "powder",
            "edge": "cast",
            "labels": "artwork",
            "body_top": spec["body_top"],
            "body_bottom": spec["body_bottom"],
            "silk": spec["ink1"],
            "knob_style": "knurled",
            "knob_cap": spec["knob_cap"],
            "knob_skirt": spec["knob_skirt"],
            "pointer": spec["pointer"],
            "led_color": spec["led_color"],
            "footswitch_style": "chrome",
            "footswitch_size": FOOTSWITCH_SIZE_NORM,
            "grain": spec["grain"],
            "seed": spec["seed"],
        },
    }


def add_knob_scale(shapes: list[dict], cx: float, cy: float, r_knob: float, ink1: str, ink2: str) -> None:
    """Precision optical-dial scale around a knob: 11 radial ticks + subtle outer arc."""
    # Standard potentiometer travel: -135 deg (7 o'clock) to +135 deg (5 o'clock), 0 deg = 12 o'clock
    r_in_minor = r_knob + 4.8
    r_out_minor = r_knob + 8.0
    r_in_major = r_knob + 4.2
    r_out_major = r_knob + 10.2

    for i in range(11):
        deg = -135.0 + i * 27.0
        rad = math.radians(deg - 90.0)
        is_major = i in (0, 5, 10)
        r0 = r_in_major if is_major else r_in_minor
        r1 = r_out_major if is_major else r_out_minor
        ox = REG_X if is_major else 0.0
        oy = REG_Y if is_major else 0.0
        shapes.append({
            "tag": "line",
            "x1": f"{cx + r0 * math.cos(rad) + ox:.2f}",
            "y1": f"{cy + r0 * math.sin(rad) + oy:.2f}",
            "x2": f"{cx + r1 * math.cos(rad) + ox:.2f}",
            "y2": f"{cy + r1 * math.sin(rad) + oy:.2f}",
            "stroke": ink2 if is_major else ink1,
            "stroke-width": "2.1" if is_major else "1.35",
            "stroke-linecap": "round",
        })


def add_iris_aperture_emblem(shapes: list[dict], cx: float, cy: float, ink1: str, ink2: str) -> None:
    """Signature 6-blade geometric optical iris motif framing the status LED.

    Pure flat silkscreen ink (2 spot colors, ink2 with registration offset),
    plus a physical metallic LED bezel with cast shadow along (0.42, 0.91).
    """
    r_outer = 21.5
    r_inner = 11.2

    # Crisp continuous outer lens ring (ink1)
    shapes.append({
        "tag": "circle",
        "cx": f"{cx:.2f}",
        "cy": f"{cy:.2f}",
        "r": f"{r_outer:.2f}",
        "fill": "none",
        "stroke": ink1,
        "stroke-width": "1.55",
    })

    # 6 mathematically tangential shutter blades (tangent to r_inner, terminating cleanly on r_outer)
    # Distance along tangent from tangency point to outer circle: L = sqrt(r_outer^2 - r_inner^2)
    blade_len = math.sqrt(r_outer * r_outer - r_inner * r_inner)
    for k in range(6):
        theta = math.radians(k * 60.0)
        # Tangency point on inner circle
        tx = cx + r_inner * math.cos(theta)
        ty = cy + r_inner * math.sin(theta)
        # Unit tangent vector (clockwise)
        ux, uy = -math.sin(theta), math.cos(theta)
        ex = tx + blade_len * ux
        ey = ty + blade_len * uy
        use_ink2 = (k % 2 == 1)
        ox = REG_X if use_ink2 else 0.0
        oy = REG_Y if use_ink2 else 0.0
        shapes.append({
            "tag": "line",
            "x1": f"{tx + ox:.2f}",
            "y1": f"{ty + oy:.2f}",
            "x2": f"{ex + ox:.2f}",
            "y2": f"{ey + oy:.2f}",
            "stroke": ink2 if use_ink2 else ink1,
            "stroke-width": "1.45",
            "stroke-linecap": "butt",
        })

    # Physical LED bezel (chrome/nickel ring, NOT silkscreen ink, so subtle metal gradient + cast shadow allowed)
    # Shadow along shared key light (0.42, 0.91)
    shapes.append({
        "tag": "circle",
        "cx": f"{cx + 1.15:.2f}",
        "cy": f"{cy + 2.50:.2f}",
        "r": "8.4",
        "fill": "#000000",
        "fill-opacity": "0.28",
    })
    shapes.append({
        "tag": "circle",
        "cx": f"{cx:.2f}",
        "cy": f"{cy:.2f}",
        "r": "8.2",
        "fill": "url(#ledBezelGrad)",
        "stroke": "#2a2e33",
        "stroke-width": "0.7",
    })
    shapes.append({
        "tag": "circle",
        "cx": f"{cx:.2f}",
        "cy": f"{cy:.2f}",
        "r": "5.5",
        "fill": "#1e2126",
    })


def build_panel_recipe(spec: dict) -> dict:
    """Build authoring/panel.json for make_panel_artwork.py."""
    ink1 = spec["ink1"]
    ink2 = spec["ink2"]

    gradients = [
        {
            "tag": "linearGradient",
            "id": "ledBezelGrad",
            "x1": "15%",
            "y1": "10%",
            "x2": "85%",
            "y2": "90%",
            "stops": [
                ["0%", "#c8cdd2", "1.0"],
                ["42%", "#7e858b", "1.0"],
                ["78%", "#494f55", "1.0"],
                ["100%", "#6b6862", "1.0"],
            ],
        }
    ]

    shapes: list[dict] = []
    texts: list[dict] = []

    # --- 1. Prism 1-over-2 Knob Scales & Labels ---
    r_knob = (KNOB_SIZE_NORM * CANVAS_W) / 2.0  # 38.25
    knob_coords = {
        k: (px * CANVAS_W, py * CANVAS_H) for k, (px, py) in KNOB_POS.items()
    }
    tx, ty = knob_coords["tone"]
    lx, ly = knob_coords["aux1"]
    rx, ry = knob_coords["gain"]

    for ctrl_id in ("tone", "aux1", "gain"):
        cx, cy = knob_coords[ctrl_id]
        add_knob_scale(shapes, cx, cy, r_knob, ink1, ink2)

    # Top-center knob label ABOVE the knob
    texts.append({
        "font": "label",
        "text": spec["labels"]["tone"],
        "box": [tx - 46.0, ty - r_knob - 25.0, 92.0, 10.5],
        "fill": ink1,
        "tracking": 140,
    })
    # Bottom-left & bottom-right knob labels BELOW the knobs
    texts.append({
        "font": "label",
        "text": spec["labels"]["aux1"],
        "box": [lx - 48.0, ly + r_knob + 14.5, 96.0, 10.5],
        "fill": ink1,
        "tracking": 140,
    })
    texts.append({
        "font": "label",
        "text": spec["labels"]["gain"],
        "box": [rx - 48.0, ry + r_knob + 14.5, 96.0, 10.5],
        "fill": ink1,
        "tracking": 140,
    })

    # --- 2. Standardized IRIS Centerpiece Nameplate (y = 280..346, clean open face) ---
    # Primary Series Wordmark: "IRIS"
    texts.append({
        "font": "brand",
        "text": "IRIS",
        "box": [55.0, 282.0, 190.0, 29.0],
        "fill": ink1,
        "tracking": 340,
    })

    # Model Designation Tag (e.g., "LEMON OD") in ink2 with registration offset
    texts.append({
        "font": "brand",
        "text": spec["model_tag"],
        "box": [44.0 + REG_X, 317.0 + REG_Y, 212.0, 12.2],
        "fill": ink2,
        "tracking": 220,
    })

    # Circuit / Function Subtitle in clean micro-caps
    texts.append({
        "font": "label",
        "text": spec["subtitle"],
        "box": [34.0, 335.5, 232.0, 7.8],
        "fill": ink1,
        "tracking": 160,
    })

    # --- 3. Optical Iris / Aperture Emblem + LED Bezel (cy = 379.0) ---
    led_cx = LED_POS[0] * CANVAS_W
    led_cy = LED_POS[1] * CANVAS_H
    add_iris_aperture_emblem(shapes, led_cx, led_cy, ink1, ink2)

    return {
        "canvas": [CANVAS_W, CANVAS_H],
        "gradients": gradients,
        "shapes": shapes,
        "texts": texts,
    }


def make_description(spec: dict) -> str:
    return (
        f"{spec['name']} — Independent DSP Model by Pedal Lab Factory\n\n"
        f"Modeled after / inspired by the circuit topology and sonic character of the {spec['reference']}.\n"
        f"This pack is an independent, non-official software implementation with original artwork and DSP code.\n"
        f"It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.\n\n"
        f"说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 {spec['reference']}，"
        f"采用 IRIS 彩虹系列原创制式外观与命名，与原硬件厂商无任何官方关联或授权关系。\n"
    )


def make_license(spec: dict) -> str:
    return (
        f"Independent DSP and original panel implementation by Pedal Lab Factory for use with Pedal Lab.\n"
        f"{spec['reference']} is referenced solely to describe the circuit topology and sonic inspiration.\n"
        f"All third-party product names and trademarks belong to their respective owners.\n"
    )


def build_pack(model_key: str, output_dir: Path, source_pack: Path,
               brand_font: Path, label_font: Path, preview_mode: bool = True) -> None:
    spec = IRIS_MODELS[model_key]
    output_dir.mkdir(parents=True, exist_ok=True)
    visual_dir = output_dir / "visual"
    visual_dir.mkdir(parents=True, exist_ok=True)

    # Copy runtime DLL(s) from source pack if building a standalone preview copy
    if output_dir.resolve() != source_pack.resolve():
        src_runtime = source_pack / "runtime"
        dst_runtime = output_dir / "runtime"
        if dst_runtime.exists():
            shutil.rmtree(dst_runtime)
        shutil.copytree(src_runtime, dst_runtime)
        # Copy thumbnail temporarily so validate passes before fresh render
        src_thumb = source_pack / "thumbnail.png"
        if src_thumb.exists() and not (output_dir / "thumbnail.png").exists():
            shutil.copy2(src_thumb, output_dir / "thumbnail.png")

    # Remove old BOSS hardware.svg if present
    old_hw = visual_dir / "hardware.svg"
    if old_hw.exists():
        old_hw.unlink()

    # Load and update pack.json (preserving stable id & native controls/module!)
    src_pack_json = json.loads((source_pack / "pack.json").read_text(encoding="utf-8-sig"))
    src_pack_json["name"] = spec["name"]
    src_pack_json["manufacturer"] = "Pedal Lab Factory"
    src_pack_json["effect_types"] = spec["effect_types"]
    src_pack_json["asset_rights"] = {
        "engine": "Independent circuit-derived DSP by Pedal Lab Factory.",
        "panel": "Original IRIS series standardized artwork by Pedal Lab Factory.",
    }
    if not preview_mode:
        # Increment patch version when migrating real packs
        parts = [int(p) for p in src_pack_json["pack_version"].split(".")]
        parts[-1] += 1
        src_pack_json["pack_version"] = ".".join(str(p) for p in parts)

    (output_dir / "pack.json").write_text(
        json.dumps(src_pack_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output_dir / "Description.txt").write_text(make_description(spec), encoding="utf-8")
    (output_dir / "LICENSE").write_text(make_license(spec), encoding="utf-8")

    # Write visual.json
    visual = build_visual_json(spec)
    (visual_dir / "visual.json").write_text(
        json.dumps(visual, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    # Write authoring recipe in pack-development/iris-series/recipes/ (kept out of runtime pack!)
    recipe_dir = Path(__file__).resolve().parent / "recipes"
    recipe_dir.mkdir(parents=True, exist_ok=True)
    recipe_path = recipe_dir / f"{model_key}-panel.json"
    recipe = build_panel_recipe(spec)
    recipe_path.write_text(json.dumps(recipe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Render font-independent SVG via tools/make_panel_artwork.py
    svg_path = visual_dir / "artwork.svg"
    cmd = [
        sys.executable,
        str(MAKE_ARTWORK),
        str(recipe_path),
        "--font", f"brand={brand_font}",
        "--font", f"label={label_font}",
        "--output", str(svg_path),
    ]
    subprocess.run(cmd, check=True)
    print(f"Built IRIS pack ({model_key}) at: {output_dir}")


def write_checksums(pack_dir: Path) -> None:
    """Compute SHA-256 checksums for all files in pack_dir (excluding checksums.json)."""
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


def render_and_update_thumbnail(pack_dir: Path, preview_dir: Path) -> Path:
    """Run PedalHostCheck --panel, write transparent thumbnail.png, and update checksums."""
    preview_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(HOST_CHECK), "--panel", str(pack_dir), str(preview_dir)], check=True)
    front_1x = preview_dir / "front-1x.png"
    front_2x = preview_dir / "front-2x.png"
    im = Image.open(front_1x).convert("RGBA")
    bbox = im.getbbox()
    if bbox:
        pad = 6
        x0 = max(0, bbox[0] - pad)
        y0 = max(0, bbox[1] - pad)
        x1 = min(im.width, bbox[2] + pad)
        y1 = min(im.height, bbox[3] + pad)
        im = im.crop((x0, y0, x1, y1))
    im.save(pack_dir / "thumbnail.png")
    write_checksums(pack_dir)
    subprocess.run([sys.executable, str(PACK_TOOL), "validate", str(pack_dir)], check=True)
    return front_2x


def migrate_all(brand_font: Path, label_font: Path) -> None:
    pedal_pack_root = REPO_ROOT / "Pedal Pack"
    preview_root = REPO_ROOT / "build" / "previews" / "iris-series"
    preview_root.mkdir(parents=True, exist_ok=True)

    rendered_2x: list[tuple[str, Path]] = []
    for key in ("lemon-od", "blue-od", "gold-od", "orange-ds", "green-tr"):
        spec = IRIS_MODELS[key]
        legacy_dir = pedal_pack_root / LEGACY_FOLDERS[key]
        target_dir = pedal_pack_root / spec["name"]
        if legacy_dir.exists() and not target_dir.exists():
            legacy_dir.rename(target_dir)
            print(f"Renamed: {legacy_dir.name} -> {target_dir.name}")
        elif not target_dir.exists():
            raise FileNotFoundError(f"Neither {legacy_dir} nor {target_dir} exists")

        build_pack(key, target_dir, target_dir, brand_font, label_font, preview_mode=False)
        front_2x = render_and_update_thumbnail(target_dir, preview_root / key)
        rendered_2x.append((spec["name"], front_2x))

    # Compose 5-pedal rainbow family portrait on warm wood-toned backdrop
    imgs = [Image.open(p).convert("RGBA") for _, p in rendered_2x]
    target_h = 680
    resized = [
        im.resize((int(round(im.width * target_h / im.height)), target_h), Image.Resampling.LANCZOS)
        for im in imgs
    ]
    pad = 24
    total_w = sum(im.width for im in resized) + pad * (len(resized) + 1)
    lineup = Image.new("RGBA", (total_w, target_h + pad * 2), (46, 36, 28, 255))
    x = pad
    for im in resized:
        lineup.alpha_composite(im, (x, pad))
        x += im.width + pad
    lineup_path = preview_root / "iris-family-lineup.png"
    lineup.save(lineup_path)
    print(f"Saved 5-pedal lineup: {lineup_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=sorted(IRIS_MODELS.keys()) + ["all"])
    parser.add_argument("--source-pack", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--brand-font", type=Path, default=Path("C:/Windows/Fonts/GOTHICB.TTF"))
    parser.add_argument("--label-font", type=Path, default=Path("C:/Windows/Fonts/arialbd.ttf"))
    parser.add_argument("--bump-version", action="store_true")
    args = parser.parse_args()
    if args.model == "all":
        migrate_all(args.brand_font, args.label_font)
        return
    if not args.source_pack or not args.output:
        parser.error("--source-pack and --output are required for single-model mode")
    build_pack(
        args.model,
        args.output,
        args.source_pack,
        args.brand_font,
        args.label_font,
        preview_mode=not args.bump_version,
    )


if __name__ == "__main__":
    main()
