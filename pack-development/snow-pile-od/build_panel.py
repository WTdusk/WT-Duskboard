"""Stage the Snow Pile OD panel. Use --install only after visual approval."""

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
LEGACY = LIBRARY / "EarthQuaker Devices Dunes (Preview)"
TARGET = LIBRARY / "Snow Pile OD"
PREVIEW = ROOT / "build/previews/snow-pile-od"
CANDIDATE = PREVIEW / "candidate"
WHITE_UPPER = PREVIEW / "v1-white-upper" / "candidate"
EXPORT = ROOT / "release/Packs/Snow-Pile-OD-0.1.1"
HOST = ROOT / "build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe"
FONT = Path("C:/Windows/Fonts/GOTHICB.TTF")
DLL = Path("runtime/windows-x64/DunesDSP.dll")
DLL_SHA = "12c8ad083d4a9bfc5c73aafcda4cd3e575dc236fc7a7f62e4f96fe63aff62dad"
PACK_ID, PACK_VERSION = "eqd-dunes-circuit", "0.1.1"
CONTROLS = (("gain", "Gain"), ("tone", "Tone"), ("aux1", "Volume"), ("mode", "Voice"),
            ("sw1", "Normal / Bright"), ("sw2", "Bandwidth"))
DIMENSIONS = [66, 121, 36]
W, H = 300.0, 300.0 * DIMENSIONS[1] / DIMENSIONS[0]
INK1, INK2 = "#18324a", "#67a8cc"
SNOW_WHITE = "#eef4f8"
REG_X, REG_Y = .45, .35
SEED = 26122
SWITCH_WIDTH = 34
VOICE_WIDTH = 76
STOMP, STOMP_MM = [.50, .765], 14.2
LED = [.50, .605]
BEZEL_X, BEZEL_Y = LED[0] * W, LED[1] * H
SHADOW_X, SHADOW_Y = .42, .91  # PedalHardwareRenderer.h, offset away from the top-left light.
BEZEL_SHADOW_R = 11.3
KNOBS = {"gain": (.785, .165, .260), "tone": (.215, .165, .260), "aux1": (.50, .355, .265)}
SWITCH_POSITIONS = {"sw1": [.21, .405], "sw2": [.79, .405]}

DESCRIPTION = """Snow Pile OD — Independent DSP Model by Pedal Lab Factory

Modeled after / inspired by the circuit topology and sonic character of the EarthQuaker Devices Dunes.
This pack is an independent, non-official software implementation with original artwork and DSP code.
It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.

说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 EarthQuaker Devices Dunes，采用原创名称与面板设计，与原硬件厂商无任何官方关联或授权关系。

Partial offline ngspice calibration preview. The model includes LM833 gain and
active tone stages, MOSFET / None / Silicon voicing, and Normal / Bright and
Bandwidth switches. The simulations use estimated devices and fixed source and
load conditions. Physical hardware measurements are pending.
"""

LICENSE = """Snow Pile OD
Copyright (c) 2026 Pedal Lab Factory

Independent circuit DSP implementation and original two-spot-color vector
screenprint artwork by Pedal Lab Factory.

EarthQuaker Devices Dunes identifies the hardware reference descriptively.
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
    # The rear crests form the bottom edge of a single flat navy field.
    # Follow the same crest curves for the blue slopes on the second plate.
    left_summit, right_summit = (81, 295), (227, 289)
    left_lee = [("C", (104, 292), (118, 308), (131, 332)),
                ("C", (137, 343), (142, 351), (151, 351))]
    right_lee = [("C", (249, 287), (270, 307), (285, 327))]
    sky = [
        ("M", (15, 337)), ("C", (39, 329), (55, 298), left_summit),
        *left_lee, ("C", (169, 351), (184, 329), (199, 311)),
        ("C", (210, 298), (217, 290), right_summit), *right_lee,
        ("L", (285, 25)), ("C", (285, 19.48), (280.52, 15), (275, 15)),
        ("L", (25, 15)), ("C", (19.48, 15), (15, 19.48), (15, 25)), ("Z",),
    ]

    # The uncovered powder coat is the lit face. Each blue plane starts at
    # a rounded summit and spreads toward the foot of the leeward slope.
    slopes = [
        # Left rear snowbank. Its lower edge is interrupted by the near mounds.
        [("M", left_summit), *left_lee, ("C", (136, 356), (109, 357), (90, 367)),
         ("C", (83, 370), (72, 372), (61, 370)),
         ("C", (82, 356), (96, 325), left_summit), ("Z",)],
        # Higher right rear snowbank, with a broad apron below its right shoulder.
        [("M", right_summit), *right_lee, ("C", (287, 337), (286, 347), (284, 356)),
         ("C", (273, 350), (260, 353), (246, 359)),
         ("C", (233, 364), (217, 363), (200, 359)),
         ("C", (226, 346), (241, 318), right_summit), ("Z",)],
        # A low, continuous middle bank separates the LED and plunger.
        [("M", (137, 360)), ("C", (158, 354), (174, 361), (191, 372)),
         ("C", (205, 381), (218, 385), (234, 386)),
         ("C", (214, 386), (202, 394), (192, 404)),
         ("C", (187, 387), (167, 379), (145, 379)),
         ("C", (129, 379), (116, 383), (104, 387)),
         ("C", (119, 377), (135, 372), (137, 360)), ("Z",)],
        # Foreground piles anchor the image on either side of the footswitch.
        [("M", (65, 380)), ("C", (85, 376), (103, 389), (114, 409)),
         ("C", (122, 423), (117, 438), (107, 443)),
         ("C", (90, 453), (60, 450), (41, 441)),
         ("C", (60, 434), (77, 415), (76, 401)),
         ("C", (75, 391), (71, 383), (65, 380)), ("Z",)],
        [("M", (228, 387)), ("C", (251, 382), (279, 398), (283, 423)),
         ("C", (287, 442), (275, 454), (253, 458)),
         ("C", (235, 462), (213, 461), (194, 453)),
         ("C", (215, 450), (242, 429), (240, 409)),
         ("C", (239, 399), (235, 391), (228, 387)), ("Z",)],
    ]
    crests = [
        [("M", (79, 376)), ("C", (103, 367), (119, 360), (140, 358)),
         ("C", (157, 355), (176, 359), (193, 373)),
         ("C", (173, 362), (158, 358), (140, 361)),
         ("C", (119, 363), (102, 370), (79, 376)), ("Z",)],
        [("M", (16, 419)), ("C", (27, 399), (41, 382), (63, 378)),
         ("C", (86, 373), (103, 387), (113, 407)),
         ("C", (103, 392), (84, 377), (64, 381)),
         ("C", (42, 385), (29, 401), (16, 419)), ("Z",)],
        [("M", (192, 406)), ("C", (199, 395), (211, 386), (226, 385)),
         ("C", (245, 380), (272, 394), (281, 416)),
         ("C", (269, 398), (246, 383), (227, 388)),
         ("C", (212, 389), (202, 396), (192, 406)), ("Z",)],
    ]
    contours = [
        [("M", (22, 366)), ("C", (43, 357), (54, 340), (70, 331)),
         ("C", (55, 343), (45, 360), (22, 366)), ("Z",)],
        [("M", (222, 350)), ("C", (233, 342), (241, 337), (249, 336)),
         ("C", (240, 340), (234, 346), (222, 350)), ("Z",)],
        [("M", (36, 433)), ("C", (53, 426), (63, 413), (66, 403)),
         ("C", (66, 414), (55, 429), (36, 433)), ("Z",)],
        [("M", (223, 452)), ("C", (243, 447), (259, 437), (265, 426)),
         ("C", (260, 440), (246, 449), (223, 452)), ("Z",)],
    ]
    shapes = [path(INK2, segments) for segments in slopes]
    shapes.extend(path(INK1, segments) for segments in crests + contours)
    shapes.append(path(INK1, sky))
    sky_stars = ((38, 300, 3.3, SNOW_WHITE), (112, 283, 2.7, INK2),
                 (177, 294, 3.5, SNOW_WHITE), (245, 274, 2.5, INK2))
    for x, y, r, ink in sky_stars:
        points = ((x, y-r), (x+.7, y-.7), (x+r, y), (x+.7, y+.7),
                  (x, y+r), (x-.7, y+.7), (x-r, y), (x-.7, y-.7))
        shapes.append(path(ink, [("M", points[0]), *[("L", p) for p in points[1:]], ("Z",)]))
    for x, y, r, ink in ((68, 276, 1.25, INK2), (146, 280, 1.3, SNOW_WHITE),
                         (268, 294, 1.4, SNOW_WHITE)):
        x, y = spot_point(x, y, ink)
        shapes.append(dict(tag="circle", fill=ink, cx=x, cy=y, r=r))
    return shapes


def voice_geometry():
    # UITheme.cpp uses an integer 45% width for the actual lever rectangle.
    lever_w = VOICE_WIDTH * 45 // 100
    height = round(VOICE_WIDTH * .74)
    center = (W/2 + VOICE_WIDTH//2 - lever_w/2, round(.165*H))
    if (lever_w, min(lever_w, height)) != (SWITCH_WIDTH, SWITCH_WIDTH):
        raise ValueError("Voice and side toggles use different lever sizes")
    return center, height, lever_w


def layout():
    voice_center, _, _ = voice_geometry()
    hardware = []
    # The combo extends right of its lever. Mount it below the knobs so its
    # hidden legend area leaves the full Gain knob available to the pointer.
    mount_order = (CONTROLS[3], *CONTROLS[:3], *CONTROLS[4:])
    for control, label in mount_order:
        if control in KNOBS:
            x, y, size = KNOBS[control]
            position, style = [x, y], "default"
        elif control == "mode":
            position = [voice_center[0]/W, .165]
            size, style = VOICE_WIDTH/W, "toggle3"
        else:
            position, size, style = SWITCH_POSITIONS[control], SWITCH_WIDTH/W, "toggle"
        hardware.append(dict(id=control, label=label, position=position, size=size, style=style))

    with TTFont(FONT) as font:
        em = font["head"].unitsPerEm
    texts = []

    def lettering(text, x, y, width, cap_height, ink=SNOW_WHITE, tracking=.15):
        x, y = spot_point(x, y, ink)
        texts.append(dict(text=text, font="gothic", box=[x-width/2, y-cap_height/2, width, cap_height],
                          fill=ink, tracking=tracking*em))

    lettering("VOICE", 150, 38, 64, 9)
    lettering("MF / N / SI", 150, 56, 76, 8.5, tracking=.09)
    for control in ("tone", "gain"):
        lettering(control.upper(), KNOBS[control][0]*W, 151, 70, 9)
    for x, up, down in ((63, "BRIGHT", "NORM"), (237, "FULL", "STOCK")):
        lettering(up, x, 192, 67, 8.5)
        lettering(down, x, 257, 67, 8.5)
    lettering("VOLUME", 150, 257, 74, 9)
    lettering("SNOW PILE", 150, 491, 232, 23, ink=INK1, tracking=.19)
    lettering("OVERDRIVE", 150, 517, 108, 8.8, ink=INK2, tracking=.33)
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
    x, y = BEZEL_X, BEZEL_Y
    shapes = [ring("bezel-shadow", (x+SHADOW_X, y+SHADOW_Y, BEZEL_SHADOW_R), (x, y, 4.9)),
              ring("bezel-metal", (x, y, 8.85), (x, y, 6.0)),
              ring("bezel-recess", (x, y, 6.1), (x, y, 4.9))]
    return dict(canvas=[W, H], gradients=gradients, shapes=shapes)


def verify_layout(svg, texts):
    # Check the emitted glyph bounds, including font fit, tracking and registration.
    paths = list(ET.parse(svg).getroot())
    footprints = {}
    for control, (x, y, size) in KNOBS.items():
        knob_w = int(size * W * 1.4)
        knob_r = knob_w * .36
        layout_midpoint = knob_w/2 - knob_w//2
        footprints[control] = (int(x*W)+layout_midpoint, int(y*H)+layout_midpoint, knob_r+14)
    toggle_r = SWITCH_WIDTH * .32
    voice_center, height, lever_w = voice_geometry()
    voice_x = voice_center[0] - VOICE_WIDTH//2 + lever_w/2
    voice_y = voice_center[1] - height//2 + height/2
    footprints["mode"] = (voice_x, voice_y, toggle_r+6)
    for control, (x, y) in SWITCH_POSITIONS.items():
        footprints[control] = (int(x*W), int(y*H), toggle_r+6)
    stomp_w = round(STOMP_MM/DIMENSIONS[0]*W)
    footprints["stomp"] = (int(STOMP[0]*W), int(STOMP[1]*H), stomp_w/2+12)
    footprints["LED bezel"] = (BEZEL_X+SHADOW_X, BEZEL_Y+SHADOW_Y, BEZEL_SHADOW_R)

    print(f"Voice bounds {VOICE_WIDTH} x {height}, lever width {lever_w}, "
          f"visible center ({voice_x:.2f}, {voice_y:.2f})", flush=True)
    gain_left = int(KNOBS["gain"][0]*W) - int(KNOBS["gain"][2]*W*1.4)//2
    print(f"Voice hitbox center x={voice_center[0]:.2f}, Gain left edge x={gain_left:.2f}, "
          f"gap {gain_left-voice_center[0]:.2f} u", flush=True)
    print(f"Toggle nut across vertices: {2*toggle_r:.4f} u ({2*toggle_r*DIMENSIONS[0]/W:.4f} mm), "
          f"lever tip {toggle_r*.48:.4f} x {toggle_r*.52:.4f} u", flush=True)
    ink_bounds = []
    for item, glyph in zip(texts, paths[-len(texts):]):
        pen = BoundsPen(None)
        matrix = tuple(map(float, glyph.attrib["transform"].removeprefix("matrix(").removesuffix(")").split()))
        parse_path(glyph.attrib["d"], TransformPen(pen, matrix))
        left, top, right, bottom = pen.bounds
        if bottom-top < 8:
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
        print(f"Clearance {item['text']} to {nearest}: {clearances[nearest]:.2f} u "
              f"(cap height {bottom-top:.2f} u)", flush=True)
    inks = {shape.get("fill") for shape in paths}
    if inks != {INK1, INK2, SNOW_WHITE} or any(
            shape.tag.rsplit("}", 1)[-1] not in {"path", "circle"} for shape in paths):
        raise ValueError("Silkscreen must contain only the specified flat colors and vector shapes")



def native_block(raw):
    # Preserve the legacy JSON object itself, including its whitespace and field order.
    key = b'"native": '
    start = raw.index(key)+len(key)
    tail = raw[start:].decode("utf-8")
    native, end = json.JSONDecoder().raw_decode(tail)
    return native, tail[:end].encode("utf-8")


def metadata(legacy):
    source = (legacy / "pack.json").read_bytes()
    manifest = json.loads(source)
    native, block = native_block(source)
    if (manifest["id"], manifest["pack_version"], native["module"]) != (PACK_ID, "0.1.0", DLL.as_posix()):
        raise ValueError("Unexpected legacy pack, version or module")
    if tuple((c["id"], c["name"]) for c in native["controls"]) != CONTROLS:
        raise ValueError("Unexpected legacy controls")
    manifest.pop("native")
    manifest.update(pack_version=PACK_VERSION, name=TARGET.name, manufacturer="Pedal Lab Factory",
                    effect_types=["Overdrive"], asset_rights={
        "engine": "Independent circuit DSP by Pedal Lab Factory.",
        "panel": "Original two-spot-color vector screenprint artwork by Pedal Lab Factory.",
    })
    return json.dumps(manifest, indent=2).encode()[:-2]+b',\n  "native": '+block+b"\n}\n"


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
    if (candidate / "pack.json").read_bytes() != metadata(legacy):
        raise ValueError("Candidate metadata differs from the expected native contract")
    if digest(candidate / DLL) != DLL_SHA or (candidate / DLL).read_bytes() != (legacy / DLL).read_bytes():
        raise ValueError("Candidate runtime differs from the pinned legacy DLL")
    if checksums(candidate) != json.loads((candidate / "checksums.json").read_bytes()):
        raise ValueError("Candidate checksum manifest is stale")
    print(f"PASS byte-identical native contract, DLL SHA-256 {DLL_SHA}", flush=True)


def build_candidate(candidate):
    hardware, texts, shapes = layout()
    panel, bezel_recipe = DEV / "panel.json", DEV / "bezel.json"
    write_json(panel, dict(canvas=[W, H], shapes=shapes, texts=texts))
    write_json(bezel_recipe, bezel())
    (candidate / "visual").mkdir(parents=True)
    (candidate / DLL).parent.mkdir(parents=True)
    for recipe, svg in ((panel, "artwork.svg"), (bezel_recipe, "bezel.svg")):
        run("Outlined SVG", sys.executable, ROOT / "tools/make_panel_artwork.py", recipe,
            "--font", f"gothic={FONT}", "--output", candidate / "visual" / svg)
    verify_layout(candidate / "visual/artwork.svg", texts)
    visual = dict(version=1, fidelity="prototype", dimensions_mm=DIMENSIONS, bevel_mm=2.8,
                  outline=cast_outline(), hardware=hardware, artwork="visual/artwork.svg",
                  hardware_artwork="visual/bezel.svg", stomp=STOMP, stomp_diameter_mm=STOMP_MM,
                  led=LED, render=dict(edge="cast", finish="powder", labels="artwork",
                                      body_top="#eff4f7", body_bottom="#dfe7ec", silk=INK1,
                                      knob_style="knurled", knob_skirt="#e8eff4", knob_cap="#cfdbe4",
                                      pointer="#162d44", led_color="#8ceeff", footswitch_style="chrome",
                                      footswitch_size=.215, grain=.085, seed=SEED))
    write_json(candidate / "visual/visual.json", visual)
    (candidate / "pack.json").write_bytes(metadata(LEGACY))
    shutil.copyfile(LEGACY / DLL, candidate / DLL)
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
    white_upper = front(WHITE_UPPER / "thumbnail.png")
    font = ImageFont.truetype(str(FONT), 22)
    ink = (248, 242, 230)
    compare_panels((("EarthQuaker Devices Dunes", before), ("Snow Pile OD · Winter Sky", after)),
                   work / "before-after.png", font, ink)
    compare_panels((("Legacy Dunes", before), ("Snow Pile v1 (White Upper)", white_upper),
                    ("Snow Pile v2 (Winter Sky Upper)", after)),
                   work / "v1-vs-v2.png", font, ink)

    # Crop directly in the host's 2x render so hardware and print stay at native resolution.
    pad, header = 32, 64
    with Image.open(work / "after/front-2x.png") as image:
        face = image.convert("RGBA")
    width, height = face.width/2, face.height/2
    scale = min((width-32)/DIMENSIONS[0], (height-64)/DIMENSIONS[1])
    unit = scale*DIMENSIONS[0]/W
    origin_x = (width-unit*W)/2
    origin_y = (height-unit*H-18)/2
    crops = (("Tone, Voice and Gain", (-4, 12, 304, 169)),
             ("Volume, toggles and LED", (-4, 147, 304, 358)),
             ("Snowdrifts and wordmark", (-4, 276, 304, 545)))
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
    incoming = destination.with_name(f".snow-pile-incoming-{token}")
    previous = destination.with_name(f".snow-pile-previous-{token}")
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
    names = ("candidate", "before", "after", "before-after.png", "details.png", "v1-vs-v2.png")
    ensure_direct(PREVIEW, LEGACY, *(PREVIEW / name for name in names))
    PREVIEW.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="snow-pile-", dir=PREVIEW) as temporary:
        work = Path(temporary)
        candidate = work / "candidate"
        build_candidate(candidate)
        write_json(candidate / "checksums.json", checksums(candidate))
        validate(candidate, LEGACY)
        run("Legacy panel", HOST, "--panel", LEGACY, work / "before")
        run("Candidate panel", HOST, "--panel", candidate, work / "after")
        thumbnail(candidate, work / "after/front-1x.png")
        write_json(candidate / "checksums.json", checksums(candidate))
        validate(candidate, LEGACY)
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
    incoming = library / f".snow-pile-incoming-{token}"
    backup = PREVIEW / f".snow-pile-rollback-{token}"
    export_incoming = export.with_name(f".snow-pile-incoming-{token}")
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
