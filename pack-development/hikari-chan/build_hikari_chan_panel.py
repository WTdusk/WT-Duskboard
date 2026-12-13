"""HIKARI CHAN pedal panel preview builder (Pedal Lab Factory).

Follows the reusable Japanese silkscreen silhouette style (docs/单块视觉制作流程.md Section 8)
and pairs with SUKI CHAN (Vemuram Jan Ray -> HIKARI CHAN, vemuram-jan-ray-circuit).

Usage:
    python pack-development/hikari-chan/build_hikari_chan_panel.py --style B1
    python pack-development/hikari-chan/build_hikari_chan_panel.py --all-styles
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
    PRESET_B1_PORCELAIN,
    PRESET_B2_CERAMIC,
    PRESET_C1_PORCELAIN,
    PRESET_C2_CERAMIC,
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

SOURCE_PACK_DIR = REPO_ROOT / "Pedal Pack" / "Vemuram Jan Ray"
TARGET_PACK_DIR = REPO_ROOT / "Pedal Pack" / "HIKARI CHAN"
PREVIEW_ROOT = REPO_ROOT / "build" / "previews" / "hikari-chan-preview"
RAW_CHAR_PATH = Path(__file__).resolve().parent / "hikari-chan-character.jpg"

PALETTE_HIKARI_ORANGE = ScreenprintPalette(
    name="hikari-orange-2c",
    mode="2color",
    body_top="#e98434",
    body_bottom="#d97122",
    ink_primary="#2d1810",
    ink_accent="#fae5a8",
    ink_cel=None,
    knob_cap="#f7f0e2",
    knob_skirt="#2b1912",
    pointer="#2d1810",
    led_color="#ffd24d",
)

STYLE_PRESETS: dict[str, ScreenprintPalette] = {
    "B1": PALETTE_HIKARI_ORANGE,
    "C1": PRESET_C1_PORCELAIN,
    "B2": PRESET_B2_CERAMIC,
    "C2": PRESET_C2_CERAMIC,
}

# ---------------------------------------------------------------------------
# Enclosure & Hardware Geometry (mm & 300-unit face space, matched to Jan Ray / SUKI CHAN)
# ---------------------------------------------------------------------------
WIDTH_MM = 70.0
HEIGHT_MM = 113.0
DEPTH_MM = 30.0
CORNER_R_MM = 3.0
BEVEL_MM = 2.6

CANVAS_W = 300.0
CANVAS_H = round(CANVAS_W * HEIGHT_MM / WIDTH_MM, 4)  # 484.2857

KNOB_SIZE_NORM = 0.214  # 14.98 mm scalloped knobs (matched pair with SUKI CHAN)
KNOB_POS = {
    "aux2": (0.224, 0.130),  # VOLUME (top-left)
    "gain": (0.776, 0.130),  # GAIN   (top-right)
    "aux1": (0.224, 0.288),  # BASS   (bottom-left)
    "tone": (0.776, 0.288),  # TREBLE (bottom-right)
}
KNOB_LABELS = {
    "aux2": "VOLUME",
    "gain": "GAIN",
    "aux1": "BASS",
    "tone": "TREBLE",
}

LED_POS = (0.500, 0.074)
JACK_Y_NORM = 0.705
STOMP_POS = (0.500, 0.875)
FOOTSWITCH_SIZE_NORM = 0.194


def extract_hikari_plates(image_path: Path) -> dict[str, np.ndarray]:
    """Extract clean 2/3-color silkscreen plates for Hikari-chan illustration.

    Strips the outer white + warm-beige rectangular backdrop, keeps her black hoodie
    and brown hair as primary ink while knocking out her skin, face, white drawstrings,
    and chest 'Hikari' lettering to the real powder-coat finish, and isolates her
    pleated skirt + golden hair braid highlight for the 2nd spot accent ink.
    """
    im = Image.open(image_path).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)
    sh, sw, _ = arr.shape
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    chroma = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)

    # 1. Strip outer white + warm-beige rectangular frame via border flood-fill
    is_backdrop = (luma > 195.0) & (chroma < 32.0)
    visited = np.zeros((sh, sw), dtype=bool)
    q: collections.deque[tuple[int, int]] = collections.deque()
    for x in range(sw):
        for y in (0, sh - 1):
            if is_backdrop[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    for y in range(sh):
        for x in (0, sw - 1):
            if is_backdrop[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < sh and 0 <= nx < sw and not visited[ny, nx] and is_backdrop[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    fg = remove_small_islands(~visited, min_pixels=250)

    y_grid, x_grid = np.mgrid[0:sh, 0:sw]
    x_norm = x_grid / float(max(1, sw - 1))
    y_norm = y_grid / float(max(1, sh - 1))

    # 2. Region masks
    face_zone = (x_norm >= 0.30) & (x_norm <= 0.67) & (y_norm >= 0.10) & (y_norm <= 0.28)
    eye_zone = (x_norm >= 0.38) & (x_norm <= 0.64) & (y_norm >= 0.12) & (y_norm <= 0.21)

    # 3. 2nd Spot Accent plate: crimson pleated skirt + blonde braid highlight
    skirt_accent = fg & (y_norm >= 0.85) & ((r - b) > 35.0) & ((r - g) > 35.0) & (luma < 165.0)
    braid_accent = fg & (y_norm < 0.33) & (x_norm > 0.56) & ((r - b) > 45.0) & (luma > 145.0)
    accent = ndimage.binary_closing(skirt_accent | braid_accent, iterations=2)
    accent = ndimage.binary_fill_holes(accent)
    accent = remove_small_islands(accent, min_pixels=60)

    # 4. Solid dark hair + solid black hoodie (knocking out 'Hikari' lettering & drawstrings!)
    hair_solid = fg & (y_norm < 0.335) & (luma < 138.0) & ~(face_zone & (luma > 96.0)) & ~eye_zone & ~accent
    hair_solid = remove_small_islands(hair_solid, min_pixels=18)

    hoodie_solid = fg & (y_norm >= 0.25) & (y_norm <= 0.895) & (luma < 92.0) & ~face_zone & ~accent
    hoodie_solid = remove_small_islands(hoodie_solid, min_pixels=40)

    # 5. Crisp Screenprint Ink Lineart via Multi-Scale DoG
    luma_s = ndimage.gaussian_filter(luma, sigma=0.65)
    local_bg = ndimage.gaussian_filter(luma, sigma=3.2)
    darkness = local_bg - luma_s

    line_face = face_zone & fg & ((darkness > 10.5) | (luma_s < 108.0))
    eye_highlight = eye_zone & (luma_s > 175.0)
    line_face = line_face & ~eye_highlight

    line_body = (~face_zone) & fg & (darkness > 11.5) & ~accent
    outer_contour = fg & ~ndimage.binary_erosion(fg, iterations=2)

    lineart = (line_face | line_body | outer_contour) & fg
    lineart = remove_small_islands(lineart & face_zone, min_pixels=5) | remove_small_islands(
        lineart & (~face_zone), min_pixels=14
    )

    primary_plate = hair_solid | hoodie_solid | lineart

    # 6. 3rd Spot Cel plate (Style C): hoodie mid-tone folds & skirt cel tone
    cel_plate = fg & (y_norm >= 0.25) & (y_norm <= 0.895) & (luma >= 92.0) & (luma < 142.0) & ~face_zone & ~accent
    cel_plate = ndimage.binary_opening(cel_plate, iterations=1)
    cel_plate = ndimage.binary_closing(cel_plate, iterations=2)
    cel_plate = remove_small_islands(cel_plate, min_pixels=60)

    return {
        "primary": primary_plate,
        "accent": accent,
        "cel": cel_plate,
        "fg": fg,
        "sw": sw,
        "sh": sh,
    }


def build_visual_json(palette: ScreenprintPalette, seed: int = 7401) -> dict:
    hardware = [
        {"id": "gain", "label": "Gain", "position": list(KNOB_POS["gain"]), "size": KNOB_SIZE_NORM},
        {"id": "aux1", "label": "Bass", "position": list(KNOB_POS["aux1"]), "size": KNOB_SIZE_NORM},
        {"id": "tone", "label": "Treble", "position": list(KNOB_POS["tone"]), "size": KNOB_SIZE_NORM},
        {"id": "aux2", "label": "Volume", "position": list(KNOB_POS["aux2"]), "size": KNOB_SIZE_NORM},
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
            "grain": 0.22,
            "seed": seed,
        },
    }


def build_panel_recipe(palette: ScreenprintPalette) -> dict:
    ink1 = palette.ink_primary
    ink2 = palette.ink_accent
    rx, ry = palette.reg_x, palette.reg_y

    shapes: list[dict] = []
    texts: list[dict] = []

    # 1. Vectorized B/C screenprint character plates
    plates = extract_hikari_plates(RAW_CHAR_PATH)
    shapes.extend(
        build_character_svg_shapes(
            plates,
            palette,
            x0_u=109.0,
            y0_u=188.0,
            height_u=264.0,
            clip_bottom_u=452.0,
        )
    )

    # 2. Top-center metallic LED bezel
    shapes.extend(build_led_bezel_shapes(LED_POS[0] * CANVAS_W, LED_POS[1] * CANVAS_H))

    # 5. Compact 2x2 knob scales & labels
    r_knob = (KNOB_SIZE_NORM * CANVAS_W) / 2.0
    for ctrl_id in ("aux2", "gain", "aux1", "tone"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        shapes.extend(build_knob_scale_shapes(cx, cy, r_knob, palette))

    for ctrl_id in ("aux2", "gain"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        texts.append({
            "font": "label",
            "text": KNOB_LABELS[ctrl_id],
            "box": [cx - 38.0, cy - r_knob - 17.6, 76.0, 8.0],
            "fill": ink1,
            "tracking": 120,
        })
    for ctrl_id in ("aux1", "tone"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        texts.append({
            "font": "label",
            "text": KNOB_LABELS[ctrl_id],
            "box": [cx - 38.0, cy + r_knob + 10.2, 76.0, 8.0],
            "fill": ink1,
            "tracking": 120,
        })

    # 6. Editorial left-aligned title block (HIKARI CHAN / OVERDRIVE)
    tx = 22.0
    texts.extend([
        {
            "font": "brand",
            "text": "HIKARI",
            "box": [tx, 226.0, 96.0, 21.0],
            "fill": ink1,
            "tracking": 90,
            "align": "left",
        },
        {
            "font": "brand",
            "text": "CHAN",
            "box": [tx, 253.0, 92.0, 21.0],
            "fill": ink1,
            "tracking": 110,
            "align": "left",
        },
        {
            "font": "label",
            "text": "OVERDRIVE",
            "box": [tx, 284.0, 84.0, 7.2],
            "fill": ink1,
            "tracking": 160,
            "align": "left",
        },
    ])
    shapes.extend([
        {"tag": "path", "d": build_sparkle_path(124.0 + rx, 200.0 + ry, 2.6), "fill": ink2},
        {"tag": "path", "d": build_sparkle_path(274.0 + rx, 214.0 + ry, 3.1), "fill": ink2},
        {"tag": "path", "d": build_sparkle_path(84.0 + rx, 376.0 + ry, 2.9), "fill": ink2},
    ])

    return {
        "canvas": [CANVAS_W, CANVAS_H],
        "gradients": [build_led_bezel_gradient()],
        "shapes": shapes,
        "texts": texts,
    }


def make_description() -> str:
    return (
        "HIKARI CHAN — Independent DSP Model by Pedal Lab Factory\n\n"
        "Modeled after / inspired by the circuit topology and sonic character of the Vemuram Jan Ray.\n"
        "This pack is an independent, non-official software implementation with original artwork and DSP code.\n"
        "It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.\n\n"
        "说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 Vemuram Jan Ray，"
        "采用原创名称与日系 2 专色丝印剪影面板设计，与原硬件厂商无任何官方关联或授权关系。\n"
    )


def make_license() -> str:
    return (
        "Independent DSP and original panel implementation by Pedal Lab Factory for use with Pedal Lab.\n"
        "Vemuram Jan Ray is referenced solely to describe the circuit topology and sonic inspiration.\n"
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


def migrate_pack(style_key: str) -> Path:
    palette = STYLE_PRESETS[style_key]
    if SOURCE_PACK_DIR.exists() and not TARGET_PACK_DIR.exists():
        SOURCE_PACK_DIR.rename(TARGET_PACK_DIR)
    pack_dir = TARGET_PACK_DIR
    visual_dir = pack_dir / "visual"
    visual_dir.mkdir(parents=True, exist_ok=True)

    old_png = visual_dir / "artwork.png"
    if old_png.exists():
        old_png.unlink()

    pack_json = json.loads((pack_dir / "pack.json").read_text(encoding="utf-8-sig"))
    pack_json["name"] = "HIKARI CHAN"
    pack_json["manufacturer"] = "Pedal Lab Factory"
    pack_json["effect_types"] = ["Overdrive"]
    pack_json["asset_rights"] = {
        "engine": "Independent circuit-derived DSP by Pedal Lab Factory.",
        "panel": "Original HIKARI CHAN 2-color vector silkscreen panel artwork by Pedal Lab Factory.",
    }
    parts = [int(p) for p in pack_json["pack_version"].split(".")]
    parts[-1] += 1
    pack_json["pack_version"] = ".".join(str(p) for p in parts)
    (pack_dir / "pack.json").write_text(json.dumps(pack_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (pack_dir / "Description.txt").write_text(make_description(), encoding="utf-8")
    (pack_dir / "LICENSE").write_text(make_license(), encoding="utf-8")
    (visual_dir / "visual.json").write_text(
        json.dumps(build_visual_json(palette), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    style_dir = PREVIEW_ROOT / style_key
    style_dir.mkdir(parents=True, exist_ok=True)
    recipe_path = style_dir / "panel-recipe.json"
    recipe = build_panel_recipe(palette)
    recipe_path.write_text(json.dumps(recipe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    subprocess.run(
        [
            sys.executable,
            str(MAKE_ARTWORK),
            str(recipe_path),
            "--font", "brand=C:/Windows/Fonts/segoeuib.ttf",
            "--font", "label=C:/Windows/Fonts/arialbd.ttf",
            "--font", "jp=C:/Windows/Fonts/YuGothB.ttc",
            "--output", str(visual_dir / "artwork.svg"),
        ],
        check=True,
    )

    subprocess.run([str(HOST_CHECK), "--panel", str(pack_dir), str(style_dir)], check=True)
    im1 = Image.open(style_dir / "front-1x.png").convert("RGBA")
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

    im2 = Image.open(style_dir / "front-2x.png").convert("RGBA")
    pad = 40
    board = Image.new("RGBA", (im2.width + pad * 2, im2.height + pad * 2), (54, 40, 29, 255))
    board.alpha_composite(im2, (pad, pad))
    board_path = style_dir / f"hikari-chan-{style_key.lower()}-board-2x.png"
    board.save(board_path)
    print(f"PASS migrated HIKARI CHAN ({pack_json['pack_version']}): {pack_dir}")
    return board_path


def build_preview_for_style(style_key: str) -> Path:
    palette = STYLE_PRESETS[style_key]
    style_dir = PREVIEW_ROOT / style_key
    pack_dir = style_dir / "pack"
    visual_dir = pack_dir / "visual"
    visual_dir.mkdir(parents=True, exist_ok=True)

    # Copy minimal pack files for PedalHostCheck --panel
    for fname in ("pack.json", "Description.txt", "LICENSE", "thumbnail.png"):
        src = SOURCE_PACK_DIR / fname
        if src.exists():
            shutil.copy2(src, pack_dir / fname)
    src_runtime = SOURCE_PACK_DIR / "runtime"
    dst_runtime = pack_dir / "runtime"
    if dst_runtime.exists():
        shutil.rmtree(dst_runtime)
    shutil.copytree(src_runtime, dst_runtime)

    pack_json = json.loads((pack_dir / "pack.json").read_text(encoding="utf-8-sig"))
    pack_json["name"] = "HIKARI CHAN"
    pack_json["manufacturer"] = "Pedal Lab Factory"
    (pack_dir / "pack.json").write_text(json.dumps(pack_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    (visual_dir / "visual.json").write_text(
        json.dumps(build_visual_json(palette), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )

    recipe_path = style_dir / "panel-recipe.json"
    recipe = build_panel_recipe(palette)
    recipe_path.write_text(json.dumps(recipe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    subprocess.run(
        [
            sys.executable,
            str(MAKE_ARTWORK),
            str(recipe_path),
            "--font", "brand=C:/Windows/Fonts/segoeuib.ttf",
            "--font", "label=C:/Windows/Fonts/arialbd.ttf",
            "--font", "jp=C:/Windows/Fonts/YuGothB.ttc",
            "--output", str(visual_dir / "artwork.svg"),
        ],
        check=True,
    )

    write_checksums(pack_dir)
    subprocess.run([str(HOST_CHECK), "--panel", str(pack_dir), str(style_dir)], check=True)

    im2 = Image.open(style_dir / "front-2x.png").convert("RGBA")
    pad = 40
    board = Image.new("RGBA", (im2.width + pad * 2, im2.height + pad * 2), (54, 40, 29, 255))
    board.alpha_composite(im2, (pad, pad))
    board_path = style_dir / f"hikari-chan-{style_key.lower()}-board-2x.png"
    board.save(board_path)
    return board_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--style", choices=tuple(STYLE_PRESETS.keys()), default="B1")
    parser.add_argument("--all-styles", action="store_true", help="Render B1, B2, C1 comparison lineup")
    parser.add_argument("--migrate", action="store_true", help="Migrate Pedal Pack/Vemuram Jan Ray -> Pedal Pack/HIKARI CHAN")
    args = parser.parse_args()

    if args.migrate:
        migrate_pack(args.style)
    elif args.all_styles:
        boards = []
        for key in ("B1", "B2", "C1"):
            p = build_preview_for_style(key)
            boards.append(Image.open(p).convert("RGBA"))
        w = sum(im.width for im in boards)
        h = max(im.height for im in boards)
        lineup = Image.new("RGBA", (w, h), (54, 40, 29, 255))
        x = 0
        for im in boards:
            lineup.alpha_composite(im, (x, 0))
            x += im.width
        lineup_path = PREVIEW_ROOT / "hikari-chan-lineup-2x.png"
        lineup.save(lineup_path)
        print(f"PASS lineup: {lineup_path}")
    else:
        p = build_preview_for_style(args.style)
        print(f"PASS {args.style}: {p}")


if __name__ == "__main__":
    main()
