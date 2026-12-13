"""MOFU MOFU Fuzz pedal panel preview & pack migration builder (Pedal Lab Factory).

Uses the reusable Japanese silkscreen toolkit (`tools/screenprint_style.py`)
with a custom Soft Lavender-Lilac powder-coat palette (`edge=cast`, pure vector
`artwork.svg`) featuring an adorable extra-fluffy chibi sheep mascot.

Source pack (when migrating): `Pedal Pack/EHX Big Muff Pi (Circuit Model)`
(`ehx-big-muff-pi-circuit`) -> `Pedal Pack/MOFU MOFU Fuzz`

Usage:
    python pack-development/mofu-mofu-fuzz/build_mofu_mofu_panel.py --preview
    python pack-development/mofu-mofu-fuzz/build_mofu_mofu_panel.py --preview --style C
    python pack-development/mofu-mofu-fuzz/build_mofu_mofu_panel.py --preview --style B
    python pack-development/mofu-mofu-fuzz/build_mofu_mofu_panel.py --migrate --style C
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

LEGACY_PACK_DIR = REPO_ROOT / "Pedal Pack" / "EHX Big Muff Pi (Circuit Model)"
TARGET_PACK_DIR = REPO_ROOT / "Pedal Pack" / "MOFU MOFU Fuzz"
PREVIEW_ROOT = REPO_ROOT / "build" / "previews" / "mofu-mofu-fuzz-preview"
RAW_MASCOT_PATH = Path(__file__).resolve().parent / "mofu-mofu-mascot.jpg"
RECIPE_PATH = Path(__file__).resolve().parent / "panel-recipe.json"

# ---------------------------------------------------------------------------
# Soft Lavender-Lilac Screenprint Palettes (all ink HSV sat > 0.22 for makeInkWear)
# ---------------------------------------------------------------------------
PALETTE_MOFU_3C = ScreenprintPalette(
    name="mofu-mofu-lavender-3c",
    mode="3color",
    body_top="#dfd7f2",       # Soft dreamy lavender-lilac powder-coat
    body_bottom="#cfc4e8",
    ink_primary="#2f244c",    # Deep indigo-violet (HSV sat = 0.526 > 0.22): lineart & labels
    ink_accent="#eb5e82",     # Warm berry-coral pink (HSV sat = 0.600 > 0.22): bow, cheeks, dots
    ink_cel="#4eb8a6",        # Pastel mint-aqua (HSV sat = 0.576 > 0.22): wool cel-shadow, clouds & notes
    knob_cap="#f8f5ff",       # Soft cloud-lilac white cap
    knob_skirt="#2f244c",     # Deep indigo-violet scalloped skirt
    pointer="#eb5e82",
    led_color="#ff658e",      # Vivid berry-pink bypass LED
)

PALETTE_MOFU_2C = ScreenprintPalette(
    name="mofu-mofu-lavender-2c",
    mode="2color",
    body_top="#dfd7f2",
    body_bottom="#cfc4e8",
    ink_primary="#2f244c",    # Deep indigo-violet (HSV sat = 0.526 > 0.22)
    ink_accent="#eb5e82",     # Warm berry-coral pink (HSV sat = 0.600 > 0.22)
    ink_cel=None,
    knob_cap="#f8f5ff",
    knob_skirt="#2f244c",
    pointer="#eb5e82",
    led_color="#ff658e",
)

STYLE_PRESETS: dict[str, ScreenprintPalette] = {
    "C": PALETTE_MOFU_3C,
    "B": PALETTE_MOFU_2C,
}

# ---------------------------------------------------------------------------
# Enclosure & Hardware Geometry (mm & 300-unit face space)
# Slightly wider plush 78 x 120 x 36 mm boutique stance echoing Big Muff
# ---------------------------------------------------------------------------
WIDTH_MM = 78.0
HEIGHT_MM = 120.0
DEPTH_MM = 36.0
CORNER_R_MM = 5.0
BEVEL_MM = 2.8

CANVAS_W = 300.0
CANVAS_H = round(CANVAS_W * HEIGHT_MM / WIDTH_MM, 4)  # 461.5385

KNOB_SIZE_NORM = 0.190  # 14.82 mm scalloped knobs
KNOB_POS = {
    "aux1": (0.200, 0.172),  # VOLUME  (left)
    "tone": (0.500, 0.172),  # TONE    (center)
    "gain": (0.800, 0.172),  # SUSTAIN (right)
}
KNOB_LABELS = {
    "aux1": "VOLUME",
    "tone": "TONE",
    "gain": "SUSTAIN",
}

LED_POS = (0.500, 0.770)
STOMP_POS = (0.500, 0.868)
FOOTSWITCH_SIZE_NORM = 0.1744  # 13.6 mm chrome 3PDT footswitch
JACK_Y_NORM = 0.680


# ---------------------------------------------------------------------------
# Chibi Fluffy Sheep Mascot Screenprint Plate Extractor
# ---------------------------------------------------------------------------
def extract_mofu_plates(image_path: Path, mode: str) -> dict[str, np.ndarray]:
    """Extract clean 2/3-color silkscreen plates for the fluffy chibi sheep mascot.

    - Primary ink (`ink_primary`): Crisp uniform dark indigo-violet outlines,
      sparkling eyes, `:3` smile, and tiny hooves.
    - Accent ink (`ink_accent`): Coral-pink bow ribbon, inner ears, rosy cheeks,
      floating heart, and sparkles.
    - Cel ink (`ink_cel`, Style C): Mint-aqua flat cel shadow on the lower wool
      curve and forehead tuft, plus floating cloud puffs and musical notes.
      In Style B (2color), the floating clouds and notes are promoted to accent
      ink while the wool cel-shadows knock out cleanly to the lavender shell.
    - Sheep wool and face knock out cleanly to the real lavender powder-coat shell.
    """
    im = Image.open(image_path).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b

    # 1. Primary dark lineart plate (dark indigo-violet ink)
    primary_raw = (luma < 122.0) & ((r - g) < 55.0)
    primary_raw = remove_small_islands(primary_raw, min_pixels=12)

    # 2. Coral-pink plate (bow, inner ears, rosy cheeks, heart, sparkles)
    pink_raw = (r > 155.0) & ((r - g) > 45.0) & ~primary_raw
    pink_raw = ndimage.binary_closing(pink_raw, iterations=1)
    pink_raw = ndimage.binary_fill_holes(pink_raw)
    pink_raw = remove_small_islands(pink_raw, min_pixels=18)

    # 3. Mint-aqua plate (wool cel-shadows + floating clouds & musical notes)
    mint_raw = ((g - r) > 20.0) & ((b - r) > 12.0) & (g > 130.0) & ~primary_raw & ~pink_raw
    mint_raw = ndimage.binary_closing(mint_raw, iterations=1)
    mint_raw = remove_small_islands(mint_raw, min_pixels=16)

    if mode == "2color":
        # Promote floating clouds & musical notes (outer left/right regions) to accent ink;
        # drop the interior wool cel-shadows so the sheep stays clean lavender-knockout.
        sh_full, sw_full = mint_raw.shape
        labeled, num = ndimage.label(mint_raw)
        extra_deco = np.zeros_like(mint_raw)
        for idx in range(1, num + 1):
            comp = labeled == idx
            if int(comp.sum()) < 16:
                continue
            cy, cx = ndimage.center_of_mass(comp)
            cx_n = cx / float(sw_full)
            in_body_cel = 0.24 <= cx_n <= 0.76
            if not in_body_cel:
                extra_deco |= comp
        accent_final = pink_raw | extra_deco
        cel_final = np.zeros_like(mint_raw)
    else:
        accent_final = pink_raw
        cel_final = mint_raw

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


def build_visual_json(palette: ScreenprintPalette, seed: int = 8734) -> dict:
    hardware = [
        {"id": "aux1", "label": "Volume",  "position": list(KNOB_POS["aux1"]), "size": KNOB_SIZE_NORM},
        {"id": "tone", "label": "Tone",    "position": list(KNOB_POS["tone"]), "size": KNOB_SIZE_NORM},
        {"id": "gain", "label": "Sustain", "position": list(KNOB_POS["gain"]), "size": KNOB_SIZE_NORM},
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
    """Assemble pure-vector `make_panel_artwork.py` recipe for MOFU MOFU Fuzz."""
    ink1 = palette.ink_primary
    ink2 = palette.ink_accent
    rx, ry = palette.reg_x, palette.reg_y

    shapes: list[dict] = []
    texts: list[dict] = []

    # 1. 3-in-a-row scalloped knob scales & labels
    r_knob = (KNOB_SIZE_NORM * CANVAS_W) / 2.0
    for ctrl_id in ("aux1", "tone", "gain"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        shapes.extend(build_knob_scale_shapes(cx, cy, r_knob, palette))
        texts.append({
            "font": "label",
            "text": KNOB_LABELS[ctrl_id],
            "box": [cx - 42.0, cy - r_knob - 16.8, 84.0, 7.0],
            "fill": ink1,
            "tracking": 105,
        })

    # 4. Editorial centered title header (MOFU MOFU / FUZZ)
    texts.append({
        "font": "brand",
        "text": "MOFU MOFU",
        "box": [22.0, 141.0, 256.0, 21.0],
        "fill": ink1,
        "tracking": 115,
    })
    texts.append({
        "font": "label",
        "text": "FUZZ",
        "box": [100.0, 169.0, 100.0, 7.0],
        "fill": ink1,
        "tracking": 220,
    })

    # 5. Hero Fluffy Chibi Sheep Mascot centered in the wide middle stage!
    plates = extract_mofu_plates(RAW_MASCOT_PATH, palette.mode)
    mascot_h = 152.0
    mascot_w = mascot_h * (float(plates["sw"]) / float(plates["sh"]))
    mascot_x0 = (CANVAS_W - mascot_w) / 2.0
    mascot_y0 = 190.0
    shapes.extend(
        build_character_svg_shapes(
            plates,
            palette,
            x0_u=mascot_x0,
            y0_u=mascot_y0,
            height_u=mascot_h,
            clip_bottom_u=345.0,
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
        "MOFU MOFU Fuzz — Independent DSP Model by Pedal Lab Factory\n\n"
        "Modeled after / inspired by the circuit topology and sonic character of the Electro-Harmonix Big Muff Pi.\n"
        "This pack is an independent, non-official software implementation with original artwork and DSP code.\n"
        "It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.\n\n"
        "Controls:\n"
        "- Volume: Output level following the Q4 recovery stage.\n"
        "- Tone: Classic passive split-path tilt tone stack (sweeps from warm bass wool to bright bite).\n"
        "- Sustain: Dual transistor diode-feedback clipping stages delivering a lush, singing wall of fuzz.\n\n"
        "SPICE-calibrated circuit-level real-time DSP (8x linear-phase oversampling, zero audio-thread allocations).\n\n"
        "说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 Electro-Harmonix Big Muff Pi，"
        "采用原创名称与毛茸茸 Q 版小绵羊吉祥物日系丝印面板设计，与原硬件厂商无任何官方关联或授权关系。\n"
    )


def make_license() -> str:
    return (
        "Independent C++17 circuit-level DSP and original panel implementation by Pedal Lab Factory for use with Pedal Lab.\n"
        "Electro-Harmonix and Big Muff Pi are referenced solely to describe the circuit topology and sonic inspiration.\n"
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
    src_pack_json["name"] = "MOFU MOFU Fuzz"
    src_pack_json["manufacturer"] = "Pedal Lab Factory"
    src_pack_json["effect_types"] = ["Fuzz"]
    src_pack_json["asset_rights"] = {
        "engine": "Independent SPICE-calibrated C++17 circuit-level real-time DSP by Pedal Lab Factory.",
        "panel": f"Original MOFU MOFU Fuzz ({palette.mode}) chibi fluffy sheep mascot vector silkscreen panel artwork by Pedal Lab Factory.",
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
    out_board = preview_dir / f"mofu-mofu-{tag}-board-2x.png"
    board.save(out_board)
    print(f"PASS MOFU MOFU Fuzz preview ({tag}): {out_board}")
    return out_board


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview", action="store_true", help="Build isolated preview in build/previews/mofu-mofu-fuzz-preview")
    mode.add_argument("--migrate", action="store_true", help="Migrate EHX Big Muff Pi (Circuit Model) -> Pedal Pack/MOFU MOFU Fuzz")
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
            out_lineup = PREVIEW_ROOT / "mofu-mofu-cb-lineup.png"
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
