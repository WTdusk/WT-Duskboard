"""SUKI CHAN pedal panel builder & pack migration script (Pedal Lab Factory).

Uses the reusable Japanese silkscreen silhouette toolkit (`tools/screenprint_style.py`).
Final approved production livery: **B1** (`PRESET_B1_PORCELAIN` — 2-color vector silkscreen
on cool porcelain matte powder-coat die-cast enclosure, `edge=cast`, pure `artwork.svg`).

Design language:
  "Cool porcelain powder-coated die-cast enclosure (edge=cast) with 2-spot-color Japanese
   silkscreen character art (solid deep-navy hair & skirt, crisp expressive ink lineart,
   warm ribbon-gold 2nd spot ink with 0.16 mm registration offset; skin and sunlit uniform
   knock out cleanly to reveal the real powder-coated metal beneath)."

Follows docs/单块视觉制作流程.md Section 7 & Section 8 (Screenprint Silhouette Style).

Usage:
    python pack-development/suki-chan/build_suki_chan_panel.py --preview
    python pack-development/suki-chan/build_suki_chan_panel.py --migrate
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from tools.screenprint_style import (  # noqa: E402
    CharacterPlateConfig,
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
    extract_screenprint_plates,
    make_rounded_outline,
)

MAKE_ARTWORK = REPO_ROOT / "tools" / "make_panel_artwork.py"
PACK_TOOL = REPO_ROOT / "tools" / "pack_tool.py"
HOST_CHECK = REPO_ROOT / "build" / "PedalHostCheck_artefacts" / "Release" / "PedalHostCheck.exe"

LEGACY_PACK_DIR = REPO_ROOT / "Pedal Pack" / "Paul Cochrane Timmy V2"
TARGET_PACK_DIR = REPO_ROOT / "Pedal Pack" / "SUKI CHAN"
PREVIEW_ROOT = REPO_ROOT / "build" / "previews" / "suki-chan-preview"
RAW_CHAR_PATH = Path(__file__).resolve().parent / "suki-chan-character.jpg"
RECIPE_PATH = Path(__file__).resolve().parent / "panel-recipe.json"

STYLE_PRESETS: dict[str, ScreenprintPalette] = {
    "B1": PRESET_B1_PORCELAIN,
    "C1": PRESET_C1_PORCELAIN,
    "B2": PRESET_B2_CERAMIC,
    "C2": PRESET_C2_CERAMIC,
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

KNOB_SIZE_NORM = 0.214  # 14.98 mm real diameter
KNOB_POS = {
    "aux2": (0.224, 0.126),  # VOLUME (top-left)
    "gain": (0.776, 0.126),  # GAIN   (top-right)
    "aux1": (0.224, 0.276),  # BASS   (bottom-left)
    "tone": (0.776, 0.276),  # TREBLE (bottom-right)
}
KNOB_LABELS = {
    "aux2": "VOLUME",
    "gain": "GAIN",
    "aux1": "BASS",
    "tone": "TREBLE",
}

TOGGLE_VISUAL_CENTER = (0.500, 0.202)
TOGGLE_SIZE_NORM = 0.236
TOGGLE_POS_COMPENSATED = (
    round(TOGGLE_VISUAL_CENTER[0] + 0.275 * TOGGLE_SIZE_NORM, 4),
    TOGGLE_VISUAL_CENTER[1],
)

LED_POS = (0.500, 0.074)
JACK_Y_NORM = 0.715
STOMP_POS = (0.500, 0.884)
FOOTSWITCH_SIZE_NORM = 0.194  # 13.6 mm real 3PDT hex nut


def build_visual_json(palette: ScreenprintPalette, seed: int = 5401) -> dict:
    hardware = [
        {"id": "gain", "label": "Gain", "position": list(KNOB_POS["gain"]), "size": KNOB_SIZE_NORM},
        {"id": "aux1", "label": "Bass", "position": list(KNOB_POS["aux1"]), "size": KNOB_SIZE_NORM},
        {"id": "tone", "label": "Treble", "position": list(KNOB_POS["tone"]), "size": KNOB_SIZE_NORM},
        {"id": "aux2", "label": "Volume", "position": list(KNOB_POS["aux2"]), "size": KNOB_SIZE_NORM},
        {
            "id": "mode",
            "label": "Clip",
            "position": list(TOGGLE_POS_COMPENSATED),
            "size": TOGGLE_SIZE_NORM,
            "style": "toggle3",
        },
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
    """Assemble pure-vector `make_panel_artwork.py` recipe using reusable screenprint primitives."""
    ink1 = palette.ink_primary
    ink2 = palette.ink_accent
    rx, ry = palette.reg_x, palette.reg_y

    shapes: list[dict] = []
    texts: list[dict] = []

    # 1. Vectorized B/C screenprint character plates (skin & sunlit blouse knock out to paint)
    plates = extract_screenprint_plates(RAW_CHAR_PATH, CharacterPlateConfig())
    shapes.extend(
        build_character_svg_shapes(
            plates,
            palette,
            x0_u=112.0,
            y0_u=191.0,
            height_u=313.0,
            clip_bottom_u=503.5,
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
            "box": [cx - 38.0, cy - r_knob - 18.2, 76.0, 8.2],
            "fill": ink1,
            "tracking": 120,
        })
    for ctrl_id in ("aux1", "tone"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        texts.append({
            "font": "label",
            "text": KNOB_LABELS[ctrl_id],
            "box": [cx - 38.0, cy + r_knob + 10.6, 76.0, 8.2],
            "fill": ink1,
            "tracking": 120,
        })

    # 6. Center 3-way Clip toggle legend
    tcx = TOGGLE_VISUAL_CENTER[0] * CANVAS_W
    tcy = TOGGLE_VISUAL_CENTER[1] * CANVAS_H
    texts.append({
        "font": "label",
        "text": "CLIP",
        "box": [tcx - 20.0, tcy - 28.0, 40.0, 7.0],
        "fill": ink1,
        "tracking": 130,
    })
    for dy_u, lbl in ((-10.8, "UP"), (0.0, "CTR"), (10.8, "DN")):
        y = tcy + dy_u
        shapes.append({
            "tag": "line",
            "x1": f"{tcx + 12.8:.2f}",
            "y1": f"{y:.2f}",
            "x2": f"{tcx + 17.0:.2f}",
            "y2": f"{y:.2f}",
            "stroke": ink1,
            "stroke-width": "1.05",
            "stroke-linecap": "round",
        })
        texts.append({
            "font": "label",
            "text": lbl,
            "box": [tcx + 19.5, y - 3.3, 24.0, 6.4],
            "fill": ink1,
            "tracking": 60,
            "align": "left",
        })

    # 7. Editorial left-aligned title block (SUKI CHAN / OVERDRIVE)
    tx = 22.0
    texts.extend([
        {
            "font": "brand",
            "text": "SUKI",
            "box": [tx, 238.0, 86.0, 21.5],
            "fill": ink1,
            "tracking": 110,
            "align": "left",
        },
        {
            "font": "brand",
            "text": "CHAN",
            "box": [tx, 265.0, 92.0, 21.5],
            "fill": ink1,
            "tracking": 110,
            "align": "left",
        },
        {
            "font": "label",
            "text": "OVERDRIVE",
            "box": [tx, 296.0, 84.0, 7.2],
            "fill": ink1,
            "tracking": 160,
            "align": "left",
        },
    ])
    shapes.extend([
        {"tag": "path", "d": build_sparkle_path(122.0 + rx, 214.0 + ry, 2.6), "fill": ink2},
        {"tag": "path", "d": build_sparkle_path(274.0 + rx, 228.0 + ry, 3.1), "fill": ink2},
        {"tag": "path", "d": build_sparkle_path(84.0 + rx, 392.0 + ry, 2.9), "fill": ink2},
    ])

    return {
        "canvas": [CANVAS_W, CANVAS_H],
        "gradients": [build_led_bezel_gradient()],
        "shapes": shapes,
        "texts": texts,
    }


def make_description() -> str:
    return (
        "SUKI CHAN — Independent DSP Model by Pedal Lab Factory\n\n"
        "Modeled after / inspired by the circuit topology and sonic character of the Paul Cochrane Timmy V2.\n"
        "This pack is an independent, non-official software implementation with original artwork and DSP code.\n"
        "It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.\n\n"
        "说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 Paul Cochrane Timmy V2，"
        "采用原创名称与日系 2 专色丝印剪影面板设计，与原硬件厂商无任何官方关联或授权关系。\n"
    )


def make_license() -> str:
    return (
        "Independent DSP and original panel implementation by Pedal Lab Factory for use with Pedal Lab.\n"
        "Paul Cochrane Timmy V2 is referenced solely to describe the circuit topology and sonic inspiration.\n"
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

    # Remove stale bitmap artwork if migrating from older PNG prototype
    old_png = visual_dir / "artwork.png"
    if old_png.exists():
        old_png.unlink()

    src_pack_json = json.loads((source_pack / "pack.json").read_text(encoding="utf-8-sig"))
    src_pack_json["name"] = "SUKI CHAN"
    src_pack_json["manufacturer"] = "Pedal Lab Factory"
    src_pack_json["effect_types"] = ["Overdrive"]
    src_pack_json["asset_rights"] = {
        "engine": "Independent circuit-derived DSP by Pedal Lab Factory.",
        "panel": "Original SUKI CHAN 2-color vector silkscreen panel artwork by Pedal Lab Factory.",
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


def render_and_validate(pack_dir: Path, preview_dir: Path) -> None:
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
    board.save(preview_dir / "suki-chan-board-2x.png")
    print(f"PASS final SUKI CHAN preview: {preview_dir / 'suki-chan-board-2x.png'}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview", action="store_true", help="Build isolated preview in build/previews/suki-chan-preview")
    mode.add_argument("--migrate", action="store_true", help="Migrate Pedal Pack/Paul Cochrane Timmy V2 -> Pedal Pack/SUKI CHAN")
    parser.add_argument("--style", choices=tuple(STYLE_PRESETS.keys()), default="B1", help="Preset style (default: B1)")
    args = parser.parse_args()

    palette = STYLE_PRESETS[args.style]

    if args.preview:
        source = TARGET_PACK_DIR if TARGET_PACK_DIR.exists() else LEGACY_PACK_DIR
        preview_pack = PREVIEW_ROOT / "pack"
        build_pack(preview_pack, source, palette, bump_version=False)
        render_and_validate(preview_pack, PREVIEW_ROOT)
    else:
        if LEGACY_PACK_DIR.exists() and not TARGET_PACK_DIR.exists():
            LEGACY_PACK_DIR.rename(TARGET_PACK_DIR)
        build_pack(TARGET_PACK_DIR, TARGET_PACK_DIR, palette, bump_version=True)
        render_and_validate(TARGET_PACK_DIR, PREVIEW_ROOT)


if __name__ == "__main__":
    main()
