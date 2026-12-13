"""CHU-CHU pedal panel preview & pack migration builder (Pedal Lab Factory).

Uses the reusable Japanese silkscreen toolkit (`tools/screenprint_style.py`)
with a custom Warm Cream-Biscuit powder-coat palette (`edge=cast`, pure vector
`artwork.svg`) featuring an adorable chibi little mouse mascot holding a wedge
of Swiss cheese with playful distortion lightning sparks.

Source pack (when migrating): `Pedal Pack/ProCo RAT 2 [DSP Model]`
(`proco-rat2-circuit`) -> `Pedal Pack/CHU-CHU`

Usage:
    python pack-development/chu-chu/build_chu_chu_panel.py --preview
    python pack-development/chu-chu/build_chu_chu_panel.py --preview --style C
    python pack-development/chu-chu/build_chu_chu_panel.py --preview --style B
    python pack-development/chu-chu/build_chu_chu_panel.py --migrate --style C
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

LEGACY_PACK_DIR = REPO_ROOT / "Pedal Pack" / "ProCo RAT 2 [DSP Model]"
TARGET_PACK_DIR = REPO_ROOT / "Pedal Pack" / "CHU-CHU"
PREVIEW_ROOT = REPO_ROOT / "build" / "previews" / "chu-chu-preview"
RAW_MASCOT_PATH = Path(__file__).resolve().parent / "chu-chu-mascot.jpg"
RECIPE_PATH = Path(__file__).resolve().parent / "panel-recipe.json"

# ---------------------------------------------------------------------------
# Warm Cream-Cheese Screenprint Palettes (all ink HSV sat > 0.22 for makeInkWear)
# ---------------------------------------------------------------------------
PALETTE_CHUCHU_3C = ScreenprintPalette(
    name="chu-chu-cream-3c",
    mode="3color",
    body_top="#f2ead8",       # Warm butter-cream biscuit powder-coat
    body_bottom="#e4dac3",
    ink_primary="#34283e",    # Deep charcoal-plum (HSV sat = 0.355 > 0.22): lineart & labels
    ink_accent="#ea5878",     # Cute coral-berry pink (HSV sat = 0.624 > 0.22): ears, cheeks, nose, dots
    ink_cel="#eb9e24",        # Warm cheddar-cheese gold (HSV sat = 0.847 > 0.22): Swiss cheese & sparks
    knob_cap="#fdf9ef",       # Warm milk-cream cap
    knob_skirt="#34283e",     # Deep charcoal-plum scalloped skirt
    pointer="#ea5878",
    led_color="#ff5c7a",      # Vivid ruby-coral bypass LED
)

PALETTE_CHUCHU_2C = ScreenprintPalette(
    name="chu-chu-cream-2c",
    mode="2color",
    body_top="#f2ead8",
    body_bottom="#e4dac3",
    ink_primary="#34283e",    # Deep charcoal-plum (HSV sat = 0.355 > 0.22)
    ink_accent="#ea5878",     # Cute coral-berry pink (HSV sat = 0.624 > 0.22)
    ink_cel=None,
    knob_cap="#fdf9ef",
    knob_skirt="#34283e",
    pointer="#ea5878",
    led_color="#ff5c7a",
)

STYLE_PRESETS: dict[str, ScreenprintPalette] = {
    "C": PALETTE_CHUCHU_3C,
    "B": PALETTE_CHUCHU_2C,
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

# 3-in-a-row top knobs (classic RAT layout, cleanly sized for 70 mm enclosure)
KNOB_SIZE_NORM = 0.204  # 14.28 mm scalloped knobs
KNOB_POS = {
    "gain": (0.195, 0.165),  # DISTORTION (left)
    "tone": (0.500, 0.165),  # FILTER     (center)
    "aux1": (0.805, 0.165),  # VOLUME     (right)
}
KNOB_LABELS = {
    "gain": "DISTORTION",
    "tone": "FILTER",
    "aux1": "VOLUME",
}

LED_POS = (0.500, 0.778)
STOMP_POS = (0.500, 0.872)
FOOTSWITCH_SIZE_NORM = 0.194  # 13.6 mm chrome 3PDT footswitch
JACK_Y_NORM = 0.695


# ---------------------------------------------------------------------------
# Chibi Mouse Mascot Screenprint Plate Extractor
# ---------------------------------------------------------------------------
def extract_chuchu_plates(image_path: Path, mode: str) -> dict[str, np.ndarray]:
    """Extract clean 2/3-color silkscreen plates for the chibi mouse mascot.

    - Primary ink (`ink_primary`): Crisp uniform dark charcoal-plum outlines,
      eyes, whiskers, mouth, and cheese hole silhouettes.
    - Accent ink (`ink_accent`): Coral-pink inner ears, rosy oval cheeks, tiny
      nose, floating sparkle, and little heart.
    - Cel ink (`ink_cel`, Style C): Golden cheddar-yellow Swiss cheese wedge
      and floating lightning sparks. In Style B (2color), the 3 small lightning
      sparks are promoted to accent ink while the cheese interior knocks out to
      the warm cream powder-coat shell.
    - Mouse fur/body knocks out cleanly to the real warm cream powder-coat shell.
    """
    im = Image.open(image_path).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b

    # 1. Primary dark lineart plate (dark charcoal-plum ink)
    primary_raw = (luma < 122.0) & ((r - g) < 55.0)
    primary_raw = remove_small_islands(primary_raw, min_pixels=12)

    # 2. Golden-yellow plate (Swiss cheese wedge + 3 floating lightning sparks)
    yellow_raw = (r > 155.0) & (g > 110.0) & ((g - b) > 52.0) & ~primary_raw
    yellow_raw = ndimage.binary_closing(yellow_raw, iterations=1)
    yellow_raw = remove_small_islands(yellow_raw, min_pixels=20)

    # 3. Coral-pink plate (inner ears, cheeks, nose, sparkle, heart)
    pink_raw = (r > 155.0) & ((r - g) > 45.0) & ((g - b) <= 52.0) & ~primary_raw & ~yellow_raw
    pink_raw = ndimage.binary_closing(pink_raw, iterations=1)
    pink_raw = ndimage.binary_fill_holes(pink_raw)
    pink_raw = remove_small_islands(pink_raw, min_pixels=18)

    if mode == "2color":
        # Promote floating lightning sparks to accent ink; knock out the cheese wedge
        # faces (located in the lower-center region) so the cheese stays warm cream.
        sh_full, sw_full = yellow_raw.shape
        labeled, num = ndimage.label(yellow_raw)
        extra_sparks = np.zeros_like(yellow_raw)
        for idx in range(1, num + 1):
            comp = labeled == idx
            if int(comp.sum()) < 20:
                continue
            cy, cx = ndimage.center_of_mass(comp)
            cx_n, cy_n = cx / float(sw_full), cy / float(sh_full)
            in_cheese = (0.34 <= cx_n <= 0.66) and (cy_n >= 0.48)
            if not in_cheese:
                extra_sparks |= comp
        accent_final = pink_raw | extra_sparks
        cel_final = np.zeros_like(yellow_raw)
    else:
        accent_final = pink_raw
        cel_final = yellow_raw

    # Tightly crop to active ink bounding box with tiny padding
    union = primary_raw | accent_final | cel_final
    ys, xs = np.where(union)
    pad = 8
    y0 = max(0, int(ys.min()) - pad)
    y1 = min(arr.shape[0], int(ys.max()) + pad + 1)
    x0 = max(0, int(xs.min()) - pad)
    x1 = min(arr.shape[1], int(xs.max()) + pad + 1)

    primary_crop = primary_raw[y0:y1, x0:x1]
    accent_crop = accent_final[y0:y1, x0:x1]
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


def build_visual_json(palette: ScreenprintPalette, seed: int = 8612) -> dict:
    hardware = [
        {"id": "gain", "label": "Distortion", "position": list(KNOB_POS["gain"]), "size": KNOB_SIZE_NORM},
        {"id": "tone", "label": "Filter",     "position": list(KNOB_POS["tone"]), "size": KNOB_SIZE_NORM},
        {"id": "aux1", "label": "Volume",     "position": list(KNOB_POS["aux1"]), "size": KNOB_SIZE_NORM},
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
            "grain": 0.20,
            "seed": seed,
        },
    }


def build_panel_recipe(palette: ScreenprintPalette) -> dict:
    """Assemble pure-vector `make_panel_artwork.py` recipe for CHU-CHU."""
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
            "box": [cx - 42.0, cy - r_knob - 18.0, 84.0, 7.2],
            "fill": ink1,
            "tracking": 100,
        })

    # 4. Editorial centered title header (CHU-CHU / DISTORTION)
    texts.append({
        "font": "brand",
        "text": "CHU-CHU",
        "box": [24.0, 152.0, 252.0, 23.5],
        "fill": ink1,
        "tracking": 130,
    })
    texts.append({
        "font": "label",
        "text": "DISTORTION",
        "box": [80.0, 182.5, 140.0, 7.0],
        "fill": ink1,
        "tracking": 180,
    })

    # 5. Hero Chibi Mouse Mascot centered in the wide middle stage!
    plates = extract_chuchu_plates(RAW_MASCOT_PATH, palette.mode)
    mascot_h = 166.0
    mascot_w = mascot_h * (float(plates["sw"]) / float(plates["sh"]))
    mascot_x0 = (CANVAS_W - mascot_w) / 2.0
    mascot_y0 = 208.0
    shapes.extend(
        build_character_svg_shapes(
            plates,
            palette,
            x0_u=mascot_x0,
            y0_u=mascot_y0,
            height_u=mascot_h,
            clip_bottom_u=382.0,
        )
    )

    # 6. Centered metallic LED bezel above chrome 3PDT footswitch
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
        "CHU-CHU — Independent DSP Model by Pedal Lab Factory\n\n"
        "Modeled after / inspired by the circuit topology and sonic character of the ProCo RAT 2.\n"
        "This pack is an independent, non-official software implementation with original artwork and DSP code.\n"
        "It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.\n\n"
        "Controls:\n"
        "- Distortion: LM308-style slew-limited non-inverting gain stage driving antiparallel silicon clipping.\n"
        "- Filter: Classic reverse-acting passive variable low-pass tone filter (clockwise cuts treble).\n"
        "- Volume: JFET output buffer and level control.\n\n"
        "SPICE-calibrated circuit-level real-time DSP (8x linear-phase oversampling, zero audio-thread allocations).\n\n"
        "说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 ProCo RAT 2，"
        "采用原创名称与 Q 版小老鼠吉祥物日系丝印面板设计，与原硬件厂商无任何官方关联或授权关系。\n"
    )


def make_license() -> str:
    return (
        "Independent C++17 circuit-level DSP and original panel implementation by Pedal Lab Factory for use with Pedal Lab.\n"
        "ProCo and RAT 2 are referenced solely to describe the circuit topology and sonic inspiration.\n"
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

    old_png = visual_dir / "artwork.png"
    if old_png.exists():
        old_png.unlink()

    src_pack_json = json.loads((source_pack / "pack.json").read_text(encoding="utf-8-sig"))
    src_pack_json["name"] = "CHU-CHU"
    src_pack_json["manufacturer"] = "Pedal Lab Factory"
    src_pack_json["effect_types"] = ["Distortion"]
    src_pack_json["asset_rights"] = {
        "engine": "Independent SPICE-calibrated C++17 circuit-level real-time DSP by Pedal Lab Factory.",
        "panel": f"Original CHU-CHU ({palette.mode}) chibi mouse mascot vector silkscreen panel artwork by Pedal Lab Factory.",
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
    out_board = preview_dir / f"chu-chu-{tag}-board-2x.png"
    board.save(out_board)
    print(f"PASS CHU-CHU preview ({tag}): {out_board}")
    return out_board


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview", action="store_true", help="Build isolated preview in build/previews/chu-chu-preview")
    mode.add_argument("--migrate", action="store_true", help="Migrate ProCo RAT 2 [DSP Model] -> Pedal Pack/CHU-CHU")
    parser.add_argument("--style", choices=("C", "B", "both"), default="both", help="Screenprint style (default: both for preview)")
    args = parser.parse_args()

    if args.preview:
        source = TARGET_PACK_DIR if TARGET_PACK_DIR.exists() else LEGACY_PACK_DIR
        styles = ("C", "B") if args.style == "both" else (args.style,)
        boards: list[Path] = []
        for st in styles:
            palette = STYLE_PRESETS[st]
            sub_dir = PREVIEW_ROOT / f"style-{st.lower()}"
            preview_pack = sub_dir / "pack"
            build_pack(preview_pack, source, palette, bump_version=False)
            boards.append(render_and_validate(preview_pack, sub_dir, st.lower()))
        if len(boards) == 2:
            im_c = Image.open(boards[0]).convert("RGBA")
            im_b = Image.open(boards[1]).convert("RGBA")
            gap = 36
            lineup = Image.new("RGBA", (im_c.width + im_b.width + gap, max(im_c.height, im_b.height)), (54, 40, 29, 255))
            lineup.alpha_composite(im_c, (0, 0))
            lineup.alpha_composite(im_b, (im_c.width + gap, 0))
            out_lineup = PREVIEW_ROOT / "chu-chu-cb-lineup.png"
            lineup.save(out_lineup)
            print(f"PASS Lineup (left=Style C 3-color, right=Style B 2-color): {out_lineup}")
    else:
        st = "C" if args.style == "both" else args.style
        palette = STYLE_PRESETS[st]
        if LEGACY_PACK_DIR.exists() and not TARGET_PACK_DIR.exists():
            LEGACY_PACK_DIR.rename(TARGET_PACK_DIR)
        build_pack(TARGET_PACK_DIR, TARGET_PACK_DIR, palette, bump_version=True)
        render_and_validate(TARGET_PACK_DIR, PREVIEW_ROOT, st.lower())


if __name__ == "__main__":
    main()
