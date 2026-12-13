"""Author and stage the Airflow OD panel. Use --install after visual approval."""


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
LEGACY = LIBRARY / "EarthQuaker Devices Plumes (Preview)"
TARGET = LIBRARY / "Airflow OD"
PREVIEW = ROOT / "build/previews/airflow-od"
CANDIDATE = PREVIEW / "candidate"
EXPORT = ROOT / "release/Packs/Airflow-OD-0.1.1"
HOST = ROOT / "build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe"
FONT = Path("C:/Windows/Fonts/GOTHICB.TTF")
DLL = Path("runtime/windows-x64/PlumesDSP.dll")
DLL_SHA = "248975877cb67562beed71ce5ad823f7feaa7f964940e4c9494250474c733734"
PACK_ID, PACK_VERSION = "eqd-plumes-circuit", "0.1.1"
CONTROLS = (("gain", "Gain"), ("tone", "Tone"), ("aux1", "Level"), ("mode", "Mode"))
DIMENSIONS = [66, 121, 36]
W, H = 300.0, 300.0 * DIMENSIONS[1] / DIMENSIONS[0]
INK1, INK2 = "#dfb547", "#8da974"
REG_X, REG_Y = .42, -.28
SEED = 26128
KNOBS = {"aux1": (.220, .185, .270), "gain": (.780, .185, .270), "tone": (.500, .355, .275)}
MODE_SIZE = .165
# PedalStompboxUI rounds the width, then UITheme truncates the lever to 45%.
MODE_WIDTH = math.floor(MODE_SIZE*W + .5)
MODE_LEVER_WIDTH = MODE_WIDTH*45//100
MODE = [(W/2 + MODE_WIDTH//2 - MODE_LEVER_WIDTH/2)/W, .177]
MODE_HEIGHT = math.floor(MODE_WIDTH*.74 + .5)
MODE_Y = math.floor(MODE[1]*H + .5) - MODE_HEIGHT//2 + MODE_HEIGHT/2
LED = [.500, .625]
STOMP, STOMP_MM = [.500, .778], 14.2
BEZEL_X, BEZEL_Y = LED[0] * W, LED[1] * H
SHADOW_X, SHADOW_Y = .42, .91  # Matches the renderer's top-left light.
BEZEL_SHADOW_R = 11.3

DESCRIPTION = """Airflow OD — Independent DSP Model by Pedal Lab Factory

Modeled after / inspired by the circuit topology and sonic character of the EarthQuaker Devices Plumes.
This pack is an independent, non-official software implementation with original artwork and DSP code.
It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.

说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 EarthQuaker Devices Plumes，采用原创名称与面板设计，与原硬件厂商无任何官方关联或授权关系。

Offline ngspice calibration preview. The model uses four TL072 stages with
Level, Tone, Gain and three clipping modes: symmetrical LED, clean boost
and asymmetrical silicon. It uses 16x oversampling with estimated devices
compared to offline ngspice. Physical hardware measurements are pending.
"""

LICENSE = """Airflow OD
Copyright (c) 2026 Pedal Lab Factory

Independent circuit DSP implementation and original two-spot-color vector
screenprint artwork by Pedal Lab Factory.

EarthQuaker Devices Plumes identifies the hardware reference descriptively.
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


def airflow():
    # The leading edges collect below Tone. The long exit tapers fan out
    # toward the right shoulder, while the lower slipstream peels away.
    return [
        path(INK1, [
            ("M", (16, 228)), ("C", (70, 224), (92, 274), (142, 272)),
            ("C", (191, 271), (211, 205), (285, 181)),
            ("C", (222, 210), (202, 273), (161, 280)),
            ("C", (99, 292), (73, 235), (16, 228)), ("Z",),
        ]),
        path(INK2, [
            ("M", (19, 237)), ("C", (73, 238), (96, 287), (145, 285)),
            ("C", (200, 283), (226, 215), (282, 199)),
            ("C", (227, 219), (202, 286), (145, 288)),
            ("C", (95, 290), (70, 240), (19, 237)), ("Z",),
        ]),
        path(INK1, [
            ("M", (22, 245)), ("C", (65, 247), (97, 296), (148, 293)),
            ("C", (207, 290), (236, 231), (284, 218)),
            ("C", (243, 235), (216, 292), (162, 303)),
            ("C", (103, 314), (72, 257), (22, 245)), ("Z",),
        ]),
        path(INK1, [
            ("M", (19, 254)), ("C", (67, 263), (103, 311), (151, 308)),
            ("C", (218, 304), (249, 248), (281, 236)),
            ("C", (251, 251), (220, 307), (151, 310)),
            ("C", (101, 313), (65, 265), (19, 254)), ("Z",),
        ]),
        path(INK2, [
            ("M", (25, 265)), ("C", (73, 282), (100, 317), (145, 314)),
            ("C", (214, 310), (249, 266), (284, 254)),
            ("C", (250, 269), (216, 314), (145, 317)),
            ("C", (97, 319), (71, 284), (25, 265)), ("Z",),
        ]),
        path(INK2, [
            ("M", (48, 288)), ("C", (85, 309), (110, 325), (148, 323)),
            ("C", (185, 321), (220, 306), (245, 287)),
            ("C", (223, 309), (182, 324), (148, 326)),
            ("C", (110, 328), (81, 310), (48, 288)), ("Z",),
        ]),
        path(INK2, [
            ("M", (25, 215)), ("C", (40, 214), (52, 219), (61, 224)),
            ("C", (48, 220), (36, 217), (25, 215)), ("Z",),
        ]),
        path(INK1, [
            ("M", (246, 187)), ("C", (258, 174), (269, 168), (281, 165)),
            ("C", (268, 170), (257, 178), (246, 187)), ("Z",),
        ]),
        path(INK2, [
            ("M", (243, 299)), ("C", (257, 286), (270, 280), (281, 277)),
            ("C", (268, 282), (256, 290), (243, 299)), ("Z",),
        ]),
    ]


def layout():
    hardware = [dict(id=control, label=label, position=MODE, size=MODE_SIZE, style="toggle3")
                for control, label in CONTROLS if control == "mode"]
    for control, label in CONTROLS[:-1]:
        x, y, size = KNOBS[control]
        hardware.append(dict(id=control, label=label, position=[x, y], size=size, style="default"))

    with TTFont(FONT) as font:
        em = font["head"].unitsPerEm
    texts = []

    def lettering(text, x, y, width, cap_height, ink=INK1, tracking=.14):
        x, y = spot_point(x, y, ink)
        texts.append(dict(text=text, font="gothic", box=[x-width/2, y-cap_height/2, width, cap_height],
                          fill=ink, tracking=tracking*em))

    lettering("LEVEL", 66, 38, 64, 10.5)
    lettering("GAIN", 234, 38, 64, 10.5)
    lettering("MODE", 150, 58, 48, 9)
    lettering("TONE", 150, 256, 59, 10.5)
    shapes = airflow()
    for number, offset in enumerate((-12, 0, 12), start=1):
        y = MODE_Y + offset
        lettering(str(number), 174, y, 10, 9)
        shapes.append(path(INK1, [("M", (161, y-.55)), ("L", (164.5, y-.55)),
                                 ("L", (164.5, y+.55)), ("L", (161, y+.55)), ("Z",)]))

    for x, y, size in KNOBS.values():
        cx, cy = x*W, y*H
        radius = size*W*1.4*.36 + 6
        for angle in (150, 270, 30):
            radians = math.radians(angle)
            dx, dy = math.cos(radians), math.sin(radians)
            points = [(cx+dx*r-dy*edge, cy+dy*r+dx*edge)
                      for r, edge in ((radius, -.7), (radius+5, -.7),
                                      (radius+5, .7), (radius, .7))]
            shapes.append(path(INK2, [("M", points[0]), *[("L", p) for p in points[1:]], ("Z",)]))

    lettering("AIRFLOW", 122.25, 487, 172, 23, tracking=.18)
    lettering("OD", 243.75, 487, 55, 23, ink=INK2, tracking=.18)
    lettering("OVERDRIVE", 150, 512, 112, 9, ink=INK2, tracking=.29)
    return hardware, texts, shapes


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
    paths = list(ET.parse(svg).getroot())
    if {shape.get("fill") for shape in paths} != {INK1, INK2} or any(
            shape.tag.rsplit("}", 1)[-1] != "path" for shape in paths):
        raise ValueError("Silkscreen must contain only the two flat inks and vector paths")

    footprints = {control: (x*W, y*H, size*W*1.4*.36+12)
                  for control, (x, y, size) in KNOBS.items()}
    footprints["mode"] = (W/2, MODE_Y, MODE_LEVER_WIDTH*.32+6)
    footprints["stomp"] = (STOMP[0]*W, STOMP[1]*H, STOMP_MM/DIMENSIONS[0]*W/2+12)
    footprints["LED"] = (BEZEL_X+SHADOW_X, BEZEL_Y+SHADOW_Y, BEZEL_SHADOW_R)
    ink_bounds = []
    for item, glyph in zip(texts, paths[-len(texts):]):
        pen = BoundsPen(None)
        matrix = tuple(map(float, glyph.attrib["transform"].removeprefix("matrix(").removesuffix(")").split()))
        parse_path(glyph.attrib["d"], TransformPen(pen, matrix))
        left, top, right, bottom = pen.bounds
        if bottom-top < 8.5:
            raise ValueError(f"Printed cap height too small for {item['text']}: {bottom-top:.2f} u")
        for x, y, radius in footprints.values():
            if math.hypot(max(left-x, x-right, 0), max(top-y, y-bottom, 0)) < radius+1:
                raise ValueError(f"Insufficient hardware clearance for {item['text']}")
        for ox0, oy0, ox1, oy1 in ink_bounds:
            if max(left, ox0) < min(right, ox1) and max(top, oy0) < min(bottom, oy1):
                raise ValueError(f"Printed text overlaps {item['text']}")
        ink_bounds.append(pen.bounds)
    print("PASS two flat inks, outlined type, 8.5+ unit caps and hardware clearance", flush=True)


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


def build_candidate(candidate, work):
    hardware, texts, shapes = layout()
    (candidate / "visual").mkdir(parents=True)
    (candidate / DLL).parent.mkdir(parents=True)
    recipes = {
        "artwork": dict(canvas=[W, H], shapes=shapes, texts=texts),
        "bezel": bezel(),
    }
    for name, recipe in recipes.items():
        recipe_file = work / f"{name}.json"
        write_json(recipe_file, recipe)
        run("Outlined SVG", sys.executable, ROOT / "tools/make_panel_artwork.py", recipe_file,
            "--font", f"gothic={FONT}", "--output", candidate / "visual" / f"{name}.svg")
    verify_layout(candidate / "visual/artwork.svg", texts)
    visual = dict(version=1, fidelity="prototype", dimensions_mm=DIMENSIONS, bevel_mm=2.8,
                  outline=cast_outline(), hardware=hardware, artwork="visual/artwork.svg",
                  hardware_artwork="visual/bezel.svg", stomp=STOMP, stomp_diameter_mm=STOMP_MM,
                  led=LED, render=dict(edge="cast", finish="powder", labels="artwork",
                                      body_top="#485e39", body_bottom="#36492a", silk=INK1,
                                      knob_style="scalloped", knob_skirt="#1a1d1b", knob_cap="#d2d4ce",
                                      pointer="#f3f1e8", led_color="#ffcf5c", footswitch_style="chrome",
                                      footswitch_size=.215, grain=.105, seed=SEED))
    write_json(candidate / "visual/visual.json", visual)
    (candidate / "pack.json").write_bytes(metadata(LEGACY))
    shutil.copyfile(LEGACY / DLL, candidate / DLL)
    (candidate / "Description.txt").write_text(DESCRIPTION, encoding="utf-8")
    (candidate / "LICENSE").write_text(LICENSE, encoding="utf-8")
    # HostCheck loads the pack with a temporary thumbnail on its first pass.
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
    before = front(work / "before/front-2x.png")
    snapshot = work / "panel/front-2x.png"
    after = front(snapshot)
    font = ImageFont.truetype(str(FONT), 22)
    ink = (248, 242, 230)
    compare_panels((("EarthQuaker Devices Plumes", before), ("Airflow OD", after)),
                   work / "before-after.png", font, ink)

    with Image.open(snapshot) as image:
        face = image.convert("RGBA")
    board = workbench(face.size)
    board.alpha_composite(face)
    board.save(work / "board-2x.png")

    # Map the authoring units to the production renderer's native 2x pixels.
    width, height = face.width/2, face.height/2
    scale = min((width-32)/DIMENSIONS[0], (height-64)/DIMENSIONS[1])
    unit = scale*DIMENSIONS[0]/W
    origin_x = (width-unit*W)/2
    origin_y = (height-unit*H-18)/2
    crops = (("Level, Mode and Gain", (-8, 17, 308, 150)),
             ("Tone, airflow and LED bezel", (-8, 147, 308, 371)),
             ("Footswitch and wordmark", (-8, 377, 308, 552)))
    tiles = []
    for label, (x0, y0, x1, y1) in crops:
        coords = (origin_x+unit*x0, origin_y+unit*y0, origin_x+unit*x1, origin_y+unit*y1)
        tiles.append((label, face.crop(tuple(round(2*v) for v in coords))))
    compare_panels(tiles, work / "details.png", font, ink)


def ensure_direct(*paths):
    for path in paths:
        if path.resolve() != path:
            raise ValueError(f"Unexpected resolved path: {path}")


def publish_preview(source, destination):
    token = uuid4().hex
    incoming = destination.with_name(f".airflow-incoming-{token}")
    previous = destination.with_name(f".airflow-previous-{token}")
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
    names = ("candidate", "before", "panel", "before-after.png", "details.png", "board-2x.png")
    ensure_direct(PREVIEW, LEGACY, *(PREVIEW / name for name in names))
    PREVIEW.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="airflow-", dir=PREVIEW) as temporary:
        work = Path(temporary)
        candidate = work / "candidate"
        build_candidate(candidate, work)
        write_json(candidate / "checksums.json", checksums(candidate))
        validate(candidate, LEGACY)
        run("Legacy panel", HOST, "--panel", LEGACY, work / "before")
        run("Candidate panel", HOST, "--panel", candidate, work / "panel")
        thumbnail(candidate, work / "panel/front-2x.png")
        write_json(candidate / "checksums.json", checksums(candidate))
        validate(candidate, LEGACY)
        compose(work)
        for name in names:
            publish_preview(work / name, PREVIEW / name)
    validate(CANDIDATE, LEGACY)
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
    incoming = library / f".airflow-incoming-{token}"
    backup = PREVIEW / f".airflow-rollback-{token}"
    export_incoming = export.with_name(f".airflow-incoming-{token}")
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
                run("Installed panel", HOST, "--panel", target, PREVIEW / "panel-installed")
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
