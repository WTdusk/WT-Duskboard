"""Convert the local Chiron plate to a two-ink, path-only pedal face."""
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

WIDTH, HEIGHT = 336, 254  # 2 drawing units per mm
INK, COPPER = '#402b21', '#916044'
CROP = (88, 245, 1072, 1675)
# Trace within the open paper around the archer, excluding the border and scenery.
SUBJECT = [
    (91, 1197), (123, 1145), (128, 761), (196, 628), (191, 557),
    (349, 403), (456, 267), (501, 259), (516, 298), (435, 410),
    (422, 439), (525, 398), (608, 401), (626, 464), (759, 242),
    (801, 247), (789, 292), (919, 414), (941, 539), (1017, 551),
    (1014, 591), (944, 589), (928, 725), (865, 830), (776, 926),
    (776, 954), (744, 955), (726, 907), (677, 827), (628, 917),
    (656, 956), (828, 989), (895, 1040), (960, 1030), (1002, 1060),
    (1025, 1127), (1025, 1232), (1034, 1262), (1065, 1281),
    (1065, 1441), (1039, 1445), (1027, 1423), (1008, 1423),
    (989, 1396), (957, 1365), (946, 1323), (929, 1272), (909, 1308),
    (917, 1365), (941, 1404), (930, 1487), (919, 1588), (898, 1645),
    (875, 1674), (791, 1674), (818, 1611), (851, 1568), (864, 1477),
    (849, 1428), (795, 1382), (748, 1291), (712, 1337), (732, 1446),
    (602, 1535), (576, 1605), (495, 1623), (490, 1576), (551, 1505),
    (635, 1420), (631, 1381), (593, 1327), (582, 1267), (495, 1252),
    (432, 1268), (385, 1310), (357, 1375), (348, 1451), (319, 1493),
    (267, 1496), (261, 1439), (277, 1377), (295, 1338), (325, 1259),
    (346, 1214), (393, 1175), (378, 1168), (356, 1181), (291, 1168),
    (228, 1126), (199, 1133), (178, 1183), (171, 1228), (161, 1238),
    (172, 1280), (137, 1314), (92, 1320), (88, 1282),
]


def engraving(reference):
    with Image.open(reference) as source:
        plate = source.convert('L').resize((1152, 2048), Image.Resampling.LANCZOS).crop(CROP)
    mask = Image.new('1', plate.size)
    ImageDraw.Draw(mask).polygon([(x - CROP[0], y - CROP[1]) for x, y in SUBJECT], fill=1)
    ImageDraw.Draw(mask).rectangle((0, 780 - CROP[1], 135 - CROP[0], 1140 - CROP[1]), fill=0)
    # Local background estimation removes paper texture while preserving etched lines.
    paper = plate.filter(ImageFilter.MaxFilter(13)).filter(ImageFilter.GaussianBlur(5))
    ink = np.asarray(paper, dtype=float) - np.asarray(plate)
    ink = np.where(np.asarray(mask), ink, 0)
    polygons, offsets = contourpy.contour_generator(z=ink, fill_type='OuterOffset').filled(44, 256)
    paths = []
    for polygon, boundaries in zip(polygons, offsets):
        for start, end in zip(boundaries[:-1], boundaries[1:]):
            x, y = polygon[start:end - 1].T
            area = abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1))) / 2
            if area >= 6:
                paths.append('M' + 'L'.join(f'{a:.1f},{b:.1f}' for a, b in zip(x, y)) + 'Z')
    return ''.join(paths)


def build(reference, pack, fonts):
    visual_path = pack / 'visual/visual.json'
    visual = json.loads(visual_path.read_text(encoding='utf-8'))
    visual.update(dimensions_mm=[168, 127, 51], bevel_mm=3.0,
                  outline=[[.036, 0], [.964, 0], [1, .048], [1, .952],
                           [.964, 1], [.036, 1], [0, .952], [0, .048]],
                  stomp=[230 / WIDTH, 191 / HEIGHT], led=[230 / WIDTH, 154 / HEIGHT],
                  side_jacks=dict(y=.44, metal='nickel'))
    visual['render'].update(edge='cast', labels='artwork', finish='powder',
                            body_top='#efe1c5', body_bottom='#e4d1ad', silk=INK,
                            knob_cap='#3b2922', knob_skirt='#271b17', pointer='#f4e8ce',
                            led_color='#e78938', footswitch_style='brass', footswitch_size=.096,
                            grain=.125, seed=42127)
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
           f'viewBox="0 0 {WIDTH} {HEIGHT}">']

    def line(path, color=INK, width=1):
        svg.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{width}"/>')

    def label(face, text, box, tracking, color=INK):
        svg.append(text_paths(dict(text=text, box=box, tracking=tracking, fill=color), face))

    line('M23 14H313L322 23V231L313 240H23L14 231V23Z', width=1.3)
    line('M25 24H311V230H25Z', width=.85)
    # Keep the second spot color on a single slightly offset printing plate.
    svg.append('<g transform="translate(.38 .28)">')
    for y, direction in [(18, 1), (236, -1)]:
        for x in range(26, 300, 15):
            line(f'M{x} {y+3*direction}v{-6*direction}h11v{6*direction}h-7v{-3*direction}h4'
                 f'M{x+12} {y+3*direction}h3', COPPER, .95)
    svg.append('</g>')
    if reference is not None:
        svg.append(f'<path fill="{INK}" fill-rule="evenodd" transform="translate(27 33) scale(.132)" '
                   f'd="{engraving(reference)}"/>')
    else:
        import re
        old_svg = (pack / 'visual/artwork.svg').read_text(encoding='utf-8')
        m = re.search(r'<path[^>]*transform="translate\(27 33\) scale\(\.132\)"[^>]*/>', old_svg)
        assert m, 'Existing Chiron engraving path not found in artwork.svg'
        svg.append(m.group(0))

    with TTFont(fonts / 'arialbd.ttf') as sans, TTFont(fonts / 'georgiab.ttf') as serif:
        for hardware, x in zip(visual['hardware'], (173, 230, 286), strict=True):
            hardware.update(position=[x / WIDTH, 55 / HEIGHT], size=.112)
            label(sans, hardware['label'], [x - 22, 81, 44, 8], 1.0)
        label(serif, 'CHIRON', [159, 104, 142, 25], 3.2)
        svg.append('<g transform="translate(.38 .28)">')
        label(sans, 'OVERDRIVE', [161, 135, 138, 9], 2.6, COPPER)
        svg.append('</g>')
    svg.append('</svg>')
    visual_path.write_text(json.dumps(visual, indent=2) + '\n', encoding='utf-8')
    (pack / 'visual/artwork.svg').write_text('\n'.join(svg) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path, nargs='?', default=None)
    parser.add_argument('pack', type=Path)
    parser.add_argument('--fonts', type=Path, default=Path('C:/Windows/Fonts'))
    args = parser.parse_args()
    build(args.reference, args.pack, args.fonts)
