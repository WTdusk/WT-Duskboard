"""Build the Deepsea Reverb panel and migrate the Walrus Fathom DSP pack in place."""
from __future__ import annotations

import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[2]
PACK_ROOT = REPO_ROOT / "Pedal Pack"
LEGACY_PACK = PACK_ROOT / "Walrus Audio Fathom [DSP Model]"
TARGET_PACK = PACK_ROOT / "Deepsea Reverb"
DEV_DIR = Path(__file__).resolve().parent
PREVIEW_ROOT = REPO_ROOT / "build" / "previews" / "deepsea-reverb"
MAKE_ARTWORK = REPO_ROOT / "tools" / "make_panel_artwork.py"
PACK_TOOL = REPO_ROOT / "tools" / "pack_tool.py"
HOST_CHECK = REPO_ROOT / "build" / "PedalHostCheck_artefacts" / "Release" / "PedalHostCheck.exe"
BRAND_FONT = Path("C:/Windows/Fonts/GOTHICB.TTF")
LABEL_FONT = Path("C:/Windows/Fonts/arialbd.ttf")

PACK_ID = "walrus-fathom-dsp"
LEGACY_VERSION = "0.1.1"
PACK_VERSION = "0.1.3"
DLL = Path("runtime/windows-x64/FathomDSP.dll")
DLL_SHA256 = "34601e6898e0b1347084a72c356315d2405ed0e3bf35279891d454581f47ce93"
UPDATED_FILES = (
    "pack.json", "Description.txt", "LICENSE", "visual/visual.json",
    "visual/artwork.svg", "thumbnail.png", "checksums.json",
)

WIDTH_MM, HEIGHT_MM, DEPTH_MM = 72.0, 124.0, 38.0
CORNER_R_MM, BEVEL_MM = 5.0, 2.8
CW = 300.0
CH = round(CW * HEIGHT_MM / WIDTH_MM, 4)
INK1, INK2 = "#cde2dc", "#4e9eb3"
REG_X, REG_Y = 0.48, -0.32
SHADOW_DX, SHADOW_DY = 1.3, 2.8
DESIGN_SEED = 73421
# Pedal Lab 0.84 accepts only 16-bit texture seeds.
RENDER_SEED = DESIGN_SEED % (1 << 16)

KNOB_SIZE = 0.208
KNOB_R = KNOB_SIZE * CW / 2
KNOBS = (
    ("gain", "Decay", 0.200, 0.148),
    ("tone", "Dampen", 0.500, 0.148),
    ("mix", "Mix", 0.800, 0.148),
    ("aux1", "X", 0.200, 0.348),
)
PROGRAM_POS = (0.800, 0.348)
PROGRAM_ANGLES = (230, 490)
TOGGLE_LEVER_CX, TOGGLE_CY, TOGGLE_SIZE = 0.448, 0.348, 0.285
# UITheme draws the lever in the left 45% of the toggle box.
TOGGLE_BOX_X = round(TOGGLE_LEVER_CX + 0.275 * TOGGLE_SIZE, 6)
FOOTSWITCH_SIZE = 0.194
BYPASS_POS, SUSTAIN_POS = (0.275, 0.868), (0.725, 0.868)
LED_BYPASS_POS, LED_SUSTAIN_POS = (0.275, 0.732), (0.725, 0.732)
LED_BYPASS_COLOR, LED_SUSTAIN_COLOR = "#f3dd5a", "#8ce2ef"
JACK_Y_NORM = 0.562


# Shared cast outline, top-origin angles and LED bezel geometry follow Luna Reverb.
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


def registered(x: float, y: float, ink: str) -> tuple[float, float]:
    return (x + REG_X, y + REG_Y) if ink == INK2 else (x, y)


def label(text, x, y, width, height, *, tracking=120, font="label", align="center"):
    """Create a typographic box from its horizontal anchor and top edge."""
    return {
        "font": font, "text": text, "box": [x if align == "left" else x - width / 2, y, width, height],
        "fill": INK1, "tracking": tracking, "align": align,
    }


def program_labels() -> list[dict]:
    cx, cy = PROGRAM_POS[0] * CW, PROGRAM_POS[1] * CH
    start, end = PROGRAM_ANGLES
    result = []
    for index, letter in enumerate("HPLS"):
        angle = start + (end - start) * index / 3
        x, y = polar(cx, cy, 45.0, angle)
        result.append(label(letter, x, y - 3.4, 7.0, 6.8, tracking=0))
    return result


def program_hitboxes() -> list[list[float]]:
    """Pad the printed lettering boxes to form the host hit targets."""
    cx, cy = PROGRAM_POS[0] * CW, PROGRAM_POS[1] * CH
    toggle_right = (TOGGLE_BOX_X + TOGGLE_SIZE / 2) * CW
    boxes = []
    for text in program_labels():
        x, y, w, h = text["box"]
        x, y, w, h = x - 1.0, y - 2.0, w + 2.0, h + 4.0
        nearest_x = min(max(cx, x), x + w)
        nearest_y = min(max(cy, y), y + h)
        if not (toggle_right < x < x + w <= 284.0 and 0 <= y < y + h <= CH
                and math.hypot(nearest_x - cx, nearest_y - cy) > KNOB_R):
            raise ValueError(f"Program label {text['text']} has insufficient panel clearance")
        boxes.append([round(value, 6) for value in (x / CW, y / CH, w / CW, h / CH)])
    return boxes


def build_visual_json() -> dict:
    hardware = [
        {"id": role, "label": name, "position": [x, y], "size": KNOB_SIZE}
        for role, name, x, y in KNOBS
    ]
    hardware.extend([
        {"id": "mode", "label": "Program", "position": list(PROGRAM_POS), "size": KNOB_SIZE,
         "style": "rotary", "rotary_angles": list(PROGRAM_ANGLES), "choice_labels_printed": True,
         "choice_labels": program_hitboxes()},
        {"id": "param1", "label": "Mod", "position": [TOGGLE_BOX_X, TOGGLE_CY],
         "size": TOGGLE_SIZE, "style": "toggle3"},
        {"id": "param2", "label": "Sustain", "position": list(SUSTAIN_POS),
         "size": FOOTSWITCH_SIZE, "style": "footswitch", "momentary": True},
    ])
    return {
        "version": 1,
        "fidelity": "prototype",
        "dimensions_mm": [WIDTH_MM, HEIGHT_MM, DEPTH_MM],
        "bevel_mm": BEVEL_MM,
        "outline": rounded_rect_outline(WIDTH_MM, HEIGHT_MM, CORNER_R_MM, 16),
        "hardware": hardware,
        "stomp": list(BYPASS_POS),
        "stomp_diameter_mm": 14.0,
        "led": list(LED_BYPASS_POS),
        "leds": [
            {"position": list(LED_BYPASS_POS), "color": LED_BYPASS_COLOR, "bind": "enabled"},
            {"position": list(LED_SUSTAIN_POS), "color": LED_SUSTAIN_COLOR, "bind": "param2"},
        ],
        "side_jacks": {"y": JACK_Y_NORM, "metal": "nickel"},
        "artwork": "visual/artwork.svg",
        "render": {
            "edge": "cast", "finish": "powder", "labels": "artwork", "seed": RENDER_SEED, "grain": 0.19,
            "body_top": "#0e5d77", "body_bottom": "#084459", "silk": INK1,
            "knob_style": "knurled", "knob_cap": "#16181c", "knob_skirt": "#0a0b0e",
            "pointer": "#eef1f6", "led_color": LED_BYPASS_COLOR,
            "footswitch_style": "chrome", "footswitch_size": FOOTSWITCH_SIZE,
        },
    }


def add_led_bezel(
    shapes: list[dict], gradients: list[dict], grad_prefix: str, cx: float, cy: float
) -> None:
    """Machined dark-chrome LED bezel with top-left key-light shadow."""
    outer_id = f"{grad_prefix}Outer"
    inner_id = f"{grad_prefix}Inner"
    gradients.extend([
        {
            "tag": "linearGradient",
            "id": outer_id,
            "x1": "15%",
            "y1": "10%",
            "x2": "85%",
            "y2": "90%",
            "stops": [
                ["0%", "#b8c0cc", "1"],
                ["42%", "#565e6d", "1"],
                ["100%", "#1c2029", "1"],
            ],
        },
        {
            "tag": "linearGradient",
            "id": inner_id,
            "x1": "15%",
            "y1": "10%",
            "x2": "85%",
            "y2": "90%",
            "stops": [
                ["0%", "#141720", "1"],
                ["100%", "#646d7a", "1"],
            ],
        },
    ])
    shapes.append({
        "tag": "circle",
        "cx": f"{cx + SHADOW_DX:.2f}",
        "cy": f"{cy + SHADOW_DY:.2f}",
        "r": "10.8",
        "fill": "#090a14",
        "fill-opacity": "0.48",
    })
    shapes.append({
        "tag": "circle",
        "cx": f"{cx:.2f}",
        "cy": f"{cy:.2f}",
        "r": "10.6",
        "fill": f"url(#{outer_id})",
    })
    shapes.append({
        "tag": "circle",
        "cx": f"{cx:.2f}",
        "cy": f"{cy:.2f}",
        "r": "7.9",
        "fill": f"url(#{inner_id})",
    })
    shapes.append({
        "tag": "circle",
        "cx": f"{cx:.2f}",
        "cy": f"{cy:.2f}",
        "r": "6.4",
        "fill": "#0c0e16",
    })


def build_panel_recipe() -> dict:
    shapes, texts, gradients = [], [], []

    def dot(x, y, radius, ink=INK1, stroke_width=None):
        x, y = registered(x, y, ink)
        shape = {"tag": "circle", "cx": f"{x:.2f}", "cy": f"{y:.2f}", "r": radius, "fill": ink}
        if stroke_width is not None:
            shape.update(fill="none", stroke=ink, **{"stroke-width": stroke_width})
        shapes.append(shape)

    def line(start, end, width, ink=INK1):
        x1, y1 = registered(*start, ink)
        x2, y2 = registered(*end, ink)
        shapes.append({"tag": "line", "x1": f"{x1:.2f}", "y1": f"{y1:.2f}",
                       "x2": f"{x2:.2f}", "y2": f"{y2:.2f}", "stroke": ink,
                       "stroke-width": width, "stroke-linecap": "round"})

    def stroke_path(path, width, ink=INK1):
        shape = {"tag": "path", "d": path, "fill": "none", "stroke": ink,
                 "stroke-width": width, "stroke-linecap": "round"}
        if ink == INK2:
            shape["transform"] = f"translate({REG_X} {REG_Y})"
        shapes.append(shape)

    # Knob labels and clickable Program letters share one pale ink.
    for _, name, nx, ny in KNOBS:
        cx, cy = nx * CW, ny * CH
        texts.append(label(name.upper(), cx, cy + KNOB_R + 6.5, 72.0, 8.2))

    pcx, pcy = PROGRAM_POS[0] * CW, PROGRAM_POS[1] * CH
    texts.extend(program_labels())
    texts.append(label("PROGRAM", pcx, pcy + KNOB_R + 6.5, 65.0, 8.2))

    # The three Mod positions are printed to the right of the lever.
    tcx, tcy = TOGGLE_LEVER_CX * CW, TOGGLE_CY * CH
    for index, position in enumerate(("HI", "MED", "LO")):
        y = tcy + (index - 1) * 15.5
        texts.append(label(position, tcx + 23.2, y - 3.3, 26.0, 6.6, tracking=55, align="left"))
    texts.append(label("MOD", tcx, tcy + KNOB_R + 6.5, 45.0, 8.2, tracking=140))

    # Sonar scope with separate registered sweep ink and cubic depth contours.
    sx, sy = 150.0, 294.0
    for radius, width in ((54, 1.25), (37, 0.9), (20, 0.85)):
        dot(sx, sy, radius, stroke_width=width)
    for angle in (0, 90, 180, 270):
        line(polar(sx, sy, 5.0, angle), polar(sx, sy, 52.5, angle), 0.8)
    dot(sx, sy, 2.15, INK2)
    for angle in range(0, 360, 15):
        cardinal = angle % 90 == 0
        line(polar(sx, sy, 53.0 if cardinal else 54.5, angle),
             polar(sx, sy, 58.0, angle), 1.2 if cardinal else 0.85, INK2 if cardinal else INK1)
    line((sx, sy), polar(sx, sy, 53.0, 38), 1.3, INK2)
    for radius, start in ((45, 12), (29, 20)):
        stroke_path(arc_path(sx, sy, radius, start, 38), 1.0, INK2)
    ping_x, ping_y = polar(sx, sy, 32, 62)
    dot(ping_x, ping_y, 3.4, INK2, 0.9)
    dot(ping_x, ping_y, 1.15, INK2)
    dot(*polar(sx, sy, 29, 235), 1.7, INK2)

    # Mirrored cubic paths keep the outer pips above and below the jack centerline.
    contours = (
        ((18, 270), (33, 265), (39, 267), (51, 276), (64, 286), (74, 283), (89, 273)),
        ((29, 292), (43, 285), (48, 285), (59, 294), (70, 303), (77, 302), (89, 296)),
        ((18, 322), (33, 315), (43, 306), (54, 311), (67, 317), (74, 324), (89, 316)),
        ((23, 315), (36, 310), (44, 301), (54, 306), (64, 310), (75, 317), (85, 311)),
    )
    for mirror in (False, True):
        for index, contour in enumerate(contours):
            points = [f"{CW - x if mirror else x:g} {y:g}" for x, y in contour]
            path = f"M {points[0]} C {' '.join(points[1:4])} C {' '.join(points[4:])}"
            stroke_path(path, 0.75 if index == 3 else 0.95, INK2 if index == 3 else INK1)
        for x, y in ((20, 265), (25, 264), (20, 326), (25, 324)):
            x = CW - x if mirror else x
            line((x, y), (x, y + 1.5), 0.85)

    # LED hardware and centered title. The ink boxes fit between the framed bezels.
    for name, position in (("ledBypass", LED_BYPASS_POS), ("ledSustain", LED_SUSTAIN_POS)):
        lx, ly = position[0] * CW, position[1] * CH
        dot(lx, ly, 14.2, stroke_width=0.85)
        add_led_bezel(shapes, gradients, name, lx, ly)
    led_y = LED_BYPASS_POS[1] * CH
    texts.append(label("DEEPSEA", CW / 2, led_y - 12.0, 84.0, 14.3, font="brand", tracking=220))
    texts.append(label("MULTI REVERB", CW / 2, led_y + 9.0, 96.0, 6.2, tracking=180))

    # Stomp labels (clean bottom without factory footer).
    for text, (nx, _) in (("BYPASS", BYPASS_POS), ("SUSTAIN", SUSTAIN_POS)):
        texts.append(label(text, nx * CW, 403.5, 68.0, 7.6, tracking=140))
    return {"canvas": [CW, CH], "gradients": gradients, "shapes": shapes, "texts": texts}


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
    items = [("Before (Fathom 0.1.1)", before_png), ("After (Deepsea Reverb 0.1.2)", after_png)]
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
        ("Knobs, Program & Mod Toggle", (int(w * 0.17), int(h * 0.03), int(w * 0.85), int(h * 0.428))),
        ("Abyssal Sonar Scope & Side Jacks", (int(w * 0.13), int(h * 0.429), int(w * 0.89), int(h * 0.645))),
        ("Dual LEDs, DEEPSEA Title & Footswitches", (int(w * 0.17), int(h * 0.647), int(w * 0.85), int(h * 0.99))),
    ]
    rendered = []
    target_w = 540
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


DESCRIPTION = """Deepsea Reverb — Independent DSP Model by Pedal Lab Factory (0.1.3)

Modeled after / inspired by the reverb topology and sonic character of the Walrus Audio Fathom.
This pack is an independent, non-official software implementation with original artwork and DSP code.
It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.

Stereo figure-8 modulated reverb with four programs:
- Hall (H): Large open hall with X controlling pre-delay (0–120 ms).
- Plate (P): Dense studio plate with X controlling pre-delay (0–120 ms).
- Lo-Fi (L): Vintage filtered reverb with X sweeping the bandpass bandwidth.
- Sonar (S): Dual-octave shimmer (-1 and +1 octave) with X blending the octave voices.
Decay, Dampen, Mix, 3-way Mod (Hi / Med / Lo), momentary Sustain, and bypass trails are available.
Supports 8–768 kHz. The momentary front-panel footswitch uses the Pedal Lab 0.83 visual capability.

Independent C++17 DSP by WTdusk. The stereo tank topology was informed by Jon Dattorro
(JAES, 1997) and Faust reverbs.lib: dattorro_rev (STK-4.3, Julius O. Smith III)
and jpverb (MIT, Julian Parker and Till Bovermann).

说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 Walrus Audio Fathom，采用原创名称与面板设计，与原硬件厂商无任何官方关联或授权关系。
"""

LICENSE_INTRO = """Independent C++17 DSP implementation by WTdusk for use with Pedal Lab.
Original Deepsea Reverb panel artwork by Pedal Lab Factory.
Walrus Audio and Fathom are referenced solely to describe the sonic inspiration.
All third-party product names and trademarks belong to their respective owners.

"""
NOTICE_HEADER = b"Third-Party Notices:"


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def build_pack(staged: Path, metadata: dict, recipe_path: Path, preview_dir: Path) -> None:
    write_json(staged / "pack.json", metadata)
    (staged / "Description.txt").write_text(DESCRIPTION, encoding="utf-8")
    license_path = staged / "LICENSE"
    _, marker, notices = license_path.read_bytes().partition(NOTICE_HEADER)
    if not marker:
        raise ValueError("Missing legacy Third-Party Notices")
    eol = "\r\n" if b"\r\n" in notices else "\n"
    license_path.write_bytes(LICENSE_INTRO.replace("\n", eol).encode("utf-8") + marker + notices)
    write_json(staged / "visual/visual.json", build_visual_json())
    subprocess.run([
        sys.executable, str(MAKE_ARTWORK), str(recipe_path),
        "--font", f"brand={BRAND_FONT}", "--font", f"label={LABEL_FONT}",
        "--output", str(staged / "visual/artwork.svg"),
    ], check=True)
    subprocess.run([str(HOST_CHECK), "--panel", str(staged), str(preview_dir)], check=True)
    with Image.open(preview_dir / "front-1x.png") as front, Image.open(staged / "thumbnail.png") as previous:
        if front.size != previous.size:
            raise ValueError(f"Panel render {front.size} differs from legacy thumbnail {previous.size}")
        thumbnail = front.convert("RGBA")
    thumbnail.save(staged / "thumbnail.png")
    write_checksums(staged)
    subprocess.run([sys.executable, str(PACK_TOOL), "validate", str(staged)], check=True)


def main() -> None:
    migrating = LEGACY_PACK.is_dir()
    if migrating and TARGET_PACK.exists():
        raise FileExistsError(f"Both pack directories exist: {LEGACY_PACK} and {TARGET_PACK}")
    source = LEGACY_PACK if migrating else TARGET_PACK
    if not source.is_dir():
        raise FileNotFoundError(source)
    if source.resolve() != source or TARGET_PACK.resolve() != TARGET_PACK:
        raise ValueError("Pack paths must resolve to their named workspace directories")

    raw = json.loads((source / "pack.json").read_text(encoding="utf-8-sig"))
    if raw["id"] != PACK_ID or raw["pack_version"] not in (LEGACY_VERSION, "0.1.2", PACK_VERSION):
        raise ValueError(f"Expected {PACK_ID} 0.1.1..{PACK_VERSION} at {source}")
    if len(raw["native"]["controls"]) != 7 or Path(raw["native"]["module"]) != DLL:
        raise ValueError("Unexpected native control contract or DSP module")
    dll_before = sha256_file(source / DLL)
    print(f"FathomDSP.dll SHA-256 before: {dll_before}", flush=True)
    if dll_before != DLL_SHA256:
        raise ValueError("FathomDSP.dll does not match the audited 0.1.1 runtime")

    print(f"Texture seed {DESIGN_SEED} maps to {RENDER_SEED} for Pedal Lab 0.84", flush=True)
    before_dir, after_dir = PREVIEW_ROOT / "before", PREVIEW_ROOT / "panel"
    if PREVIEW_ROOT.resolve() != PREVIEW_ROOT:
        raise ValueError("Preview path must resolve to its named workspace directory")
    PREVIEW_ROOT.mkdir(parents=True, exist_ok=True)
    if migrating:
        subprocess.run([str(HOST_CHECK), "--panel", str(source), str(before_dir)], check=True)
    before_2x = before_dir / "front-2x.png"
    if not before_2x.is_file():
        raise FileNotFoundError(f"The legacy render is required for the comparison: {before_2x}")

    metadata = dict(raw, pack_version=PACK_VERSION, name="Deepsea Reverb", manufacturer="Pedal Lab Factory")
    metadata["asset_rights"] = dict(
        raw["asset_rights"],
        engine=("Independent C++17 DSP implementation by WTdusk. Stereo Hall/Plate tank topology informed "
                "by Jon Dattorro (JAES, 1997) and Faust reverbs.lib dattorro_rev (STK-4.3, Julius O. Smith III) "
                "and jpverb (MIT, Julian Parker and Till Bovermann)."),
        panel="Original two-spot Abyssal Bathymetry & Sonar Scope vector artwork by Pedal Lab Factory.",
    )
    recipe_path = DEV_DIR / "panel.json"
    write_json(recipe_path, build_panel_recipe())

    # Generate and validate the complete candidate before changing the Library.
    with TemporaryDirectory(prefix="_stage-", dir=PREVIEW_ROOT) as temp:
        staged = Path(temp) / TARGET_PACK.name
        shutil.copytree(source, staged)
        build_pack(staged, metadata, recipe_path, after_dir)
        if sha256_file(staged / DLL) != dll_before:
            raise RuntimeError("Candidate DSP hash differs from source")
        originals = {name: (source / name).read_bytes() for name in UPDATED_FILES}
        if migrating:
            source.rename(TARGET_PACK)
        installed = []
        try:
            for name in UPDATED_FILES:
                (staged / name).replace(TARGET_PACK / name)
                installed.append(name)
            dll_after = sha256_file(TARGET_PACK / DLL)
            if dll_after != dll_before:
                raise RuntimeError(f"FathomDSP.dll changed: {dll_before} != {dll_after}")
            actual = json.loads((TARGET_PACK / "pack.json").read_text(encoding="utf-8"))
            if actual["id"] != raw["id"] or actual["native"] != raw["native"]:
                raise RuntimeError("Pack ID or native controls changed")
        except Exception:
            for name in installed:
                (TARGET_PACK / name).write_bytes(originals[name])
            if migrating:
                TARGET_PACK.rename(source)
            raise
    if migrating:
        print(f"Renamed: {LEGACY_PACK.name} -> {TARGET_PACK.name}")
    print(f"FathomDSP.dll SHA-256 after:  {dll_after}")
    print("Verified unchanged pack ID and all seven native controls")

    after_2x = after_dir / "front-2x.png"
    compose_before_after(before_2x, after_2x, PREVIEW_ROOT / "before-after.png")
    compose_details(after_2x, PREVIEW_ROOT / "details.png")


if __name__ == "__main__":
    main()
