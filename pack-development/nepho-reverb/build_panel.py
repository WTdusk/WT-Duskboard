"""Rebrand the archived BigSky 0.1.2 panel and render Nepho Reverb for review."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from uuid import uuid4

import xml.etree.ElementTree as ET
from zipfile import ZipFile
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[2]
DEV_DIR = Path(__file__).resolve().parent
PACK_ROOT = REPO_ROOT / "Pedal Pack"
LEGACY_PACK = PACK_ROOT / "Strymon BigSky [DSP Model]"
TARGET_PACK = PACK_ROOT / "Nepho Reverb"
PREVIEW_ROOT = REPO_ROOT / "build/previews/nepho-reverb"
MAKE_ARTWORK = REPO_ROOT / "tools/make_panel_artwork.py"
PACK_TOOL = REPO_ROOT / "tools/pack_tool.py"
HOST_CHECK = REPO_ROOT / "build/PedalHostCheck_artefacts/Release/PedalHostCheck.exe"
BRAND_FONT = Path("C:/Windows/Fonts/arialbi.ttf")
LABEL_FONT = Path("C:/Windows/Fonts/arialbd.ttf")
PACK_ID = "strymon-bigsky-dsp"
PACK_VERSION = "0.1.3"
DLL = Path("runtime/windows-x64/BigSkyDSP.dll")
DLL_SHA256 = "2028a2925ef33a135507b19b6fe189a2babf3dc3850ffd26a6c102359eeb5402"
BASELINE_RELEASE = REPO_ROOT / "release/Packs/Strymon-BigSky-DSP-0.1.2-Preview"
BASELINE_ARCHIVE = BASELINE_RELEASE / "Strymon-BigSky-DSP-0.1.2-Preview-Windows-x64.zip"
BASELINE_FILES = (
    "pack.json", "checksums.json", "Description.txt", "LICENSE", "thumbnail.png",
    "visual/visual.json", "visual/artwork.svg", DLL.as_posix(),
)
ARTWORK = Path("visual/artwork.svg")
VISUAL = Path("visual/visual.json")
BASELINE_ARTWORK_SHA256 = "cdc4bcf6dbb8a8f99a60d9d5ab7d36676616d0e15f341983de1b0940b4d90b68"
BASELINE_VISUAL_SHA256 = "bca467cf21b79361ca0ba3e6f4fd8be333b5a6cec85fc125b3647e758c6260fd"
SVG_PATH = "{http://www.w3.org/2000/svg}path"
# Audited standalone SVG path lines, in original paint order.
WORDMARK_LINES = {
    "eaffc97d8e3061deccfc966607add328739cfcfcc11277476061c9b059dc4374": "strymon.",
    "d770a58266f687ba5ee5348baf2150aaed3d3df3dbd27d57d7872d027d342d3c": "BigSky",
}


def unpack_baseline(directory: Path) -> None:
    """Read only the known pack members from the original release archive."""
    with ZipFile(BASELINE_ARCHIVE) as archive:
        for name in BASELINE_FILES:
            destination = directory / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(archive.read(name))
    for name, expected in ((ARTWORK, BASELINE_ARTWORK_SHA256), (VISUAL, BASELINE_VISUAL_SHA256), (DLL, DLL_SHA256)):
        if sha256_file(directory / name) != expected:
            raise ValueError(f"Unexpected 0.1.2 baseline hash for {name}")


def replace_wordmark(artwork: Path, work: Path) -> None:
    # Match the original BigSky ink center and height. The subtitle goes above
    # Nepho, in the clear space previously occupied by the smaller wordmark.
    recipe = {
        "canvas": [300, 211.04651162790697],
        "texts": [
            {"font": "label", "text": "REVERB", "box": [176.5, 120, 60, 8],
             "fill": "#E1ECE4", "tracking": 220},
            {"font": "brand", "text": "Nepho", "box": [156.5, 132, 100, 26], "fill": "#E1ECE4"},
        ],
    }
    recipe_path = work / "wordmark.json"
    output = work / "wordmark.svg"
    write_json(recipe_path, recipe)
    subprocess.run([
        sys.executable, str(MAKE_ARTWORK), str(recipe_path),
        "--font", f"brand={BRAND_FONT}", "--font", f"label={LABEL_FONT}", "--output", str(output),
    ], check=True)
    generated = list(ET.parse(output).getroot())
    if len(generated) != len(recipe["texts"]) or any(element.tag != SVG_PATH for element in generated):
        raise ValueError("Wordmark generator must emit exactly two SVG paths")
    replacements = output.read_bytes().splitlines()[1:-1]
    if len(replacements) != len(WORDMARK_LINES):
        raise ValueError("Expected each outlined wordmark on a single line")

    original = artwork.read_bytes()
    lines = original.splitlines(keepends=True)
    indices = [i for i, line in enumerate(lines) if hashlib.sha256(line.rstrip(b"\r\n")).hexdigest() in WORDMARK_LINES]
    matched = [WORDMARK_LINES[hashlib.sha256(lines[i].rstrip(b"\r\n")).hexdigest()] for i in indices]
    if matched != list(WORDMARK_LINES.values()):
        raise ValueError(f"Unexpected baseline wordmark paths: {matched}")
    for index, replacement in zip(indices, replacements, strict=True):
        stripped = lines[index].rstrip(b"\r\n")
        lines[index] = replacement + lines[index][len(stripped):]
    result = b"".join(lines)
    if any(element.tag.endswith("}text") for element in ET.fromstring(result).iter()):
        raise ValueError("Panel artwork must contain no live text")
    artwork.write_bytes(result)
    print("Replaced two original SVG paths; all other artwork bytes preserved")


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
    target_h = 540
    items = [("Before (Strymon BigSky 0.1.2)", before_png), ("After (Nepho Reverb 0.1.3)", after_png)]
    imgs = []
    for label, p in items:
        with Image.open(p) as front:
            im = front.crop(front.getbbox()).convert("RGBA")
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


def compose_details(before_2x: Path, after_2x: Path, out_path: Path) -> None:
    panels = []
    for title, path in (("Original BigSky 0.1.2", before_2x), ("Nepho Reverb 0.1.3", after_2x)):
        with Image.open(path) as front:
            face = front.crop(front.getbbox()).convert("RGBA")
        w, h = face.size
        crop = face.crop((round(w * .47), round(h * .33), round(w * .96), round(h * .98)))
        panels.append((title, crop))
    pad, header = 24, 48
    width = sum(image.width for _, image in panels) + pad * 3
    height = max(image.height for _, image in panels) + header + pad
    canvas = Image.new("RGBA", (width, height), (42, 34, 28, 255))
    font = ImageFont.truetype(str(LABEL_FONT), 18)
    draw = ImageDraw.Draw(canvas)
    x = pad
    for title, image in panels:
        draw.text((x, 15), title, fill=(240, 232, 215, 255), font=font)
        canvas.alpha_composite(image, (x, header))
        x += image.width + pad
    canvas.save(out_path)
    print(f"Saved wordmark details: {out_path}")


DESCRIPTION = """Nepho Reverb — Independent DSP Model by Pedal Lab Factory

Modeled after / inspired by the circuit topology and sonic character of the Strymon BigSky.
This pack is an independent, non-official software implementation with original artwork and DSP code.
It is not affiliated with, endorsed by, or sponsored by the original hardware manufacturer.

说明：本单块为 Pedal Lab Factory 独立实现的开源建模单块，音色与拓扑参考自 Strymon BigSky，采用原创名称与面板设计，与原硬件厂商无任何官方关联或授权关系。

Twelve algorithms: Bloom, Cloud, Chorale, Shimmer, Magneto, Nonlinear, Reflections,
Room, Hall, Plate, Spring, and Swell. The six native controls are Decay, Pre-Delay,
Tone, Mod, Mix, and the twelve-position Type selector. The stereo C++17 engine
supports 8–768 kHz, bypass trails, and host automation.

The reverb topologies draw on Jon Dattorro’s JAES 1997 figure-eight tank and on
Faust reverbs.lib references dattorro_rev (Jakob Zerbian, LicenseRef-STK-4.3) and
greyhole (Julian Parker and Till Bovermann, MIT). See LICENSE for third-party notices.
"""
LICENSE_INTRO = """Nepho Reverb — original panel artwork by Pedal Lab Factory.
Independent C++17 DSP implementation for use with Pedal Lab.
Strymon and BigSky are reference names belonging to their respective owners.

"""
NOTICE_HEADER = b"Third-Party Notices (Topological & Parameterization References):"


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def metadata_with_original_native(legacy_json: bytes) -> bytes:
    raw = json.loads(legacy_json)
    native = raw.pop("native")
    if ((raw["id"], raw["pack_version"]) != (PACK_ID, "0.1.2")
            or len(native["controls"]) != 6 or Path(native["module"]) != DLL
            or native["controls"][-1]["id"] != "param1"
            or len(native["controls"][-1]["choices"]) != 12):
        raise ValueError("Unexpected legacy pack or native contract")
    raw.update(pack_version=PACK_VERSION, name="Nepho Reverb", manufacturer="Pedal Lab Factory",
               effect_types=["Reverb"])
    raw["asset_rights"] = {
        "engine": ("Independent C++17 DSP implementation. Topology references: Jon Dattorro "
                   "(JAES 1997), Faust reverbs.lib dattorro_rev (Jakob Zerbian, LicenseRef-STK-4.3), "
                   "and greyhole (Julian Parker and Till Bovermann, MIT)."),
        "panel": "Original cloud panel artwork with Nepho Reverb wordmark by Pedal Lab Factory.",
    }
    marker = b'  "native": '
    _, separator, native_tail = legacy_json.partition(marker)
    if not separator:
        raise ValueError("Cannot locate the original native JSON block")
    eol = "\r\n" if b"\r\n" in native_tail else "\n"
    prefix = json.dumps(raw, indent=2, ensure_ascii=False).removesuffix("\n}") + ",\n"
    result = prefix.replace("\n", eol).encode("utf-8") + separator + native_tail
    if json.loads(result)["native"] != native:
        raise ValueError("Native JSON changed")
    return result


def build_pack(staged: Path, baseline: Path, work: Path, preview_dir: Path) -> None:
    metadata = metadata_with_original_native((baseline / "pack.json").read_bytes())
    (staged / "pack.json").write_bytes(metadata)
    (staged / "Description.txt").write_text(DESCRIPTION, encoding="utf-8")
    license_path = staged / "LICENSE"
    _, marker, notices = license_path.read_bytes().partition(NOTICE_HEADER)
    if not marker:
        raise ValueError("Missing legacy third-party notices")
    eol = b"\r\n" if b"\r\n" in notices else b"\n"
    license_terms = (DEV_DIR / "LICENSE.references.txt").read_text(encoding="utf-8")
    license_path.write_bytes(
        LICENSE_INTRO.encode("utf-8").replace(b"\n", eol) + marker + notices.rstrip(b"\r\n")
        + eol * 2 + license_terms.encode("utf-8").replace(b"\n", eol)
    )
    replace_wordmark(staged / ARTWORK, work)
    subprocess.run([str(HOST_CHECK), "--panel", str(staged), str(preview_dir)], check=True)
    with Image.open(preview_dir / "front-1x.png") as front, Image.open(staged / "thumbnail.png") as previous:
        thumbnail = Image.new("RGBA", previous.size)
        # Fit the renderer snapshot to the archived thumbnail canvas.
        face = front.convert("RGBA")
        face = face.crop(face.getbbox())
        scale = min(previous.width / face.width, previous.height / face.height)
        face = face.resize((round(face.width * scale), round(face.height * scale)), Image.Resampling.LANCZOS)
        thumbnail.alpha_composite(face, ((previous.width - face.width) // 2, (previous.height - face.height) // 2))
    thumbnail.save(staged / "thumbnail.png")
    write_checksums(staged)
    subprocess.run([sys.executable, str(PACK_TOOL), "validate", str(staged)], check=True)
    if (staged / DLL).read_bytes() != (baseline / DLL).read_bytes():
        raise RuntimeError("Staged DSP runtime changed")
    if (staged / VISUAL).read_bytes() != (baseline / VISUAL).read_bytes():
        raise RuntimeError("The archived visual geometry or render recipe changed")


def install_pack(staged: Path) -> None:
    """Promote the validated candidate and retain the previous pack for rollback."""
    for path in (TARGET_PACK, LEGACY_PACK):
        if path.resolve() != path:
            raise ValueError(f"Path must resolve to its named workspace location: {path}")
    if TARGET_PACK.exists() and LEGACY_PACK.exists():
        raise ValueError("Both Nepho and the legacy BigSky pack are present in the Library")
    source = TARGET_PACK if TARGET_PACK.exists() else LEGACY_PACK
    installed = json.loads((source / "pack.json").read_bytes())
    expected_version = PACK_VERSION if source == TARGET_PACK else "0.1.2"
    if (installed["id"], installed["pack_version"]) != (PACK_ID, expected_version):
        raise ValueError(f"Unexpected pack at {source}")

    # Create the incoming tree beside the destination so its files inherit the
    # Library ACL on Windows. Renaming a temporary tree can retain its old ACL.
    rollback_dir = PREVIEW_ROOT / f"install-backup-{uuid4().hex}"
    rollback_dir.mkdir()
    backup = rollback_dir / source.name
    incoming = PACK_ROOT / f".nepho-incoming-{uuid4().hex}"
    try:
        shutil.copytree(staged, incoming)
        source.rename(backup)
        try:
            incoming.rename(TARGET_PACK)
        except OSError:
            backup.rename(source)
            raise
    finally:
        if incoming.exists():
            incoming.rename(rollback_dir / "failed-candidate")
    print(f"Previous pack retained at: {backup}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--stage-only", action="store_true", help="Render and validate a local candidate")
    mode.add_argument("--install", action="store_true", help="Promote to the Library after visual approval")
    args = parser.parse_args()

    staged = PREVIEW_ROOT / "staged-pack"
    before_dir, after_dir = PREVIEW_ROOT / "before", PREVIEW_ROOT / "panel"
    for path in (PREVIEW_ROOT, staged, before_dir, after_dir):
        if path.resolve() != path:
            raise ValueError(f"Path must resolve to its named workspace location: {path}")
    PREVIEW_ROOT.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="_stage-", dir=PREVIEW_ROOT) as temp:
        work = Path(temp)
        baseline, candidate = work / "baseline", work / "candidate"
        unpack_baseline(baseline)
        subprocess.run([str(HOST_CHECK), "--panel", str(baseline), str(before_dir)], check=True)
        shutil.copytree(baseline, candidate)
        build_pack(candidate, baseline, work, after_dir)
        compose_before_after(before_dir / "front-2x.png", after_dir / "front-2x.png", PREVIEW_ROOT / "before-after.png")
        compose_details(before_dir / "front-2x.png", after_dir / "front-2x.png", PREVIEW_ROOT / "details.png")
        old_stage = Path(temp) / "previous-stage"
        if staged.exists():
            staged.rename(old_stage)
        try:
            # Copy into the review directory so the staged pack inherits its ACL.
            shutil.copytree(candidate, staged)
        except OSError:
            if staged.exists():
                staged.rename(work / "failed-stage")
            if old_stage.exists():
                old_stage.rename(staged)
            raise
    print(f"Verified six native controls and DSP SHA-256 {DLL_SHA256}")
    print(f"Staged pack: {staged}")
    if args.install:
        install_pack(staged)
        print(f"Installed: {TARGET_PACK}")


if __name__ == "__main__":
    main()
