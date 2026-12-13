"""Build transparent, font-independent panel SVGs from reusable layout recipes.

Authoring dependency: fonttools. Fonts are local inputs, never copied to packs.
Runtime output contains only paths, simple SVG shapes and gradients, no fonts or bitmaps.
"""
import argparse
import html
import json
from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.transformPen import TransformPen


def text_paths(item, font):
    glyphs, cmap = font.getGlyphSet(), font.getBestCmap()
    pen = SVGPathPen(glyphs)
    cursor = 0
    bounds = []
    for character in item['text']:
        name = cmap.get(ord(character))
        if name is None:
            raise ValueError(f'Font has no glyph for {character!r}')
        glyph = glyphs[name]
        glyph.draw(TransformPen(pen, (1, 0, 0, 1, cursor, 0)))
        box = BoundsPen(glyphs)
        glyph.draw(box)
        if box.bounds:
            x0, y0, x1, y1 = box.bounds
            bounds.append((x0 + cursor, y0, x1 + cursor, y1))
        cursor += glyph.width + item.get('tracking', 0)
    if not bounds:
        raise ValueError('Text must contain visible glyphs')
    x0, y0 = min(b[0] for b in bounds), min(b[1] for b in bounds)
    x1, y1 = max(b[2] for b in bounds), max(b[3] for b in bounds)
    x, y, width, height = item['box']
    sx, sy = width / (x1 - x0), height / (y1 - y0)
    if item.get('fit', 'contain') == 'contain':
        sx = sy = min(sx, sy)
    # Optional 'align': 'left' pins the ink to the box's left edge (legend columns).
    tx = (x if item.get('align') == 'left' else x + (width - (x1-x0)*sx)/2) - x0*sx
    ty = y + (height - (y1-y0)*sy)/2 + y1*sy
    rotation = ''
    if 'rotate_deg' in item:
        rotation = f'rotate({float(item["rotate_deg"]):.5f} {x+width/2:.5f} {y+height/2:.5f}) '
    return (f'<path fill="{html.escape(item["fill"])}" '
            f'transform="{rotation}matrix({sx:.7f} 0 0 {-sy:.7f} {tx:.7f} {ty:.7f})" '
            f'd="{pen.getCommands()}"/>')


def build(recipe, fonts):
    width, height = recipe['canvas']
    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                f'viewBox="0 0 {width} {height}">']
    gradients = recipe.get('gradients', [])
    if gradients:
        elements.append('<defs>')
        for item in gradients:
            if item['tag'] not in {'linearGradient', 'radialGradient'}:
                raise ValueError('Only linear and radial gradients are supported')
            attrs = ' '.join(f'{k}="{html.escape(str(v))}"' for k, v in item.items()
                             if k not in {'tag', 'stops'})
            elements.append(f'<{item["tag"]} {attrs}>')
            for offset, colour, opacity in item['stops']:
                elements.append(f'<stop offset="{offset}" stop-color="{html.escape(colour)}" '
                                f'stop-opacity="{opacity}"/>')
            elements.append(f'</{item["tag"]}>')
        elements.append('</defs>')
    for shape in recipe.get('shapes', []):
        if shape['tag'] not in {'rect', 'path', 'line', 'circle', 'ellipse'}:
            raise ValueError('Only simple vector shapes are supported')
        attrs = ' '.join(f'{k}="{html.escape(str(v))}"' for k, v in shape.items() if k != 'tag')
        elements.append(f'<{shape["tag"]} {attrs}/>')
    for item in recipe.get('texts', []):
        elements.append(text_paths(item, fonts[item['font']]))
    return '\n'.join(elements + ['</svg>']) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recipe', type=Path)
    parser.add_argument('--font', action='append', required=True, metavar='NAME=FILE')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    fonts = {}
    try:
        for entry in args.font:
            key, filename = entry.split('=', 1)
            fonts[key] = TTFont(filename, fontNumber=0)
        recipe = json.loads(args.recipe.read_text(encoding='utf-8-sig'))
        svg = build(recipe, fonts)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(svg, encoding='utf-8')
        print(f'PASS outlined panel artwork: {args.output}')
    finally:
        for font in fonts.values():
            font.close()


if __name__ == '__main__':
    main()
