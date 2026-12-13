"""Local programmatic 2-Color (B) & 3-Color (C) Japanese Screenprint pedal renderer for SUKI CHAN.

Preserves the exact expressive ink-lineart + solid hair/skirt silkscreen look from B & C,
polishes minor JPEG threshold blemishes (stray cheek/blouse dust, ragged skirt edge),
converts every flat spot-color ink plate into clean vector SVG `<path>`s, and renders
real physical `edge=cast` powder-coated pedals via `PedalHostCheck --panel`.

Zero cloud image generation. Does NOT modify `Pedal Pack/` or `version.json`.
Outputs stay strictly inside:
    build/previews/suki-chan-preview/screenprint-bc/
"""
from __future__ import annotations

import collections
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import contourpy
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

REPO_ROOT = Path(__file__).resolve().parents[2]
MAKE_ARTWORK = REPO_ROOT / "tools" / "make_panel_artwork.py"
HOST_CHECK = REPO_ROOT / "build" / "PedalHostCheck_artefacts" / "Release" / "PedalHostCheck.exe"
SOURCE_PACK = REPO_ROOT / "Pedal Pack" / "Paul Cochrane Timmy V2"
SRC_CHAR = Path(__file__).resolve().parent / "suki-chan-character.jpg"
OUT_ROOT = REPO_ROOT / "build" / "previews" / "suki-chan-preview" / "screenprint-bc"

# Enclosure geometry (70 x 120 x 36 mm die-cast box)
WIDTH_MM = 70.0
HEIGHT_MM = 120.0
DEPTH_MM = 36.0
CORNER_R_MM = 5.0
BEVEL_MM = 2.8

CANVAS_W = 300.0
CANVAS_H = round(CANVAS_W * HEIGHT_MM / WIDTH_MM, 4)  # 514.2857

# Authentic screenprint 2nd/3rd-ink registration offset (~0.16 mm in 300-unit face space)
REG_X = 0.42
REG_Y = -0.28

KNOB_SIZE_NORM = 0.214
KNOB_POS = {
    "aux2": (0.224, 0.126),  # VOLUME
    "gain": (0.776, 0.126),  # GAIN
    "aux1": (0.224, 0.276),  # BASS
    "tone": (0.776, 0.276),  # TREBLE
}
KNOB_LABELS = {
    "aux2": "VOLUME",
    "gain": "GAIN",
    "aux1": "BASS",
    "tone": "TREBLE",
}

TOGGLE_VISUAL_CENTER = (0.500, 0.202)
TOGGLE_SIZE_NORM = 0.236
TOGGLE_POS_COMPENSATED = (
    round(TOGGLE_VISUAL_CENTER[0] + 0.275 * TOGGLE_SIZE_NORM, 4),
    TOGGLE_VISUAL_CENTER[1],
)

LED_POS = (0.500, 0.074)
JACK_Y_NORM = 0.715
STOMP_POS = (0.500, 0.884)
FOOTSWITCH_SIZE_NORM = 0.194


def make_rounded_outline(w_mm: float, h_mm: float, r_mm: float, segs: int = 16) -> list[list[float]]:
    rx = r_mm / w_mm
    ry = r_mm / h_mm
    corners = [
        (1.0 - rx, ry, -math.pi / 2.0, 0.0),
        (1.0 - rx, 1.0 - ry, 0.0, math.pi / 2.0),
        (rx, 1.0 - ry, math.pi / 2.0, math.pi),
        (rx, ry, math.pi, 1.5 * math.pi),
    ]
    pts: list[list[float]] = []
    for cx, cy, a0, a1 in corners:
        for i in range(segs + 1):
            t = a0 + (a1 - a0) * (i / segs)
            pts.append([
                max(0.0, min(1.0, round(cx + rx * math.cos(t), 5))),
                max(0.0, min(1.0, round(cy + ry * math.sin(t), 5))),
            ])
    return pts


def remove_small_islands(mask: np.ndarray, min_pixels: int) -> np.ndarray:
    labeled, num = ndimage.label(mask)
    if num == 0:
        return mask
    sizes = ndimage.sum(mask, labeled, range(1, num + 1))
    keep = np.zeros(num + 1, dtype=bool)
    for idx, sz in enumerate(sizes, start=1):
        if sz >= min_pixels:
            keep[idx] = True
    return keep[labeled]


def rdp_simplify(pts: np.ndarray, eps: float) -> np.ndarray:
    n = len(pts)
    if n <= 3:
        return pts
    keep = np.zeros(n, dtype=bool)
    keep[0] = True
    keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        i0, i1 = stack.pop()
        if i1 <= i0 + 1:
            continue
        a = pts[i0]
        b = pts[i1]
        ab = b - a
        ab_len2 = float(ab[0] * ab[0] + ab[1] * ab[1])
        seg = pts[i0 + 1 : i1]
        if ab_len2 < 1e-12:
            d2 = np.sum((seg - a) ** 2, axis=1)
        else:
            t = np.clip(np.sum((seg - a) * ab, axis=1) / ab_len2, 0.0, 1.0)
            proj = a + t[:, None] * ab
            d2 = np.sum((seg - proj) ** 2, axis=1)
        idx = int(np.argmax(d2))
        if d2[idx] > eps * eps:
            mid = i0 + 1 + idx
            keep[mid] = True
            stack.append((i0, mid))
            stack.append((mid, i1))
    return pts[keep]


def polygon_area(pts: np.ndarray) -> float:
    x, y = pts[:, 0], pts[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def mask_to_svg_path(
    mask_bool: np.ndarray,
    tx_scale: float,
    tx_x0: float,
    tx_y0: float,
    up_scale: int = 3,
    smooth_sigma: float = 1.15,
    rdp_eps_src: float = 0.42,
    min_area_src: float = 2.5,
) -> str:
    """Upsample a boolean ink plate, smooth iso-contour, and trace into crisp SVG Bezier paths."""
    sh, sw = mask_bool.shape
    uh, uw = sh * up_scale, sw * up_scale
    up = np.array(
        Image.fromarray(np.where(mask_bool, 255, 0).astype(np.uint8), mode="L").resize(
            (uw, uh), Image.Resampling.BILINEAR
        ),
        dtype=np.float32,
    ) / 255.0

    pad = 2
    padded = np.pad(up, pad_width=pad, mode="constant", constant_values=0.0)
    if smooth_sigma > 0:
        padded = ndimage.gaussian_filter(padded, sigma=smooth_sigma)

    cg = contourpy.contour_generator(z=padded)
    lines = cg.lines(0.5)

    subpaths: list[str] = []
    for line in lines:
        if len(line) < 4:
            continue
        pts = (line - pad) / up_scale
        if np.hypot(*(pts[0] - pts[-1])) < 1e-3:
            pts = pts[:-1]
        if len(pts) < 3:
            continue
        if abs(polygon_area(pts)) < min_area_src:
            continue

        d0 = np.sum((pts - pts[0]) ** 2, axis=1)
        far = int(np.argmax(d0))
        if far > 1 and far < len(pts) - 1:
            part1 = rdp_simplify(pts[: far + 1], rdp_eps_src)
            part2 = rdp_simplify(np.vstack([pts[far:], pts[0:1]]), rdp_eps_src)
            simp = np.vstack([part1[:-1], part2[:-1]])
        else:
            simp = rdp_simplify(np.vstack([pts, pts[0:1]]), rdp_eps_src)[:-1]
        if len(simp) < 3:
            continue

        fx = simp[:, 0] * tx_scale + tx_x0
        fy = simp[:, 1] * tx_scale + tx_y0
        m = len(simp)
        cmds = [f"M {fx[0]:.2f} {fy[0]:.2f}"]
        for i in range(m):
            p_prev = (fx[(i - 1) % m], fy[(i - 1) % m])
            p0 = (fx[i], fy[i])
            p1 = (fx[(i + 1) % m], fy[(i + 1) % m])
            p_next = (fx[(i + 2) % m], fy[(i + 2) % m])

            v_in = (p0[0] - p_prev[0], p0[1] - p_prev[1])
            v_seg = (p1[0] - p0[0], p1[1] - p0[1])
            v_out = (p_next[0] - p1[0], p_next[1] - p1[1])
            l_in = math.hypot(*v_in)
            l_seg = math.hypot(*v_seg)
            l_out = math.hypot(*v_out)

            cos0 = (v_in[0] * v_seg[0] + v_in[1] * v_seg[1]) / max(l_in * l_seg, 1e-6)
            cos1 = (v_seg[0] * v_out[0] + v_seg[1] * v_out[1]) / max(l_seg * l_out, 1e-6)
            s0 = 0.14 * max(0.0, (cos0 + 0.25) / 1.25)
            s1 = 0.14 * max(0.0, (cos1 + 0.25) / 1.25)

            c1x = p0[0] + (p1[0] - p_prev[0]) * s0
            c1y = p0[1] + (p1[1] - p_prev[1]) * s0
            c2x = p1[0] - (p_next[0] - p0[0]) * s1
            c2y = p1[1] - (p_next[1] - p0[1]) * s1
            cmds.append(f"C {c1x:.2f} {c1y:.2f} {c2x:.2f} {c2y:.2f} {p1[0]:.2f} {p1[1]:.2f}")
        cmds.append("Z")
        subpaths.append(" ".join(cmds))

    return " ".join(subpaths)


def extract_bc_plates(src_path: Path) -> dict[str, np.ndarray]:
    """Extract clean, high-fidelity B (2-color) & C (3-color) screenprint plates from suki-chan-character.jpg.

    Faithfully preserves the exact face/eyes/bangs/uniform ink work of B & C while removing
    minor JPEG dust specks (left-cheek dash, stray blouse dots, ragged skirt highlight).
    """
    src = Image.open(src_path).convert("RGB")
    sw, sh = src.size
    arr = np.array(src, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b

    # 1. Estimate smooth vertical sky background B(y)
    ys = np.linspace(0.0, 1.0, sh, dtype=np.float32)
    margin_rgb = 0.5 * (arr[:, :24, :].mean(axis=1) + arr[:, -24:, :].mean(axis=1))
    sky_coeffs = [np.polyfit(ys, margin_rgb[:, c], deg=2) for c in range(3)]
    sky_col = np.stack([np.clip(np.polyval(sky_coeffs[c], ys), 0.0, 255.0) for c in range(3)], axis=1)
    bg = np.repeat(sky_col[:, None, :], sw, axis=1)
    diff = np.linalg.norm(arr - bg, axis=2)

    # 2. Exterior BFS flood-fill + trapped hair sky pockets
    is_sky = diff < 15.0
    visited = np.zeros((sh, sw), dtype=bool)
    q: collections.deque[tuple[int, int]] = collections.deque()
    for x in range(sw):
        if is_sky[0, x] and not visited[0, x]:
            visited[0, x] = True
            q.append((0, x))
    for y in range(sh):
        for x in (0, sw - 1):
            if is_sky[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < sh and 0 <= nx < sw and not visited[ny, nx] and is_sky[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    y_grid, x_grid = np.mgrid[0:sh, 0:sw]
    trapped_hair_sky = (y_grid < 422) & (diff < 28.0) & ((b - r) > 14.0)
    fg = ~(visited | trapped_hair_sky)
    fg = remove_small_islands(fg, min_pixels=12)

    # 3. Yellow Ribbon Bow plate
    ribbon_raw = (
        fg
        & (y_grid >= 495)
        & (y_grid <= 760)
        & (x_grid >= 95)
        & (x_grid <= 295)
        & ((r - b) > 22.0)
        & ((g - b) > 14.0)
        & (luma > 115.0)
    )
    ribbon = ndimage.binary_closing(ribbon_raw, iterations=2)
    ribbon = ndimage.binary_fill_holes(ribbon)
    ribbon = remove_small_islands(ribbon, min_pixels=120)

    # 4. Pleated Skirt plate (clean solid mass without ragged left-edge white blotch)
    skirt_raw = (
        fg
        & (y_grid >= 838)
        & (luma < 158.0)
        & ((b - r) > 2.5)
    )
    skirt = ndimage.binary_closing(skirt_raw, iterations=3)
    skirt = ndimage.binary_fill_holes(skirt)
    skirt = remove_small_islands(skirt, min_pixels=180)
    # Keep warm skin forearm strictly excluded from skirt!
    skin_arm = fg & (y_grid >= 830) & (x_grid >= 175) & (x_grid <= 305) & (luma > 155.0) & ((r - b) > 2.0)
    skin_arm = ndimage.binary_closing(skin_arm, iterations=2)
    skirt = skirt & ~skin_arm

    # 5. Dark Hair solid mass plate (exact expressive bangs & bob silhouette)
    hair_raw = (
        fg
        & (y_grid < 438)
        & (luma < 142.0)
        & ~((y_grid >= 210) & (y_grid <= 365) & (x_grid >= 180) & (x_grid <= 375) & (luma > 92.0))
    )
    eye_zone = (y_grid >= 215) & (y_grid <= 305) & (x_grid >= 185) & (x_grid <= 365)
    hair_solid = hair_raw & ~eye_zone
    hair_crown = ndimage.binary_closing(hair_solid, iterations=1)
    hair_solid = hair_solid | (hair_crown & (luma < 168.0) & ~eye_zone)
    hair_solid = remove_small_islands(hair_solid, min_pixels=12)

    # 6. Crisp Screenprint Ink Lineart (Multi-scale DoG — exact B & C face/uniform expression!)
    luma_s = ndimage.gaussian_filter(luma, sigma=0.65)
    local_bg = ndimage.gaussian_filter(luma, sigma=3.2)
    darkness = local_bg - luma_s

    face_zone = (y_grid >= 195) & (y_grid <= 385) & (x_grid >= 175) & (x_grid <= 385)
    collar_zone = (y_grid >= 415) & (y_grid <= 700) & (x_grid >= 165) & (x_grid <= 485)

    line_face = face_zone & fg & ((darkness > 11.5) | (luma_s < 112.0))
    # Preserve crisp eye specular catchlight dots
    eye_highlight = eye_zone & (luma_s > 175.0)
    line_face = line_face & ~eye_highlight
    # Polish: remove only the tiny stray broken dash on left cheek (x=205..232, y=312..346)
    cheek_stray = (y_grid >= 312) & (y_grid <= 346) & (x_grid >= 205) & (x_grid <= 232) & (darkness < 20.0)
    line_face = line_face & ~cheek_stray

    line_body = (~face_zone) & fg & (darkness > 10.8)
    # Crisp 2px outer contour
    fg_eroded = ndimage.binary_erosion(fg, iterations=2)
    outer_contour = fg & ~fg_eroded
    # Sailor collar double stripes
    collar_stripes = collar_zone & fg & (darkness > 7.5) & (luma_s < 195.0) & ~ribbon

    lineart = (line_face | line_body | collar_stripes | outer_contour) & fg
    # Clean stray micro-specks on lower blouse (y > 600) while keeping delicate facial strokes intact
    lineart_face = remove_small_islands(lineart & face_zone, min_pixels=5)
    lineart_rest = remove_small_islands(lineart & (~face_zone), min_pixels=14)
    lineart = lineart_face | lineart_rest

    # Primary deep-navy plate = solid hair + solid skirt + crisp lineart
    navy_plate = hair_solid | skirt | lineart

    # 7. Flat Cel-Shadow Sky-Blue Uniform plate (for Style C 3-color print)
    uniform_zone = fg & (y_grid >= 412) & ~ribbon & ~skirt & ~hair_solid
    is_cool_blue = (b - r) > 12.0
    sky_plate = uniform_zone & is_cool_blue & (luma < 216.0)
    sky_plate = ndimage.binary_opening(sky_plate, iterations=1)
    sky_plate = ndimage.binary_closing(sky_plate, iterations=2)
    sky_plate = remove_small_islands(sky_plate, min_pixels=70)
    # Exclude skin forearm cleanly from sky plate
    sky_plate = sky_plate & ~skin_arm

    return {
        "navy": navy_plate,
        "ribbon": ribbon,
        "sky": sky_plate,
        "sw": sw,
        "sh": sh,
    }


# ---------------------------------------------------------------------------
# Pedal Visual Configurations (B 2-Color & C 3-Color on Realistic Powder-Coat)
# ---------------------------------------------------------------------------

CONCEPTS = {
    "b_2color_porcelain": {
        "title": "B1. 2-Color Screenprint (Cool Porcelain Shell)",
        "subtitle": "2 专色丝印（实心发裙 + 锐利五官线稿 + 缎带金）· 冷瓷白粉体壳（肤色与衬衫透底漆）",
        "mode": "B",
        "body_top": "#e6edf3",
        "body_bottom": "#d6e0ea",
        "ink_navy": "#1a304b",   # HSV sat 0.65 > 0.22 -> full ink relief
        "ink_gold": "#d3941c",   # HSV sat 0.86 > 0.22 -> full ink relief
        "ink_sky": None,
        "knob_cap": "#f4f1e8",
        "knob_skirt": "#20364f",
        "pointer": "#d3941c",
        "led_color": "#ffd552",
        "seed": 5401,
    },
    "c_3color_porcelain": {
        "title": "C1. 3-Color Screenprint (Cool Porcelain Shell)",
        "subtitle": "3 专色丝印（增加平涂晴空蓝衣褶专色版 · 零渐变）· 冷瓷白粉体壳",
        "mode": "C",
        "body_top": "#e6edf3",
        "body_bottom": "#d6e0ea",
        "ink_navy": "#1a304b",
        "ink_gold": "#d3941c",
        "ink_sky": "#81bde0",    # HSV sat 0.42 > 0.22 -> full ink relief!
        "knob_cap": "#f4f1e8",
        "knob_skirt": "#20364f",
        "pointer": "#d3941c",
        "led_color": "#ffd552",
        "seed": 5402,
    },
    "b_2color_ceramic": {
        "title": "B2. 2-Color Screenprint (Warm Ceramic Shell)",
        "subtitle": "2 专色丝印 · 暖米瓷粉体壳（复古日系精品单块漆面质感，肤色更温润）",
        "mode": "B",
        "body_top": "#ede8de",
        "body_bottom": "#dfd8ca",
        "ink_navy": "#1a304b",
        "ink_gold": "#cf9019",
        "ink_sky": None,
        "knob_cap": "#f5f1e7",
        "knob_skirt": "#20364f",
        "pointer": "#cf9019",
        "led_color": "#ffd552",
        "seed": 5403,
    },
    "c_3color_ceramic": {
        "title": "C2. 3-Color Screenprint (Warm Ceramic Shell)",
        "subtitle": "3 专色丝印（平涂晴空蓝 + 深海蓝 + 缎带金）· 暖米瓷粉体壳",
        "mode": "C",
        "body_top": "#ede8de",
        "body_bottom": "#dfd8ca",
        "ink_navy": "#1a304b",
        "ink_gold": "#cf9019",
        "ink_sky": "#7db9dc",
        "knob_cap": "#f5f1e7",
        "knob_skirt": "#20364f",
        "pointer": "#cf9019",
        "led_color": "#ffd552",
        "seed": 5404,
    },
}


def build_sparkle_path(cx: float, cy: float, r: float) -> str:
    ri = r * 0.27
    pts = [
        (cx, cy - r), (cx + ri, cy - ri), (cx + r, cy), (cx + ri, cy + ri),
        (cx, cy + r), (cx - ri, cy + ri), (cx - r, cy), (cx - ri, cy - ri),
    ]
    return "M " + " L ".join(f"{x:.2f} {y:.2f}" for x, y in pts) + " Z"


def build_panel_recipe(
    cfg: dict,
    navy_d: str,
    ribbon_d: str,
    sky_d: str,
) -> dict:
    ink1 = cfg["ink_navy"]
    ink2 = cfg["ink_gold"]
    ink_sky = cfg["ink_sky"]

    shapes: list[dict] = []
    texts: list[dict] = []
    gradients = [
        {
            "tag": "linearGradient",
            "id": "ledBezelGrad",
            "x1": "15%",
            "y1": "10%",
            "x2": "85%",
            "y2": "90%",
            "stops": [
                ["0%", "#d2d7dc", "1.0"],
                ["42%", "#858d94", "1.0"],
                ["78%", "#4d555d", "1.0"],
                ["100%", "#706e69", "1.0"],
            ],
        }
    ]

    # --- 1. Minimalist Flat Silkscreen Diagonal Horizon Accent (behind character, ZERO gradient fill!) ---
    # Sweeps only across the left side up to the character silhouette so it never crosses her blouse/face!
    # Left segment: x=16..152, plus subtle short continuation behind right collar x=260..284
    x_l, y_l = 16.0, 358.0
    x_mid, y_mid = 132.0, 326.0
    shapes.append({
        "tag": "line",
        "x1": f"{x_l + REG_X:.2f}",
        "y1": f"{y_l - 4.5 + REG_Y:.2f}",
        "x2": f"{x_mid + REG_X:.2f}",
        "y2": f"{y_mid - 4.5 + REG_Y:.2f}",
        "stroke": ink2,
        "stroke-width": "1.55",
        "stroke-linecap": "round",
    })
    shapes.append({
        "tag": "line",
        "x1": f"{x_l:.2f}",
        "y1": f"{y_l:.2f}",
        "x2": f"{x_mid:.2f}",
        "y2": f"{y_mid:.2f}",
        "stroke": ink1,
        "stroke-width": "1.35",
        "stroke-linecap": "round",
    })
    shapes.append({
        "tag": "line",
        "x1": f"{x_l:.2f}",
        "y1": f"{y_l + 5.0:.2f}",
        "x2": f"{x_mid - 14.0:.2f}",
        "y2": f"{y_mid + 8.8:.2f}",
        "stroke": ink1,
        "stroke-width": "0.95",
        "stroke-linecap": "round",
        "stroke-opacity": "0.60",
    })

    # --- 2. Screenprint Character Plates (order: 3rd Sky Plate -> 2nd Gold Bow -> 1st Deep Navy Ink) ---
    if cfg["mode"] == "C" and ink_sky and sky_d:
        shapes.append({
            "tag": "path",
            "d": sky_d,
            "fill": ink_sky,
            "fill-rule": "evenodd",
            "transform": f"translate({-REG_X * 0.7:.2f} {REG_Y * 0.8:.2f})",
        })
    shapes.append({
        "tag": "path",
        "d": ribbon_d,
        "fill": ink2,
        "fill-rule": "evenodd",
        "transform": f"translate({REG_X:.2f} {REG_Y:.2f})",
    })
    shapes.append({
        "tag": "path",
        "d": navy_d,
        "fill": ink1,
        "fill-rule": "evenodd",
    })

    # --- 3. Upper-Right Corner Accent Lines ---
    shapes.append({
        "tag": "line",
        "x1": f"{252.0 + REG_X:.2f}",
        "y1": f"{12.0 + REG_Y:.2f}",
        "x2": f"{288.0 + REG_X:.2f}",
        "y2": f"{38.0 + REG_Y:.2f}",
        "stroke": ink2,
        "stroke-width": "1.4",
        "stroke-linecap": "round",
    })
    shapes.append({
        "tag": "line",
        "x1": "260.0",
        "y1": "12.0",
        "x2": "288.0",
        "y2": "32.2",
        "stroke": ink1,
        "stroke-width": "1.1",
        "stroke-linecap": "round",
    })

    # --- 4. Top-Center 9V DC & Physical Metallic LED Bezel ---
    texts.append({
        "font": "label",
        "text": "9V DC",
        "box": [128.0, 16.5, 44.0, 6.6],
        "fill": ink1,
        "tracking": 120,
    })
    led_cx = LED_POS[0] * CANVAS_W
    led_cy = LED_POS[1] * CANVAS_H
    shapes.extend([
        {
            "tag": "circle",
            "cx": f"{led_cx + 1.1:.2f}",
            "cy": f"{led_cy + 2.4:.2f}",
            "r": "7.8",
            "fill": "#000000",
            "fill-opacity": "0.28",
        },
        {
            "tag": "circle",
            "cx": f"{led_cx:.2f}",
            "cy": f"{led_cy:.2f}",
            "r": "7.6",
            "fill": "url(#ledBezelGrad)",
            "stroke": "#26313c",
            "stroke-width": "0.7",
        },
        {
            "tag": "circle",
            "cx": f"{led_cx:.2f}",
            "cy": f"{led_cy:.2f}",
            "r": "4.9",
            "fill": "#192028",
        },
    ])

    # --- 5. Compact 2x2 Knob Scales & Labels ---
    r_knob = (KNOB_SIZE_NORM * CANVAS_W) / 2.0
    r_arc = r_knob + 5.6
    for ctrl_id in ("aux2", "gain", "aux1", "tone"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        a0 = math.radians(-135.0 - 90.0)
        a1 = math.radians(135.0 - 90.0)
        x0, y0 = cx + r_arc * math.cos(a0), cy + r_arc * math.sin(a0)
        x1, y1 = cx + r_arc * math.cos(a1), cy + r_arc * math.sin(a1)
        shapes.append({
            "tag": "path",
            "d": f"M {x0:.2f} {y0:.2f} A {r_arc:.2f} {r_arc:.2f} 0 1 1 {x1:.2f} {y1:.2f}",
            "fill": "none",
            "stroke": ink1,
            "stroke-width": "0.9",
            "stroke-opacity": "0.45",
        })
        for i in range(11):
            deg = -135.0 + i * 27.0
            rad = math.radians(deg - 90.0)
            if i in (0, 5, 10):
                dx = cx + (r_arc + 0.4) * math.cos(rad) + REG_X
                dy = cy + (r_arc + 0.4) * math.sin(rad) + REG_Y
                r_dot = 2.1 if i == 5 else 1.7
                shapes.append({
                    "tag": "circle",
                    "cx": f"{dx:.2f}",
                    "cy": f"{dy:.2f}",
                    "r": f"{r_dot:.2f}",
                    "fill": ink2,
                })
            else:
                tx0 = cx + (r_arc - 1.1) * math.cos(rad)
                ty0 = cy + (r_arc - 1.1) * math.sin(rad)
                tx1 = cx + (r_arc + 1.9) * math.cos(rad)
                ty1 = cy + (r_arc + 1.9) * math.sin(rad)
                shapes.append({
                    "tag": "line",
                    "x1": f"{tx0:.2f}",
                    "y1": f"{ty0:.2f}",
                    "x2": f"{tx1:.2f}",
                    "y2": f"{ty1:.2f}",
                    "stroke": ink1,
                    "stroke-width": "1.05",
                    "stroke-linecap": "round",
                })

    for ctrl_id in ("aux2", "gain"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        texts.append({
            "font": "label",
            "text": KNOB_LABELS[ctrl_id],
            "box": [cx - 38.0, cy - r_knob - 18.2, 76.0, 8.2],
            "fill": ink1,
            "tracking": 120,
        })
    for ctrl_id in ("aux1", "tone"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        texts.append({
            "font": "label",
            "text": KNOB_LABELS[ctrl_id],
            "box": [cx - 38.0, cy + r_knob + 10.6, 76.0, 8.2],
            "fill": ink1,
            "tracking": 120,
        })

    # --- 6. Center 3-Way Clip Toggle Legend ---
    tcx = TOGGLE_VISUAL_CENTER[0] * CANVAS_W
    tcy = TOGGLE_VISUAL_CENTER[1] * CANVAS_H
    texts.append({
        "font": "label",
        "text": "CLIP",
        "box": [tcx - 20.0 + REG_X, tcy - 28.0 + REG_Y, 40.0, 7.0],
        "fill": ink2,
        "tracking": 130,
    })
    for dy_u, lbl in ((-10.8, "UP"), (0.0, "CTR"), (10.8, "DN")):
        y = tcy + dy_u
        shapes.append({
            "tag": "line",
            "x1": f"{tcx + 12.8:.2f}",
            "y1": f"{y:.2f}",
            "x2": f"{tcx + 17.0:.2f}",
            "y2": f"{y:.2f}",
            "stroke": ink1,
            "stroke-width": "1.05",
            "stroke-linecap": "round",
        })
        texts.append({
            "font": "label",
            "text": lbl,
            "box": [tcx + 19.5, y - 3.3, 24.0, 6.4],
            "fill": ink1,
            "tracking": 60,
            "align": "left",
        })

    # --- 7. Editorial Left-Aligned Title Block (SUKI CHAN / スキちゃん / OVERDRIVE) ---
    tx = 22.0
    shapes.append({
        "tag": "rect",
        "x": f"{tx:.2f}",
        "y": "224.0",
        "width": "62.0",
        "height": "15.0",
        "rx": "3.0",
        "fill": ink1,
    })
    texts.append({
        "font": "jp",
        "text": "スキちゃん",
        "box": [tx + 4.5, 227.2, 53.0, 8.6],
        "fill": cfg["body_top"],
        "tracking": 140,
    })
    shapes.append({
        "tag": "path",
        "d": build_sparkle_path(tx + 72.0 + REG_X, 231.5 + REG_Y, 3.4),
        "fill": ink2,
    })
    texts.append({
        "font": "brand",
        "text": "SUKI",
        "box": [tx, 248.0, 86.0, 21.5],
        "fill": ink1,
        "tracking": 110,
        "align": "left",
    })
    texts.append({
        "font": "brand",
        "text": "CHAN",
        "box": [tx, 275.0, 92.0, 21.5],
        "fill": ink1,
        "tracking": 110,
        "align": "left",
    })
    shapes.append({
        "tag": "rect",
        "x": f"{tx + REG_X:.2f}",
        "y": f"{303.0 + REG_Y:.2f}",
        "width": "42.0",
        "height": "2.8",
        "fill": ink2,
    })
    texts.append({
        "font": "label",
        "text": "OVERDRIVE",
        "box": [tx, 311.5, 84.0, 7.2],
        "fill": ink1,
        "tracking": 160,
        "align": "left",
    })

    shapes.append({"tag": "path", "d": build_sparkle_path(122.0 + REG_X, 214.0 + REG_Y, 2.6), "fill": ink2})
    shapes.append({"tag": "path", "d": build_sparkle_path(274.0 + REG_X, 228.0 + REG_Y, 3.1), "fill": ink2})
    shapes.append({"tag": "path", "d": build_sparkle_path(84.0 + REG_X, 392.0 + REG_Y, 2.9), "fill": ink2})

    # --- 8. Side Jack Indicators ---
    jy = JACK_Y_NORM * CANVAS_H
    shapes.append({
        "tag": "path",
        "d": f"M 18.5 {jy:.2f} L 24.5 {jy - 3.1:.2f} L 24.5 {jy + 3.1:.2f} Z",
        "fill": ink1,
    })
    texts.append({
        "font": "label",
        "text": "OUT",
        "box": [27.5, jy - 3.4, 24.0, 6.8],
        "fill": ink1,
        "tracking": 90,
        "align": "left",
    })
    shapes.append({
        "tag": "path",
        "d": f"M 275.5 {jy:.2f} L 281.5 {jy - 3.1:.2f} L 281.5 {jy + 3.1:.2f} Z",
        "fill": ink1,
    })
    texts.append({
        "font": "label",
        "text": "IN",
        "box": [254.0, jy - 3.4, 18.0, 6.8],
        "fill": ink1,
        "tracking": 90,
    })

    # --- 9. Factory Footer Badge ---
    shapes.append({
        "tag": "rect",
        "x": "101.0",
        "y": "489.0",
        "width": "98.0",
        "height": "11.5",
        "rx": "2.6",
        "fill": ink1,
    })
    texts.append({
        "font": "label",
        "text": "PEDAL LAB FACTORY",
        "box": [107.0, 491.7, 86.0, 6.0],
        "fill": cfg["body_top"],
        "tracking": 120,
    })

    return {
        "canvas": [CANVAS_W, CANVAS_H],
        "gradients": gradients,
        "shapes": shapes,
        "texts": texts,
    }


def build_visual_json(cfg: dict) -> dict:
    return {
        "version": 1,
        "fidelity": "prototype",
        "dimensions_mm": [WIDTH_MM, HEIGHT_MM, DEPTH_MM],
        "bevel_mm": BEVEL_MM,
        "outline": make_rounded_outline(WIDTH_MM, HEIGHT_MM, CORNER_R_MM, segs=16),
        "hardware": [
            {"id": "gain", "label": "Gain", "position": list(KNOB_POS["gain"]), "size": KNOB_SIZE_NORM},
            {"id": "aux1", "label": "Bass", "position": list(KNOB_POS["aux1"]), "size": KNOB_SIZE_NORM},
            {"id": "tone", "label": "Treble", "position": list(KNOB_POS["tone"]), "size": KNOB_SIZE_NORM},
            {"id": "aux2", "label": "Volume", "position": list(KNOB_POS["aux2"]), "size": KNOB_SIZE_NORM},
            {
                "id": "mode",
                "label": "Clip",
                "position": list(TOGGLE_POS_COMPENSATED),
                "size": TOGGLE_SIZE_NORM,
                "style": "toggle3",
            },
        ],
        "stomp": [STOMP_POS[0], STOMP_POS[1]],
        "led": [LED_POS[0], LED_POS[1]],
        "side_jacks": {"y": JACK_Y_NORM, "metal": "nickel"},
        "artwork": "visual/artwork.svg",
        "render": {
            "finish": "powder",
            "edge": "cast",
            "labels": "artwork",
            "body_top": cfg["body_top"],
            "body_bottom": cfg["body_bottom"],
            "silk": cfg["ink_navy"],
            "knob_style": "scalloped",
            "knob_cap": cfg["knob_cap"],
            "knob_skirt": cfg["knob_skirt"],
            "pointer": cfg["pointer"],
            "led_color": cfg["led_color"],
            "footswitch_style": "chrome",
            "footswitch_size": FOOTSWITCH_SIZE_NORM,
            "grain": 0.22,
            "seed": cfg["seed"],
        },
    }


def render_concept(name: str, cfg: dict, navy_d: str, ribbon_d: str, sky_d: str) -> Path:
    cdir = OUT_ROOT / name
    pdir = cdir / "pack"
    vdir = pdir / "visual"
    vdir.mkdir(parents=True, exist_ok=True)

    if not (pdir / "runtime").exists():
        shutil.copytree(SOURCE_PACK / "runtime", pdir / "runtime")
    for fname in ("pack.json", "Description.txt", "LICENSE", "thumbnail.png"):
        src_f = SOURCE_PACK / fname
        if src_f.exists() and not (pdir / fname).exists():
            shutil.copy2(src_f, pdir / fname)

    pj = json.loads((pdir / "pack.json").read_text(encoding="utf-8-sig"))
    pj["name"] = "SUKI CHAN"
    pj["manufacturer"] = "Pedal Lab Factory"
    (pdir / "pack.json").write_text(json.dumps(pj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    (vdir / "visual.json").write_text(
        json.dumps(build_visual_json(cfg), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    recipe = build_panel_recipe(cfg, navy_d, ribbon_d, sky_d)
    recipe_path = cdir / "panel-recipe.json"
    recipe_path.write_text(json.dumps(recipe, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    svg_out = vdir / "artwork.svg"
    subprocess.run(
        [
            sys.executable,
            str(MAKE_ARTWORK),
            str(recipe_path),
            "--font", "brand=C:/Windows/Fonts/segoeuib.ttf",
            "--font", "label=C:/Windows/Fonts/arialbd.ttf",
            "--font", "jp=C:/Windows/Fonts/YuGothB.ttc",
            "--output", str(svg_out),
        ],
        check=True,
    )

    render_dir = cdir / "renders"
    render_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(HOST_CHECK), "--panel", str(pdir), str(render_dir)], check=True)

    im2 = Image.open(render_dir / "front-2x.png").convert("RGBA")
    pad = 40
    board = Image.new("RGBA", (im2.width + pad * 2, im2.height + pad * 2), (54, 40, 29, 255))
    board.alpha_composite(im2, (pad, pad))
    out_board = OUT_ROOT / f"{name}-board-2x.png"
    board.save(out_board, optimize=True)
    print(f"PASS rendered real cast preview: {out_board}")
    return render_dir / "front-2x.png"


def build_sheets(front_paths: list[tuple[str, dict, Path]]) -> None:
    """Build 2x2 full pedal comparison sheet and 1:1 close-up detail inspection sheet."""
    ims = [Image.open(p).convert("RGBA") for _, _, p in front_paths]
    pw, ph = ims[0].size
    pad_x = 40
    pad_y = 64
    header_h = 84
    label_h = 68

    # 4-across panoramic lineup (so B1, C1, B2, C2 are directly comparable side-by-side)
    total_w = pad_x * 5 + pw * 4
    total_h = header_h + ph + label_h + 24
    sheet = Image.new("RGBA", (total_w, total_h), (48, 36, 27, 255))
    draw = ImageDraw.Draw(sheet, "RGBA")
    font_h1 = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 34)
    font_h2 = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 21)
    font_sub = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 16)

    draw.text(
        (pad_x, 24),
        "SUKI CHAN — Style B (2-Color) & Style C (3-Color) Vector Screenprint on Real Cast Enclosure",
        font=font_h1,
        fill=(244, 240, 232, 255),
    )

    for i, ((_, cfg, _), im) in enumerate(zip(front_paths, ims)):
        x = pad_x + i * (pw + pad_x)
        y = header_h
        sheet.alpha_composite(im, (x, y))
        draw.text((x + 12, y + ph + 12), cfg["title"], font=font_h2, fill=(244, 212, 126, 255))
        draw.text((x + 12, y + ph + 40), cfg["subtitle"], font=font_sub, fill=(226, 224, 218, 255))

    lineup_path = OUT_ROOT / "suki-chan-bc-lineup.png"
    sheet.save(lineup_path, optimize=True)
    print(f"PASS saved lineup: {lineup_path}")

    # 1:1 detail crop focusing on B1 vs C1 (Cool Porcelain) and B2 vs C2 (Warm Ceramic)
    crops = []
    for _, cfg, p in front_paths[:2]:
        im = Image.open(p).convert("RGBA")
        w, h = im.size
        box = (int(w * 0.14), int(h * 0.36), int(w * 0.86), int(h * 0.90))
        bg = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]), (48, 36, 27, 255))
        bg.alpha_composite(im.crop(box))
        crops.append((cfg["title"], bg))

    cw, ch = crops[0][1].size
    dp = 30
    det = Image.new("RGBA", (dp * 3 + cw * 2, ch + 100), (40, 30, 22, 255))
    ddraw = ImageDraw.Draw(det, "RGBA")
    ddraw.text((dp, 20), "1:1 Silkscreen Lineart & Powder-Coat Detail (Style B 2-Color vs Style C 3-Color)", font=font_h2, fill=(244, 240, 232, 255))
    for i, (t, cim) in enumerate(crops):
        x = dp + i * (cw + dp)
        det.alpha_composite(cim, (x, 58))
        ddraw.text((x + 6, 58 + ch + 8), t, font=font_sub, fill=(244, 212, 126, 255))

    det_path = OUT_ROOT / "suki-chan-bc-detail.png"
    det.save(det_path, optimize=True)
    print(f"PASS saved detail: {det_path}")


def main() -> None:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    plates = extract_bc_plates(SRC_CHAR)

    sw, sh = plates["sw"], plates["sh"]
    char_h_u = 313.0
    tx_scale = char_h_u / sh
    char_x0_u = 112.0
    char_y0_u = 191.0

    # Clip bottom cleanly at flat cast top face (y=503.5 in face units)
    max_y_src = int(round((503.5 - char_y0_u) / tx_scale))

    def clip_plate(m: np.ndarray) -> np.ndarray:
        c = m.copy()
        if max_y_src < c.shape[0]:
            c[max_y_src:, :] = False
        return c

    navy_d = mask_to_svg_path(clip_plate(plates["navy"]), tx_scale, char_x0_u, char_y0_u, up_scale=3, smooth_sigma=1.0, rdp_eps_src=0.38, min_area_src=2.0)
    ribbon_d = mask_to_svg_path(clip_plate(plates["ribbon"]), tx_scale, char_x0_u, char_y0_u, up_scale=3, smooth_sigma=1.15, rdp_eps_src=0.55, min_area_src=8.0)
    sky_d = mask_to_svg_path(clip_plate(plates["sky"]), tx_scale, char_x0_u, char_y0_u, up_scale=3, smooth_sigma=1.25, rdp_eps_src=0.60, min_area_src=12.0)

    front_paths: list[tuple[str, dict, Path]] = []
    for name, cfg in CONCEPTS.items():
        fp = render_concept(name, cfg, navy_d, ribbon_d, sky_d)
        front_paths.append((name, cfg, fp))

    build_sheets(front_paths)
    print("ALL DONE.")


if __name__ == "__main__":
    main()
