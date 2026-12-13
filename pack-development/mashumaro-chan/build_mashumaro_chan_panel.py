"""Mashumaro Chan pedal panel preview & pack migration builder (Pedal Lab Factory).

Uses the reusable Japanese silkscreen toolkit (`tools/screenprint_style.py`)
with a custom Pastel Strawberry-Marshmallow Pink powder-coat palette (`edge=cast`,
pure vector `artwork.svg`) featuring an adorable chibi marshmallow mascot.

Source pack (when migrating): `Pedal Pack/EarthQuaker Devices Rainbow Machine [DSP Model]`
(`eqd-rainbow-machine-dsp`) -> `Pedal Pack/Mashumaro Chan`

Usage:
    python pack-development/mashumaro-chan/build_mashumaro_chan_panel.py --preview
    python pack-development/mashumaro-chan/build_mashumaro_chan_panel.py --preview --style B
    python pack-development/mashumaro-chan/build_mashumaro_chan_panel.py --preview --style C
    python pack-development/mashumaro-chan/build_mashumaro_chan_panel.py --migrate --style C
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

LEGACY_PACK_DIR = REPO_ROOT / "Pedal Pack" / "EarthQuaker Devices Rainbow Machine [DSP Model]"
TARGET_PACK_DIR = REPO_ROOT / "Pedal Pack" / "Mashumaro Chan"
PREVIEW_ROOT = REPO_ROOT / "build" / "previews" / "mashumaro-chan-preview"
RAW_MASCOT_PATH = Path(__file__).resolve().parent / "mashumaro-chan-mascot.jpg"
RECIPE_PATH = Path(__file__).resolve().parent / "panel-recipe.json"

# ---------------------------------------------------------------------------
# Strawberry-Marshmallow Screenprint Palettes (all ink HSV sat > 0.22 for makeInkWear)
# ---------------------------------------------------------------------------
PALETTE_MASHUMARO_3C = ScreenprintPalette(
    name="mashumaro-strawberry-3c",
    mode="3color",
    body_top="#f7d6e3",       # Pastel strawberry-marshmallow milk powder-coat
    body_bottom="#ebbdd0",
    ink_primary="#4a2342",    # Deep berry-cocoa plum (HSV sat = 0.527 > 0.22): lineart & labels
    ink_accent="#e8458a",     # Vivid strawberry-magenta (HSV sat = 0.703 > 0.22): bow, cheeks, star, dots
    ink_cel="#58bed4",        # Cotton-candy sky-mint (HSV sat = 0.585 > 0.22): flat cel crescent & sparkles
    knob_cap="#fff3f7",       # Soft marshmallow-cream cap
    knob_skirt="#4a2342",     # Deep berry-plum scalloped skirt
    pointer="#e8458a",
    led_color="#fff2cc",      # Warm marshmallow-cream bypass LED
)

PALETTE_MASHUMARO_2C = ScreenprintPalette(
    name="mashumaro-strawberry-2c",
    mode="2color",
    body_top="#f7d6e3",
    body_bottom="#ebbdd0",
    ink_primary="#4a2342",    # Deep berry-cocoa plum (HSV sat = 0.527 > 0.22)
    ink_accent="#e8458a",     # Vivid strawberry-magenta (HSV sat = 0.703 > 0.22)
    ink_cel=None,
    knob_cap="#fff3f7",
    knob_skirt="#4a2342",
    pointer="#e8458a",
    led_color="#fff2cc",
)

MAGIC_LED_COLOR = "#ff4fa8"   # Vivid magical pink LED for Magic footswitch

STYLE_PRESETS: dict[str, ScreenprintPalette] = {
    "C": PALETTE_MASHUMARO_3C,
    "B": PALETTE_MASHUMARO_2C,
}

# ---------------------------------------------------------------------------
# Enclosure & Hardware Geometry (mm & 300-unit face space)
# ---------------------------------------------------------------------------
WIDTH_MM = 93.0
HEIGHT_MM = 118.0
DEPTH_MM = 38.0
CORNER_R_MM = 4.8
BEVEL_MM = 2.8

CANVAS_W = 300.0
CANVAS_H = round(CANVAS_W * HEIGHT_MM / WIDTH_MM, 4)  # 380.6452

KNOB_SIZE_NORM = 0.1591  # 14.8 mm scalloped knobs
KNOB_POS = {
    "mix":    (0.195, 0.160),  # PRIMARY   (row 1 left)
    "param1": (0.500, 0.160),  # PITCH     (row 1 center)
    "aux1":   (0.805, 0.160),  # SECONDARY (row 1 right)
    "gain":   (0.195, 0.370),  # MAGIC     (row 2 left)
    "tone":   (0.500, 0.370),  # TONE      (row 2 center)
    "aux2":   (0.805, 0.370),  # TRACKING  (row 2 right)
}
KNOB_LABELS = {
    "mix":    "PRIMARY",
    "param1": "PITCH",
    "aux1":   "SECONDARY",
    "gain":   "MAGIC",
    "tone":   "TONE",
    "aux2":   "TRACKING",
}

FOOTSWITCH_SIZE_NORM = 0.1484  # 13.8 mm chrome 3PDT footswitches
MAGIC_SW_POS = (0.178, 0.870)
BYPASS_SW_POS = (0.822, 0.870)

MAGIC_LED_POS = (0.178, 0.742)
BYPASS_LED_POS = (0.822, 0.742)

JACK_Y_NORM = 0.635


# ---------------------------------------------------------------------------
# Chibi Marshmallow Mascot Screenprint Plate Extractor
# ---------------------------------------------------------------------------
def extract_mashumaro_plates(image_path: Path, mode: str) -> dict[str, np.ndarray]:
    """Extract clean 2/3-color silkscreen plates for the chibi marshmallow mascot.

    - Primary ink (`ink_primary`): Crisp uniform dark plum-black lineart, eyes, mouth.
    - Accent ink (`ink_accent`): Bright pink bow, rosy oval cheeks, and magic-wand star.
      In Style B (2color), the floating sparkles & musical note are promoted to accent
      ink while the cel-shadow crescent is omitted so the marshmallow body stays clean.
    - Cel ink (`ink_cel`, Style C): Flat pastel cyan shadow crescent + floating sparkles
      and musical note.
    - Marshmallow body knocks out cleanly to the real strawberry-pink powder-coat shell.
    """
    im = Image.open(image_path).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b

    # 1. Primary dark lineart plate (dark plum-black ink)
    primary_raw = (luma < 118.0) & ((r - g) < 55.0)
    primary_raw = remove_small_islands(primary_raw, min_pixels=12)

    # 2. Accent pink plate (bow, rosy cheeks, star on wand)
    accent_raw = ((r - g) > 42.0) & (r > 140.0) & (luma >= 75.0) & ~primary_raw
    accent_raw = ndimage.binary_closing(accent_raw, iterations=1)
    accent_raw = ndimage.binary_fill_holes(accent_raw)
    accent_raw = remove_small_islands(accent_raw, min_pixels=20)

    # 3. Cyan cel plate (bottom crescent shadow + floating sparkles + musical note)
    cyan_raw = ((b - r) > 28.0) & ((g - r) > 16.0) & (b > 130.0) & ~primary_raw & ~accent_raw
    cyan_raw = ndimage.binary_closing(cyan_raw, iterations=1)
    cyan_raw = remove_small_islands(cyan_raw, min_pixels=16)

    if mode == "2color":
        # In 2-color mode, keep floating cyan sparkles/note as accent ink, drop the body cel crescent.
        # The body crescent is the largest connected component of cyan_raw.
        labeled, num = ndimage.label(cyan_raw)
        extra_sparkles = np.zeros_like(cyan_raw)
        if num > 0:
            sizes = ndimage.sum(cyan_raw, labeled, range(1, num + 1))
            max_idx = int(np.argmax(sizes)) + 1
            for idx in range(1, num + 1):
                if idx != max_idx and sizes[idx - 1] >= 16:
                    extra_sparkles |= (labeled == idx)
        accent_final = accent_raw | extra_sparkles
        cel_final = np.zeros_like(cyan_raw)
    else:
        accent_final = accent_raw
        cel_final = cyan_raw

    # Crop tightly to active ink bounding box with a tiny padding so placement is exact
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


def build_visual_json(palette: ScreenprintPalette, seed: int = 8521) -> dict:
    hardware = [
        {"id": "mix",    "label": "Primary",   "position": list(KNOB_POS["mix"]),    "size": KNOB_SIZE_NORM},
        {"id": "param1", "label": "Pitch",     "position": list(KNOB_POS["param1"]), "size": KNOB_SIZE_NORM},
        {"id": "aux1",   "label": "Secondary", "position": list(KNOB_POS["aux1"]),   "size": KNOB_SIZE_NORM},
        {"id": "gain",   "label": "Magic",     "position": list(KNOB_POS["gain"]),   "size": KNOB_SIZE_NORM},
        {"id": "tone",   "label": "Tone",      "position": list(KNOB_POS["tone"]),   "size": KNOB_SIZE_NORM},
        {"id": "aux2",   "label": "Tracking",  "position": list(KNOB_POS["aux2"]),   "size": KNOB_SIZE_NORM},
        {
            "id": "param2",
            "label": "Magic",
            "position": list(MAGIC_SW_POS),
            "size": FOOTSWITCH_SIZE_NORM,
            "style": "footswitch",
        },
    ]
    return {
        "version": 1,
        "fidelity": "prototype",
        "dimensions_mm": [WIDTH_MM, HEIGHT_MM, DEPTH_MM],
        "bevel_mm": BEVEL_MM,
        "outline": make_rounded_outline(WIDTH_MM, HEIGHT_MM, CORNER_R_MM, segs=16),
        "hardware": hardware,
        "stomp": list(BYPASS_SW_POS),
        "stomp_diameter_mm": 13.8,
        "led": list(BYPASS_LED_POS),
        "leds": [
            {
                "position": list(BYPASS_LED_POS),
                "color": palette.led_color,
                "bind": "enabled",
            },
            {
                "position": list(MAGIC_LED_POS),
                "color": MAGIC_LED_COLOR,
                "bind": "param2",
            },
        ],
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
    """Assemble pure-vector `make_panel_artwork.py` recipe for Mashumaro Chan."""
    ink1 = palette.ink_primary
    ink2 = palette.ink_accent
    rx, ry = palette.reg_x, palette.reg_y

    shapes: list[dict] = []
    texts: list[dict] = []

    # 1. 3x2 scalloped knob scales & labels
    r_knob = (KNOB_SIZE_NORM * CANVAS_W) / 2.0
    for ctrl_id in ("mix", "param1", "aux1", "gain", "tone", "aux2"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        shapes.extend(build_knob_scale_shapes(cx, cy, r_knob, palette))

    # Row 1 labels above row 1 knobs
    for ctrl_id in ("mix", "param1", "aux1"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        texts.append({
            "font": "label",
            "text": KNOB_LABELS[ctrl_id],
            "box": [cx - 42.0, cy - r_knob - 15.8, 84.0, 7.0],
            "fill": ink1,
            "tracking": 115,
        })

    # Row 2 labels above row 2 knobs (cleanly separating upper control zone from lower stage)
    for ctrl_id in ("gain", "tone", "aux2"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        texts.append({
            "font": "label",
            "text": KNOB_LABELS[ctrl_id],
            "box": [cx - 42.0, cy - r_knob - 15.6, 84.0, 7.0],
            "fill": ink1,
            "tracking": 115,
        })

    # 4. Editorial centered title header (MASHUMARO CHAN / PITCH MODULATOR)
    texts.append({
        "font": "brand",
        "text": "MASHUMARO CHAN",
        "box": [20.0, 188.0, 260.0, 16.5],
        "fill": ink1,
        "tracking": 85,
    })
    texts.append({
        "font": "label",
        "text": "PITCH MODULATOR",
        "box": [70.0, 211.0, 160.0, 6.4],
        "fill": ink1,
        "tracking": 160,
    })

    # 5. Hero Chibi Marshmallow Mascot centered in the lower stage between MAGIC & BYPASS!
    plates = extract_mashumaro_plates(RAW_MASCOT_PATH, palette.mode)
    mascot_h = 122.0
    mascot_w = mascot_h * (float(plates["sw"]) / float(plates["sh"]))
    mascot_x0 = (CANVAS_W - mascot_w) / 2.0 + 2.0
    mascot_y0 = 231.0
    shapes.extend(
        build_character_svg_shapes(
            plates,
            palette,
            x0_u=mascot_x0,
            y0_u=mascot_y0,
            height_u=mascot_h,
            clip_bottom_u=356.0,
        )
    )

    # Tiny flanking sparkles for balanced charm
    shapes.extend([
        {"tag": "path", "d": build_sparkle_path(78.0 + rx, 244.0 + ry, 2.7), "fill": ink2},
        {"tag": "path", "d": build_sparkle_path(224.0 + rx, 240.0 + ry, 2.5), "fill": ink2},
    ])

    # 6. Dual LED metallic bezels & footswitch labels (MAGIC left, BYPASS right)
    m_led_x, m_led_y = MAGIC_LED_POS[0] * CANVAS_W, MAGIC_LED_POS[1] * CANVAS_H
    b_led_x, b_led_y = BYPASS_LED_POS[0] * CANVAS_W, BYPASS_LED_POS[1] * CANVAS_H
    shapes.extend(build_led_bezel_shapes(m_led_x, m_led_y))
    shapes.extend(build_led_bezel_shapes(b_led_x, b_led_y))

    texts.extend([
        {
            "font": "label",
            "text": "MAGIC",
            "box": [m_led_x - 28.0, m_led_y + 12.0, 56.0, 6.6],
            "fill": ink1,
            "tracking": 120,
        },
        {
            "font": "label",
            "text": "BYPASS",
            "box": [b_led_x - 28.0, b_led_y + 12.0, 56.0, 6.6],
            "fill": ink1,
            "tracking": 120,
        },
    ])

    return {
        "canvas": [CANVAS_W, CANVAS_H],
        "gradients": [build_led_bezel_gradient()],
        "shapes": shapes,
        "texts": texts,
    }


def make_description() -> str:
    return (
        "Mashumaro Chan — Independent DSP Model by Pedal Lab Factory\n\n"
        "Modeled after / inspired by the polyphonic pitch-shifting, chorus-thickening, and runaway Magic\n"
        "oscillation topology of the EarthQuaker Devices Rainbow Machine.\n"
        "This pack is an independent, non-official software implementation with original artwork and DSP code.\n"
        "It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.\n\n"
        "Controls:\n"
        "- Primary: Wet pitch-shifted level blended over unity analog dry.\n"
        "- Pitch: Polyphonic pitch shift from 4th down (-5 st) through unison chorus to 3rd up (+4 st).\n"
        "- Secondary: Accompanying octave shifter (noon = off, CCW = -1 oct, CW = +1 oct).\n"
        "- Magic & Magic Footswitch: Engages regenerative pitch feedback for cascading musical self-oscillation.\n"
        "- Tone: 2-pole high-cut filter shaping wet & feedback brightness.\n"
        "- Tracking: Lag delay between dry and wet (~18 ms to ~320 ms).\n\n"
        "Third-Party Notices: FV-1 style delay/pitch-feedback topology informed by SpinCAD Designer community\n"
        "reference `choir-saw.spn` (fv1-programs archive).\n\n"
        "说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 EarthQuaker Devices Rainbow Machine，"
        "采用原创名称与 Q 版棉花糖吉祥物日系丝印面板设计，与原硬件厂商无任何官方关联或授权关系。\n"
    )


def make_license() -> str:
    return (
        "Independent C++17 DSP and original panel implementation by Pedal Lab Factory for use with Pedal Lab.\n"
        "EarthQuaker Devices Rainbow Machine is referenced solely to describe the circuit/algorithm topology and sonic inspiration.\n"
        "All third-party product names and trademarks belong to their respective owners.\n\n"
        "Third-Party Notices:\n"
        "Topology reference: SpinCAD Designer community reference `choir-saw.spn`\n"
        "(fv1-programs archive, https://github.com/mstratman/fv1-programs).\n"
        "All DSP code in RainbowMachineDSP.cpp is independently implemented from scratch in C++17.\n"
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
    src_pack_json["name"] = "Mashumaro Chan"
    src_pack_json["manufacturer"] = "Pedal Lab Factory"
    src_pack_json["effect_types"] = ["Pitch", "Modulation", "Delay"]
    src_pack_json["asset_rights"] = {
        "engine": (
            "Independent C++17 DSP implementation by Pedal Lab Factory; FV-1 style coarse-delay, "
            "dual-window pitch shift, and regenerative feedback topology informed by SpinCAD Designer "
            "community reference choir-saw.spn (fv1-programs archive)."
        ),
        "panel": f"Original Mashumaro Chan ({palette.mode}) chibi marshmallow mascot vector silkscreen panel artwork by Pedal Lab Factory.",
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
    out_board = preview_dir / f"mashumaro-chan-{tag}-board-2x.png"
    board.save(out_board)
    print(f"PASS Mashumaro Chan preview ({tag}): {out_board}")
    return out_board


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview", action="store_true", help="Build isolated preview in build/previews/mashumaro-chan-preview")
    mode.add_argument("--migrate", action="store_true", help="Migrate Rainbow Machine DSP -> Pedal Pack/Mashumaro Chan")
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
            out_lineup = PREVIEW_ROOT / "mashumaro-chan-cb-lineup.png"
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
