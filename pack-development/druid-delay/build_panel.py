"""Build the Druid Delay preview, or promote an already reviewed candidate."""

import argparse
import hashlib
import json
from math import cos, degrees, hypot, pi, radians, sin, atan2
from pathlib import Path
from random import Random
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4
from xml.etree import ElementTree

from PIL import Image, ImageDraw, ImageFont

DEV = Path(__file__).resolve().parent
ROOT = DEV.parents[1]
LIBRARY = ROOT / "Pedal Pack"
LEGACY = LIBRARY / "Walrus Audio Fable [DSP Model]"
TARGET = LIBRARY / "Druid Delay"
PREVIEW = ROOT / "build/previews/druid-delay"
CANDIDATE = PREVIEW / "candidate"
HOST = ROOT / "build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe"
FONT_DIR = Path("C:/Windows/Fonts")
LABEL_FONT = FONT_DIR / "arialbd.ttf"
BRAND_FONT = FONT_DIR / "GOTHICB.TTF"
DLL = Path("runtime/windows-x64/FableDSP.dll")
PACK_ID, PACK_VERSION = "walrus-fable-dsp", "0.1.1"
W, H = 300.0, 396.774
DIMENSIONS = [93.0, 123.0, 38.0]
STOMP, LED = [0.50, 0.845], [0.50, 0.748]
SEED = 61423
INK1, INK2, INK3 = "#182e2f", "#a4cc88", "#ebd07c"
REGISTRATION = {INK1: (0.0, 0.0), INK2: (0.42, -0.28), INK3: (-0.30, 0.24)}
CONTROLS = (
    ("gain", "Feedback"), ("aux1", "Regen"), ("aux2", "Mod"), ("mix", "Mix"),
    ("param1", "X"), ("param2", "Time"), ("tone", "Tone"), ("param3", "Program"),
)


def make_brush_stroke(cx, cy, length, width, angle_deg, bend, rng):
    """Return a closed impasto dab with a curved spine and irregular shoulders."""
    half = length / 2
    top, bottom = width * rng.uniform(.40, .60), width * rng.uniform(.41, .58)
    left = width * rng.uniform(-.16, .16)
    right = width * rng.uniform(-.20, .14)
    shoulder = rng.uniform(.32, .57)
    angle = radians(angle_deg)
    u, v = cos(angle), sin(angle)

    def point(x, y):
        return f"{cx + u*x - v*y:.2f} {cy + v*x + u*y:.2f}"

    return " ".join((
        "M", point(-half, left),
        "C", point(-.98*half, left-top*.8), point(-shoulder*half, bend-top),
        point(.05*half, bend-top),
        "C", point(.44*half, bend-top*.95), point(.94*half, right-top*.74), point(half, right),
        "C", point(.98*half, right+bottom*.70), point(.48*half, bend+bottom*.65),
        point(-.10*half, bend+bottom),
        "C", point(-.55*half, bend+bottom*.95), point(-.98*half, left+bottom*.61),
        point(-half, left), "Z",
    ))


def outline():
    width, height = DIMENSIONS[:2]
    radius = 5.0
    corners = ((width-radius, radius, -90), (width-radius, height-radius, 0),
               (radius, height-radius, 90), (radius, radius, 180))
    points = []
    for cx, cy, start in corners:
        for step in range(17):
            angle = radians(start + step*90/16)
            points.append([round((cx + radius*cos(angle))/width, 9),
                           round((cy + radius*sin(angle))/height, 9)])
    return points


def layout():
    texts, hardware = [], []

    def text(value, cx, cy, width, height, font="label", tracking=125):
        dx, dy = REGISTRATION[INK3]
        box = [cx + dx - width/2, cy + dy - height/2, width, height]
        texts.append(dict(text=value, box=box, font=font, tracking=tracking, fill=INK3))
        return box

    for index, (role, label) in enumerate(CONTROLS):
        x = (.160, .386, .614, .840)[index % 4]
        y = (.138, .355)[index // 4]
        control = dict(id=role, label=label, position=[x, y], size=.172)
        hardware.append(control)
        text(label.upper(), x*W, y*H + 31.7, 54, 6.1)
        if role == "param3":
            boxes = []
            for choice_index, roman in enumerate(("I", "II", "III", "IV", "V")):
                angle = radians(296 + 32*choice_index)
                radius = 37.8
                box = text(roman, x*W + radius*sin(angle), y*H - radius*cos(angle), 12, 5.7,
                           tracking=90)
                left, top, width, height = box
                # Keep a little clickable padding centered on the registered glyph.
                boxes.append([(left-1.4)/W, (top-2.1)/H, (width+2.8)/W, (height+4.2)/H])
            control.update(style="rotary", rotary_angles=[296, 424], choice_labels_printed=True,
                           choice_labels=boxes)

    text("DRUID", 150, 372.0, 119, 12.8, font="brand", tracking=490)
    text("GRANULAR DELAY", 150, 386.5, 146, 5.9, tracking=215)
    return hardware, texts


def painting(hardware, texts):
    shapes = []
    rng = Random(SEED)
    circles = [(h["position"][0]*W, h["position"][1]*H, 27.2) for h in hardware]
    circles += [(LED[0]*W, LED[1]*H, 14), (STOMP[0]*W, STOMP[1]*H, 27)]
    boxes = [tuple(t["box"]) for t in texts]

    def dab(ink, x, y, length, width, angle, bend):
        dx, dy = REGISTRATION[ink]
        x, y = x + dx, y + dy
        # The cubic lies inside the control-point hull. These projected extents
        # enclose that hull before testing the protected face areas.
        a = radians(angle)
        thickness = abs(bend) + .76*width
        ex = abs(cos(a))*length/2 + abs(sin(a))*thickness
        ey = abs(sin(a))*length/2 + abs(cos(a))*thickness
        if x-ex < 15 or x+ex > 285 or y-ey < 16 or y+ey > 349:
            return
        for cx, cy, radius in circles:
            if hypot(max(abs(cx-x)-ex, 0), max(abs(cy-y)-ey, 0)) < radius:
                return
        for left, top, w, h in boxes:
            if left-2 < x+ex and x-ex < left+w+2 and top-2 < y+ey and y-ey < top+h+2:
                return
        shapes.append(dict(tag="path", fill=ink,
                           d=make_brush_stroke(x, y, length, width, angle, bend, rng)))

    # The three brushes have nonidentical scale ranges. The large brush lays
    # in masses, the medium brush breaks their edges, and the small brush
    # catches the light at a few edges and branch tips.
    brushes = {
        "large": ((14, 26), (4.2, 6.8)),
        "medium": ((8, 15), (2.5, 4.4)),
        "small": ((4, 8), (1.5, 2.6)),
    }

    def brush(ink, x, y, scale, angle, bend):
        length, width = brushes[scale]
        dab(ink, x, y, rng.uniform(*length), rng.uniform(*width), angle, bend)

    def foliage(clusters, scale):
        for cx, cy, span, depth, count, slope, colors in clusters:
            for _ in range(count):
                offset = rng.triangular(-1, 1)
                x = cx + span*offset
                y = cy + span*offset*slope + 9*offset**2 + rng.triangular(-depth, depth)
                # Two low openings isolate the trunk before its roots spread.
                if y > 244 and (112 < x < 140 or 161 < x < 192):
                    continue
                angle = degrees(atan2(slope + 18*offset/span, 1)) + rng.uniform(-23, 23)
                ink = rng.choices((INK1, INK2, INK3), colors)[0]
                brush(ink, x, y, scale, angle, rng.uniform(-2.2, 2.2))

    # Broad foliage masses with separate crowns, broken edges, and a darker
    # right-hand grove. Lay the light just below the top-left canopy edge.
    foliage((
        (69, 216, 43, 18, 27, -.14, (5, 8, 0)),
        (104, 204, 36, 13, 28, .13, (3, 9, 1)),
        (152, 212, 38, 14, 28, .26, (5, 8, 0)),
        (196, 229, 43, 19, 27, .29, (7, 5, 0)),
        (229, 245, 43, 17, 23, .22, (10, 5, 0)),
        (69, 247, 35, 13, 21, -.13, (7, 6, 0)),
    ), "large")

    # Lit curves descend from the upper left, crossing the masses below them.
    # Gold is concentrated in the inner crown with cooler glints at the edges.
    foliage((
        (54, 202, 36, 13, 25, -.18, (2, 8, 1)),
        (91, 195, 31, 11, 48, .13, (1, 5, 11)),
        (127, 198, 34, 12, 46, .24, (1, 4, 11)),
        (158, 213, 35, 13, 40, .37, (2, 7, 5)),
        (197, 226, 39, 13, 31, .34, (4, 9, 0)),
        (228, 252, 44, 14, 25, .18, (9, 7, 0)),
        (66, 244, 39, 15, 23, -.16, (5, 9, 0)),
    ), "medium")

    # The two halves of the trunk fork into crooked antlers. Directional
    # overlaps keep the boughs legible while leaving seams of exposed paint.
    branches = (
        (6.8, [(129, 282), (144, 268), (147, 253), (143, 238), (133, 220), (128, 204)]),
        (5.9, [(170, 282), (157, 270), (155, 254), (161, 237), (175, 222), (182, 205), (181, 192)]),
        (5.1, [(145, 249), (130, 238), (111, 231), (98, 217), (94, 200), (86, 190)]),
        (3.7, [(108, 230), (91, 230), (80, 224), (70, 210)]),
        (3.4, [(133, 220), (117, 213), (110, 199), (114, 187)]),
        (3.1, [(128, 207), (136, 196), (135, 185)]),
        (5.5, [(159, 246), (177, 238), (195, 234), (211, 222), (222, 207), (220, 194)]),
        (3.3, [(196, 233), (214, 235), (230, 227), (237, 216)]),
        (3.4, [(175, 218), (165, 208), (161, 195), (165, 185)]),
        (3.1, [(212, 221), (207, 207), (200, 197)]),
        (2.8, [(98, 218), (86, 214), (82, 203)]),
        (3.2, [(143, 271), (127, 275), (111, 281), (100, 283)]),
        (3.1, [(158, 269), (174, 275), (190, 277), (202, 282)]),
    )
    for width, points in branches:
        for start, end in zip(points, points[1:]):
            dx, dy = end[0]-start[0], end[1]-start[1]
            angle = degrees(atan2(dy, dx))
            segment = hypot(dx, dy)
            dab(INK1, (start[0]+end[0])/2+rng.uniform(-.6, .6),
                (start[1]+end[1])/2+rng.uniform(-.6, .6), segment*rng.uniform(1.12, 1.33),
                width*rng.uniform(.87, 1), angle+rng.uniform(-5, 5), rng.uniform(-1.3, 1.3))

    # Broken light crosses the branches at the crown, with a handful of
    # luminous touches drifting up from the canopy into the empty panel.
    foliage((
        (89, 191, 20, 7, 17, -.16, (0, 2, 9)),
        (116, 201, 23, 11, 19, .23, (0, 2, 9)),
        (155, 215, 23, 10, 13, .39, (0, 4, 7)),
        (184, 221, 22, 10, 9, .45, (0, 7, 2)),
    ), "small")
    for x, y, angle, ink in ((62, 179, -52, INK2), (74, 175, -57, INK3), (85, 181, -34, INK3),
                             (123, 180, -59, INK2), (143, 177, -42, INK2)):
        brush(ink, x, y, "small", angle, -.7)

    # Overlapping strokes form the curved moss bank at the foot of the tree.
    # Length and angle vary to leave broken edges, especially at either end.
    for cx, span, count, scale in ((93, 64, 27, "large"), (194, 72, 33, "large"),
                                    (105, 65, 21, "medium"), (197, 63, 24, "medium")):
        for _ in range(count):
            x = cx + span*rng.triangular(-1, 1)
            distance = (x-150)/115
            y = 283 - 6*distance**2 + 2*sin(x/17) + rng.uniform(-3.6, 3.6)
            ink = rng.choices((INK1, INK2, INK3), (8, 7, 0))[0]
            brush(ink, x, y, scale, -8*distance+rng.uniform(-12, 12), rng.uniform(-1.1, 1.1))

    # Horizontal water bands widen below the bank and then taper back toward
    # the center. The gold follows the vertical light column, split by the
    # LED bezel and the nut. Cool ripples dissolve into the outer sage paint.
    for cy, half_span, count in ((294, 99, 34), (302, 110, 40), (310, 105, 39),
                                 (318, 85, 33), (326, 70, 28), (333, 54, 22), (339, 43, 15)):
        for _ in range(count):
            x = 150 + half_span*rng.triangular(-1, 1)
            y = cy + rng.uniform(-2.8, 2.8)
            distance = abs(x-150)
            light = max(0, 1 - distance/57)
            ink = rng.choices((INK1, INK2, INK3), (4-2*light, 5-2*light, 14*light))[0]
            scale = "small" if rng.random() < (.50 if cy >= 326 else .13) else "medium"
            length, width = brushes[scale]
            dab(ink, x, y, rng.uniform(*length), rng.uniform(width[0], min(width[1], 3.6)),
                rng.uniform(-6, 6), rng.uniform(-.64, .64))
    return shapes


def led_bezel():
    cx, cy = LED[0]*W, LED[1]*H

    def disc(x, y, r):
        k = r * .55228475
        return (f"M {x-r:.3f} {y:.3f} C {x-r:.3f} {y-k:.3f} {x-k:.3f} {y-r:.3f} {x:.3f} {y-r:.3f} "
                f"C {x+k:.3f} {y-r:.3f} {x+r:.3f} {y-k:.3f} {x+r:.3f} {y:.3f} "
                f"C {x+r:.3f} {y+k:.3f} {x+k:.3f} {y+r:.3f} {x:.3f} {y+r:.3f} "
                f"C {x-k:.3f} {y+r:.3f} {x-r:.3f} {y+k:.3f} {x-r:.3f} {y:.3f} Z")

    gradients = [
        dict(tag="radialGradient", id="bezel-shadow", stops=[(0, "#161717", .67),
             (.71, "#161717", .42), (1, "#161717", 0)]),
        dict(tag="linearGradient", id="bezel-metal", x1="12%", y1="4%", x2="86%", y2="93%",
             stops=[(0, "#b2b4b4", 1), (.28, "#777979", 1), (.64, "#3d4040", 1), (1, "#656767", 1)]),
    ]
    shapes = [dict(tag="path", fill=fill, d=d) for fill, d in (
        ("url(#bezel-shadow)", disc(cx+1.2, cy+2.6, 11.4)),
        ("url(#bezel-metal)", disc(cx, cy, 9.4)),
        ("#343636", disc(cx, cy, 7.1)),
    )]
    return gradients, shapes


def write_json(path, data):
    path.write_bytes((json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def metadata():
    raw = (LEGACY / "pack.json").read_bytes()
    manifest = json.loads(raw)
    native = manifest.pop("native")
    if (manifest["id"], manifest["pack_version"], native["module"]) != (PACK_ID, "0.1.0", DLL.as_posix()):
        raise ValueError("Unexpected legacy pack or module")
    if [(c["id"], c["name"]) for c in native["controls"]] != list(CONTROLS):
        raise ValueError("Unexpected native control order")
    manifest.update(name="Druid Delay", manufacturer="Pedal Lab Factory", pack_version=PACK_VERSION,
                    effect_types=["Delay", "Granular"])
    manifest["asset_rights"]["panel"] = "Original three-spot-ink forest and water artwork by Pedal Lab Factory."
    # Keep the native value as an exact byte slice, including its formatting.
    _, marker, tail = raw.partition(b'  "native": ')
    result = (json.dumps(manifest, indent=2, ensure_ascii=False)[:-2].encode("utf-8")
              + b",\n" + marker + tail)
    if not marker or json.loads(result)["native"] != native:
        raise ValueError("Could not preserve legacy native block")
    return result


def checksums(directory):
    return {file.relative_to(directory).as_posix(): hashlib.sha256(file.read_bytes()).hexdigest()
            for file in sorted(directory.rglob("*")) if file.is_file() and file.name != "checksums.json"}


def run(label, *command):
    result = subprocess.run([str(arg) for arg in command], check=False)
    print(f"{label}: exit {result.returncode}", flush=True)
    result.check_returncode()


def validate(candidate):
    run("Pack validation", sys.executable, ROOT / "tools/pack_tool.py", "validate", candidate)
    if (candidate / "pack.json").read_bytes() != metadata():
        raise ValueError("Candidate metadata diverges from the current legacy native contract")
    if (candidate / DLL).read_bytes() != (LEGACY / DLL).read_bytes():
        raise ValueError("Candidate DSP DLL differs from the legacy runtime")
    if checksums(candidate) != json.loads((candidate / "checksums.json").read_bytes()):
        raise ValueError("Candidate checksum manifest is stale")


def build_candidate(candidate):
    hardware, texts = layout()
    dabs = painting(hardware, texts)
    gradients, metal = led_bezel()
    panel = DEV / "panel.json"
    write_json(panel, dict(canvas=[W, H], gradients=gradients, shapes=dabs+metal, texts=texts))
    visual = dict(version=1, fidelity="prototype", dimensions_mm=DIMENSIONS, bevel_mm=2.8,
                  outline=outline(), hardware=hardware, stomp=STOMP, stomp_diameter_mm=14.5,
                  led=LED, artwork="visual/artwork.svg", render=dict(
                      finish="powder", edge="cast", labels="artwork", knob_style="scalloped",
                      footswitch_style="chrome", footswitch_size=.156, body_top="#4e6b62",
                      body_bottom="#3e574f", silk=INK3, knob_cap="#222c26", knob_skirt="#141b17",
                      pointer="#f2e5c6", led_color="#f7d47c", grain=.18, seed=SEED))
    (candidate / "visual").mkdir(parents=True)
    (candidate / DLL).parent.mkdir(parents=True)
    artwork = candidate / "visual/artwork.svg"
    run("Outlined SVG", sys.executable, ROOT / "tools/make_panel_artwork.py", panel,
        "--font", f"brand={BRAND_FONT}", "--font", f"label={LABEL_FONT}", "--output", artwork)
    svg_paths = len(ElementTree.parse(artwork).findall("{http://www.w3.org/2000/svg}path"))
    if svg_paths != len(dabs) + len(metal) + len(texts):
        raise ValueError("Unexpected SVG path count")
    print(f"SVG: {len(dabs)} brushstrokes, {svg_paths} paths, {artwork.stat().st_size} bytes", flush=True)
    write_json(candidate / "visual/visual.json", visual)
    (candidate / "pack.json").write_bytes(metadata())
    shutil.copyfile(LEGACY / DLL, candidate / DLL)
    (candidate / "Description.txt").write_text("""Druid Delay — Independent DSP Model by Pedal Lab Factory

Modeled after / inspired by the circuit topology and sonic character of the Walrus Audio Fable.
This pack is an independent, non-official software implementation with original artwork and DSP code.
It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.

说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 Walrus Audio Fable，采用原创名称与面板设计，与原硬件厂商无任何官方关联或授权关系。

Druid Delay 0.1.1 uses original three-spot-ink artwork depicting a forest grove and reflected light.

Two delay/granular stages with nested feedback and five programs: I Reverse,
II Octave Up, III Octave Down, IV Multi-Tap, and V Random Pitch. Native controls:
Feedback, Regen, Mod, Mix, X, Time, Tone, and Program. Supports bypass trails.
Requires Pedal Lab 0.80+ on Windows x64. DSP sample rates: 8–768 kHz.

Architecture references: bkshepherd's DaisySeedProjects granulardelay_module.cpp
and delayline_revoct.h (MIT), and Emilie Gillet's Mutable Instruments clouds/beads
(MIT). See LICENSE for third-party notices.
""", encoding="utf-8")
    _, header, notices = (LEGACY / "LICENSE").read_bytes().partition(b"Third-Party Notices:")
    if not header:
        raise ValueError("Missing legacy DSP notices")
    # Preserve both reference entries and restore the legacy notice's omitted MIT terms.
    notices = notices.replace(b"  https://github.com/bkshepherd/DaisySeedProjects)",
                              b"  Copyright (c) 2023 Keith Shepherd, https://github.com/bkshepherd/DaisySeedProjects)")
    short_warranty = b'THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED.'
    if short_warranty not in notices:
        raise ValueError("Unexpected legacy MIT notice")
    notices = notices.replace(short_warranty, b'''THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.''')
    (candidate / "LICENSE").write_bytes(b"""Druid Delay original panel artwork by Pedal Lab Factory.
Independent C++17 DSP implementation by WTdusk for use with Pedal Lab.
Walrus Audio and Fable are reference names belonging to their respective owners.
Century Gothic Bold and Arial Bold are used from the local Windows font installation.
Only outlined lettering is shipped. Font files and font software are not distributed.

""" + header + notices)
    # Seed the required thumbnail asset for HostCheck. Replace it with the new render.
    shutil.copyfile(LEGACY / "thumbnail.png", candidate / "thumbnail.png")
    write_json(candidate / "checksums.json", checksums(candidate))


def front(path):
    with Image.open(path) as image:
        rgba = image.convert("RGBA")
        return rgba.crop(rgba.getbbox())


def compose(before, after, output):
    font = ImageFont.truetype(str(LABEL_FONT), 19)
    paper, ink = (39, 35, 29, 255), (245, 234, 214, 255)
    pad, header = 24, 48
    shot_width = before.width + after.width + pad*3
    comparison = Image.new("RGBA", (shot_width, max(before.height, after.height) + header + pad), paper)
    draw = ImageDraw.Draw(comparison)
    for title, image, x in (("Walrus Audio Fable", before, pad),
                            ("Druid Delay 0.1.1", after, before.width + pad*2)):
        draw.text((x+image.width/2, 24), title, font=font, fill=ink, anchor="mm")
        comparison.alpha_composite(image, (x, header))
    comparison.save(output / "before-after.png")

    crops = []
    for title, top, bottom in (("Knobs and Program arc", .015, .451),
                               ("Antler tree and dappled canopy", .439, .735),
                               ("Water, LED, footswitch and title", .676, 1.0)):
        crop = after.crop((0, round(after.height*top), after.width, round(after.height*bottom)))
        crops.append((title, crop.resize((540, round(crop.height*540/crop.width)), Image.Resampling.LANCZOS)))
    details = Image.new("RGBA", (540+pad*2, sum(image.height+header for _, image in crops)+pad), paper)
    draw = ImageDraw.Draw(details)
    y = 0
    for title, image in crops:
        draw.text((pad, y+15), title, font=font, fill=ink)
        details.alpha_composite(image, (pad, y+header))
        y += header + image.height
    details.save(output / "details.png")


def preview():
    PREVIEW.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="druid-", dir=PREVIEW) as directory:
        work = Path(directory)
        candidate = work / "candidate"
        build_candidate(candidate)
        run("Before panel", HOST, "--panel", LEGACY, PREVIEW / "before")
        run("Candidate panel", HOST, "--panel", candidate, PREVIEW / "panel")
        thumbnail = front(PREVIEW / "panel/front-1x.png")
        thumbnail.thumbnail((400, 400), Image.Resampling.LANCZOS)
        thumbnail.save(candidate / "thumbnail.png")
        write_json(candidate / "checksums.json", checksums(candidate))
        validate(candidate)
        compose(front(PREVIEW / "before/front-2x.png"), front(PREVIEW / "panel/front-2x.png"), PREVIEW)
        if CANDIDATE.exists():
            if CANDIDATE.resolve() != CANDIDATE:
                raise ValueError("Candidate resolves outside its named preview location")
            CANDIDATE.rename(work / "previous")
        try:
            candidate.rename(CANDIDATE)
        except OSError:
            previous = work / "previous"
            if previous.exists():
                previous.rename(CANDIDATE)
            raise


def install():
    """Promote the reviewed candidate with Library ACLs and retain a rollback copy."""
    for path in (CANDIDATE, LEGACY, TARGET):
        if path.resolve() != path:
            raise ValueError(f"Unexpected resolved path: {path}")
    if TARGET.exists():
        raise FileExistsError(TARGET)
    validate(CANDIDATE)
    token = uuid4().hex
    rollback = PREVIEW / f"install-backup-{token}"
    rollback.mkdir()
    backup = rollback / LEGACY.name
    incoming = LIBRARY / f".druid-incoming-{token}"
    try:
        # Copy beside the destination so the new files inherit the Library ACL.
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
    parser.add_argument("--install", action="store_true", help="Promote the visually approved candidate")
    args = parser.parse_args()
    if args.install:
        install()
    else:
        preview()


if __name__ == "__main__":
    main()
