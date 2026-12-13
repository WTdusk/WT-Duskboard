"""Stage the Corridor Compressor redesign, or install the reviewed candidate explicitly."""
import argparse
import hashlib
import json
from math import cos, pi, radians, sin
from pathlib import Path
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
LEGACY = LIBRARY / "EarthQuaker Devices The Warden (Circuit Model)"
TARGET = LIBRARY / "Corridor Compressor"
PREVIEW = ROOT / "build/previews/corridor-compressor"
CANDIDATE = PREVIEW / "candidate-pack"
HOST = ROOT / "build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe"
FONT = Path("C:/Windows/Fonts/GOTHICB.TTF")
DLL = Path("runtime/windows-x64/WardenDSP.dll")
DLL_SHA = "0f06848ac5e2705b09bfb968c9a9d05ada190b30abc9d848f50f1197c6f8ec5a"
PACK_ID = "eqd-the-warden-circuit"
PACK_VERSION = "0.1.2"
NAMES = ("Tone", "Attack", "Release", "Level", "Ratio", "Sustain")
CONTROLS = tuple((f"param{i}", name) for i, name in enumerate(NAMES, 1))
DIMENSIONS = [66, 120, 38]
W, H = 300.0, 300.0 * DIMENSIONS[1] / DIMENSIONS[0]
LED, STOMP = (0.5, 0.625), (0.5, 0.805)
VP = (W * LED[0], H * LED[1])
INK1, INK2 = "#0e2438", "#b8e6f8"
REG_X, REG_Y = 0.40, -0.25
SCALES = (1.00, 0.72, 0.50, 0.34, 0.22)
RX, RY, SPRING, FLOOR, BAND = 126.0, 72.0, 326.0, 456.0, 4.5


def outline():
    width, height = DIMENSIONS[:2]
    radius = 5.0
    corners = ((width-radius, radius, -90), (width-radius, height-radius, 0),
               (radius, height-radius, 90), (radius, radius, 180))
    return [[round((cx + radius*cos(radians(start + step*90/16)))/width, 9),
             round((cy + radius*sin(radians(start + step*90/16)))/height, 9)]
            for cx, cy, start in corners for step in range(17)]


def layout():
    # make_panel_artwork takes tracking in font units. The design uses fractions of an em.
    with TTFont(FONT) as font:
        em = font["head"].unitsPerEm

    def lettering(text, x, y, width, height, font="label", tracking=0.12):
        return dict(text=text, font=font, box=[x-width/2, y, width, height],
                    fill=INK1, tracking=tracking*em)

    hardware, texts = [], []
    for index, (control, name) in enumerate(CONTROLS):
        row, col = divmod(index, 3)
        x, y = (0.205, 0.500, 0.795)[col], (0.138, 0.342)[row]
        hardware.append(dict(id=control, label=name, position=[x, y], size=0.2197))
        texts.append(lettering(name.upper(), W*x, (122.0, 233.5)[row], 76, 8.5))
    texts.extend([lettering("CORRIDOR", W/2, 489.5, 252, 18.5, "brand", 0.22),
                  lettering("COMPRESSOR", W/2, 514.0, 220, 8.8)])
    return hardware, texts


def project(x, y, scale):
    return VP[0] + (x-VP[0])*scale, VP[1] + (y-VP[1])*scale


def path(fill, segments):
    # Registration is applied to coordinates so no SVG group or clip support is needed.
    dx, dy = (REG_X, REG_Y) if fill == INK2 else (0.0, 0.0)
    commands = []
    for command, *points in segments:
        coords = " ".join(f"{x+dx:.4f} {y+dy:.4f}" for x, y in points)
        commands.append(f"{command} {coords}" if points else command)
    return dict(tag="path", fill=fill, d=" ".join(commands))


def polygon(fill, points):
    return path(fill, [("M", points[0]), *(("L", point) for point in points[1:]), ("Z",)])


def arc(scale, inset=0, reverse=False):
    """Two cubic segments for the elliptical vault, from jamb to jamb."""
    rx, ry = RX-inset, RY-inset
    k = 0.5522847498
    x, y = VP[0], SPRING
    points = [(x-rx, y), (x-rx, y-k*ry), (x-k*rx, y-ry), (x, y-ry),
              (x+k*rx, y-ry), (x+rx, y-k*ry), (x+rx, y)]
    if reverse:
        points.reverse()
    return [project(*point, scale) for point in points]


def portal(scale, niche=False):
    inset = BAND if niche else 0
    outside = arc(scale, inset)
    left = project(VP[0]-RX+inset, FLOOR, scale)
    right = project(VP[0]+RX-inset, FLOOR, scale)
    segments = [("M", left), ("L", outside[0]), ("C", *outside[1:4]),
                ("C", *outside[4:]), ("L", right)]
    if not niche:
        # Trace back along the inner edge to close the band while leaving the passage open.
        inside = arc(scale, BAND, reverse=True)
        segments.extend([("L", project(VP[0]+RX-BAND, FLOOR, scale)), ("L", inside[0]),
                         ("C", *inside[1:4]), ("C", *inside[4:]),
                         ("L", project(VP[0]-RX+BAND, FLOOR, scale))])
    return path(INK2 if niche else INK1, [*segments, ("Z",)])


def clip_x(points, edge, direction):
    """Clip a convex floor polygon to one side of the open threshold."""
    result = []
    for a, b in zip(points[-1:] + points[:-1], points):
        a_inside, b_inside = (a[0]-edge)*direction >= 0, (b[0]-edge)*direction >= 0
        if a_inside != b_inside:
            fraction = (edge-a[0]) / (b[0]-a[0])
            result.append((edge, a[1] + fraction*(b[1]-a[1])))
        if b_inside:
            result.append(b)
    return result


def floor_print():
    shapes = []
    centre = W*STOMP[0]
    clearance = 40.5  # Leaves at least 40 units after the pale ink's registration shift.
    left, right = VP[0]-RX+BAND+4.2, VP[0]+RX-BAND-4.2

    def strip(fill, start, end, split):
        points = [project(left, FLOOR, start), project(right, FLOOR, start),
                  project(right, FLOOR, end), project(left, FLOOR, end)]
        if not split:
            shapes.append(polygon(fill, points))
            return
        for side in (-1, 1):
            wing = clip_x(points, centre+side*clearance, side)
            shapes.append(polygon(fill, wing))

    # Transverse joints project as horizontal edges. Both spacing and band depth
    # grow towards the viewer. The first three bands clear the switch vertically.
    for start, end, split in ((.255, .283, False), (.326, .366, False), (.434, .493, False),
                              (.61, .702, True), (.855, .98, True)):
        strip(INK1, start, end, split)
        strip(INK2, start+.007, end-.009, split)
    return shapes


def inner_highlight(scale, width):
    spring, low, high, crown = arc(scale, BAND)[:4]
    # Taper to the spring and crown. The return curve bows into the opening.
    return path(INK2, [("M", spring), ("C", low, high, crown),
                       ("C", (high[0], high[1]+2*width), (low[0]+2*width, low[1]), spring), ("Z",)])


def corridor():
    shapes = []
    for side in (-1, 1):
        wall = VP[0] + side*(RX-BAND)
        for y, thickness in ((SPRING, 2.1), (FLOOR, -2.6)):
            shapes.append(polygon(INK1, [project(wall, y, 1), VP,
                                         project(wall, y+thickness, 1)]))
        for near, far in zip(SCALES, SCALES[1:]):
            # A narrow recessed bay in each side wall, between successive columns.
            start, end = .87*near + .13*far, .18*near + .82*far
            jamb = wall - side*2.3
            shoulders = [project(jamb, SPRING+16, start), project(jamb, SPRING+20, end),
                         project(jamb, FLOOR-17, end), project(jamb, FLOOR-13, start)]
            shapes.append(polygon(INK1, shoulders))
            sill = FLOOR-13
            shapes.append(polygon(INK2, [project(jamb, sill, start),
                                         project(jamb, sill-4, end),
                                         project(jamb, sill+2.0, end),
                                         project(jamb, sill+5.0, start)]))
            if side == 1:
                # The soffit of the right bay faces the upper-left light.
                shapes.append(polygon(INK2, [project(jamb, SPRING+6, start),
                                             project(jamb, SPRING+6, end), shoulders[1], shoulders[0]]))
    shapes.extend(floor_print())
    shapes.append(portal(SCALES[-1], niche=True))
    for index in reversed(range(len(SCALES))):
        scale = SCALES[index]
        shapes.append(portal(scale))
        if index in (1, 2):
            shapes.append(inner_highlight(scale, 0.5 + 1.4*scale))
        if index != 0:
            continue
        # The outer reveal continues down its jamb.
        rx, ry = RX-BAND, RY-BAND
        x = VP[0]
        k = 0.5522847498
        segments = [("M", (x-rx, FLOOR-5)), ("L", (x-rx, SPRING)),
                    ("C", (x-rx, SPRING-k*ry), (x-k*rx, SPRING-ry), (x, SPRING-ry)),
                    ("C", (x-k*rx, SPRING-ry+5), (x-rx+5.5, SPRING-k*ry+2), (x-rx+5.5, SPRING)),
                    ("L", (x-rx+5.5, FLOOR-11)), ("Z",)]
        shapes.append(path(INK2, [(command, *(project(*point, scale) for point in points))
                                  for command, *points in segments]))
    return shapes


def led_bezel():
    x, y = VP
    shadow_gradient = dict(tag="radialGradient", id="bezel-shadow", stops=[(0, "#17212b", .60),
                           (.72, "#17212b", .36), (1, "#17212b", 0)])
    shadow = dict(tag="circle", cx=x+1.0, cy=y+2.2, r=10.4, fill="url(#bezel-shadow)")
    metal_gradients = [
        dict(tag="linearGradient", id="bezel-metal", x1="15%", y1="5%", x2="83%", y2="92%",
             stops=[(0, "#adb9c4", 1), (.46, "#53606c", 1), (1, "#232b34", 1)]),
        dict(tag="linearGradient", id="bezel-recess", x1="16%", y1="7%", x2="87%", y2="94%",
             stops=[(0, "#1b222a", 1), (1, "#38434e", 1)]),
    ]

    def ring(fill, outer, inner):
        # Opposite windings leave the native lamp visible through both metal rings.
        segments = []
        for radius, direction in ((outer, 1), (inner, -1)):
            points = [(x+radius*cos(i*pi/2), y+direction*radius*sin(i*pi/2))
                      for i in range(4)]
            tangent = 0.5522847498 * direction
            segments.append(("M", points[0]))
            for a, b in zip(points, points[1:]+points[:1]):
                segments.append(("C", (a[0]-(a[1]-y)*tangent, a[1]+(a[0]-x)*tangent),
                                 (b[0]+(b[1]-y)*tangent, b[1]-(b[0]-x)*tangent), b))
            segments.append(("Z",))
        return path(fill, segments)

    # The host draws hardware artwork over the LED glow. Keep the cast shadow on
    # the panel artwork and the metal above the glow to preserve its cool finish.
    hardware_art = dict(canvas=[W, H], gradients=metal_gradients,
                        shapes=[ring("url(#bezel-metal)", 8.8, 5.65), ring("url(#bezel-recess)", 5.8, 4.65)])
    return shadow_gradient, shadow, hardware_art


def write_json(path, data):
    path.write_bytes((json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def metadata():
    raw = (LEGACY / "pack.json").read_bytes()
    manifest = json.loads(raw)
    native = manifest.pop("native")
    if (manifest["id"], manifest["pack_version"], native["module"]) != (PACK_ID, "0.1.1", DLL.as_posix()):
        raise ValueError("Unexpected legacy pack or module")
    if tuple((c["id"], c["name"]) for c in native["controls"]) != CONTROLS:
        raise ValueError("Unexpected native control order")
    manifest.update(pack_version=PACK_VERSION, name=TARGET.name, manufacturer="Pedal Lab Factory",
                    effect_types=["Compressor"])
    manifest["asset_rights"]["panel"] = "Original vector artwork by Pedal Lab Factory."
    # Retain the exact native value including its field order, whitespace and numeric spelling.
    _, marker, tail = raw.partition(b'  "native": ')
    result = json.dumps(manifest, indent=2, ensure_ascii=False)[:-2].encode("utf-8") + b",\n" + marker + tail
    if not marker or json.loads(result)["native"] != native:
        raise ValueError("Could not preserve legacy native block")
    return result


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def checksums(directory):
    return {file.relative_to(directory).as_posix(): digest(file)
            for file in sorted(directory.rglob("*")) if file.is_file() and file.name != "checksums.json"}


def run(label, *command):
    print(f"{label}: {subprocess.list2cmdline([str(arg) for arg in command])}", flush=True)
    result = subprocess.run([str(arg) for arg in command], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, check=False)
    print(result.stdout.decode("utf-8", errors="replace"), end="", flush=True)
    print(f"{label}: exit {result.returncode}", flush=True)
    result.check_returncode()


def check_runtime(candidate):
    if (candidate / DLL).read_bytes() != (LEGACY / DLL).read_bytes() or digest(candidate / DLL) != DLL_SHA:
        raise ValueError("Candidate DLL differs from the pinned legacy runtime")
    print(f"PASS DLL SHA-256 {DLL_SHA.upper()} (byte-identical to legacy)", flush=True)


def validate(candidate):
    run("Pack validation", sys.executable, ROOT / "tools/pack_tool.py", "validate", candidate)
    if (candidate / "pack.json").read_bytes() != metadata():
        raise ValueError("Candidate metadata diverges from the legacy native contract")
    check_runtime(candidate)
    if checksums(candidate) != json.loads((candidate / "checksums.json").read_bytes()):
        raise ValueError("Candidate checksum manifest is stale")


def build_candidate(candidate):
    hardware, texts = layout()
    shadow_gradient, shadow, hardware_art = led_bezel()
    panel = DEV / "panel.json"
    bezel = candidate.parent / "bezel.json"
    write_json(panel, dict(canvas=[W, H], shapes=corridor()+[shadow], gradients=[shadow_gradient], texts=texts))
    write_json(bezel, hardware_art)
    visual = dict(version=1, fidelity="prototype", dimensions_mm=DIMENSIONS, bevel_mm=2.8,
                  outline=outline(), hardware=hardware, led=LED, stomp=STOMP, artwork="visual/artwork.svg", hardware_artwork="visual/bezel.svg",
                  render=dict(finish="powder", edge="cast", labels="artwork", seed=41907, grain=0.12,
                              body_top="#1ba3d4", body_bottom="#128ab8", silk=INK1,
                              knob_style="knurled", knob_cap="#17222d", knob_skirt="#0c131a",
                              pointer="#eef4f7", footswitch_style="chrome", footswitch_size=0.2121,
                              led_color="#f0d06e"))
    (candidate / "visual").mkdir(parents=True)
    (candidate / DLL).parent.mkdir(parents=True)
    run("Outlined SVG", sys.executable, ROOT / "tools/make_panel_artwork.py", panel,
        "--font", f"brand={FONT}", "--font", f"label={FONT}", "--output", candidate / "visual/artwork.svg")
    run("Hardware SVG", sys.executable, ROOT / "tools/make_panel_artwork.py", bezel,
        "--font", f"label={FONT}", "--output", candidate / "visual/bezel.svg")
    write_json(candidate / "visual/visual.json", visual)
    (candidate / "pack.json").write_bytes(metadata())
    shutil.copyfile(LEGACY / DLL, candidate / DLL)
    check_runtime(candidate)
    (candidate / "Description.txt").write_text("""Corridor Compressor — Independent DSP Model by Pedal Lab Factory

Modeled after / inspired by the circuit topology and sonic character of the EarthQuaker Devices The Warden.
This pack is an independent, non-official software implementation with original artwork and DSP code.
It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.

说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 EarthQuaker Devices The Warden，采用原创名称与面板设计，与原硬件厂商无任何官方关联或授权关系。

Circuit-informed optical compressor with Tone, Attack, Release, Level, Ratio, and Sustain.
The real-time DSP approximates an estimated closed-loop SPICE model with light-dependent
feedback and frequency shaping. Component values and optical dynamics are estimates.
""", encoding="utf-8")
    (candidate / "LICENSE").write_text("""Corridor Compressor — Pedal Lab Factory
Independent circuit-informed DSP and original vector panel artwork by Pedal Lab Factory.
EarthQuaker Devices and The Warden are reference names belonging to their respective owners.
Century Gothic Bold from the local Windows installation is used for outlined lettering.
Font files and font software are not distributed.
""", encoding="utf-8")
    shutil.copyfile(LEGACY / "thumbnail.png", candidate / "thumbnail.png")
    write_json(candidate / "checksums.json", checksums(candidate))


def front(path):
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
    return rgba.crop(rgba.getchannel("A").getbbox())


def thumbnail(candidate):
    with Image.open(LEGACY / "thumbnail.png") as image:
        width, height = image.size
    face = front(PREVIEW / "after/front-1x.png")
    face.thumbnail((width, height), Image.Resampling.LANCZOS)
    tile = Image.new("RGBA", (width, height))
    tile.alpha_composite(face, ((width-face.width)//2, (height-face.height)//2))
    tile.save(candidate / "thumbnail.png")
    print(f"Thumbnail: {width} x {height}, alpha-cropped and fitted", flush=True)


def compose(before, after):
    font = ImageFont.truetype(str(FONT), 19)
    paper, ink = (39, 35, 29, 255), (245, 234, 214, 255)
    pad, header = 24, 48
    width = before.width + after.width + pad*3
    comparison = Image.new("RGBA", (width, max(before.height, after.height)+header+pad), paper)
    draw = ImageDraw.Draw(comparison)
    for title, image, x in (("EarthQuaker Devices The Warden", before, pad),
                            ("Corridor Compressor 0.1.2", after, before.width+pad*2)):
        draw.text((x+image.width/2, header/2), title, font=font, fill=ink, anchor="mm")
        comparison.alpha_composite(image, (x, header))
    comparison.save(PREVIEW / "before-after.png")

    crops = []
    detail_width = max(640, round(after.width*1.25))
    for title, top, bottom in (("Knobs and labels", 0, .456),
                               ("Arched corridor and LED portal", .446, .833),
                               ("Footswitch and wordmark", .702, 1.0)):
        crop = after.crop((0, round(after.height*top), after.width, round(after.height*bottom)))
        crops.append((title, crop.resize((detail_width, round(crop.height*detail_width/crop.width)),
                                         Image.Resampling.LANCZOS)))
    details = Image.new("RGBA", (detail_width+pad*2, sum(image.height+header for _, image in crops)+pad), paper)
    draw = ImageDraw.Draw(details)
    y = 0
    for title, image in crops:
        draw.text((pad, y+15), title, font=font, fill=ink)
        details.alpha_composite(image, (pad, y+header))
        y += header + image.height
    details.save(PREVIEW / "details.png")


def preview():
    for path in (PREVIEW, CANDIDATE, PREVIEW / "before", PREVIEW / "after"):
        if path.resolve() != path:
            raise ValueError(f"Unexpected resolved path: {path}")
    PREVIEW.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="corridor-", dir=PREVIEW) as directory:
        work = Path(directory)
        candidate = work / "candidate"
        previous = work / "previous"
        build_candidate(candidate)
        run("Legacy panel", HOST, "--panel", LEGACY, PREVIEW / "before")
        run("Candidate panel", HOST, "--panel", candidate, PREVIEW / "after")
        thumbnail(candidate)
        write_json(candidate / "checksums.json", checksums(candidate))
        validate(candidate)
        compose(front(PREVIEW / "before/front-2x.png"), front(PREVIEW / "after/front-2x.png"))
        if CANDIDATE.exists():
            CANDIDATE.rename(previous)
        try:
            candidate.rename(CANDIDATE)
        except OSError:
            if previous.exists():
                previous.rename(CANDIDATE)
            raise
    print(f"Staged {CANDIDATE}", flush=True)


def install():
    """Promote the reviewed candidate with Library ACLs and retain a rollback copy."""
    for path in (PREVIEW, CANDIDATE, LEGACY, TARGET):
        if path.resolve() != path:
            raise ValueError(f"Unexpected resolved path: {path}")
    if TARGET.exists():
        raise FileExistsError(TARGET)
    validate(CANDIDATE)
    token = uuid4().hex
    rollback = PREVIEW / f"install-backup-{token}"
    rollback.mkdir()
    backup = rollback / LEGACY.name
    incoming = LIBRARY / f".corridor-incoming-{token}"
    try:
        shutil.copytree(CANDIDATE, incoming, copy_function=shutil.copyfile)
        LEGACY.rename(backup)
        try:
            incoming.rename(TARGET)
        except OSError:
            backup.rename(LEGACY)
            raise
    except OSError:
        if incoming.exists():
            incoming.rename(rollback / "failed-candidate")
        raise
    print(f"Installed {TARGET}\nRollback: {backup}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="Promote the reviewed candidate into the Library")
    args = parser.parse_args()
    if args.install:
        install()
    else:
        preview()


if __name__ == "__main__":
    main()
