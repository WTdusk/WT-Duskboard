"""Kowai Chan Fuzz pedal panel preview & pack migration builder (Pedal Lab Factory).

Uses the reusable Japanese silkscreen silhouette toolkit (`tools/screenprint_style.py`)
with a custom Deep Purple powder-coat palette (`edge=cast`, pure `artwork.svg`).

Source pack (when migrating): `Pedal Pack/EarthQuaker Devices Hizumitas [DSP Model]`
(`eqd-hizumitas-circuit`) -> `Pedal Pack/Kowai Chan Fuzz`

Usage:
    python pack-development/kowai-chan/build_kowai_chan_panel.py --preview
    python pack-development/kowai-chan/build_kowai_chan_panel.py --preview --style B
    python pack-development/kowai-chan/build_kowai_chan_panel.py --preview --style C
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from tools.screenprint_style import (  # noqa: E402
    ScreenprintPalette,
    build_character_svg_shapes,
    build_diagonal_accent_shapes,
    build_knob_scale_shapes,
    build_led_bezel_gradient,
    build_led_bezel_shapes,
    build_sparkle_path,
    make_rounded_outline,
    remove_small_islands,
)

MAKE_ARTWORK = REPO_ROOT / "tools" / "make_panel_artwork.py"
PACK_TOOL = REPO_ROOT / "tools" / "pack_tool.py"
HOST_CHECK = REPO_ROOT / "build" / "PedalHostCheck_artefacts" / "Release" / "PedalHostCheck.exe"

LEGACY_PACK_DIR = REPO_ROOT / "Pedal Pack" / "EarthQuaker Devices Hizumitas [DSP Model]"
TARGET_PACK_DIR = REPO_ROOT / "Pedal Pack" / "Kowai Chan Fuzz"
PREVIEW_ROOT = REPO_ROOT / "build" / "previews" / "kowai-chan-preview"
RAW_CHAR_PATH = Path(__file__).resolve().parent / "kowai-ghost-mascot.jpg"
RECIPE_PATH = Path(__file__).resolve().parent / "panel-recipe.json"

# ---------------------------------------------------------------------------
# Deep Purple Screenprint Palettes (all ink HSV sat > 0.22 for makeInkWear)
# ---------------------------------------------------------------------------
PALETTE_KOWAI_3C = ScreenprintPalette(
    name="kowai-deep-purple-3c",
    mode="3color",
    body_top="#36204b",       # Deep royal plum-purple powder-coat
    body_bottom="#251536",
    ink_primary="#f6b2cd",    # Sakura pink (HSV sat = 0.276 > 0.22): hair, lineart, labels
    ink_accent="#f04e79",     # Vivid crimson-berry (HSV sat = 0.675 > 0.22): bows, mask, dots
    ink_cel="#b5487b",        # Gothic plum-rose (HSV sat = 0.602 > 0.22): dress flat cel plate
    knob_cap="#f4e6ee",       # Soft sakura-ivory cap
    knob_skirt="#1a0f26",     # Deep obsidian-violet skirt
    pointer="#f04e79",
    led_color="#ff6aa8",      # Neon sakura-magenta LED
)

PALETTE_KOWAI_2C = ScreenprintPalette(
    name="kowai-deep-purple-2c",
    mode="2color",
    body_top="#36204b",
    body_bottom="#251536",
    ink_primary="#f6b2cd",    # Sakura pink (HSV sat = 0.276 > 0.22)
    ink_accent="#f04e79",     # Vivid crimson-berry (HSV sat = 0.675 > 0.22)
    ink_cel=None,
    knob_cap="#f4e6ee",
    knob_skirt="#1a0f26",
    pointer="#f04e79",
    led_color="#ff6aa8",
)

STYLE_PRESETS: dict[str, ScreenprintPalette] = {
    "C": PALETTE_KOWAI_3C,
    "B": PALETTE_KOWAI_2C,
}

# ---------------------------------------------------------------------------
# Enclosure & Hardware Geometry (mm & 300-unit face space)
# ---------------------------------------------------------------------------
WIDTH_MM = 70.0
HEIGHT_MM = 120.0
DEPTH_MM = 36.0
CORNER_R_MM = 5.0
BEVEL_MM = 2.8

CANVAS_W = 300.0
CANVAS_H = round(CANVAS_W * HEIGHT_MM / WIDTH_MM, 4)  # 514.2857

KNOB_SIZE_NORM = 0.214  # 14.98 mm scalloped knobs (matched to -Chan series)
KNOB_POS = {
    "aux1": (0.224, 0.132),  # VOLUME (top-left)
    "tone": (0.776, 0.132),  # TONE   (top-right)
    "gain": (0.500, 0.268),  # SUSTAIN (center)
}
KNOB_LABELS = {
    "aux1": "VOLUME",
    "tone": "TONE",
    "gain": "SUSTAIN",
}

LED_POS = (0.500, 0.080)
JACK_Y_NORM = 0.715
STOMP_POS = (0.500, 0.884)
FOOTSWITCH_SIZE_NORM = 0.194  # 13.6 mm 3PDT chrome footswitch


# ---------------------------------------------------------------------------
# Kowai Chan Custom Screenprint Plate Extractor
# ---------------------------------------------------------------------------
def extract_kowai_plates(image_path: Path) -> dict[str, np.ndarray]:
    """Extract clean 2-color silkscreen plates for the Kowai Chan chibi ghost mascot.

    - Crops tightly around the mascot foreground so it fills its pedal stage cleanly.
    - Primary ink (`ink_primary` sakura pink): bold black outlines, eyes, mouth.
    - Accent ink (`ink_accent` berry crimson): magenta-pink blush cheeks, tongue, wisps, sparkles.
    - Interior ghost body knocks out cleanly to the deep purple powder-coat shell.
    """
    im = Image.open(image_path).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    chroma = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)

    # Magenta-pink accent pixels (blush, tongue, wisps, sparkles)
    accent_raw = ((r - g) > 42.0) & (r > 120.0) & (chroma > 42.0)
    # Crisp black outline & eyes (excluding accent)
    primary_raw = (luma < 145.0) & (~accent_raw)

    # Tight bounding-box crop around all ink pixels with small margin
    ink_any = primary_raw | accent_raw
    ys, xs = np.where(ink_any)
    if len(ys) > 0:
        pad = 12
        y0 = max(0, int(ys.min()) - pad)
        y1 = min(arr.shape[0], int(ys.max()) + pad + 1)
        x0 = max(0, int(xs.min()) - pad)
        x1 = min(arr.shape[1], int(xs.max()) + pad + 1)
        primary_raw = primary_raw[y0:y1, x0:x1]
        accent_raw = accent_raw[y0:y1, x0:x1]

    primary = remove_small_islands(primary_raw, min_pixels=8)
    accent = remove_small_islands(accent_raw, min_pixels=8)
    primary = primary & (~accent)

    sh, sw = primary.shape
    return {
        "primary": primary,
        "accent": accent,
        "cel": np.zeros((sh, sw), dtype=bool),
        "fg": primary | accent,
        "sw": sw,
        "sh": sh,
    }


def build_visual_json(palette: ScreenprintPalette, seed: int = 8401) -> dict:
    hardware = [
        {"id": "aux1", "label": "Volume", "position": list(KNOB_POS["aux1"]), "size": KNOB_SIZE_NORM},
        {"id": "tone", "label": "Tone", "position": list(KNOB_POS["tone"]), "size": KNOB_SIZE_NORM},
        {"id": "gain", "label": "Sustain", "position": list(KNOB_POS["gain"]), "size": KNOB_SIZE_NORM},
    ]
    return {
        "version": 1,
        "fidelity": "prototype",
        "dimensions_mm": [WIDTH_MM, HEIGHT_MM, DEPTH_MM],
        "bevel_mm": BEVEL_MM,
        "outline": make_rounded_outline(WIDTH_MM, HEIGHT_MM, CORNER_R_MM, segs=16),
        "hardware": hardware,
        "stomp": [STOMP_POS[0], STOMP_POS[1]],
        "led": [LED_POS[0], LED_POS[1]],
        "side_jacks": {"y": JACK_Y_NORM, "metal": "nickel"},
        "artwork": "visual/artwork.svg",
        "render": {
            "finish": "powder",
            "edge": "cast",
            "labels": "artwork",
            "body_top": palette.body_top,
            "body_bottom": palette.body_bottom,
            "silk": palette.ink_primary,
            "knob_style": "scalloped",
            "knob_cap": palette.knob_cap,
            "knob_skirt": palette.knob_skirt,
            "pointer": palette.pointer,
            "led_color": palette.led_color,
            "footswitch_style": "chrome",
            "footswitch_size": FOOTSWITCH_SIZE_NORM,
            "grain": 0.24,
            "seed": seed,
        },
    }


def build_panel_recipe(palette: ScreenprintPalette) -> dict:
    """Assemble pure-vector `make_panel_artwork.py` recipe using reusable screenprint primitives."""
    ink1 = palette.ink_primary
    ink2 = palette.ink_accent
    rx, ry = palette.reg_x, palette.reg_y

    shapes: list[dict] = []
    texts: list[dict] = []

    # 1. Top-center metallic LED bezel
    shapes.extend(build_led_bezel_shapes(LED_POS[0] * CANVAS_W, LED_POS[1] * CANVAS_H))

    # 2. 3-knob triangle scales & labels
    r_knob = (KNOB_SIZE_NORM * CANVAS_W) / 2.0
    for ctrl_id in ("aux1", "tone", "gain"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        shapes.extend(build_knob_scale_shapes(cx, cy, r_knob, palette))

    for ctrl_id in ("aux1", "tone"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        texts.append({
            "font": "label",
            "text": KNOB_LABELS[ctrl_id],
            "box": [cx - 38.0, cy - r_knob - 18.2, 76.0, 8.2],
            "fill": ink1,
            "tracking": 120,
        })

    # SUSTAIN label below center knob
    scx = KNOB_POS["gain"][0] * CANVAS_W
    scy = KNOB_POS["gain"][1] * CANVAS_H
    texts.append({
        "font": "label",
        "text": KNOB_LABELS["gain"],
        "box": [scx - 42.0, scy + r_knob + 10.6, 84.0, 8.2],
        "fill": ink1,
        "tracking": 120,
    })

    # 3. Centered editorial title header (KOWAI CHAN / FUZZ)
    texts.extend([
        {
            "font": "brand",
            "text": "KOWAI CHAN",
            "box": [22.0, 200.0, 256.0, 20.0],
            "fill": ink1,
            "tracking": 100,
        },
        {
            "font": "label",
            "text": "FUZZ",
            "box": [100.0, 226.5, 100.0, 7.2],
            "fill": ink1,
            "tracking": 220,
        },
    ])

    # 4. Centered chibi ghost mascot in the wide middle stage (above footswitch)
    plates = extract_kowai_plates(RAW_CHAR_PATH)
    ghost_h = 166.0
    ghost_w = ghost_h * (float(plates["sw"]) / float(plates["sh"]))
    ghost_x0 = (CANVAS_W - ghost_w) / 2.0
    ghost_y0 = 242.0
    shapes.extend(
        build_character_svg_shapes(
            plates,
            palette,
            x0_u=ghost_x0,
            y0_u=ghost_y0,
            height_u=ghost_h,
            clip_bottom_u=414.0,
        )
    )

    return {
        "canvas": [CANVAS_W, CANVAS_H],
        "gradients": [build_led_bezel_gradient()],
        "shapes": shapes,
        "texts": texts,
    }


def make_description() -> str:
    return (
        "Kowai Chan Fuzz — Independent DSP Model by Pedal Lab Factory\n\n"
        "Modeled after / inspired by the circuit topology and heavy sustaining fuzz character of the EarthQuaker Devices Hizumitas.\n"
        "This pack is an independent, non-official software implementation with original artwork and DSP code.\n"
        "It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.\n\n"
        "说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 EarthQuaker Devices Hizumitas，"
        "采用原创名称与深紫色日系丝印剪影面板设计，与原硬件厂商无任何官方关联或授权关系。\n"
    )


def make_license() -> str:
    return (
        "Independent DSP and original panel implementation by Pedal Lab Factory for use with Pedal Lab.\n"
        "EarthQuaker Devices Hizumitas is referenced solely to describe the circuit topology and sonic inspiration.\n"
        "All third-party product names and trademarks belong to their respective owners.\n"
    )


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


def build_pack(output_dir: Path, source_pack: Path, palette: ScreenprintPalette, bump_version: bool) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    visual_dir = output_dir / "visual"
    visual_dir.mkdir(parents=True, exist_ok=True)

    if output_dir.resolve() != source_pack.resolve():
        src_runtime = source_pack / "runtime"
        dst_runtime = output_dir / "runtime"
        if dst_runtime.exists():
            shutil.rmtree(dst_runtime)
        shutil.copytree(src_runtime, dst_runtime)
        src_thumb = source_pack / "thumbnail.png"
        if src_thumb.exists() and not (output_dir / "thumbnail.png").exists():
            shutil.copy2(src_thumb, output_dir / "thumbnail.png")

    old_png = visual_dir / "artwork.png"
    if old_png.exists():
        old_png.unlink()

    src_pack_json = json.loads((source_pack / "pack.json").read_text(encoding="utf-8-sig"))
    src_pack_json["name"] = "Kowai Chan Fuzz"
    src_pack_json["manufacturer"] = "Pedal Lab Factory"
    src_pack_json["effect_types"] = ["Fuzz"]
    src_pack_json["asset_rights"] = {
        "engine": "Independent circuit-derived DSP by Pedal Lab Factory.",
        "panel": f"Original Kowai Chan Fuzz ({palette.mode}) vector silkscreen panel artwork by Pedal Lab Factory.",
    }
    if bump_version:
        parts = [int(p) for p in src_pack_json["pack_version"].split(".")]
        parts[-1] += 1
        src_pack_json["pack_version"] = ".".join(str(p) for p in parts)

    (output_dir / "pack.json").write_text(
        json.dumps(src_pack_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (output_dir / "Description.txt").write_text(make_description(), encoding="utf-8")
    (output_dir / "LICENSE").write_text(make_license(), encoding="utf-8")

    (visual_dir / "visual.json").write_text(
        json.dumps(build_visual_json(palette), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    recipe = build_panel_recipe(palette)
    RECIPE_PATH.write_text(json.dumps(recipe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    subprocess.run(
        [
            sys.executable,
            str(MAKE_ARTWORK),
            str(RECIPE_PATH),
            "--font", "brand=C:/Windows/Fonts/segoeuib.ttf",
            "--font", "label=C:/Windows/Fonts/arialbd.ttf",
            "--font", "jp=C:/Windows/Fonts/YuGothB.ttc",
            "--output", str(visual_dir / "artwork.svg"),
        ],
        check=True,
    )


def render_and_validate(pack_dir: Path, preview_dir: Path, tag: str) -> Path:
    preview_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(HOST_CHECK), "--panel", str(pack_dir), str(preview_dir)], check=True)
    front_1x = preview_dir / "front-1x.png"
    front_2x = preview_dir / "front-2x.png"

    im1 = Image.open(front_1x).convert("RGBA")
    bbox = im1.getbbox()
    if bbox:
        pad = 6
        im1 = im1.crop((
            max(0, bbox[0] - pad),
            max(0, bbox[1] - pad),
            min(im1.width, bbox[2] + pad),
            min(im1.height, bbox[3] + pad),
        ))
    im1.save(pack_dir / "thumbnail.png")

    write_checksums(pack_dir)
    subprocess.run([sys.executable, str(PACK_TOOL), "validate", str(pack_dir)], check=True)

    im2 = Image.open(front_2x).convert("RGBA")
    pad = 40
    board = Image.new("RGBA", (im2.width + pad * 2, im2.height + pad * 2), (54, 40, 29, 255))
    board.alpha_composite(im2, (pad, pad))
    out_board = preview_dir / f"kowai-chan-{tag}-board-2x.png"
    board.save(out_board)
    print(f"PASS Kowai Chan preview ({tag}): {out_board}")
    return out_board


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview", action="store_true", help="Build isolated preview in build/previews/kowai-chan-preview")
    mode.add_argument("--migrate", action="store_true", help="Migrate Hizumitas DSP -> Pedal Pack/Kowai Chan Fuzz")
    parser.add_argument("--style", choices=("C", "B", "both"), default="both", help="Screenprint style (default: both for preview)")
    args = parser.parse_args()

    if args.preview:
        source = TARGET_PACK_DIR if TARGET_PACK_DIR.exists() else LEGACY_PACK_DIR
        styles = ("C", "B") if args.style == "both" else (args.style,)
        for st in styles:
            palette = STYLE_PRESETS[st]
            sub_dir = PREVIEW_ROOT / f"style-{st.lower()}"
            preview_pack = sub_dir / "pack"
            build_pack(preview_pack, source, palette, bump_version=False)
            render_and_validate(preview_pack, sub_dir, st.lower())
    else:
        st = "C" if args.style == "both" else args.style
        palette = STYLE_PRESETS[st]
        if LEGACY_PACK_DIR.exists() and not TARGET_PACK_DIR.exists():
            LEGACY_PACK_DIR.rename(TARGET_PACK_DIR)
        build_pack(TARGET_PACK_DIR, TARGET_PACK_DIR, palette, bump_version=True)
        render_and_validate(TARGET_PACK_DIR, PREVIEW_ROOT, st.lower())


if __name__ == "__main__":
    main()
