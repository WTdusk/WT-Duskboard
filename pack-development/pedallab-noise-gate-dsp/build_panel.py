"""Stage and install the Pedal Lab Factory Noise Gate pack (silver metallic single-knob)."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4
import xml.etree.ElementTree as ET

from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.transformPen import TransformPen
from fontTools.svgLib.path import parse_path
from PIL import Image, ImageDraw, ImageFont

DEV = Path(__file__).resolve().parent
ROOT = DEV.parents[1]
LIBRARY = ROOT / "Pedal Pack"
TARGET = LIBRARY / "Noise Gate"
PREVIEW = ROOT / "build/previews/noise-gate"
CANDIDATE = PREVIEW / "candidate"
EXPORT = ROOT / "release/Packs/Noise-Gate-0.1.1"
OLD_EXPORT = ROOT / "release/Packs/Noise-Gate-0.1.0"
HOST = ROOT / "build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe"
FONT = Path("C:/Windows/Fonts/GOTHICB.TTF")
DLL_SRC = DEV / "runtime/windows-x64/NoiseGateDSP.dll"
DLL_REL = Path("runtime/windows-x64/NoiseGateDSP.dll")

PACK_ID = "pedallab-noise-gate-dsp"
PACK_VERSION = "0.1.1"
DIMENSIONS = [64.0, 118.0, 36.0]
W, H = 300.0, 300.0 * DIMENSIONS[1] / DIMENSIONS[0]  # 300.0 x 553.125

INK1 = "#1b2028"  # Crisp charcoal-black silkscreen on brushed/bead silver aluminum
SEED = 26127

LED = [0.50, 0.115]
KNOB_POS = (0.50, 0.375)
KNOB_SIZE = 0.360
STOMP = [0.50, 0.755]
STOMP_MM = 14.5

BEZEL_X, BEZEL_Y = LED[0] * W, LED[1] * H
SHADOW_X, SHADOW_Y = 0.42, 0.91
BEZEL_SHADOW_R = 11.3

DESCRIPTION = """Noise Gate — Original Single-Knob Dynamics Pedal by Pedal Lab Factory

An original zero-latency single-knob noise gate designed by Pedal Lab Factory.
Turn the Gate knob clockwise to set the silence threshold from -80 dB (wide open)
to -10 dB. Under the hood, a stereo-linked guitar-voiced bandpass sidechain detector,
true hysteresis + hold state machine, and program-dependent adaptive release keep
sustained notes natural while clamping palm-muted stops and high-gain hiss tightly.

Controls:
- Gate (-80 to -10 dB): Noise gate threshold (fully counter-clockwise = wide open).

说明：本单块为 Pedal Lab Factory 原创开发的银色金属极简单旋钮零延迟降噪单块，仅保留一颗 Gate 阈值旋钮，内部采用立体声联动吉他频段侧链、真滞回保持与程序自适应释放，支持 8–768 kHz 全采样率与零音频线程分配。
"""

LICENSE = """Noise Gate (pedallab-noise-gate-dsp)
Copyright (c) 2026 Pedal Lab Factory. All rights reserved.

Original C++17 DSP engine and original vector screenprint artwork by Pedal Lab Factory.
"""


def cast_outline():
    width, height = DIMENSIONS[:2]
    radius = 5.0
    corners = (
        (width - radius, radius, -90),
        (width - radius, height - radius, 0),
        (radius, height - radius, 90),
        (radius, radius, 180),
    )
    return [
        [
            round((cx + radius * math.cos(math.radians(start + step * 90 / 16))) / width, 9),
            round((cy + radius * math.sin(math.radians(start + step * 90 / 16))) / height, 9),
        ]
        for cx, cy, start in corners
        for step in range(17)
    ]


def knob_ticks():
    """Minimalist 11-step threshold tick marks matching the 270-degree knob sweep (-135..+135 deg)."""
    cx, cy = KNOB_POS[0] * W, KNOB_POS[1] * H
    knob_w = int(KNOB_SIZE * W * 1.4)
    knob_r = knob_w * 0.36
    r_inner = knob_r + 12.0
    shapes = []
    for idx in range(11):
        # 0 = -135 deg (7:30 o'clock), 10 = +135 deg (4:30 o'clock), measured from 12 o'clock (-90 deg)
        deg = -90.0 + (-135.0 + idx * 27.0)
        rad = math.radians(deg)
        major = idx in (0, 5, 10)
        length = 9.5 if major else 5.5
        thickness = 2.6 if major else 1.8
        x0 = cx + r_inner * math.cos(rad)
        y0 = cy + r_inner * math.sin(rad)
        x1 = cx + (r_inner + length) * math.cos(rad)
        y1 = cy + (r_inner + length) * math.sin(rad)
        shapes.append(
            dict(
                tag="line",
                x1=f"{x0:.3f}",
                y1=f"{y0:.3f}",
                x2=f"{x1:.3f}",
                y2=f"{y1:.3f}",
                stroke=INK1,
                **{"stroke-width": f"{thickness:.2f}", "stroke-linecap": "round"},
            )
        )
    return shapes


def ring(fill, outer, inner):
    ox, oy, orad = outer
    ix, iy, irad = inner
    d = (
        f"M {ox - orad:.3f} {oy:.3f} "
        f"A {orad:.3f} {orad:.3f} 0 1 0 {ox + orad:.3f} {oy:.3f} "
        f"A {orad:.3f} {orad:.3f} 0 1 0 {ox - orad:.3f} {oy:.3f} Z "
        f"M {ix - irad:.3f} {iy:.3f} "
        f"A {irad:.3f} {irad:.3f} 0 1 1 {ix + irad:.3f} {iy:.3f} "
        f"A {irad:.3f} {irad:.3f} 0 1 1 {ix - irad:.3f} {iy:.3f} Z"
    )
    return dict(tag="path", d=d, fill=fill, **{"fill-rule": "evenodd"})


def bezel():
    gradients = [
        dict(
            tag="radialGradient",
            id="bezel-shadow",
            cx="50%",
            cy="50%",
            r="50%",
            stops=[(0, "#10161d", 0.42), (0.64, "#10161d", 0.24), (1, "#10161d", 0)],
        ),
        dict(
            tag="linearGradient",
            id="bezel-metal",
            x1="15%",
            y1="9%",
            x2="86%",
            y2="92%",
            stops=[
                (0, "#eef3f7", 1),
                (0.28, "#b2bcc4", 1),
                (0.46, "#88939d", 1),
                (0.56, "#76818b", 1),
                (1, "#39424b", 1),
            ],
        ),
        dict(
            tag="linearGradient",
            id="bezel-recess",
            x1="16%",
            y1="8%",
            x2="75%",
            y2="93%",
            stops=[(0, "#182028", 1), (0.58, "#4c5864", 1), (1, "#9aa6b0", 1)],
        ),
    ]
    x, y = BEZEL_X, BEZEL_Y
    shapes = [
        ring("bezel-shadow", (x + SHADOW_X, y + SHADOW_Y, BEZEL_SHADOW_R), (x, y, 4.9)),
        ring("bezel-metal", (x, y, 8.85), (x, y, 6.0)),
        ring("bezel-recess", (x, y, 6.1), (x, y, 4.9)),
    ]
    return dict(canvas=[W, H], gradients=gradients, shapes=shapes)


def layout():
    hardware = [
        dict(id="param1", label="Gate", style="default", position=[KNOB_POS[0], KNOB_POS[1]], size=KNOB_SIZE),
    ]

    def centered_text(text, cx, cy, w, h, tracking=160, fill=INK1):
        return dict(text=text, box=[cx - w * 0.5, cy - h * 0.5, w, h], tracking=tracking, fill=fill, font="gothic")

    texts = [
        centered_text("GATE", KNOB_POS[0] * W, KNOB_POS[1] * H + 84.0, 96.0, 14.5, tracking=240),
        centered_text("NOISE GATE", W * 0.5, H * 0.915, 184.0, 17.5, tracking=280),
    ]
    shapes = knob_ticks()
    return hardware, texts, shapes


def verify_layout(svg, texts):
    paths = list(ET.parse(svg).getroot())
    knob_w = int(KNOB_SIZE * W * 1.4)
    knob_r = knob_w * 0.36
    footprints = {
        "param1": (KNOB_POS[0] * W, KNOB_POS[1] * H, knob_r + 12),
        "stomp": (STOMP[0] * W, STOMP[1] * H, round(STOMP_MM / DIMENSIONS[0] * W) * 0.5 + 10),
        "LED bezel": (BEZEL_X + SHADOW_X, BEZEL_Y + SHADOW_Y, BEZEL_SHADOW_R),
    }

    ink_bounds = []
    for item, glyph in zip(texts, paths[-len(texts):]):
        pen = BoundsPen(None)
        matrix = tuple(map(float, glyph.attrib["transform"].removeprefix("matrix(").removesuffix(")").split()))
        parse_path(glyph.attrib["d"], TransformPen(pen, matrix))
        left, top, right, bottom = pen.bounds
        if bottom - top < 8.0:
            raise ValueError(f"Printed cap height too small for {item['text']}: {bottom - top:.2f} u")
        clearances = {}
        for name, (x, y, radius) in footprints.items():
            dx = max(left - x, x - right, 0.0)
            dy = max(top - y, y - bottom, 0.0)
            clearances[name] = math.hypot(dx, dy) - radius
        nearest = min(clearances, key=clearances.get)
        if clearances[nearest] < 1.0:
            raise ValueError(f"{item['text']} misses clearance at {nearest}: {clearances[nearest]:.2f} u")
        for other, (ox0, oy0, ox1, oy1) in ink_bounds:
            if max(left, ox0) < min(right, ox1) and max(top, oy0) < min(bottom, oy1):
                raise ValueError(f"{item['text']} overlaps {other}")
        ink_bounds.append((item["text"], pen.bounds))
        print(f"Clearance {item['text']} to {nearest}: {clearances[nearest]:.2f} u (cap {bottom - top:.2f} u)", flush=True)


def make_pack_manifest():
    return {
        "schema_version": 1,
        "pack_version": PACK_VERSION,
        "id": PACK_ID,
        "name": "Noise Gate",
        "manufacturer": "Pedal Lab Factory",
        "effect_types": ["Dynamics", "Noise Gate", "Tools"],
        "visual": "visual/visual.json",
        "image": "thumbnail.png",
        "description": "Description.txt",
        "license": "LICENSE",
        "asset_rights": {
            "engine": "Original C++17 DSP implementation by Pedal Lab Factory.",
            "panel": "Original Pedal Lab Factory bead-blasted silver metallic cast enclosure and vector silkscreen.",
        },
        "native": {
            "version": 1,
            "platform": "windows-x64",
            "module": DLL_REL.as_posix(),
            "controls": [
                {
                    "id": "param1",
                    "name": "Gate",
                    "type": "knob",
                    "min": -80,
                    "max": -10,
                    "default": -50,
                    "unit": "dB",
                },
            ],
        },
    }


def write_json(path, data):
    path.write_bytes((json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checksums(directory):
    return {
        file.relative_to(directory).as_posix(): digest(file)
        for file in sorted(directory.rglob("*"))
        if file.is_file() and file.name != "checksums.json"
    }


def run(label, *args):
    command = [str(arg) for arg in args]
    print(f"{label}: {subprocess.list2cmdline(command)}", flush=True)
    result = subprocess.run(command, check=False)
    print(f"{label}: exit {result.returncode}", flush=True)
    result.check_returncode()


def front(path):
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
    return rgba.crop(rgba.getchannel("A").getbbox())


def thumbnail(candidate, snapshot):
    width, height = 420, 480
    face = front(snapshot)
    face.thumbnail((width, height), Image.Resampling.LANCZOS)
    tile = Image.new("RGBA", (width, height))
    tile.alpha_composite(face, ((width - face.width) // 2, (height - face.height) // 2))
    tile.save(candidate / "thumbnail.png")
    print(f"Thumbnail: {width} x {height}, RGBA", flush=True)


def workbench(size):
    width, height = size
    rng = random.Random(SEED)
    board = Image.new("RGBA", size)
    draw = ImageDraw.Draw(board)
    pitch = 133
    phases = [rng.uniform(0, 2 * math.pi) for _ in range(width // pitch + 1)]
    for x in range(width):
        plank, local = divmod(x, pitch)
        phase = phases[plank]
        grain = math.sin(x * 0.49 + phase + 2 * math.sin(x * 0.081)) ** 10
        tone = 5 * math.sin(0.093 * x + phase) + 4 * math.cos(phase) - 8 * grain
        if local < 2:
            tone -= 20 if local == 0 else 9
        draw.line((x, 0, x, height), fill=(round(95 + tone), round(68 + tone), round(49 + tone), 255))
    noise = Image.frombytes("L", size, rng.randbytes(width * height)).convert("RGBA")
    return Image.blend(board, noise, 0.03)


def compose_preview(work):
    font = ImageFont.truetype(str(FONT), 22)
    ink = (248, 242, 230)
    pad, header = 32, 64

    face_1x = front(work / "panel/front-1x.png")
    board = workbench((face_1x.width + 2 * pad, header + face_1x.height + pad))
    draw = ImageDraw.Draw(board)
    draw.text((board.width // 2, header // 2), "Noise Gate (1x)", anchor="mm", font=font, fill=ink)
    board.alpha_composite(face_1x, (pad, header))
    board.save(work / "board-1x.png")

    face_2x = front(work / "panel/front-2x.png")
    board2 = workbench((face_2x.width + 2 * pad, header + face_2x.height + pad))
    draw2 = ImageDraw.Draw(board2)
    draw2.text((board2.width // 2, header // 2), "Noise Gate (2x)", anchor="mm", font=font, fill=ink)
    board2.alpha_composite(face_2x, (pad, header))
    board2.save(work / "board-2x.png")


def build_candidate(candidate):
    if not DLL_SRC.is_file():
        raise FileNotFoundError(f"Build NoiseGateDSP.dll first: {DLL_SRC}")
    hardware, texts, shapes = layout()
    panel_recipe, bezel_recipe = DEV / "panel.json", DEV / "bezel.json"
    write_json(panel_recipe, dict(canvas=[W, H], shapes=shapes, texts=texts))
    write_json(bezel_recipe, bezel())

    (candidate / "visual").mkdir(parents=True)
    (candidate / DLL_REL).parent.mkdir(parents=True)
    for recipe, svg in ((panel_recipe, "artwork.svg"), (bezel_recipe, "bezel.svg")):
        run(
            f"Outlined {svg}",
            sys.executable,
            ROOT / "tools/make_panel_artwork.py",
            recipe,
            "--font",
            f"gothic={FONT}",
            "--output",
            candidate / "visual" / svg,
        )
    verify_layout(candidate / "visual/artwork.svg", texts)

    visual = dict(
        version=1,
        fidelity="approved",
        dimensions_mm=DIMENSIONS,
        bevel_mm=2.8,
        outline=cast_outline(),
        hardware=hardware,
        artwork="visual/artwork.svg",
        hardware_artwork="visual/bezel.svg",
        stomp=STOMP,
        stomp_diameter_mm=STOMP_MM,
        led=LED,
        render=dict(
            edge="cast",
            finish="bead",
            labels="artwork",
            body_top="#d6dce2",
            body_bottom="#bec6cf",
            silk=INK1,
            knob_style="knurled",
            knob_cap="#1b2026",
            knob_skirt="#0f1216",
            pointer="#e8eef4",
            led_color="#e53935",
            footswitch_style="chrome",
            footswitch_size=0.22,
            grain=0.36,
            seed=SEED,
        ),
    )
    write_json(candidate / "visual/visual.json", visual)
    write_json(candidate / "pack.json", make_pack_manifest())
    shutil.copyfile(DLL_SRC, candidate / DLL_REL)
    (candidate / "Description.txt").write_text(DESCRIPTION, encoding="utf-8")
    (candidate / "LICENSE").write_text(LICENSE, encoding="utf-8")
    Image.new("RGBA", (420, 480), (0, 0, 0, 0)).save(candidate / "thumbnail.png")


def publish_dir(source, destination):
    token = uuid4().hex
    incoming = destination.with_name(f".noise-gate-in-{token}")
    previous = destination.with_name(f".noise-gate-prev-{token}")
    try:
        if source.is_dir():
            shutil.copytree(source, incoming, copy_function=shutil.copyfile)
        else:
            shutil.copyfile(source, incoming)
        if destination.exists():
            destination.rename(previous)
        try:
            incoming.rename(destination)
        except OSError:
            if previous.exists():
                previous.rename(destination)
            raise
    finally:
        if incoming.is_dir():
            shutil.rmtree(incoming)
        elif incoming.exists():
            incoming.unlink()
    if previous.is_dir():
        shutil.rmtree(previous)
    elif previous.exists():
        previous.unlink()


def verify_copy(source, replica):
    def files(root):
        return {p.relative_to(root) for p in root.rglob("*") if p.is_file()}

    rels = files(source)
    if rels != files(replica):
        raise ValueError(f"File inventory differs for {replica}")
    for rel in sorted(rels):
        if (source / rel).read_bytes() != (replica / rel).read_bytes():
            raise ValueError(f"File differs: {replica / rel}")
    print(f"PASS all {len(rels)} files byte-identical in {replica}", flush=True)


def stage():
    PREVIEW.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="noise-gate-", dir=PREVIEW) as temporary:
        work = Path(temporary)
        candidate = work / "candidate"
        build_candidate(candidate)
        write_json(candidate / "checksums.json", checksums(candidate))
        run("Pack validation (pass 1)", sys.executable, ROOT / "tools/pack_tool.py", "validate", candidate)
        run("Panel render & hit-test", HOST, "--panel", candidate, work / "panel")
        thumbnail(candidate, work / "panel/front-1x.png")
        write_json(candidate / "checksums.json", checksums(candidate))
        run("Pack validation (final)", sys.executable, ROOT / "tools/pack_tool.py", "validate", candidate)
        compose_preview(work)
        for name in ("candidate", "panel", "board-1x.png", "board-2x.png"):
            publish_dir(work / name, PREVIEW / name)
    run("Staged pack validation", sys.executable, ROOT / "tools/pack_tool.py", "validate", CANDIDATE)
    print(f"Staged {CANDIDATE} (DLL SHA-256: {digest(CANDIDATE / DLL_REL)})", flush=True)


def install():
    run("Staged pack validation", sys.executable, ROOT / "tools/pack_tool.py", "validate", CANDIDATE)
    run(
        "Pack unit tests",
        sys.executable,
        "-m",
        "unittest",
        "discover",
        "-s",
        ROOT / "tools",
        "-p",
        "test_pack_tool.py",
    )
    with TemporaryDirectory(prefix="ng-iso-", dir=PREVIEW) as temporary:
        isolated = Path(temporary) / "isolated"
        shutil.copytree(CANDIDATE, isolated / TARGET.name, copy_function=shutil.copyfile)
        run("Isolated runtime check", HOST, "--runtime", isolated, PREVIEW / "runtime-check")

    EXPORT.parent.mkdir(parents=True, exist_ok=True)
    publish_dir(CANDIDATE, TARGET)
    publish_dir(CANDIDATE, EXPORT)
    verify_copy(CANDIDATE, TARGET)
    verify_copy(TARGET, EXPORT)
    run("Installed pack validation", sys.executable, ROOT / "tools/pack_tool.py", "validate", TARGET)
    run("Exported pack validation", sys.executable, ROOT / "tools/pack_tool.py", "validate", EXPORT)
    run("Installed panel check", HOST, "--panel", TARGET, PREVIEW / "panel-final")
    run("Full library regression", HOST, "--library", LIBRARY, PREVIEW / "library-check")
    if OLD_EXPORT.exists():
        shutil.rmtree(OLD_EXPORT)
        print(f"Cleaned superseded pack {OLD_EXPORT}", flush=True)
    print(f"Installed {TARGET}\nExported {EXPORT}\nDLL SHA-256: {digest(TARGET / DLL_REL)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="Install to Pedal Pack and export to release/Packs")
    args = parser.parse_args()
    if args.install:
        install()
    else:
        stage()


if __name__ == "__main__":
    main()
