"""Generate and render the Orbit-87 Delay candidate. Install only after review."""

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

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

DEV = Path(__file__).resolve().parent
ROOT = DEV.parents[1]
LIBRARY = ROOT / "Pedal Pack"
LEGACY = LIBRARY / "Orbit-87 Delay" if (LIBRARY / "Orbit-87 Delay").exists() else LIBRARY / "Walrus Audio ARP-87 [DSP Model]"
TARGET = LIBRARY / "Orbit-87 Delay"
PREVIEW = ROOT / "build/previews/orbit-87-delay"
CANDIDATE = PREVIEW / "candidate"
EXPORT = ROOT / "release/Packs/Orbit-87-Delay-0.1.3"
HOST = ROOT / "build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe"
FONTS = {"brand": Path("C:/Windows/Fonts/GOTHICB.TTF"),
         "label": Path("C:/Windows/Fonts/arialbd.ttf")}
DLL = Path("runtime/windows-x64/Arp87DSP.dll")
DLL_SHA = "9d18e0a2a782b5844c7b3ceae0f7a93f1441df046e21c9a7c98104aef28be284"
CONTROLS = (("mix", "Level"), ("tone", "Dampen"), ("gain", "Repeats"), ("aux1", "X"),
            ("param1", "Ratio"), ("mode", "Program"), ("param2", "Tap"), ("param3", "Tempo"))
DIMENSIONS = [72.0, 124.0, 38.0]
W, H = 300.0, 300.0 * DIMENSIONS[1] / DIMENSIONS[0]
INK1, INK2 = "#dde6ee", "#62b6d4"
REG_X, REG_Y = 0.45, -0.30
ART_DIRECTION_SEED = 87412
# Both the pack schema and the native host accept unsigned 16-bit texture seeds.
TEXTURE_SEED = ART_DIRECTION_SEED % (1 << 16)
STOMP, TAP = [0.26, 0.855], [0.74, 0.855]
BYPASS_LED, TAP_LED = [0.26, 0.725], [0.74, 0.725]
PLANET = (150.0, 297.0)
PLANET_R = 24.0
PRIMARY_ORBIT = (98.0, 21.5, -18.0)
TELEMETRY_ORBIT = (76.0, 18.0, 15.0)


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


def path(ink, segments, stroke=None):
    commands = []
    for command, *points in segments:
        coords = " ".join(f"{x:.4f} {y:.4f}" for x, y in
                          (spot_point(*point, ink) for point in points))
        commands.append(f"{command} {coords}" if points else command)
    shape = {"tag": "path", "d": " ".join(commands), "fill": ink if stroke is None else "none"}
    if stroke is not None:
        shape.update({"stroke": ink, "stroke-width": stroke, "stroke-linecap": "round"})
    return shape


def circle(ink, x, y, radius, stroke=None):
    x, y = spot_point(x, y, ink)
    shape = dict(tag="circle", cx=round(x, 4), cy=round(y, 4), r=radius,
                 fill=ink if stroke is None else "none")
    if stroke is not None:
        shape.update({"stroke": ink, "stroke-width": stroke})
    return shape


def polygon(ink, points):
    return path(ink, [("M", points[0]), *(("L", p) for p in points[1:]), ("Z",)])


def music_note(x, y, index, lettering):
    # Offset the smaller note body to center the complete symbol, including dot/3.
    u = x - (1.3 if index in (1, 3) else 0)
    head = dict(tag="ellipse", cx=u-2.0, cy=y+4.0, rx=3.0, ry=1.9, fill=INK1,
                transform=f"rotate(-24 {u-2:.4f} {y+4:.4f})")
    stem = dict(tag="rect", x=u-.25, y=y-6.3, width=1.25, height=10.4, fill=INK1)
    shapes = [head, stem]
    if index:
        shapes.append(path(INK1, [("M", (u+.65, y-6.3)),
                                  ("C", (u+1.4, y-4.2), (u+6.0, y-3.9), (u+4.1, y+.2)),
                                  ("C", (u+4.1, y-1.9), (u+2.7, y-2.4), (u+.65, y-3.35)),
                                  ("Z",)]))
    if index == 1:
        shapes.append(circle(INK1, u+5.3, y+3.4, 1.15))
    if index == 3:
        lettering("3", u+5.05, y+3.6, 4, 4.8, tracking=0)
    return shapes


def layout():
    em = {}
    for name, filename in FONTS.items():
        with TTFont(filename) as font:
            em[name] = font["head"].unitsPerEm
    hardware, texts, shapes = [], [], []

    def lettering(text, x, y, width, height, font="label", ink=INK1, tracking=.13):
        x, y = spot_point(x, y, ink)
        texts.append(dict(text=text, font=font, box=[x-width/2, y-height/2, width, height],
                          fill=ink, tracking=tracking*em[font]))

    for index in (0, 1, 2, 4, 3, 5):
        control, label = CONTROLS[index]
        column = {"mix": .20, "tone": .50, "gain": .80, "param1": .20, "aux1": .50, "mode": .80}
        x, y = column[control], .145 if index < 3 else .348
        item = dict(id=control, label=label, position=[x, y], size=15.6/72.0)
        lettering(label.upper(), x*W, 120.2 if index < 3 else 225.6, 80, 7.2)
        if control in ("param1", "mode"):
            boxes = []
            for choice, (dx, dy) in enumerate(((-39, 28), (-39, -28), (39, -28), (39, 28))):
                cx, cy = x*W+dx, y*H+dy
                boxes.append([(cx-8)/W, (cy-8)/H, 16/W, 16/H])
                if control == "param1":
                    shapes.extend(music_note(cx, cy, choice, lettering))
                else:
                    lettering("DALS"[choice], cx, cy, 12, 8.5, tracking=0)
            item.update(style="rotary", rotary_angles=[230, 490], choice_labels_printed=True, choice_labels=boxes)
        hardware.append(item)
    hardware.append(dict(id="param2", label="Tap", position=TAP, size=.1875,
                         style="footswitch", momentary=True))
    lettering("ORBIT-87", 150, 372.4, 104, 16, "brand", tracking=.08)
    lettering("DELAY", 150, 390, 104, 7.2, ink=INK2, tracking=.24)
    lettering("BYPASS", 78, 405, 80, 7.2)
    lettering("TAP", 222, 405, 80, 7.2)
    return hardware, texts, shapes


def orbit_point(angle, orbit):
    rx, ry, tilt = orbit
    theta, rotation = math.radians(angle), math.radians(tilt)
    u, v = rx*math.cos(theta), ry*math.sin(theta)
    return (PLANET[0]+u*math.cos(rotation)-v*math.sin(rotation),
            PLANET[1]+u*math.sin(rotation)+v*math.cos(rotation))


def ellipse_arc(orbit, start, end, ink, stroke):
    """Emit an exact rotated SVG ellipse arc between two parameter angles."""
    rx, ry, tilt = orbit
    x0, y0 = spot_point(*orbit_point(start, orbit), ink)
    x1, y1 = spot_point(*orbit_point(end, orbit), ink)
    large_arc = int(end-start > 180)
    return {"tag": "path", "fill": "none", "stroke": ink, "stroke-width": stroke,
            "stroke-linecap": "round",
            "d": f"M {x0:.7f} {y0:.7f} A {rx} {ry} {tilt} {large_arc} 1 {x1:.7f} {y1:.7f}"}


def visible_arcs(orbit, start, end, cutouts, ink, stroke):
    """Split the orbit at disc, crossing, and halo boundaries without SVG masks."""
    def visible(angle):
        point = spot_point(*orbit_point(angle, orbit), ink)
        return all(math.dist(point, center) >= radius for center, radius in cutouts)

    spans = []
    begin = start if visible(start) else None
    count = math.ceil((end-start)*4)
    previous = start
    for i in range(1, count+1):
        angle = start+(end-start)*i/count
        was_visible = visible(previous)
        if visible(angle) != was_visible:
            lo, hi = previous, angle
            for _ in range(16):
                mid = (lo+hi)/2
                if visible(mid) == was_visible:
                    lo = mid
                else:
                    hi = mid
            if begin is None:
                begin = (lo+hi)/2
            else:
                spans.append((begin, (lo+hi)/2))
                begin = None
        previous = angle
    if begin is not None and end > begin:
        spans.append((begin, end))
    return [ellipse_arc(orbit, a, b, ink, stroke) for a, b in spans]


def telemetry_crossings():
    """Locate the registered telemetry ellipse's intersections with the primary."""
    rx, ry, tilt = PRIMARY_ORBIT
    rotation = math.radians(tilt)

    def position(angle):
        return spot_point(*orbit_point(angle, TELEMETRY_ORBIT), INK2)

    def inside(angle):
        x, y = position(angle)
        dx, dy = x-PLANET[0], y-PLANET[1]
        u = dx*math.cos(rotation)+dy*math.sin(rotation)
        v = -dx*math.sin(rotation)+dy*math.cos(rotation)
        return (u/rx)**2+(v/ry)**2 < 1

    crossings = []
    for angle in range(360):
        starts_inside = inside(angle)
        if starts_inside == inside(angle+1):
            continue
        lo, hi = angle, angle+1
        for _ in range(20):
            mid = (lo+hi)/2
            if starts_inside == inside(mid):
                lo = mid
            else:
                hi = mid
        crossings.append(position((lo+hi)/2))
    return crossings


def ephemeris():
    lead = orbit_point(24, PRIMARY_ORBIT)
    echoes = [(orbit_point(angle, PRIMARY_ORBIT), radius)
              for angle, radius in ((40, 3.4), (51, 2.3), (60, 1.5))]
    front_cutouts = [(lead, 9.4), *((center, radius+1.4) for center, radius in echoes)]
    rim_clearance = PLANET_R+1.0+2.5  # Include the half-width of the planet's outline.
    telemetry_cutouts = [(PLANET, rim_clearance+.65),
                         *((crossing, 4.0) for crossing in telemetry_crossings())]
    # Bake 4.3 / 3.2 unit dashes as ellipse arcs for the host's SVG renderer.
    shapes = []
    theta = 0.0
    while theta < 359:
        origin = orbit_point(theta, TELEMETRY_ORBIT)
        velocity = math.dist(origin, orbit_point(theta+.01, TELEMETRY_ORBIT))/.01
        dash_end = min(theta+4.3/velocity, 359)
        shapes.extend(visible_arcs(TELEMETRY_ORBIT, theta, dash_end, telemetry_cutouts, INK2, 1.3))
        theta = dash_end+3.2/velocity
    shapes.extend(visible_arcs(PRIMARY_ORBIT, 180, 360, [(PLANET, rim_clearance+.85)], INK1, 1.7))
    # The lit crescent follows the planet's ring and leaves the lower face open.
    diagonal = PLANET_R/math.sqrt(2)
    right, top = PLANET[0]+diagonal, PLANET[1]-diagonal
    left, bottom = PLANET[0]-diagonal, PLANET[1]+diagonal
    shapes += [circle(INK1, *PLANET, PLANET_R, 2),
               dict(tag="path", fill=INK1,
                    d=f"M {right:.7f} {top:.7f} A {PLANET_R} {PLANET_R} 0 0 0 {left:.7f} {bottom:.7f} "
                      f"C 137.0 298.0 146.8 286.8 {right:.7f} {top:.7f} Z")]
    shapes.extend(visible_arcs(PRIMARY_ORBIT, 0, 180, front_cutouts, INK1, 1.7))
    for angle in (0, 180):
        x, y = orbit_point(angle, PRIMARY_ORBIT)
        rotation = math.radians(PRIMARY_ORBIT[2])
        dx, dy = 3.8*math.cos(rotation), 3.8*math.sin(rotation)
        shapes.append(path(INK1, [("M", (x-dx, y-dy)), ("L", (x+dx, y+dy))], 1.35))
    shapes += [circle(INK1, *lead, 8.2, 1), circle(INK1, *lead, 4.8)]
    # Compensate at these three positions so the cyan beads register on the white orbit.
    shapes.extend(circle(INK2, x-REG_X, y-REG_Y, radius) for (x, y), radius in echoes)
    stars = [(48, 277, 2.7, INK1), (72, 272, 1.15, INK2), (91, 250, 1.25, INK1),
             (125, 255, 2.4, INK2), (168, 247, 1.25, INK1), (202, 250, 2.8, INK1),
             (253, 294, 2.5, INK2), (240, 317, 1.10, INK1), (210, 342, 1.30, INK2),
             (169, 344, 2.6, INK1), (116, 346, 1.10, INK1), (66, 339, 2.4, INK2)]
    for x, y, radius, ink in stars:
        if radius < 2:
            shapes.append(circle(ink, x, y, radius))
        else:
            shapes.append(polygon(ink, [(x, y-radius), (x+radius*.33, y-radius*.28),
                                        (x+radius*.8, y), (x+radius*.33, y+radius*.28),
                                        (x, y+radius), (x-radius*.33, y+radius*.28),
                                        (x-radius*.8, y), (x-radius*.33, y-radius*.28)]))
    return shapes


def bezels():
    def ring(gradient, outer, inner):
        def subpath(x, y, radius, sweep):
            return (f"M {x-radius:.4f} {y:.4f} A {radius} {radius} 0 1 {sweep} {x+radius:.4f} {y:.4f} "
                    f"A {radius} {radius} 0 1 {sweep} {x-radius:.4f} {y:.4f} Z")
        return dict(tag="path", fill=f"url(#{gradient})", d=subpath(*outer, 1)+" "+subpath(*inner, 0))

    gradients = [
        dict(tag="radialGradient", id="bezel-shadow", stops=[(0, "#0c1118", .72),
             (.68, "#0c1118", .55), (1, "#0c1118", 0)]),
        dict(tag="radialGradient", id="bezel-metal", cx="31%", cy="23%", r="79%",
             stops=[(0, "#c8d2da", 1), (.35, "#818c97", 1), (.72, "#485460", 1), (1, "#202832", 1)]),
        dict(tag="radialGradient", id="bezel-recess", cx="62%", cy="78%", r="71%",
             stops=[(0, "#788692", 1), (.52, "#35424d", 1), (1, "#111820", 1)]),
    ]
    shapes = []
    for nx, ny in (BYPASS_LED, TAP_LED):
        x, y = nx*W, ny*H
        shapes += [ring("bezel-shadow", (x+1.3, y+2.8, 11.1), (x, y, 5.15)),
                   ring("bezel-metal", (x, y, 8.8), (x, y, 5.85)),
                   ring("bezel-recess", (x, y, 5.95), (x, y, 4.8))]
    return dict(canvas=[W, H], gradients=gradients, shapes=shapes)


DESCRIPTION = """Orbit-87 Delay — Independent DSP Model by Pedal Lab Factory

Modeled after / inspired by the circuit topology and sonic character of the Walrus Audio ARP-87.
This pack is an independent, non-official software implementation with original artwork and DSP code.
It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.

说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 Walrus Audio ARP-87，采用原创名称与面板设计，与原硬件厂商无任何官方关联或授权关系。

Stereo modulated delay with Digital, Analog, Lo-Fi, and Slap programs, four rhythmic
ratios, tap tempo, and bypass trails. Supported sample rates: 8–768 kHz.
Architecture references: Audiofab FV-1 SpinASM Modulated_Eight_Tap_Delay.spn and
bkshepherd DaisySeedProjects multi_delay_module.cpp (MIT). See LICENSE.
"""

LICENSE = """Orbit-87 Delay original panel artwork by Pedal Lab Factory.
Independent C++17 DSP implementation by WTdusk for use with Pedal Lab.
Walrus Audio and ARP-87 are reference names belonging to their respective owners.
Century Gothic Bold and Arial Bold are used from the local Windows installation.
Only outlined lettering is shipped. Font files and font software are not distributed.

Third-Party Notices

Audiofab FV-1 SpinASM Modulated_Eight_Tap_Delay.spn is a topology reference from
https://github.com/mstratman/fv1-programs. The SpinASM file is not distributed
in this pack, and the MIT terms below apply to the DaisySeedProjects reference.

bkshepherd DaisySeedProjects, multi_delay_module.cpp (MIT License).
https://github.com/bkshepherd/DaisySeedProjects
Copyright (c) 2023 Keith Shepherd

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""


def native_block(raw):
    # Preserve the legacy JSON object itself, including its whitespace and field order.
    key = b'"native": '
    start = raw.index(key)+len(key)
    tail = raw[start:].decode("utf-8")
    native, end = json.JSONDecoder().raw_decode(tail)
    return native, tail[:end].encode("utf-8")


def metadata():
    source = (LEGACY / "pack.json").read_bytes()
    manifest = json.loads(source)
    native, block = native_block(source)
    if (manifest["id"], native["module"]) != ("walrus-arp87-dsp", DLL.as_posix()):
        raise ValueError("Unexpected legacy pack or module")
    if tuple((c["id"], c["name"]) for c in native["controls"]) != CONTROLS:
        raise ValueError("Unexpected legacy control order")
    if tuple(native["controls"][-1][key] for key in ("min", "max", "default", "unit")) != (40, 240, 120, "BPM"):
        raise ValueError("Unexpected legacy tempo contract")
    manifest.pop("native")
    manifest.update(schema_version=1, pack_version="0.1.3", name=TARGET.name,
                    manufacturer="Pedal Lab Factory", effect_types=["Delay"], asset_rights={
        "engine": "Independent C++17 DSP implementation; stereo modulated multi-algorithm delay topology "
                  "informed by Audiofab FV-1 SpinASM Modulated_Eight_Tap_Delay.spn and bkshepherd "
                  "DaisySeedProjects multi_delay_module.cpp (MIT License).",
        "panel": "Original cast-enclosure Orbital Ephemeris screenprint vector panel by Pedal Lab Factory.",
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


def validate(candidate):
    run("Pack validation", sys.executable, ROOT / "tools/pack_tool.py", "validate", candidate)
    if (candidate / "pack.json").read_bytes() != metadata():
        raise ValueError("Candidate metadata differs from the expected native contract")
    if digest(candidate / DLL) != DLL_SHA or (candidate / DLL).read_bytes() != (LEGACY / DLL).read_bytes():
        raise ValueError("Candidate runtime differs from the pinned legacy DLL")
    if checksums(candidate) != json.loads((candidate / "checksums.json").read_bytes()):
        raise ValueError("Candidate checksum manifest is stale")
    print(f"PASS byte-identical native contract and DLL SHA-256 {DLL_SHA}", flush=True)


def build_candidate(candidate):
    hardware, texts, glyphs = layout()
    panel, bezel = DEV / "panel.json", DEV / "bezel.json"
    write_json(panel, dict(canvas=[W, H], shapes=glyphs+ephemeris(), texts=texts))
    write_json(bezel, bezels())
    (candidate / "visual").mkdir(parents=True)
    (candidate / DLL).parent.mkdir(parents=True)
    font_args = [arg for name, file in FONTS.items() for arg in ("--font", f"{name}={file}")]
    for recipe, svg in ((panel, "artwork.svg"), (bezel, "bezel.svg")):
        run("Outlined SVG", sys.executable, ROOT / "tools/make_panel_artwork.py", recipe,
            *font_args, "--output", candidate / "visual" / svg)
    visual = dict(version=1, fidelity="prototype", dimensions_mm=DIMENSIONS, bevel_mm=2.8,
                  outline=cast_outline(), hardware=hardware, artwork="visual/artwork.svg",
                  hardware_artwork="visual/bezel.svg", stomp=STOMP, stomp_diameter_mm=13.5,
                  led=BYPASS_LED, leds=[dict(position=BYPASS_LED, color="#66d8ff", bind="enabled"),
                                       dict(position=TAP_LED, color="#f2f7ff", bind="param2")],
                  render=dict(finish="powder", edge="cast", labels="artwork", knob_style="fluted",
                              footswitch_style="chrome", footswitch_size=.1875, body_top="#2e333a",
                              body_bottom="#21252b", silk=INK1, knob_cap="#1d2128", knob_skirt="#111418",
                              pointer="#e4edf5", led_color="#66d8ff", grain=.15, seed=TEXTURE_SEED))
    write_json(candidate / "visual/visual.json", visual)
    (candidate / "pack.json").write_bytes(metadata())
    shutil.copyfile(LEGACY / DLL, candidate / DLL)
    (candidate / "Description.txt").write_text(DESCRIPTION, encoding="utf-8")
    (candidate / "LICENSE").write_text(LICENSE, encoding="utf-8")
    # HostCheck loads the pack normally, so seed the required image until it renders the replacement.
    shutil.copyfile(LEGACY / "thumbnail.png", candidate / "thumbnail.png")


def front(path):
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
    return rgba.crop(rgba.getchannel("A").getbbox())


def thumbnail(candidate, snapshot):
    with Image.open(LEGACY / "thumbnail.png") as legacy:
        width, height = legacy.size
    face = front(snapshot)
    face.thumbnail((width, height), Image.Resampling.LANCZOS)
    tile = Image.new("RGBA", (width, height))
    tile.alpha_composite(face, ((width-face.width)//2, (height-face.height)//2))
    tile.save(candidate / "thumbnail.png")
    print(f"Thumbnail: {width} x {height}, alpha-cropped and fitted", flush=True)


def workbench(size):
    width, height = size
    rng = random.Random(ART_DIRECTION_SEED)
    noise = Image.frombytes("L", size, rng.randbytes(width*height))
    base = Image.new("RGBA", size)
    draw = ImageDraw.Draw(base)
    for y in range(height):
        shade = round(54-12*y/max(1, height-1)+1.7*math.sin(y*.084))
        draw.line((0, y, width, y), fill=(shade+4, shade+1, shade-4, 255))
    return Image.blend(base, noise.convert("RGBA"), .022)


def compose(work):
    before, after = (front(work / name / "front-2x.png") for name in ("before", "after"))
    font = ImageFont.truetype(str(FONTS["brand"]), 23)
    ink = (233, 234, 232)
    pad, header = 32, 72
    column = max(before.width, after.width)+2*pad
    comparison = workbench((column*2, header+max(before.height, after.height)+pad))
    draw = ImageDraw.Draw(comparison)
    for index, (label, photo) in enumerate((("Walrus Audio ARP-87", before), ("Orbit-87 Delay", after))):
        center = index*column+column//2
        draw.text((center, header//2), label, anchor="mm", font=font, fill=ink)
        comparison.alpha_composite(photo, (center-photo.width//2, header))
    comparison.save(work / "before-after.png")

    crops = (("Level / Ratio", (0, 0, .39, .464)), ("Repeats / Program", (.61, 0, 1, .464)),
             ("Orbital Ephemeris / LED bezels", (0, .455, 1, .737)),
             ("Bypass / Tap / Pedal Lab Factory", (0, .738, 1, 1)))
    tiles = []
    for label, (left, top, right, bottom) in crops:
        photo = after.crop((round(left*after.width), round(top*after.height),
                            round(right*after.width), round(bottom*after.height)))
        zoom = 1.7 if right-left < .5 else 1.25
        photo = photo.resize((round(photo.width*zoom), round(photo.height*zoom)), Image.Resampling.LANCZOS)
        tiles.append((label, photo))
    column = max(photo.width for _, photo in tiles)+2*pad
    row_heights = [header+max(photo.height for _, photo in tiles[i:i+2])+pad for i in (0, 2)]
    details = workbench((2*column, sum(row_heights)))
    draw = ImageDraw.Draw(details)
    for index, (label, photo) in enumerate(tiles):
        center = (index%2)*column+column//2
        top = row_heights[0] if index >= 2 else 0
        draw.text((center, top+header//2), label, anchor="mm", font=font, fill=ink)
        details.alpha_composite(photo, (center-photo.width//2, top+header))
    details.save(work / "details.png")


def ensure_direct(*paths):
    for path in paths:
        if path.resolve() != path:
            raise ValueError(f"Unexpected resolved path: {path}")


def stage():
    names = ("candidate", "before", "after", "before-after.png", "details.png")
    ensure_direct(PREVIEW, LEGACY, *(PREVIEW / name for name in names))
    PREVIEW.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="orbit-", dir=PREVIEW) as temporary:
        work = Path(temporary)
        candidate = work / "candidate"
        build_candidate(candidate)
        run("Legacy panel", HOST, "--panel", LEGACY, work / "before")
        run("Candidate panel", HOST, "--panel", candidate, work / "after")
        thumbnail(candidate, work / "after/front-1x.png")
        write_json(candidate / "checksums.json", checksums(candidate))
        validate(candidate)
        compose(work)
        for name in names:
            destination = PREVIEW / name
            previous = work / f"previous-{name}"
            if destination.exists():
                destination.rename(previous)
            try:
                (work / name).rename(destination)
            except OSError:
                if previous.exists():
                    previous.rename(destination)
                raise
    print(f"Staged {CANDIDATE}", flush=True)


def install():
    """Promote an existing reviewed candidate with Library ACL inheritance."""
    ensure_direct(PREVIEW, CANDIDATE, LIBRARY, LEGACY, TARGET, EXPORT)
    for destination in (TARGET, EXPORT):
        if destination.exists():
            raise FileExistsError(destination)
    validate(CANDIDATE)
    token = uuid4().hex
    incoming = LIBRARY / f".orbit-incoming-{token}"
    backup = LIBRARY / f".orbit-rollback-{token}"
    export_incoming = EXPORT.with_name(f".orbit-incoming-{token}")
    ensure_direct(incoming, backup, export_incoming)
    installed = exported = False
    try:
        shutil.copytree(CANDIDATE, incoming, copy_function=shutil.copyfile)
        shutil.copytree(CANDIDATE, export_incoming, copy_function=shutil.copyfile)
        validate(incoming)
        validate(export_incoming)
        LEGACY.rename(backup)
        incoming.rename(TARGET)
        installed = True
        export_incoming.rename(EXPORT)
        exported = True
    finally:
        if not exported:
            if installed:
                TARGET.rename(incoming)
            if backup.exists():
                backup.rename(LEGACY)
        for scratch in (incoming, export_incoming):
            if scratch.exists():
                ensure_direct(scratch)
                shutil.rmtree(scratch)
    ensure_direct(backup)
    shutil.rmtree(backup)
    print(f"Installed {TARGET}\nExported {EXPORT}", flush=True)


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
