"""Apply the Tape Clean Boost visual to a staged copy of the EP Booster pack."""
import argparse
import json
from math import cos, radians, sin
import os
from pathlib import Path
import sys

from fontTools.ttLib import TTFont

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from make_panel_artwork import build


INK = '#eef1f4'
OXIDE = '#9aa4b0'


def panel(visual):
    width, height, _ = visual['dimensions_mm']
    w, h = 300, 300 * height / width
    shapes, texts = [], []

    def shape(tag, **attrs):
        shapes.append({'tag': tag, **{k.replace('_', '-'): v for k, v in attrs.items()}})

    def line(x1, y1, x2, y2, color=INK, weight=3):
        shape('line', x1=x1, y1=y1, x2=x2, y2=y2, stroke=color, stroke_width=weight)

    def letter(text, box, color=INK, tracking=70, font='sans'):
        texts.append(dict(text=text, box=box, fill=color, tracking=tracking, font=font))

    letter('TAPE PREAMP', [81, 52, 138, 14], tracking=120, font='mono')

    # Numberless gain scale: the host slider sweeps from 216 to 504 degrees.
    knob = visual['hardware'][0]
    x, y = knob['position'][0] * w, knob['position'][1] * h
    for i in range(11):
        a = radians(216 + 288 * i / 10)
        outer = 91 if i in (0, 5, 10) else 85
        line(x + sin(a)*78, y - cos(a)*78, x + sin(a)*outer, y - cos(a)*outer,
             OXIDE if i == 10 else INK, 4 if i in (0, 5, 10) else 3)
    letter('BOOST', [97, 245, 106, 18], tracking=180)

    # Flat imprint, not a hardware display: two reels linked by a tape path.
    # The powder coat shows through the reel hubs and between the spokes.
    shape('rect', x=37, y=335, width=226, height=78, rx=7,
          fill='none', stroke=INK, stroke_width=3)
    for x in (93, 207):
        shape('circle', cx=x, cy=371, r=25, fill='none', stroke=INK, stroke_width=4)
        shape('circle', cx=x, cy=371, r=5, fill=INK)
        for angle in (0, 120, 240):
            a = radians(angle)
            shape('circle', cx=x + sin(a)*15, cy=371 - cos(a)*15, r=4.6, fill=INK)
    shape('path', d='M93 397 H207 M139 388 L150 399 L161 388',
          fill='none', stroke=OXIDE, stroke_width=4, stroke_linejoin='round')
    shape('path', d='M139 360 L163 371 L139 382 Z', fill=OXIDE)

    letter('TAPE CLEAN', [35, 444, 230, 32], tracking=30)
    letter('BOOST', [34, 484, 232, 47], tracking=100)
    return dict(canvas=[w, round(h, 6)], shapes=shapes, texts=texts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('staged_pack', type=Path)
    root = parser.parse_args().staged_pack
    manifest_path = root / 'pack.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    if manifest['id'] != 'xotic-ep-booster-circuit' or manifest['pack_version'] not in ('0.1.1', '0.1.2', '0.1.3', '0.1.4'):
        raise ValueError('Expected the existing EP Booster Pack (0.1.1..0.1.4)')
    visual_path = root / manifest['visual']
    visual = json.loads(visual_path.read_text(encoding='utf-8-sig'))
    visual['bevel_mm'] = 1.35
    visual['hardware'][0].update(position=[0.5, 0.236], size=0.46)
    visual['led'] = [0.5, 0.419]
    visual['stomp'] = [0.5, 0.855]
    visual['render'].update(body_top='#202327', body_bottom='#16181b', silk=INK,
                            knob_style='knurled', knob_cap='#2b2f35', knob_skirt='#111316',
                            pointer='#ffffff', led_color='#eef6ff', grain=0.16, seed=38089)
    font_dir = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts'
    with TTFont(font_dir / 'arialbd.ttf') as sans, TTFont(font_dir / 'consolab.ttf') as mono:
        artwork = build(panel(visual), {'sans': sans, 'mono': mono})

    manifest.update(pack_version='0.1.4', name='Tape Clean Boost', manufacturer='Pedal Lab Factory')
    manifest['asset_rights']['panel'] = 'Original Tape Clean Boost path artwork by Pedal Lab Factory.'
    for path, data in [(manifest_path, manifest), (visual_path, visual)]:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (root / visual['artwork']).write_text(artwork, encoding='utf-8')


if __name__ == '__main__':
    main()
