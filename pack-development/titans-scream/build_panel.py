"""Draw a two-ink mountain engraving on the original TS808 panel grid."""
import argparse
import json
import math
import random
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'tools'))
from make_panel_artwork import build

INK = '#20382B'
OLIVE = '#526C42'
WIDTH, HEIGHT = 300, 535.7143
REG_X, REG_Y = 0.45, 0.35


def draw(visual):
    shapes, texts = [], []
    rng = random.Random(808)

    def path(d, stroke=INK, width=1.15, fill='none', register=False):
        item = {'tag': 'path', 'd': d, 'fill': fill, 'stroke': stroke,
                'stroke-width': width, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'}
        if register:
            item['transform'] = f'translate({REG_X} {REG_Y})'
        shapes.append(item)

    def polyline(points, color, width, closed=False, fill='none'):
        vertices = 'L'.join(f'{x:.2f} {y:.2f}' for x, y in points)
        path('M' + vertices + ('Z' if closed else ''), color, width, fill, color == OLIVE)

    def hatch(a, b, c, count, color=INK):
        # Run ink strokes along the depth of a triangular rock face.
        def mix(p, q, t):
            return tuple(x + (y - x) * t for x, y in zip(p, q))

        for index in range(1, count + 1):
            fraction = (index + rng.uniform(-0.24, 0.24)) / (count + 1)
            left = mix(a, b, fraction)
            right = mix(c, b, fraction)
            polyline([mix(left, right, rng.uniform(0.04, 0.16)),
                      mix(left, right, rng.uniform(0.77, 0.96))], color, 0.68)

    def label(text, box, tracking=180, font='bold'):
        texts.append({'text': text, 'box': box, 'font': font, 'fill': INK, 'tracking': tracking})

    path('M21 43V25Q21 20 26 20H118M182 20H274Q279 20 279 25V43 '
         'M21 128V158M279 128V158M21 370V501Q21 511 31 511H41 '
         'M279 370V501Q279 511 269 511H259', OLIVE, 1.4, register=True)
    for knob in visual['hardware']:
        x, y = knob['position'][0] * WIDTH, knob['position'][1] * HEIGHT
        radius = knob['size'] * WIDTH / 2 + 4
        for i in range(9):
            angle = math.radians(224 + i * 34)
            a = (x + radius * math.sin(angle), y - radius * math.cos(angle))
            outer = radius + (4.7 if i in (0, 4, 8) else 2.7)
            b = (x + outer * math.sin(angle), y - outer * math.cos(angle))
            polyline([a, b], OLIVE, 1.5)
        label(knob['label'], [x - 50, y + radius + 9, 100, 9], 135)

    # The landscape starts at an open sky, falls into a pass, then rises into a
    # broken foreground. All drawing coordinates are original to this panel.
    path('M22 202C39 198 44 189 69 187C81 186 92 188 103 183 '
         'M31 209C46 205 51 197 75 195M53 185C59 182 64 182 72 182 '
         'M169 179C184 177 199 167 219 167C241 167 254 175 276 172 '
         'M181 185C204 178 221 175 241 180M230 160C248 161 254 166 269 165',
         OLIVE, 1.05, register=True)
    path('M23 266L39 257L46 249L62 250L77 235L83 236M96 233L103 223L111 224L125 207L142 228'
         'L152 229L160 241L176 245L188 233L196 234L213 219L222 228M264 247L276 253', OLIVE, 1.35, register=True)
    path('M111 224L123 222L125 207L132 227L142 228L150 244M156 239L165 251'
         'M188 233L190 247M213 219L214 234M66 255L78 235L81 249', OLIVE,
         0.85, register=True)

    path('M23 310L38 298L45 285L57 280L69 258L80 246L89 219L95 225L101 247L115 261'
         'L123 260L132 279L145 285L153 296L164 286L177 281L187 261L197 260L210 239'
         'L220 234L230 211L242 195L249 223L258 239L265 244L268 262L277 274', width=1.9)
    path('M89 219L86 247L75 263L77 274L60 296L47 301L43 312'
         'M86 247L98 264L105 269L114 293L132 302'
         'M98 264L107 260L115 261M123 260L120 278L133 291L139 292L147 308'
         'M242 195L236 223L229 241L229 254L216 268L205 290L189 296L180 310'
         'M236 223L248 247L246 259L255 273L260 292L276 300'
         'M220 234L214 251L201 267L201 276L188 296M187 261L187 278L178 292L162 303'
         'M247 252L258 252L268 262', width=1.25)
    hatch((89, 225), (105, 269), (91, 248), 12)
    hatch((98, 264), (110, 266), (120, 291), 10, OLIVE)
    hatch((235, 225), (248, 249), (253, 238), 15)
    hatch((246, 256), (268, 289), (273, 269), 15, OLIVE)
    hatch((210, 239), (215, 258), (200, 266), 8)
    hatch((60, 296), (75, 264), (81, 277), 9, OLIVE)
    path('M31 308L45 300M48 311L54 306M55 296L64 289M75 286L80 282'
         'M118 297L126 300M120 306L134 309M136 317L154 319L173 313'
         'M172 306L179 303M194 303L205 300M220 283L225 278L231 264'
         'M231 281L237 275L234 288M250 285L254 291M260 298L268 303', OLIVE,
         1.05, register=True)

    # Foreground plates use inked fracture lines and sparse planar hatching.
    path('M23 334L45 323L66 327L87 317L119 321L147 334L169 329L180 331L208 317'
         'L231 319L249 310L277 318M23 355L40 347L59 349L78 342L102 347L112 343L147 334'
         'M78 342L78 353L51 360L43 369M102 347L114 360L104 369'
         'M23 369L63 367L79 370H115L135 358L172 352L186 343L208 340L231 319'
         'M277 339L263 337L249 343L228 345L214 356L192 359L177 367L151 368'
         'M249 343L252 353L270 357L277 364M214 356L227 368H277'
         'M172 352L184 357L192 359M40 347L34 337L45 323', width=1.65)
    hatch((45, 323), (66, 327), (39, 339), 11, OLIVE)
    hatch((87, 317), (116, 321), (84, 337), 13, OLIVE)
    hatch((78, 354), (106, 349), (113, 360), 11)
    hatch((116, 369), (149, 367), (175, 352), 17, OLIVE)
    hatch((188, 350), (221, 343), (235, 326), 12)
    hatch((254, 352), (276, 360), (276, 348), 10, OLIVE)
    path('M49 339L57 336L65 337M52 360L62 359M89 329L107 330L115 333M123 346L139 341'
         'M161 342L172 339M198 331L210 325M234 331L248 326L255 327M235 361L248 360',
         OLIVE, 1.0, register=True)
    label('TITAN’S SCREAM', [27, 492, 246, 24], 100, 'display')
    return {'canvas': [WIDTH, HEIGHT], 'shapes': shapes, 'texts': texts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pack', type=Path)
    parser.add_argument('--fonts', type=Path, default=Path('C:/Windows/Fonts'))
    args = parser.parse_args()
    pack = args.pack
    visual_path = pack / 'visual' / 'visual.json'
    visual = json.loads(visual_path.read_text(encoding='utf-8'))
    visual['render'].update(body_top='#9DB875', body_bottom='#91AB6C', silk=INK,
                            knob_cap='#242C26', knob_skirt='#171F19', pointer='#EDF0D7',
                            grain=0.22, seed=8083)
    with TTFont(args.fonts / 'arialbd.ttf') as bold, TTFont(args.fonts / 'ARIALNB.TTF') as display:
        artwork = build(draw(visual), {'bold': bold, 'display': display})
    (pack / visual['artwork']).write_text(artwork, encoding='utf-8')
    visual_path.write_text(json.dumps(visual, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
