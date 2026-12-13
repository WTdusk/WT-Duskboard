"""Stage the Singularity Reverb panel. Use --install only after review."""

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
LEGACY = LIBRARY / "Eventide Blackhole [DSP Model]"
TARGET = LIBRARY / "Singularity Reverb"
PREVIEW = ROOT / "build/previews/singularity-reverb"
CANDIDATE = PREVIEW / "candidate"
EXPORT = ROOT / "release/Packs/Singularity-Reverb-0.1.2"
HOST = ROOT / "build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe"
FONTS = {"brand": Path("C:/Windows/Fonts/GOTHICB.TTF"),
         "subtitle": Path("C:/Windows/Fonts/GOTHIC.TTF"),
         "label": Path("C:/Windows/Fonts/arialbd.ttf")}
DLL = Path("runtime/windows-x64/BlackholeDSP.dll")
DLL_SHA = "feb0db63cb2de90c7ad707be3378da46728e966f32d443be41859401203f499d"
CONTROLS = (("mix", "Mix"), ("gain", "Gravity"), ("aux1", "Feedback"),
            ("aux2", "Size"), ("tone", "Lo"), ("param1", "Hi"),
            ("sw1", "Freeze"), ("param2", "Mod Depth"))
BIPOLAR = {"gain", "tone", "param1"}
DIMENSIONS = [114, 122, 40]
W, H = 300.0, 300.0 * DIMENSIONS[1] / DIMENSIONS[0]
INK1, INK2 = "#b9def4", "#748ee8"
REG_X, REG_Y = .42, -.28
ART_DIRECTION_SEED = 51927
# The 69-unit scalloped slider bounds produced a one-pixel repaint mismatch in
# the stock host check. This size uses 68-unit bounds with the same knob centers.
KNOB_SIZE, STOMP_MM, FREEZE_SIZE, LED_SIZE = .164, 14.0, .123, .036
KNOB_RADIUS = int(KNOB_SIZE * W * 1.4) * .36  # Host's truncated bounds and grip ratio.
PIP_GAP, PIP_LENGTH, PIP_STROKE = 3.0, 3.2, 1.05
STOMP, FREEZE = [.20, .845], [.80, .845]
BYPASS_LED, FREEZE_LED = [.20, .725], [.80, .725]
HORIZON = (150., 212.)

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


def point_at(center, angle, radius):
    return center[0] + radius * math.cos(angle), center[1] + radius * math.sin(angle)


def smooth_segments(points):
    """Interpolate a sampled analytic curve with Catmull–Rom cubic Béziers."""
    def at(index):
        return points[max(0, min(index, len(points)-1))]

    segments = [("M", points[0])]
    for i in range(len(points)-1):
        a, b, c, d = (at(j) for j in range(i-1, i+3))
        first = tuple(b[k] + (c[k]-a[k])/6 for k in range(2))
        second = tuple(c[k] - (d[k]-b[k])/6 for k in range(2))
        segments.append(("C", first, second, c))
    return segments


def lensing():
    cx, cy = HORIZON
    tilt = math.radians(-14)
    cos_tilt, sin_tilt = math.cos(tilt), math.sin(tilt)
    shapes, bounds = [], []

    def on_panel(x, y):
        return cx + x*cos_tilt - y*sin_tilt, cy + x*sin_tilt + y*cos_tilt

    def add(ink, segments, stroke=None):
        shapes.append(path(ink, segments, stroke))
        half = (stroke or 0)/2
        # Control hulls conservatively bound the printed cubic paths.
        for _, *coords in segments:
            for point in coords:
                x, y = spot_point(*point, ink)
                bounds.extend(((x-half, y-half), (x+half, y+half)))

    def ellipse_arc(major, minor, start, end):
        start, end = math.radians(start), math.radians(end)
        count = math.ceil((end-start)/(math.pi/4))
        step = (end-start)/count
        handle = 4/3 * math.tan(step/4)
        segments = [("M", on_panel(major*math.cos(start), minor*math.sin(start)))]
        for index in range(count):
            left, right = start+step*index, start+step*(index+1)
            x0, y0 = major*math.cos(left), minor*math.sin(left)
            x1, y1 = major*math.cos(right), minor*math.sin(right)
            segments.append(("C", on_panel(x0-handle*major*math.sin(left), y0+handle*minor*math.cos(left)),
                                  on_panel(x1+handle*major*math.sin(right), y1-handle*minor*math.cos(right)),
                                  on_panel(x1, y1)))
        return segments

    # Draw the upper lensing arcs and underside before the foreground disc.
    # Ends stop in the narrow gaps above and below the equatorial belt.
    for radius, start, end, stroke in ((24, 201, 339, 1.05), (19.5, 203, 337, .95),
                                      (17.5, 40, 140, .95)):
        add(INK2, ellipse_arc(radius, radius, start, end), stroke)
    add(INK1, ellipse_arc(15.2, 15.2, 48, 132), .8)

    # Upper photon rim. Vary the outer radius so the unprinted void stays round,
    # and cut both ends just before the foreground flare meets the silhouette.
    upper_points, inner_points = [], []
    for index in range(29):
        progress = index/28
        angle = math.radians(169 + 202*progress)
        thickness = .8 + 1.2*(1 + math.cos(math.pi*progress))/2
        for points, radius in ((upper_points, 14.5+thickness), (inner_points, 14.5)):
            points.append(on_panel(radius*math.cos(angle), radius*math.sin(angle)))
    add(INK1, smooth_segments(upper_points) + [("L", inner_points[-1])]
        + smooth_segments(inner_points[::-1])[1:] + [("Z",)])

    # One continuous curve for each band: rear shoulder, rounded tip, front
    # half, rounded tip, rear shoulder. Omit the rear center behind the halos.
    for major, minor, stroke in ((62, 9.5, 1.2), (52, 7.8, 1.1), (42, 6.2, 1.0)):
        rear_cut_radius = 25.1
        shoulder_cos = math.sqrt((rear_cut_radius**2-minor**2)/(major**2-minor**2))
        shoulder = math.degrees(math.acos(shoulder_cos))
        add(INK2, ellipse_arc(major, minor, -shoulder, 180+shoulder), stroke)

    # The bright belt sits on the near face of the disc, just above its blue
    # lanes. Taper the tips and widen the approaching (left) half of the flare.
    top_edge, bottom_edge = [], []
    for index in range(29):
        progress = index/28
        angle = math.radians(30 + 120*progress)
        x, y = 46*math.cos(angle), 6.5*math.sin(angle) - 2.05
        width = .18 + (1.06 + .55*progress)*math.sin(math.pi*progress)**.65
        top_edge.append(on_panel(x, y-width/2))
        bottom_edge.append(on_panel(x, y+width/2))
    add(INK1, smooth_segments(top_edge) + [("L", bottom_edge[-1])]
        + smooth_segments(bottom_edge[::-1])[1:] + [("Z",)])

    for x, y, radius in ((86.6, 217.4, .85), (97.7, 191.7, .75),
                         (212.8, 224.0, 1.05), (204.6, 232.8, .72)):
        shapes.append(dict(tag="circle", fill=INK1, cx=x, cy=y, r=radius))
        bounds.extend(((x-radius, y-radius), (x+radius, y+radius)))
    return shapes, (min(x for x, _ in bounds), min(y for _, y in bounds),
                    max(x for x, _ in bounds), max(y for _, y in bounds))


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

    for index, (control, label) in enumerate(CONTROLS[:6]):
        nx, ny = (.20, .50, .80)[index % 3], (.175, .420)[index//3]
        hardware.append(dict(id=control, label=label, position=[nx, ny], size=KNOB_SIZE))
        x, y = nx*W, ny*H
        lettering(label.upper(), x, y+34.2, 68, 6.2)
        if control in BIPOLAR:
            minus_x, minus_y = point_at((x, y), math.radians(135), 31.5)
            plus_x, plus_y = point_at((x, y), math.radians(45), 31.5)
            for mark_x, mark_y in ((minus_x, minus_y), (plus_x, plus_y)):
                shapes.append(path(INK1, [("M", (mark_x-1.75, mark_y)),
                                          ("L", (mark_x+1.75, mark_y))], 1.05))
            shapes.append(path(INK1, [("M", (plus_x, plus_y-1.75)),
                                      ("L", (plus_x, plus_y+1.75))], 1.05))
            pip_base = y - KNOB_RADIUS - PIP_GAP
            shapes.append(path(INK2, [("M", (x, pip_base-PIP_LENGTH)), ("L", (x, pip_base))], PIP_STROKE))
    hardware.append(dict(id="sw1", label="Freeze", position=FREEZE, size=FREEZE_SIZE, style="footswitch"))
    for nx, label in ((STOMP[0], "BYPASS"), (FREEZE[0], "FREEZE")):
        lettering(label, nx*W, .935*H, 62, 6.4)
    lettering("SINGULARITY", W/2, 266, 122, 11.5, font="brand", tracking=.235)
    lettering("REVERB", W/2, 284, 54, 6.2, font="subtitle", ink=INK2, tracking=.38)
    motif, motif_bounds = lensing()
    return hardware, texts, shapes + motif, motif_bounds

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
    for nx, ny in (BYPASS_LED, FREEZE_LED):
        x, y = nx*W, ny*H
        shapes += [ring("bezel-shadow", (x+.42, y+.91, 9.8), (x, y, 5.15)),
                   ring("bezel-metal", (x, y, 7.85), (x, y, 6.25)),
                   ring("bezel-recess", (x, y, 6.35), (x, y, 5.2))]
    return dict(canvas=[W, H], gradients=gradients, shapes=shapes)


DESCRIPTION = """Singularity Reverb — Independent DSP Model by Pedal Lab Factory

Modeled after / inspired by the circuit topology and sonic character of the Eventide Blackhole.
This pack is an independent, non-official software implementation with original artwork and DSP code.
It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.

说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 Eventide Blackhole，采用原创名称与面板设计，与原硬件厂商无任何官方关联或授权关系。

Stereo modulated feedback-delay-network reverb with a 12-stage diffuser, bidirectional
Gravity (forward decay / reverse swell), Lo/Hi shelving EQ, latching Freeze and bypass
trails. Mod Depth is host-automatable. Supports sample rates from 8 to 768 kHz.
Core FDN topology adapted from Faust reverbs.lib greyhole (MIT License, Julian Parker
& Till Bovermann). Independent C++17 implementation credited to Pedal Lab Factory.
See LICENSE for the original notices and MIT terms.
"""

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
    if (manifest["id"], native["module"]) != ("eventide-blackhole-dsp", DLL.as_posix()):
        raise ValueError("Unexpected legacy pack or module")
    if tuple((c["id"], c["name"]) for c in native["controls"]) != CONTROLS:
        raise ValueError("Unexpected legacy controls")
    manifest.pop("native")
    manifest.update(schema_version=1, pack_version="0.1.2", name=TARGET.name,
                    manufacturer="Pedal Lab Factory", effect_types=["Reverb"], asset_rights={
        "engine": "DSP adapted from Faust reverbs.lib greyhole (MIT License, Julian Parker & Till Bovermann); "
                  "independent C++17 implementation with bidirectional Gravity, Lo/Hi EQ, and Freeze by Pedal Lab Factory.",
        "panel": "Original Pedal Lab Factory top-down cast-enclosure vector artwork "
                 "(Gravitational Lensing Observatory, 2-spot-ink screenprint).",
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
    if (candidate / "LICENSE").read_bytes() != (legacy / "LICENSE").read_bytes():
        raise ValueError("Candidate license differs from legacy")
    if checksums(candidate) != json.loads((candidate / "checksums.json").read_bytes()):
        raise ValueError("Candidate checksum manifest is stale")
    print(f"PASS byte-identical native contract and LICENSE, DLL SHA-256 {DLL_SHA}", flush=True)


def verify_layout(texts, motif):
    left, top, right, bottom = motif
    row2_bottom = max(b[1]+b[3] for b in (item["box"] for item in texts[3:6]))
    logo_x, logo_y, logo_w, _ = texts[-2]["box"]
    first_row_label_bottom = max(b[1]+b[3] for b in (item["box"] for item in texts[:3]))
    second_row_pip_top = .420*H - KNOB_RADIUS - PIP_GAP - PIP_LENGTH + REG_Y - PIP_STROKE/2
    led_extent = 9.8 + .42  # Bezel shadow's largest horizontal reach.
    stomp_radius = max(STOMP_MM/DIMENSIONS[0], FREEZE_SIZE) * W/2
    clearances = {
        "row2_labels_to_motif": top-row2_bottom,
        "motif_to_nearest_bezel": min(left-BYPASS_LED[0]*W, FREEZE_LED[0]*W-right)-led_extent,
        "motif_to_wordmark": logo_y-bottom,
        "wordmark_to_nearest_footswitch": min(logo_x-STOMP[0]*W, FREEZE[0]*W-logo_x-logo_w)-stomp_radius,
        "knob_to_label": 34.2-6.2/2-KNOB_RADIUS,
        "footswitch_to_label": (.935-.845)*H-6.4/2-stomp_radius,
        "row1_labels_to_row2_pips": second_row_pip_top-first_row_label_bottom,
        "knob_to_bipolar_zero_tick": PIP_GAP-REG_Y-PIP_STROKE/2,
        "knob_to_bipolar_plus_minus": 31.5-1.75-1.05/2-KNOB_RADIUS,
    }
    if not (85 <= left < right <= 215 and 180 <= top < bottom <= 248):
        raise ValueError(f"Motif outside specified footprint: {motif}")
    if min(clearances.values()) <= 0:
        raise ValueError(f"Panel artwork overlaps hardware or neighboring artwork: {clearances}")
    print(f"Motif bounds (panel units): {tuple(round(n, 2) for n in motif)}", flush=True)
    for name, clearance in clearances.items():
        print(f"Clearance {name}: >= {clearance:.2f} u", flush=True)


def build_candidate(candidate):
    hardware, texts, shapes, motif = layout()
    verify_layout(texts, motif)
    panel, bezel = DEV / "panel.json", DEV / "bezel.json"
    write_json(panel, dict(canvas=[W, H], shapes=shapes, texts=texts))
    write_json(bezel, bezels())
    (candidate / "visual").mkdir(parents=True)
    (candidate / DLL).parent.mkdir(parents=True)
    font_args = [arg for name, file in FONTS.items() for arg in ("--font", f"{name}={file}")]
    for recipe, svg in ((panel, "artwork.svg"), (bezel, "bezel.svg")):
        run("Outlined SVG", sys.executable, ROOT / "tools/make_panel_artwork.py", recipe,
            *font_args, "--output", candidate / "visual" / svg)
    visual = dict(version=1, fidelity="prototype", dimensions_mm=DIMENSIONS, bevel_mm=2.8,
                  outline=cast_outline(), hardware=hardware, artwork="visual/artwork.svg",
                  hardware_artwork="visual/bezel.svg", stomp=STOMP, stomp_diameter_mm=STOMP_MM,
                  led=None, leds=[dict(position=BYPASS_LED, color="#f04858", size=LED_SIZE, bind="enabled"),
                                  dict(position=FREEZE_LED, color="#54d2ff", size=LED_SIZE, bind="sw1")],
                  render=dict(finish="powder", edge="cast", labels="artwork", knob_style="scalloped",
                              footswitch_style="chrome", footswitch_size=FREEZE_SIZE, body_top="#1c2029",
                              body_bottom="#13161e", silk=INK1, knob_cap="#1a1f2b", knob_skirt="#0e1118",
                              pointer="#d8eefc", led_color="#f04858", grain=.14, seed=ART_DIRECTION_SEED))
    write_json(candidate / "visual/visual.json", visual)
    (candidate / "pack.json").write_bytes(metadata(LEGACY))
    shutil.copyfile(LEGACY / DLL, candidate / DLL)
    (candidate / "Description.txt").write_text(DESCRIPTION, encoding="utf-8")
    shutil.copyfile(LEGACY / "LICENSE", candidate / "LICENSE")
    # HostCheck loads the pack normally. Seed the required image before rendering its replacement.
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
    before = front(work / "before/front-1x.png")
    after = front(work / "after/front-1x.png")
    font = ImageFont.truetype(str(FONTS["brand"]), 23)
    ink = (233, 234, 232)
    pad, header = 32, 60
    column = max(before.width, after.width)+2*pad
    comparison = workbench((column*2, header+max(before.height, after.height)+pad))
    draw = ImageDraw.Draw(comparison)
    for index, (label, photo) in enumerate((("Eventide Blackhole", before), ("Singularity Reverb", after))):
        center = index*column+column//2
        draw.text((center, header//2), label, anchor="mm", font=font, fill=ink)
        comparison.alpha_composite(photo, (center-photo.width//2, header))
    comparison.save(work / "before-after.png")

    # Use the host's native 2x snapshot, in the same plan-view coordinates as the panel.
    with Image.open(work / "after/front-2x.png") as image:
        face = image.convert("RGBA")
    width, height = face.width/2, face.height/2
    scale = min((width-32)/DIMENSIONS[0], (height-64)/DIMENSIONS[1])
    unit = scale*DIMENSIONS[0]/W
    origin_x = (width-unit*W)/2
    origin_y = (height-unit*H-18)/2
    crops = (("Knobs and bipolar marks", (24, 15, 276, 177)),
             ("Gravitational lensing", (80, 176, 220, 251)),
             ("Bypass, Freeze and wordmark", (23, 217, 277, 311)))
    tiles = []
    for label, (x0, y0, x1, y1) in crops:
        coords = (origin_x+unit*x0, origin_y+unit*y0, origin_x+unit*x1, origin_y+unit*y1)
        tiles.append((label, face.crop(tuple(round(2*v) for v in coords))))
    width = max(tiles[0][1].width+2*pad, tiles[1][1].width+tiles[2][1].width+3*pad)
    height = 2*header+tiles[0][1].height+max(tiles[1][1].height, tiles[2][1].height)+2*pad
    details = workbench((width, height))
    draw = ImageDraw.Draw(details)
    bottom_y = header+tiles[0][1].height+pad
    bottom_left = (width-tiles[1][1].width-tiles[2][1].width-pad)//2
    for (label, photo), (left, top) in zip(tiles, (((width-tiles[0][1].width)//2, 0),
                                                  (bottom_left, bottom_y),
                                                  (bottom_left+tiles[1][1].width+pad, bottom_y))):
        draw.text((left+photo.width//2, top+header//2), label, anchor="mm", font=font, fill=ink)
        details.alpha_composite(photo, (left, top+header))
    details.save(work / "details.png")


def ensure_direct(*paths):
    for path in paths:
        if path.resolve() != path:
            raise ValueError(f"Unexpected resolved path: {path}")


def publish_preview(source, destination):
    token = uuid4().hex
    incoming = destination.with_name(f".singularity-incoming-{token}")
    previous = destination.with_name(f".singularity-previous-{token}")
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
    names = ("candidate", "before", "after", "before-after.png", "details.png")
    ensure_direct(PREVIEW, LEGACY, *(PREVIEW / name for name in names))
    PREVIEW.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="singularity-", dir=PREVIEW) as temporary:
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
    run("Pack unit tests", sys.executable, "-m", "unittest", "discover", "-s",
        ROOT / "tools", "-p", "test_pack_tool.py")
    token = uuid4().hex
    incoming = library / f".singularity-incoming-{token}"
    backup = PREVIEW / f".singularity-rollback-{token}"
    export_incoming = export.with_name(f".singularity-incoming-{token}")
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
    ensure_direct(backup)
    shutil.rmtree(backup)
    print(f"Installed {target}\nExported {export}", flush=True)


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
