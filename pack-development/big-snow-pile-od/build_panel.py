"""Stage the Big Snow Pile OD panel. Use --install only after visual approval."""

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
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

DEV = Path(__file__).resolve().parent
ROOT = DEV.parents[1]
LIBRARY = ROOT / "Pedal Pack"
LEGACY = LIBRARY / "EarthQuaker Devices Palisades Preview"
SIBLING = LIBRARY / "Snow Pile OD"
TARGET = LIBRARY / "Big Snow Pile OD"
PREVIEW = ROOT / "build/previews/big-snow-pile-od"
CANDIDATE = PREVIEW / "candidate"
EXPORT = ROOT / "release/Packs/Big-Snow-Pile-OD-0.1.4"
HOST = ROOT / "build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe"
FONT = Path("C:/Windows/Fonts/GOTHICB.TTF")
DLL = Path("runtime/windows-x64/PalisadesDSP.dll")
DLL_SHA = "b9f1764fe7ad8728fcc61e9f36834493bd2dedb4296c532549e39f00cbb202ca"
PACK_ID, PACK_VERSION = "eqd-palisades-circuit", "0.1.4"
LEGACY_CONTROLS = ("param1", "param2", "param3", "param4", "param5", "param6", "sw1", "sw2")
NEW_CONTROLS = (
    dict(id="param7", name="Boost Level", type="knob", default=5.0, min=0, max=10),
    dict(id="param8", name="Normal / Bright", type="switch", default=0, choices=["Normal", "Bright"]),
    dict(id="param9", name="Buffer", type="switch", default=0, choices=["Off", "On"]),
)
DIMENSIONS = [140, 117.6, 48]
W, H = 300.0, 300.0 * DIMENSIONS[1] / DIMENSIONS[0]
INK1, INK2 = "#18324a", "#67a8cc"
SNOW_WHITE = "#eef4f8"
REG_X, REG_Y = .45, .35
SEED = 26123
STOMP_Y, STOMP_MM = .865, 14.2
STOMP_SIZE = round(STOMP_MM / DIMENSIONS[0], 4)
STOMPS = (("sw2", "BOOST", .180, "#c4f2ff"), ("sw1", "GAIN B", .500, "#5cb8ff"),
          ("enabled", "ACTIVATE", .820, "#8ceeff"))
STOMP = [STOMPS[-1][2], STOMP_Y]
LED_Y = .750
SHADOW_X, SHADOW_Y = .42, .91  # PedalHardwareRenderer.h
BEZEL_SHADOW_R = 6.3
KNOBS = (("param7", "BOOST", .360, .145), ("param4", "VOLUME", .500, .145),
         ("param3", "TONE", .640, .145), ("param1", "GAIN A", .430, .355),
         ("param2", "GAIN B", .570, .355))
TOGGLES = (("param8", "Normal / Bright", .310, "BRIGHT", "NORM"),
           ("param9", "Buffer", .690, "BUFFER", "OFF"))
TOGGLE_Y, TOGGLE_MM = .355, 7.5
# The host draws the nut at 64% of the toggle widget's width across vertices.
TOGGLE_SIZE = round(TOGGLE_MM / (.64 * DIMENSIONS[0]), 4)
KNOB_SIZE, ROTARY_SIZE = .120, .148
ROTARIES = (("param5", "Voice", .155, 6), ("param6", "Bandwidth", .845, 5))
ROTARY_Y, ROTARY_ANGLES, DETENT_RADIUS = .245, (225, 495), 32.0
DETENT_BOX = 8.5


DESCRIPTION = """Big Snow Pile OD — Independent DSP Model by Pedal Lab Factory

Modeled after / inspired by the circuit topology and sonic character of the EarthQuaker Devices Palisades.
This pack is an independent, non-official software implementation with original artwork and DSP code.
It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.

说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 EarthQuaker Devices Palisades，采用原创名称与面板设计，与原硬件厂商无任何官方关联或授权关系。

Windows x64. Requires Pedal Lab 0.84 or later. All 11 modeled hardware controls
are active: Gain A, Gain B, Tone, Volume, Voice 1–6, Bandwidth 1–5, the Gain B
and Boost footswitches, Boost Level, Normal / Bright, and Buffer. Voice and
Bandwidth snap at the modeled detents. Boost, Gain B, and main bypass have
dedicated chrome footswitches and status LEDs.

The rebuilt model passed its independent HOLD validation against offline
ngspice 47. Calibration remains partial because LED and some transistor
parameters are estimated and physical hardware measurements are pending.
"""

LICENSE = """Big Snow Pile OD
Copyright (c) 2026 Pedal Lab Factory

Independent circuit DSP implementation and original two-spot-color vector
screenprint artwork by Pedal Lab Factory.

EarthQuaker Devices Palisades identifies the hardware reference descriptively.
Third-party product names and marks belong to their respective owners.
This independent software implementation has no affiliation, endorsement
or sponsorship from the original hardware manufacturer.
"""


def cast_outline():
    width, height = DIMENSIONS[:2]
    radius = 5.0
    corners = ((width-radius, radius, -90), (width-radius, height-radius, 0),
               (radius, height-radius, 90), (radius, radius, 180))
    return [[round((cx+radius*math.cos(math.radians(start+step*90/16)))/width, 9),
             round((cy+radius*math.sin(math.radians(start+step*90/16)))/height, 9)]
            for cx, cy, start in corners for step in range(17)]


def spot_point(x, y, ink):
    return (x+REG_X, y+REG_Y) if ink == INK2 else (x, y)


def path(ink, segments):
    commands = []
    for command, *points in segments:
        coords = " ".join(f"{x:.4f} {y:.4f}" for x, y in
                          (spot_point(*point, ink) for point in points))
        commands.append(f"{command} {coords}" if points else command)
    return dict(tag="path", d=" ".join(commands), fill=ink)


def snowdrifts():
    left, middle, right = (53, 112), (166, 121), (237, 113)
    left_lee = [("C", (70, 112), (89, 128), (111, 129))]
    middle_lee = [("C", (183, 121), (196, 131), (210, 130))]
    right_lee = [("C", (255, 108), (273, 128), (292.5, 134))]
    sky = [
        ("M", (7.5, 131)), ("C", (23, 128), (37, 111), left), *left_lee,
        ("C", (134, 130), (148, 122), middle), *middle_lee,
        ("C", (221, 128), (226, 116), right), *right_lee,
        ("L", (292.5, 12.5)), ("C", (292.5, 9.74), (290.26, 7.5), (287.5, 7.5)),
        ("L", (12.5, 7.5)), ("C", (9.74, 7.5), (7.5, 9.74), (7.5, 12.5)), ("Z",),
    ]
    # Unprinted powder coat is the lit face. Blue slopes follow the rear crests.
    slopes = [
        [("M", left), *left_lee, ("C", (106, 132), (96, 134), (85, 142)),
         ("C", (67, 147), (51, 143), (38, 149)), ("C", (52, 137), (66, 123), left), ("Z",)],
        [("M", middle), *middle_lee, ("C", (214, 134), (216, 140), (229, 144)),
         ("C", (204, 147), (189, 145), (177, 140)),
         ("C", (167, 136), (153, 134), (139, 138)), ("C", (147, 131), (165, 131), middle), ("Z",)],
        [("M", right), *right_lee, ("L", (292, 150)), ("C", (278, 151), (269, 142), (257, 142)),
         ("C", (249, 141), (239, 145), (227, 147)), ("C", (242, 138), (251, 123), right), ("Z",)],
        [("M", (96, 143)), ("C", (114, 138), (130, 142), (150, 149)),
         ("C", (161, 153), (178, 154), (192, 152)), ("C", (173, 158), (148, 157), (134, 152)),
         ("C", (119, 147), (101, 149), (86, 154)), ("C", (91, 150), (96, 147), (96, 143)), ("Z",)],
    ]
    crests = [
        [("M", (14, 148)), ("C", (27, 145), (36, 137), (47, 130)),
         ("C", (39, 139), (27, 147), (14, 148)), ("Z",)],
        [("M", (65, 155)), ("C", (88, 141), (114, 137), (137, 144)),
         ("C", (111, 138), (86, 144), (65, 155)), ("Z",)],
        [("M", (157, 137)), ("C", (171, 134), (180, 139), (192, 142)),
         ("C", (177, 141), (169, 136), (157, 137)), ("Z",)],
        [("M", (211, 153)), ("C", (230, 149), (242, 142), (257, 141)),
         ("C", (269, 141), (279, 148), (285, 149)), ("C", (275, 148), (268, 142), (257, 142.5)),
         ("C", (240, 144), (231, 151), (211, 153)), ("Z",)],
    ]
    shapes = [path(INK2, segments) for segments in slopes]
    shapes.extend(path(INK1, segments) for segments in crests)
    shapes.append(path(INK1, sky))
    for x, y, r, ink in ((82, 20, 2.5, INK2), (219, 20, 3.1, SNOW_WHITE),
                         (275, 19, 2.6, INK2), (68, 109, 2.6, SNOW_WHITE)):
        points = ((x, y-r), (x+.7, y-.7), (x+r, y), (x+.7, y+.7),
                  (x, y+r), (x-.7, y+.7), (x-r, y), (x-.7, y-.7))
        shapes.append(path(ink, [("M", points[0]), *[("L", p) for p in points[1:]], ("Z",)]))
    for x, y, r, ink in ((21, 20, 1.1, SNOW_WHITE), (62, 17, 1.1, SNOW_WHITE),
                         (148, 13, 1.3, INK2), (233, 18, 1.15, INK2),
                         (281, 102, 1.15, SNOW_WHITE)):
        x, y = spot_point(x, y, ink)
        shapes.append(dict(tag="circle", fill=ink, cx=x, cy=y, r=r))
    return shapes


def layout():
    hardware = [dict(id=control, label="Boost Level" if control == "param7" else label.title(),
                     position=[x, y], size=KNOB_SIZE)
                for control, label, x, y in KNOBS]
    texts = []
    with TTFont(FONT) as font:
        em = font["head"].unitsPerEm

    def lettering(text, x, y, width, cap_height, ink=SNOW_WHITE, tracking=.15):
        x, y = spot_point(x, y, ink)
        texts.append(dict(text=text, font="gothic", box=[x-width/2, y-cap_height/2, width, cap_height],
                          fill=ink, tracking=tracking*em))

    for control, label, x, y in KNOBS:
        lettering(label, x*W, y*H+26, 50, 4.8)
    for control, label, x, choices in ROTARIES:
        choice_labels = []
        start, end = ROTARY_ANGLES
        for index in range(choices):
            # JUCE measures clockwise from the upward vertical.
            angle = math.radians(start + index*(end-start)/(choices-1))
            cx = x*W + DETENT_RADIUS*math.sin(angle)
            cy = ROTARY_Y*H - DETENT_RADIUS*math.cos(angle)
            lettering(str(index+1), cx, cy, DETENT_BOX, 4.6, tracking=0)
            choice_labels.append([(cx-DETENT_BOX/2)/W, (cy-DETENT_BOX/2)/H,
                                  DETENT_BOX/W, DETENT_BOX/H])
        hardware.append(dict(id=control, label=label, position=[x, ROTARY_Y], size=ROTARY_SIZE,
                             style="rotary", rotary_angles=ROTARY_ANGLES,
                             choice_labels_printed=True, choice_labels=choice_labels))
        lettering(label.upper(), x*W, 96, 68, 4.8)
    for control, label, x, up, down in TOGGLES:
        hardware.append(dict(id=control, label=label,
                             position=[x, TOGGLE_Y], size=TOGGLE_SIZE, style="toggle"))
        lettering(up, x*W, 75, 48, 4.6)
        lettering(down, x*W, 104, 42, 4.6)
    for control, label, x, _ in STOMPS:
        if control != "enabled":
            hardware.append(dict(id=control, label="Gain B" if control == "sw1" else "Boost",
                                 position=[x, STOMP_Y],
                                 size=STOMP_SIZE, style="footswitch"))
        lettering(label, x*W, 241, 66, 4.8, ink=INK1)
    lettering("BIG SNOW PILE", W/2, 164.5, 162, 10.6, ink=INK1, tracking=.18)
    lettering("OVERDRIVE", W/2, 176, 75, 4.7, ink=INK2, tracking=.30)
    return hardware, texts, snowdrifts()


def bezel():
    def ring(gradient, outer, inner):
        def circle(x, y, radius, sweep):
            return (f"M {x-radius:.4f} {y:.4f} A {radius} {radius} 0 1 {sweep} {x+radius:.4f} {y:.4f} "
                    f"A {radius} {radius} 0 1 {sweep} {x-radius:.4f} {y:.4f} Z")
        return dict(tag="path", fill=f"url(#{gradient})", d=circle(*outer, 1)+" "+circle(*inner, 0))

    gradients = [
        dict(tag="radialGradient", id="bezel-shadow", stops=[(0, "#101a25", .62),
             (.68, "#101a25", .38), (1, "#101a25", 0)]),
        dict(tag="linearGradient", id="bezel-metal", x1="17%", y1="5%", x2="74%", y2="96%",
             stops=[(0, "#d6dfe3", 1), (.28, "#a2adb5", 1), (.44, "#838e98", 1),
                    (.48, "#8d99a2", 1), (.54, "#798791", 1), (1, "#34414b", 1)]),
        dict(tag="linearGradient", id="bezel-recess", x1="16%", y1="8%", x2="75%", y2="93%",
             stops=[(0, "#18232d", 1), (.58, "#485660", 1), (1, "#94a2ab", 1)]),
    ]
    shapes = []
    for _, _, position_x, _ in STOMPS:
        x, y = position_x*W, LED_Y*H
        shapes.extend([ring("bezel-shadow", (x+SHADOW_X, y+SHADOW_Y, BEZEL_SHADOW_R), (x, y, 3.7)),
                       ring("bezel-metal", (x, y, 5.15), (x, y, 4.25)),
                       ring("bezel-recess", (x, y, 4.30), (x, y, 3.7))])
    return dict(canvas=[W, H], gradients=gradients, shapes=shapes)


def verify_layout(svg, texts, hardware):
    # Use the host's canonical 300-unit face and pad radii for pixel rounding.
    paths = list(ET.parse(svg).getroot())
    footprints = {}
    for control in hardware:
        if control.get("style") != "footswitch":
            x, y = control["position"]
            scale = .32 if control.get("style") == "toggle" else 1.4*.36
            radius = control["size"]*W*scale + .75
            footprints[control["id"]] = (x*W, y*H, radius)
    for control, _, x, _ in STOMPS:
        footprints[control] = (x*W, STOMP_Y*H, STOMP_SIZE*W/2+.75)
        footprints[f"{control} LED bezel"] = (x*W+SHADOW_X, LED_Y*H+SHADOW_Y, BEZEL_SHADOW_R)

    ink_bounds = []
    min_gap, min_cap = math.inf, math.inf
    for item, glyph in zip(texts, paths[-len(texts):], strict=True):
        pen = BoundsPen(None)
        matrix = tuple(map(float, glyph.attrib["transform"].removeprefix("matrix(").removesuffix(")").split()))
        parse_path(glyph.attrib["d"], TransformPen(pen, matrix))
        left, top, right, bottom = pen.bounds
        if bottom-top < 4.2:
            raise ValueError(f"Printed cap height too small for {item['text']}: {bottom-top:.2f} u")
        clearances = {}
        for name, (x, y, radius) in footprints.items():
            dx = max(left-x, x-right, 0)
            dy = max(top-y, y-bottom, 0)
            clearances[name] = math.hypot(dx, dy) - radius
        nearest = min(clearances, key=clearances.get)
        if clearances[nearest] < 1:
            raise ValueError(f"{item['text']} misses clearance at {nearest}: {clearances[nearest]:.2f} u")
        for other, (ox0, oy0, ox1, oy1) in ink_bounds:
            if max(left, ox0) < min(right, ox1) and max(top, oy0) < min(bottom, oy1):
                raise ValueError(f"{item['text']} overlaps {other}")
        ink_bounds.append((item["text"], pen.bounds))
        min_gap = min(min_gap, clearances[nearest])
        min_cap = min(min_cap, bottom-top)
        print(f"Clearance {item['text']} to {nearest}: {clearances[nearest]:.2f} u "
              f"(cap height {bottom-top:.2f} u)", flush=True)
    inks = {shape.get("fill") for shape in paths}
    if inks != {INK1, INK2, SNOW_WHITE} or any(
            shape.tag.rsplit("}", 1)[-1] not in {"path", "circle"} for shape in paths):
        raise ValueError("Silkscreen must contain only the specified flat colors and vector shapes")

    print(f"PASS zero label/hardware and label/label overlaps. Minimum hardware clearance "
          f"{min_gap:.2f} u, minimum cap height {min_cap:.2f} u across {len(texts)} labels.", flush=True)


def metadata(legacy):
    manifest = json.loads((legacy / "pack.json").read_bytes())
    native = manifest["native"]
    if (manifest["id"], manifest["pack_version"], native["module"]) != (PACK_ID, "0.1.3", DLL.as_posix()):
        raise ValueError("Unexpected legacy pack, version or module")
    if tuple(c["id"] for c in native["controls"]) != LEGACY_CONTROLS:
        raise ValueError("Unexpected legacy controls")
    native["controls"].extend(NEW_CONTROLS)
    manifest.update(pack_version=PACK_VERSION, name=TARGET.name, manufacturer="Pedal Lab Factory",
                    effect_types=["Overdrive"], asset_rights={
        "engine": "Independent circuit DSP by Pedal Lab Factory.",
        "panel": "Original two-spot-color vector screenprint artwork by Pedal Lab Factory.",
    })
    return manifest


def write_json(path, data):
    path.write_bytes((json.dumps(data, indent=2, ensure_ascii=False)+"\n").encode("utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checksums(directory):
    return {file.relative_to(directory).as_posix(): digest(file)
            for file in sorted(directory.rglob("*")) if file.is_file() and file.name != "checksums.json"}


def run(label, *args):
    command = [str(arg) for arg in args]
    print(f"{label}: {subprocess.list2cmdline(command)}", flush=True)
    result = subprocess.run(command, check=False)
    print(f"{label}: exit {result.returncode}", flush=True)
    result.check_returncode()


def validate(candidate, legacy):
    run("Pack validation", sys.executable, ROOT / "tools/pack_tool.py", "validate", candidate)
    if json.loads((candidate / "pack.json").read_bytes()) != metadata(legacy):
        raise ValueError("Candidate metadata differs from the expected native contract")
    if digest(candidate / DLL) != DLL_SHA:
        raise ValueError("Candidate runtime differs from the pinned calibrated DLL")
    if checksums(candidate) != json.loads((candidate / "checksums.json").read_bytes()):
        raise ValueError("Candidate checksum manifest is stale")
    print(f"PASS preserved legacy controls and appended three controls, DLL SHA-256 {DLL_SHA}", flush=True)


def build_candidate(candidate, work):
    hardware, texts, shapes = layout()
    panel, bezel_recipe = work / "panel.json", work / "bezel.json"
    write_json(panel, dict(canvas=[W, H], shapes=shapes, texts=texts))
    write_json(bezel_recipe, bezel())
    (candidate / "visual").mkdir(parents=True)
    (candidate / DLL).parent.mkdir(parents=True)
    for recipe, svg in ((panel, "artwork.svg"), (bezel_recipe, "bezel.svg")):
        run("Outlined SVG", sys.executable, ROOT / "tools/make_panel_artwork.py", recipe,
            "--font", f"gothic={FONT}", "--output", candidate / "visual" / svg)
    verify_layout(candidate / "visual/artwork.svg", texts, hardware)
    visual = dict(version=1, fidelity="prototype", dimensions_mm=DIMENSIONS, bevel_mm=2.8,
                  outline=cast_outline(), hardware=hardware, artwork="visual/artwork.svg",
                  hardware_artwork="visual/bezel.svg", stomp=STOMP, stomp_diameter_mm=STOMP_MM,
                  led=None, leds=[dict(position=[x, LED_Y], size=.025, color=color, bind=role)
                                  for role, _, x, color in STOMPS],
                  render=dict(edge="cast", finish="powder", labels="artwork",
                                      body_top="#eff4f7", body_bottom="#dfe7ec", silk=INK1,
                                      knob_style="knurled", knob_skirt="#e8eff4", knob_cap="#cfdbe4",
                                      pointer="#162d44", led_color="#8ceeff", footswitch_style="chrome",
                                      footswitch_size=STOMP_SIZE, grain=.085, seed=SEED))
    write_json(candidate / "visual/visual.json", visual)
    write_json(candidate / "pack.json", metadata(LEGACY))
    shutil.copyfile(DEV / DLL, candidate / DLL)
    (candidate / "Description.txt").write_text(DESCRIPTION, encoding="utf-8")
    (candidate / "LICENSE").write_text(LICENSE, encoding="utf-8")
    # HostCheck loads the pack normally, with a temporary thumbnail for this first pass.
    shutil.copyfile(LEGACY / "thumbnail.png", candidate / "thumbnail.png")


def front(path):
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
    return rgba.crop(rgba.getchannel("A").getbbox())


def thumbnail(candidate, snapshot):
    width, height = 420, 480
    face = front(snapshot)
    face.thumbnail((width, height), Image.Resampling.LANCZOS)
    tile = Image.new("RGBA", (width, height))
    tile.alpha_composite(face, ((width-face.width)//2, (height-face.height)//2))
    tile.save(candidate / "thumbnail.png")
    print(f"Thumbnail: {width} x {height}, RGBA", flush=True)


def workbench(size):
    # A deterministic, warm vertical wood grain behind the transparent host renders.
    width, height = size
    rng = random.Random(SEED)
    board = Image.new("RGBA", size)
    draw = ImageDraw.Draw(board)
    pitch = 133
    phases = [rng.uniform(0, 2*math.pi) for _ in range(width//pitch+1)]
    for x in range(width):
        plank, local = divmod(x, pitch)
        phase = phases[plank]
        grain = math.sin(x*.49 + phase + 2*math.sin(x*.081))**10
        tone = 5*math.sin(.093*x+phase) + 4*math.cos(phase) - 8*grain
        if local < 2:
            tone -= 20 if local == 0 else 9
        draw.line((x, 0, x, height), fill=(round(95+tone), round(68+tone), round(49+tone), 255))
    noise = Image.frombytes("L", size, rng.randbytes(width*height)).convert("RGBA")
    return Image.blend(board, noise, .03)


def compare_panels(panels, output, font, ink):
    pad, header = 32, 64
    label_width = max(font.getlength(label) for label, _ in panels)
    photo_width = max(photo.width for _, photo in panels)
    photo_height = max(photo.height for _, photo in panels)
    column = math.ceil(max(label_width, photo_width)) + 2*pad
    comparison = workbench((column*len(panels), header+photo_height+pad))
    draw = ImageDraw.Draw(comparison)
    for index, (label, photo) in enumerate(panels):
        center = index*column+column//2
        draw.text((center, header//2), label, anchor="mm", font=font, fill=ink)
        comparison.alpha_composite(photo, (center-photo.width//2, header))
    comparison.save(output)


def compose(work):
    before = front(work / "before/front-1x.png")
    after = front(work / "after/front-1x.png")
    font = ImageFont.truetype(str(FONT), 22)
    ink = (248, 242, 230)
    compare_panels((("EarthQuaker Devices Palisades", before), ("Big Snow Pile OD", after)),
                   work / "before-after.png", font, ink)
    sibling = front(work / "sibling/front-1x.png")
    compare_panels((("Snow Pile OD", sibling), ("Big Snow Pile OD", after)),
                   work / "family-lineup.png", font, ink)

    # Crop directly in the host's 2x render so hardware and print stay at native resolution.
    pad, header = 32, 64
    with Image.open(work / "after/front-2x.png") as image:
        face = image.convert("RGBA")
    width, height = face.width/2, face.height/2
    scale = min((width-32)/DIMENSIONS[0], (height-64)/DIMENSIONS[1])
    unit = scale*DIMENSIONS[0]/W
    origin_x = (width-unit*W)/2
    origin_y = (height-unit*H-18)/2
    crops = (("Knobs, rotary selectors and toggles", (-4, -4, 304, 127)),
             ("Snowdrifts and wordmark", (-4, 108, 304, 182)),
             ("LEDs and chrome footswitches", (-4, 179, 304, 258)))
    tiles = []
    for label, (x0, y0, x1, y1) in crops:
        coords = (origin_x+unit*x0, origin_y+unit*y0, origin_x+unit*x1, origin_y+unit*y1)
        tiles.append((label, face.crop(tuple(round(2*v) for v in coords))))
    width = sum(photo.width for _, photo in tiles) + 4*pad
    height = max(photo.height for _, photo in tiles) + header + pad
    details = workbench((width, height))
    draw = ImageDraw.Draw(details)
    x = pad
    for label, photo in tiles:
        draw.text((x+photo.width//2, header//2), label, anchor="mm", font=font, fill=ink)
        details.alpha_composite(photo, (x, header))
        x += photo.width + pad
    details.save(work / "details.png")


def ensure_direct(*paths):
    for path in paths:
        if path.resolve() != path:
            raise ValueError(f"Unexpected resolved path: {path}")


def publish_preview(source, destination):
    token = uuid4().hex
    incoming = destination.with_name(f".big-snow-pile-incoming-{token}")
    previous = destination.with_name(f".big-snow-pile-previous-{token}")
    ensure_direct(destination, incoming, previous)

    # A Windows TemporaryDirectory can have a private ACL. Create fresh copies
    # under the destination parent before swapping names within that directory.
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
            ensure_direct(incoming)
            shutil.rmtree(incoming)
        elif incoming.exists():
            incoming.unlink()
    if previous.is_dir():
        ensure_direct(previous)
        shutil.rmtree(previous)
    elif previous.exists():
        previous.unlink()


def stage():
    names = ("candidate", "before", "after", "before-after.png", "details.png", "family-lineup.png")
    ensure_direct(PREVIEW, LEGACY, *(PREVIEW / name for name in names))
    PREVIEW.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="big-snow-pile-", dir=PREVIEW) as temporary:
        work = Path(temporary)
        candidate = work / "candidate"
        build_candidate(candidate, work)
        write_json(candidate / "checksums.json", checksums(candidate))
        validate(candidate, LEGACY)
        run("Legacy panel", HOST, "--panel", LEGACY, work / "before")
        run("Candidate panel", HOST, "--panel", candidate, work / "after")
        run("Sibling panel", HOST, "--panel", SIBLING, work / "sibling")
        thumbnail(candidate, work / "after/front-1x.png")
        write_json(candidate / "checksums.json", checksums(candidate))
        validate(candidate, LEGACY)
        isolated = work / "isolated"
        shutil.copytree(candidate, isolated / TARGET.name)
        run("Isolated runtime", HOST, "--runtime", isolated, work / "runtime-check")
        compose(work)
        for name in names:
            publish_preview(work / name, PREVIEW / name)
    # Validate the published preview path as well as the temporary build.
    run("Staged pack validation", sys.executable, ROOT / "tools/pack_tool.py", "validate", CANDIDATE)
    print(f"Staged {CANDIDATE}", flush=True)


def verify_copy(source, replica):
    def files(root):
        return {path.relative_to(root) for path in root.rglob("*") if path.is_file()}

    relative_paths = files(source)
    if relative_paths != files(replica):
        raise ValueError(f"File inventory differs for {replica}")
    for relative in sorted(relative_paths):
        if (source / relative).read_bytes() != (replica / relative).read_bytes():
            raise ValueError(f"File differs: {replica / relative}")
    print(f"PASS all {len(relative_paths)} files byte-identical in {replica}", flush=True)


def install(library=LIBRARY, export=EXPORT):
    """Promote the reviewed package and roll back both destinations if checks fail."""
    legacy, target = library / LEGACY.name, library / TARGET.name
    ensure_direct(PREVIEW, CANDIDATE, library, legacy, target, export)
    for destination in (target, export):
        if destination.exists():
            raise FileExistsError(destination)
    validate(CANDIDATE, legacy)
    with TemporaryDirectory(prefix="panel-check-", dir=PREVIEW) as temporary:
        run("Reviewed candidate panel", HOST, "--panel", CANDIDATE, temporary)
    run("Pack unit tests", sys.executable, "-m", "unittest", "discover", "-s",
        ROOT / "tools", "-p", "test_pack_tool.py")
    token = uuid4().hex
    incoming = library / f".big-snow-pile-incoming-{token}"
    backup = PREVIEW / f".big-snow-pile-rollback-{token}"
    export_incoming = export.with_name(f".big-snow-pile-incoming-{token}")
    ensure_direct(incoming, backup, export_incoming)
    installed = exported = verified = False
    try:
        shutil.copytree(CANDIDATE, incoming, copy_function=shutil.copyfile)
        shutil.copytree(CANDIDATE, export_incoming, copy_function=shutil.copyfile)
        verify_copy(CANDIDATE, incoming)
        verify_copy(CANDIDATE, export_incoming)
        with TemporaryDirectory(prefix="install-check-", dir=PREVIEW) as temporary:
            work = Path(temporary)
            isolated = work / "isolated"
            shutil.copytree(export_incoming, isolated / target.name, copy_function=shutil.copyfile)
            verify_copy(CANDIDATE, isolated / target.name)
            run("Isolated runtime", HOST, "--runtime", isolated, PREVIEW / "runtime-check")
            # Keep the legacy backup outside the live scan to avoid duplicate IDs.
            legacy.rename(backup)
            try:
                incoming.rename(target)
                installed = True
                export_incoming.rename(export)
                exported = True
                validate(target, backup)
                validate(export, backup)
                verify_copy(CANDIDATE, target)
                verify_copy(target, export)
                run("Installed panel", HOST, "--panel", target, PREVIEW / "panel-final")
                run("Full library", HOST, "--library", library, PREVIEW / "library-check")
                verified = True
            finally:
                if not verified:
                    try:
                        backup.rename(legacy)
                    finally:
                        try:
                            if installed:
                                target.rename(incoming)
                        finally:
                            if exported:
                                export.rename(export_incoming)
    finally:
        for scratch in (incoming, export_incoming):
            if scratch.exists():
                ensure_direct(scratch)
                shutil.rmtree(scratch)
    print(f"Installed {target}\nExported {export}\nLegacy rollback copy: {backup}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="Install and export the already reviewed candidate")
    args = parser.parse_args()
    if args.install:
        install()
    else:
        stage()


if __name__ == "__main__":
    main()
