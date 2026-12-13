"""MORI DRIVE pedal panel preview & pack migration builder (Pedal Lab Factory).

Uses the reusable Japanese silkscreen toolkit (`tools/screenprint_style.py`)
with a custom Deep Forest Green powder-coat palette (`edge=cast`, pure vector
`artwork.svg`) featuring a minimalist Japanese woodblock woodland emblem.

Source pack (when migrating): `Pedal Pack/Nobels ODR-1 (Circuit)`
(`nobels-odr1-circuit`) -> `Pedal Pack/MORI DRIVE`

Usage:
    python pack-development/mori-drive/build_mori_drive_panel.py --preview
    python pack-development/mori-drive/build_mori_drive_panel.py --preview --style B
    python pack-development/mori-drive/build_mori_drive_panel.py --preview --style C
    python pack-development/mori-drive/build_mori_drive_panel.py --migrate --style B
"""
from __future__ import annotations

import argparse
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

LEGACY_PACK_DIR = REPO_ROOT / "Pedal Pack" / "Nobels ODR-1 (Circuit)"
TARGET_PACK_DIR = REPO_ROOT / "Pedal Pack" / "MORI DRIVE"
PREVIEW_ROOT = REPO_ROOT / "build" / "previews" / "mori-drive-preview"
RAW_EMBLEM_PATH = Path(__file__).resolve().parent / "mori-drive-emblem.jpg"
RECIPE_PATH = Path(__file__).resolve().parent / "panel-recipe.json"

# ---------------------------------------------------------------------------
# Deep Forest Green Screenprint Palettes (all ink HSV sat > 0.22 for makeInkWear)
# ---------------------------------------------------------------------------
PALETTE_MORI_2C = ScreenprintPalette(
    name="mori-forest-2c",
    mode="2color",
    body_top="#264d36",       # Deep Japanese pine-forest green powder-coat
    body_bottom="#1b3826",
    ink_primary="#ebe0b4",    # Warm sunlit birch-cream (HSV sat = 0.234 > 0.22): trees, ferns, labels
    ink_accent="#e5a336",     # Sunlit forest amber-gold (HSV sat = 0.764 > 0.22): sun, rays, dots
    ink_cel=None,
    knob_cap="#f2ebd4",       # Warm birch-ivory cap
    knob_skirt="#142119",     # Deep pine-ebony scalloped skirt
    pointer="#e5a336",
    led_color="#ffbe42",      # Warm sunlit-amber bypass LED
)

PALETTE_MORI_3C = ScreenprintPalette(
    name="mori-forest-3c",
    mode="3color",
    body_top="#264d36",
    body_bottom="#1b3826",
    ink_primary="#ebe0b4",    # Warm sunlit birch-cream (HSV sat = 0.234 > 0.22)
    ink_accent="#e5a336",     # Sunlit forest amber-gold (HSV sat = 0.764 > 0.22)
    ink_cel="#5ea672",        # Fresh sage-moss green (HSV sat = 0.434 > 0.22): rolling hills & fern accents
    knob_cap="#f2ebd4",
    knob_skirt="#142119",
    pointer="#e5a336",
    led_color="#ffbe42",
)

STYLE_PRESETS: dict[str, ScreenprintPalette] = {
    "B": PALETTE_MORI_2C,
    "C": PALETTE_MORI_3C,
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

KNOB_SIZE_NORM = 0.204  # 14.28 mm scalloped knobs
KNOB_POS = {
    "gain": (0.195, 0.152),  # DRIVE    (left)
    "tone": (0.500, 0.152),  # SPECTRUM (center)
    "aux1": (0.805, 0.152),  # LEVEL    (right)
}
KNOB_LABELS = {
    "gain": "DRIVE",
    "tone": "SPECTRUM",
    "aux1": "LEVEL",
}

TOGGLE_POS = (0.500, 0.264)     # sw1 Bass Cut (0 = down Normal, 1 = up Bass Cut)
TOGGLE_SIZE_NORM = 0.115        # 8.05 mm miniature 2-position metal toggle

LED_POS = (0.500, 0.782)
STOMP_POS = (0.500, 0.874)
FOOTSWITCH_SIZE_NORM = 0.194    # 13.6 mm chrome 3PDT footswitch
JACK_Y_NORM = 0.696


# ---------------------------------------------------------------------------
# Woodland Emblem Screenprint Plate Extractor
# ---------------------------------------------------------------------------
def extract_mori_plates(image_path: Path, mode: str) -> dict[str, np.ndarray]:
    """Extract clean 2/3-color silkscreen plates for the Japanese woodland emblem.

    - Primary ink (`ink_primary`): Stylized pine trees, mountain ridge, winding
      forest path, fern fronds, and outer arched brackets.
    - Accent ink (`ink_accent`): Rising golden sun disc, geometric rays, and
      tiny sky sparkles.
    - Cel ink (`ink_cel`, Style C): Layered rolling sage-moss forest hills and
      inner fern leaf highlights. In Style B (2color), the rolling hills knock
      out cleanly to the deep forest green powder-coat shell.
    """
    im = Image.open(image_path).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b

    # 1. Primary dark forest charcoal silhouettes & linework
    primary_raw = (luma < 92.0) & ((g - r) < 35.0)
    primary_raw = remove_small_islands(primary_raw, min_pixels=12)

    # 2. Warm amber-gold sun, rays & sparkles
    accent_raw = (r > 155.0) & (g > 110.0) & ((g - b) > 55.0) & ~primary_raw
    accent_raw = ndimage.binary_closing(accent_raw, iterations=1)
    accent_raw = remove_small_islands(accent_raw, min_pixels=14)

    # 3. Sage-moss green rolling hills & inner fern leaves
    cel_raw = ((g - r) > 22.0) & (g > 105.0) & (luma >= 92.0) & ~primary_raw & ~accent_raw
    cel_raw = ndimage.binary_closing(cel_raw, iterations=1)
    cel_raw = remove_small_islands(cel_raw, min_pixels=20)

    if mode == "2color":
        cel_final = np.zeros_like(cel_raw)
    else:
        cel_final = cel_raw

    # Tightly crop to active ink bounding box with tiny padding
    union = primary_raw | accent_raw | cel_final
    ys, xs = np.where(union)
    pad = 8
    y0 = max(0, int(ys.min()) - pad)
    y1 = min(arr.shape[0], int(ys.max()) + pad + 1)
    x0 = max(0, int(xs.min()) - pad)
    x1 = min(arr.shape[1], int(xs.max()) + pad + 1)

    primary_crop = primary_raw[y0:y1, x0:x1]
    accent_crop = accent_raw[y0:y1, x0:x1]
    cel_crop = cel_final[y0:y1, x0:x1]
    fg_crop = union[y0:y1, x0:x1]
    sh, sw = primary_crop.shape

    return {
        "primary": primary_crop,
        "accent": accent_crop,
        "cel": cel_crop,
        "fg": fg_crop,
        "sw": sw,
        "sh": sh,
    }


def build_visual_json(palette: ScreenprintPalette, seed: int = 8845) -> dict:
    hardware = [
        {"id": "gain", "label": "Drive",    "position": list(KNOB_POS["gain"]), "size": KNOB_SIZE_NORM},
        {"id": "tone", "label": "Spectrum", "position": list(KNOB_POS["tone"]), "size": KNOB_SIZE_NORM},
        {"id": "aux1", "label": "Level",    "position": list(KNOB_POS["aux1"]), "size": KNOB_SIZE_NORM},
        {
            "id": "sw1",
            "label": "Bass Cut",
            "position": list(TOGGLE_POS),
            "size": TOGGLE_SIZE_NORM,
            "style": "toggle",
        },
    ]
    return {
        "version": 1,
        "fidelity": "prototype",
        "dimensions_mm": [WIDTH_MM, HEIGHT_MM, DEPTH_MM],
        "bevel_mm": BEVEL_MM,
        "outline": make_rounded_outline(WIDTH_MM, HEIGHT_MM, CORNER_R_MM, segs=16),
        "hardware": hardware,
        "stomp": list(STOMP_POS),
        "stomp_diameter_mm": 13.6,
        "led": list(LED_POS),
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
            "grain": 0.22,
            "seed": seed,
        },
    }


def build_panel_recipe(palette: ScreenprintPalette) -> dict:
    """Assemble pure-vector `make_panel_artwork.py` recipe for MORI DRIVE."""
    ink1 = palette.ink_primary
    ink2 = palette.ink_accent
    rx, ry = palette.reg_x, palette.reg_y

    shapes: list[dict] = []
    texts: list[dict] = []

    # 1. 3-in-a-row scalloped knob scales & labels
    r_knob = (KNOB_SIZE_NORM * CANVAS_W) / 2.0
    for ctrl_id in ("gain", "tone", "aux1"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        shapes.extend(build_knob_scale_shapes(cx, cy, r_knob, palette))
        texts.append({
            "font": "label",
            "text": KNOB_LABELS[ctrl_id],
            "box": [cx - 42.0, cy - r_knob - 16.5, 84.0, 7.0],
            "fill": ink1,
            "tracking": 100,
        })

    # 4. Miniature Bass Cut toggle fixed silkscreen legends (0 = down NORM, 1 = up CUT)
    tx, ty = TOGGLE_POS[0] * CANVAS_W, TOGGLE_POS[1] * CANVAS_H
    texts.extend([
        {
            "font": "label",
            "text": "BASS CUT",
            "box": [66.0, ty - 3.3, 62.0, 6.4],
            "fill": ink1,
            "tracking": 105,
            "align": "right",
        },
        {
            "font": "label",
            "text": "CUT",
            "box": [tx + 20.0, ty - 9.0, 34.0, 5.4],
            "fill": ink1,
            "tracking": 90,
            "align": "left",
        },
        {
            "font": "label",
            "text": "NORM",
            "box": [tx + 20.0, ty + 3.4, 38.0, 5.4],
            "fill": ink1,
            "tracking": 90,
            "align": "left",
        },
    ])

    # 5. Editorial centered title header (MORI DRIVE / OVERDRIVE)
    texts.append({
        "font": "brand",
        "text": "MORI DRIVE",
        "box": [22.0, 174.0, 256.0, 22.0],
        "fill": ink1,
        "tracking": 115,
    })
    texts.append({
        "font": "label",
        "text": "OVERDRIVE",
        "box": [80.0, 203.0, 140.0, 6.8],
        "fill": ink1,
        "tracking": 180,
    })

    # 6. Hero Japanese Woodland Silkscreen Emblem centered in the lower-middle stage!
    plates = extract_mori_plates(RAW_EMBLEM_PATH, palette.mode)
    emblem_h = 156.0
    emblem_w = emblem_h * (float(plates["sw"]) / float(plates["sh"]))
    emblem_x0 = (CANVAS_W - emblem_w) / 2.0
    emblem_y0 = 226.0
    shapes.extend(
        build_character_svg_shapes(
            plates,
            palette,
            x0_u=emblem_x0,
            y0_u=emblem_y0,
            height_u=emblem_h,
            clip_bottom_u=386.0,
        )
    )

    # 7. Centered metallic LED bezel above chrome 3PDT footswitch
    led_x, led_y = LED_POS[0] * CANVAS_W, LED_POS[1] * CANVAS_H
    shapes.extend(build_led_bezel_shapes(led_x, led_y))

    return {
        "canvas": [CANVAS_W, CANVAS_H],
        "gradients": [build_led_bezel_gradient()],
        "shapes": shapes,
        "texts": texts,
    }


def make_description() -> str:
    return (
        "MORI DRIVE — Independent DSP Model by Pedal Lab Factory\n\n"
        "Modeled after / inspired by the circuit topology and sonic character of the Nobels ODR-1.\n"
        "This pack is an independent, non-official software implementation with original artwork and DSP code.\n"
        "It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.\n\n"
        "Controls:\n"
        "- Drive: Natural soft-clipping overdrive stage preserving pick dynamics and open lows.\n"
        "- Spectrum: Dual-band tilt/contour control simultaneously shaping low-mid warmth and upper sparkle.\n"
        "- Level: Output level control.\n"
        "- Bass Cut: 2-position toggle switch tightening low-end rumble for humbuckers or high-gain stacks.\n\n"
        "SPICE-calibrated circuit-level real-time DSP (zero audio-thread allocations).\n\n"
        "说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 Nobels ODR-1，"
        "采用原创名称与深森林绿日系木刻林间丝印面板设计，与原硬件厂商无任何官方关联或授权关系。\n"
    )


def make_license() -> str:
    return (
        "Independent C++17 circuit-level DSP and original panel implementation by Pedal Lab Factory for use with Pedal Lab.\n"
        "Nobels and ODR-1 are referenced solely to describe the circuit topology and sonic inspiration.\n"
        "All third-party product names and trademarks belong to their respective owners.\n"
        "No source NAM captures are included in this runtime Pack.\n"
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

    for stale in ("artwork.png", "treadle.svg"):
        stale_p = visual_dir / stale
        if stale_p.exists():
            stale_p.unlink()

    src_pack_json = json.loads((source_pack / "pack.json").read_text(encoding="utf-8-sig"))
    src_pack_json["name"] = "MORI DRIVE"
    src_pack_json["manufacturer"] = "Pedal Lab Factory"
    src_pack_json["effect_types"] = ["Overdrive"]
    src_pack_json["asset_rights"] = {
        "engine": "Independent SPICE-calibrated C++17 circuit-level real-time DSP by Pedal Lab Factory.",
        "panel": f"Original MORI DRIVE ({palette.mode}) Japanese woodland vector silkscreen panel artwork by Pedal Lab Factory.",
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
    out_board = preview_dir / f"mori-drive-{tag}-board-2x.png"
    board.save(out_board)
    print(f"PASS MORI DRIVE preview ({tag}): {out_board}")
    return out_board


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview", action="store_true", help="Build isolated preview in build/previews/mori-drive-preview")
    mode.add_argument("--migrate", action="store_true", help="Migrate Nobels ODR-1 (Circuit) -> Pedal Pack/MORI DRIVE")
    parser.add_argument("--style", choices=("B", "C", "both"), default="both", help="Screenprint style (default: both for preview)")
    args = parser.parse_args()

    if args.preview:
        source = TARGET_PACK_DIR if TARGET_PACK_DIR.exists() else LEGACY_PACK_DIR
        styles = ("B", "C") if args.style == "both" else (args.style,)
        boards: list[Path] = []
        for st in styles:
            palette = STYLE_PRESETS[st]
            sub_dir = PREVIEW_ROOT / f"style-{st.lower()}"
            preview_pack = sub_dir / "pack"
            build_pack(preview_pack, source, palette, bump_version=False)
            boards.append(render_and_validate(preview_pack, sub_dir, st.lower()))
        if len(boards) == 2:
            im_b = Image.open(boards[0]).convert("RGBA")
            im_c = Image.open(boards[1]).convert("RGBA")
            gap = 36
            lineup = Image.new("RGBA", (im_b.width + im_c.width + gap, max(im_b.height, im_c.height)), (54, 40, 29, 255))
            lineup.alpha_composite(im_b, (0, 0))
            lineup.alpha_composite(im_c, (im_b.width + gap, 0))
            out_lineup = PREVIEW_ROOT / "mori-drive-bc-lineup.png"
            lineup.save(out_lineup)
            print(f"PASS Lineup (left=Style B 2-color, right=Style C 3-color): {out_lineup}")
    else:
        st = "B" if args.style == "both" else args.style
        palette = STYLE_PRESETS[st]
        if LEGACY_PACK_DIR.exists() and not TARGET_PACK_DIR.exists():
            LEGACY_PACK_DIR.rename(TARGET_PACK_DIR)
        build_pack(TARGET_PACK_DIR, TARGET_PACK_DIR, palette, bump_version=True)
        render_and_validate(TARGET_PACK_DIR, PREVIEW_ROOT, st.lower())


if __name__ == "__main__":
    main()
