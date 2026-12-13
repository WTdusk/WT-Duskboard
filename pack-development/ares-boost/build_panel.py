"""Build the Ares Boost spot-color panel from the supplied local engraving."""
import argparse
import json
from pathlib import Path
import sys

import contourpy
from fontTools.ttLib import TTFont
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from make_panel_artwork import text_paths

INK = '#493025'
COPPER = '#975a38'
REG_X, REG_Y = 0.53, 0.36
CROP = (310, 194, 1060, 1084)
# Vertices follow the negative space around the spear, helmet, cape and shield.
# Coordinates are on the resized reference plate, before cropping.
SUBJECT = [(312, 198), (342, 198), (382, 407), (414, 564), (451, 604),
           (506, 564), (551, 534), (544, 462), (541, 361), (568, 294),
           (617, 251), (677, 232), (741, 239), (789, 269), (790, 308),
           (754, 324), (738, 350), (770, 402), (768, 478), (739, 521),
           (802, 535), (853, 571), (888, 611), (933, 602), (971, 620),
           (1009, 679), (1038, 760), (1054, 872), (1056, 991),
           (1035, 1054), (990, 1082), (927, 1079), (877, 1047),
           (832, 996), (779, 986), (731, 969), (673, 950), (609, 938),
           (541, 919), (467, 891), (437, 862), (401, 708), (368, 680),
           (328, 628), (315, 457), (323, 347)]


def engraving(reference):
    with Image.open(reference) as source:
        plate = source.convert('L').resize((1368, 1824), Image.Resampling.LANCZOS).crop(CROP)
    mask = Image.new('1', plate.size)
    ImageDraw.Draw(mask).polygon([(x - CROP[0], y - CROP[1]) for x, y in SUBJECT], fill=1)
    paper = plate.filter(ImageFilter.MaxFilter(13)).filter(ImageFilter.GaussianBlur(6))
    ink = np.asarray(paper, dtype=float) - np.asarray(plate)
    # Let the lower cloak hatching taper toward the plate's open bottom.
    y, x = np.indices(ink.shape)
    hem = np.clip((y - (630 + 0.16 * x)) / 112, 0, 1)
    hem *= np.clip((570 - x) / 90, 0, 1)
    ink = np.where(np.asarray(mask), ink - 145 * hem, 0)
    polygons, offsets = contourpy.contour_generator(z=ink, fill_type='OuterOffset').filled(44, 256)
    commands = []
    for polygon, boundaries in zip(polygons, offsets):
        for start, end in zip(boundaries[:-1], boundaries[1:]):
            ring = polygon[start:end - 1]
            x, y = ring.T
            area = abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) / 2
            if area >= 4:
                commands.append('M' + 'L'.join(f'{a:.1f},{b:.1f}' for a, b in ring) + 'Z')
    return ''.join(commands)


def build(reference, pack, fonts):
    visual_path = pack / 'visual/visual.json'
    visual = json.loads(visual_path.read_text(encoding='utf-8'))
    width, length, _ = visual['dimensions_mm']
    height = 300 * length / width
    visual['hardware'][0]['position'] = [0.5, 132 / height]
    visual['led'] = [0.5, 425 / height]
    visual['render'].update(finish='powder', body_top='#fafafa', body_bottom='#f2f2f2',
                            silk=INK, knob_cap='#3b302b', knob_skirt='#231b18',
                            pointer='#f6e8c9', led_color='#f2a348', grain=0.105, seed=4031)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="300" height="{height}" '
           f'viewBox="0 0 300 {height}">']

    def line(path, color=INK, width=1.6):
        svg.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{width}"/>')

    def label(text, box, tracking, color=INK):
        with TTFont(fonts / 'arialbd.ttf') as face:
            svg.append(text_paths(dict(text=text, box=box, tracking=tracking, fill=color), face))

    if reference is not None:
        svg.append(f'<path fill="{INK}" fill-rule="evenodd" transform="translate(53 195) scale(.257)" '
                   f'd="{engraving(reference)}"/>')
    else:
        import re
        old_svg = (pack / 'visual/artwork.svg').read_text(encoding='utf-8')
        m = re.search(r'<path[^>]*transform="translate\(53 195\) scale\(\.257\)"[^>]*/>', old_svg)
        assert m, 'Existing Ares engraving path not found in artwork.svg'
        svg.append(m.group(0))
    svg.append(f'<g transform="translate({REG_X} {REG_Y})">')
    label('BOOST', [116, 61, 68, 10], 390, COPPER)
    # Paired Greek-key rails bracket the engraving without touching its outline.
    for x, transform in ((39, ''), (261, 'scale(-1 1)')):
        svg.append(f'<g transform="translate({x} 238) {transform}">')
        for y in range(0, 144, 16):
            line(f'M0 {y}v14h9v-10h-5v6h2', COPPER, 1.35)
        svg.append('</g>')
    svg.append('</g>')
    label('ARES', [50, 30, 200, 25], 390)
    label('LEVEL', [103, 186, 94, 10], 220)
    svg.append('</svg>')
    (pack / 'visual/artwork.svg').write_text('\n'.join(svg) + '\n', encoding='utf-8')
    visual_path.write_text(json.dumps(visual, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path, nargs='?', default=None)
    parser.add_argument('pack', type=Path)
    parser.add_argument('--fonts', type=Path, default=Path('C:/Windows/Fonts'))
    args = parser.parse_args()
    build(args.reference, args.pack, args.fonts)
