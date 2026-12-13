"""Reusable Japanese 2-Color (Style B) & 3-Color (Style C) Silkscreen Character Style Toolkit.

Implements the official Pedal Lab Factory "-Chan / Screenprint Silhouette" reusable visual style
for `edge=cast` die-cast powder-coated guitar pedals:

  - Style B (`mode="2color"`):
      2-spot-color silkscreen — solid dark ink hair/garment masses + crisp ink lineart for
      expressive eyes/features/folds + 2nd spot-color accent plate (ribbon/bow/accessory),
      with skin and sunlit highlights knocked out directly to the real painted aluminum shell.

  - Style C (`mode="3color"`):
      3-spot-color cel-screenprint — adds a flat, zero-gradient 3rd spot-color cel-shadow plate
      (e.g. sky blue, coral, lavender) with authentic silkscreen registration offset, while
      keeping skin and bright highlights knocked out to the powder-coat finish.

All output ink plates are pure font-independent SVG `<path fill-rule="evenodd">` Cubic Bezier
vectors compatible with `tools/make_panel_artwork.py` and JUCE `edge=cast` (`makePaintRelief`
+ `makeInkWear`). Ink colors should keep HSV saturation > 0.22 to receive physical raised-ink
micro-texture in `makeInkWear`.

CLI usage (standalone character SVG plate generation):
    python tools/screenprint_style.py input.jpg --mode 2color --out-svg out.svg
"""
from __future__ import annotations

import argparse
import collections
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import contourpy
import numpy as np
from PIL import Image
from scipy import ndimage


# ---------------------------------------------------------------------------
# Reusable Palette & Style Presets
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ScreenprintPalette:
    """Flat spot-color silkscreen + powder-coat palette (all ink HSV sat > 0.22 for makeInkWear)."""
    name: str
    mode: str                 # "2color" (Style B) or "3color" (Style C)
    body_top: str             # Enclosure powder-coat top hex
    body_bottom: str          # Enclosure powder-coat bottom hex
    ink_primary: str          # Primary dark ink (hair, skirt, lineart, labels)
    ink_accent: str           # 2nd spot ink (ribbon, cardinal dots, accent bar)
    ink_cel: str | None       # 3rd spot ink for Style C flat cel-shadow (None for Style B)
    knob_cap: str
    knob_skirt: str
    pointer: str
    led_color: str
    reg_x: float = 0.42       # 2nd ink horizontal registration offset (~0.15 mm in 300-u face)
    reg_y: float = -0.28      # 2nd ink vertical registration offset


# Verified production presets (Style B & Style C on Cool Porcelain and Warm Ceramic powder-coat)
PRESET_B1_PORCELAIN = ScreenprintPalette(
    name="style-b-porcelain",
    mode="2color",
    body_top="#e6edf3",
    body_bottom="#d6e0ea",
    ink_primary="#1a304b",
    ink_accent="#4e96c8",
    ink_cel=None,
    knob_cap="#f4f1e8",
    knob_skirt="#20364f",
    pointer="#1a304b",
    led_color="#58d8ff",
)

PRESET_C1_PORCELAIN = ScreenprintPalette(
    name="style-c-porcelain",
    mode="3color",
    body_top="#e6edf3",
    body_bottom="#d6e0ea",
    ink_primary="#1a304b",
    ink_accent="#d3941c",
    ink_cel="#81bde0",
    knob_cap="#f4f1e8",
    knob_skirt="#20364f",
    pointer="#d3941c",
    led_color="#ffd552",
)

PRESET_B2_CERAMIC = ScreenprintPalette(
    name="style-b-ceramic",
    mode="2color",
    body_top="#ede8de",
    body_bottom="#dfd8ca",
    ink_primary="#1a304b",
    ink_accent="#cf9019",
    ink_cel=None,
    knob_cap="#f5f1e7",
    knob_skirt="#20364f",
    pointer="#cf9019",
    led_color="#ffd552",
)

PRESET_C2_CERAMIC = ScreenprintPalette(
    name="style-c-ceramic",
    mode="3color",
    body_top="#ede8de",
    body_bottom="#dfd8ca",
    ink_primary="#1a304b",
    ink_accent="#cf9019",
    ink_cel="#7db9dc",
    knob_cap="#f5f1e7",
    knob_skirt="#20364f",
    pointer="#cf9019",
    led_color="#ffd552",
)


@dataclass
class CharacterPlateConfig:
    """Normalized (0..1) region & threshold parameters for extracting clean B/C silkscreen plates.

    All boxes are normalized `(x0, y0, x1, y1)` in `[0, 1]` so the same config works across
    any source resolution. Defaults are tuned for portrait anime illustrations; override boxes
    or custom predicates for new characters (e.g. HIKARI CHAN, Kowai Chan, Mashumaro Chan).
    """
    bg_diff_thresh: float = 15.0
    trapped_bg_y_max: float = 0.412
    trapped_bg_diff_thresh: float = 28.0
    trapped_bg_blue_excess: float = 14.0

    # Region boxes in normalized (x0, y0, x1, y1)
    face_box: tuple[float, float, float, float] = (0.306, 0.190, 0.674, 0.376)
    eye_box: tuple[float, float, float, float] = (0.324, 0.210, 0.639, 0.298)
    collar_box: tuple[float, float, float, float] = (0.289, 0.405, 0.849, 0.684)
    accent_box: tuple[float, float, float, float] = (0.166, 0.483, 0.517, 0.742)
    hair_y_max: float = 0.428
    skirt_y_min: float = 0.818
    skin_arm_box: tuple[float, float, float, float] | None = (0.306, 0.810, 0.534, 1.000)

    # Optional list of normalized (x0, y0, x1, y1, max_darkness) boxes to suppress faint JPEG stray marks
    stray_suppress_boxes: list[tuple[float, float, float, float, float]] = field(
        default_factory=lambda: [(0.359, 0.305, 0.406, 0.338, 20.0)]
    )

    # Luminance & lineart thresholds
    hair_luma_max: float = 142.0
    hair_crown_luma_max: float = 168.0
    skirt_luma_max: float = 158.0
    face_darkness_thresh: float = 11.5
    face_luma_dark: float = 112.0
    eye_highlight_luma: float = 175.0
    body_darkness_thresh: float = 10.8
    collar_darkness_thresh: float = 7.5
    cel_luma_max: float = 216.0
    cel_blue_excess: float = 12.0

    # Optional custom accent/cel predicate hooks: fn(r, g, b, luma, fg, x_norm, y_norm) -> bool mask
    accent_predicate: Callable | None = None
    cel_predicate: Callable | None = None


# ---------------------------------------------------------------------------
# Morphology & Vector Tracing Primitives
# ---------------------------------------------------------------------------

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


def _box_mask(x_norm: np.ndarray, y_norm: np.ndarray, box: tuple[float, float, float, float]) -> np.ndarray:
    x0, y0, x1, y1 = box
    return (x_norm >= x0) & (x_norm <= x1) & (y_norm >= y0) & (y_norm <= y1)


def rdp_simplify(pts: np.ndarray, eps: float) -> np.ndarray:
    """Iterative Ramer-Douglas-Peucker polyline simplification."""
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


def _polygon_area(pts: np.ndarray) -> float:
    x, y = pts[:, 0], pts[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def mask_to_svg_path(
    mask_bool: np.ndarray,
    tx_scale: float,
    tx_x0: float,
    tx_y0: float,
    up_scale: int = 3,
    smooth_sigma: float = 1.05,
    rdp_eps_src: float = 0.40,
    min_area_src: float = 2.0,
) -> str:
    """Convert a boolean ink plate into a smooth, closed SVG Cubic Bezier `<path>` `d` string."""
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
        if abs(_polygon_area(pts)) < min_area_src:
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


# ---------------------------------------------------------------------------
# Reusable Plate Extraction Engine (Style B 2-Color & Style C 3-Color)
# ---------------------------------------------------------------------------

def extract_screenprint_plates(
    src_path: Path,
    cfg: CharacterPlateConfig | None = None,
) -> dict[str, np.ndarray]:
    """Segment a character illustration into clean B (2-color) & C (3-color) silkscreen plates.

    Returns dict with keys:
      - `primary` (bool HxW): solid dark hair/garment masses + crisp ink lineart
      - `accent`  (bool HxW): 2nd spot-color accent plate (ribbon/bow/accessory)
      - `cel`     (bool HxW): 3rd spot-color flat cel-shadow plate (used in Style C)
      - `fg`      (bool HxW): foreground silhouette mask
      - `sw`, `sh` (int): source image width and height
    """
    cfg = cfg or CharacterPlateConfig()
    src = Image.open(src_path).convert("RGB")
    sw, sh = src.size
    arr = np.array(src, dtype=np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    luma = 0.299 * r + 0.587 * g + 0.114 * b

    # 1. Estimate smooth vertical background gradient B(y) from left/right border strips
    ys = np.linspace(0.0, 1.0, sh, dtype=np.float32)
    strip = max(8, min(24, sw // 20))
    margin_rgb = 0.5 * (arr[:, :strip, :].mean(axis=1) + arr[:, -strip:, :].mean(axis=1))
    bg_coeffs = [np.polyfit(ys, margin_rgb[:, c], deg=2) for c in range(3)]
    bg_col = np.stack([np.clip(np.polyval(bg_coeffs[c], ys), 0.0, 255.0) for c in range(3)], axis=1)
    bg = np.repeat(bg_col[:, None, :], sw, axis=1)
    diff = np.linalg.norm(arr - bg, axis=2)

    # 2. Exterior BFS flood-fill + trapped hair background pockets
    is_bg = diff < cfg.bg_diff_thresh
    visited = np.zeros((sh, sw), dtype=bool)
    q: collections.deque[tuple[int, int]] = collections.deque()
    for x in range(sw):
        if is_bg[0, x] and not visited[0, x]:
            visited[0, x] = True
            q.append((0, x))
    for y in range(sh):
        for x in (0, sw - 1):
            if is_bg[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < sh and 0 <= nx < sw and not visited[ny, nx] and is_bg[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    y_grid, x_grid = np.mgrid[0:sh, 0:sw]
    x_norm = x_grid / float(max(1, sw - 1))
    y_norm = y_grid / float(max(1, sh - 1))

    trapped_bg = (
        (y_norm < cfg.trapped_bg_y_max)
        & (diff < cfg.trapped_bg_diff_thresh)
        & ((b - r) > cfg.trapped_bg_blue_excess)
    )
    fg = ~(visited | trapped_bg)
    fg = remove_small_islands(fg, min_pixels=12)

    # 3. 2nd Spot-Color Accent plate (ribbon/bow/accessory)
    if cfg.accent_predicate is not None:
        accent_raw = cfg.accent_predicate(r, g, b, luma, fg, x_norm, y_norm)
    else:
        accent_zone = _box_mask(x_norm, y_norm, cfg.accent_box)
        accent_raw = fg & accent_zone & ((r - b) > 22.0) & ((g - b) > 14.0) & (luma > 115.0)
    accent = ndimage.binary_closing(accent_raw, iterations=2)
    accent = ndimage.binary_fill_holes(accent)
    accent = remove_small_islands(accent, min_pixels=120)

    # 4. Lower solid garment/skirt plate (with clean warm-skin exclusion)
    skin_arm = np.zeros((sh, sw), dtype=bool)
    if cfg.skin_arm_box is not None:
        skin_arm = fg & _box_mask(x_norm, y_norm, cfg.skin_arm_box) & (luma > 155.0) & ((r - b) > 2.0)
        skin_arm = ndimage.binary_closing(skin_arm, iterations=2)

    skirt_raw = fg & (y_norm >= cfg.skirt_y_min) & (luma < cfg.skirt_luma_max) & ((b - r) > 2.5)
    skirt = ndimage.binary_closing(skirt_raw, iterations=3)
    skirt = ndimage.binary_fill_holes(skirt)
    skirt = remove_small_islands(skirt, min_pixels=180) & ~skin_arm

    # 5. Solid Dark Hair plate (protecting face/eye interior for crisp lineart)
    face_zone = _box_mask(x_norm, y_norm, cfg.face_box)
    eye_zone = _box_mask(x_norm, y_norm, cfg.eye_box)
    hair_raw = fg & (y_norm < cfg.hair_y_max) & (luma < cfg.hair_luma_max) & ~(face_zone & (luma > 92.0))
    hair_solid = hair_raw & ~eye_zone
    hair_crown = ndimage.binary_closing(hair_solid, iterations=1)
    hair_solid = hair_solid | (hair_crown & (luma < cfg.hair_crown_luma_max) & ~eye_zone)
    hair_solid = remove_small_islands(hair_solid, min_pixels=12)

    # 6. Crisp Screenprint Ink Lineart via Multi-Scale DoG
    luma_s = ndimage.gaussian_filter(luma, sigma=0.65)
    local_bg = ndimage.gaussian_filter(luma, sigma=3.2)
    darkness = local_bg - luma_s

    collar_zone = _box_mask(x_norm, y_norm, cfg.collar_box)
    line_face = face_zone & fg & ((darkness > cfg.face_darkness_thresh) | (luma_s < cfg.face_luma_dark))
    eye_highlight = eye_zone & (luma_s > cfg.eye_highlight_luma)
    line_face = line_face & ~eye_highlight

    for sx0, sy0, sx1, sy1, max_dk in cfg.stray_suppress_boxes:
        sbox = _box_mask(x_norm, y_norm, (sx0, sy0, sx1, sy1))
        line_face = line_face & ~(sbox & (darkness < max_dk))

    line_body = (~face_zone) & fg & (darkness > cfg.body_darkness_thresh)
    outer_contour = fg & ~ndimage.binary_erosion(fg, iterations=2)
    collar_stripes = collar_zone & fg & (darkness > cfg.collar_darkness_thresh) & (luma_s < 195.0) & ~accent

    lineart = (line_face | line_body | collar_stripes | outer_contour) & fg
    lineart = remove_small_islands(lineart & face_zone, min_pixels=5) | remove_small_islands(
        lineart & (~face_zone), min_pixels=14
    )

    primary_plate = hair_solid | skirt | lineart

    # 7. 3rd Spot-Color Flat Cel-Shadow plate (Style C)
    if cfg.cel_predicate is not None:
        cel_raw = cfg.cel_predicate(r, g, b, luma, fg, x_norm, y_norm)
    else:
        uniform_zone = fg & (y_norm >= 0.402) & ~accent & ~skirt & ~hair_solid
        cel_raw = uniform_zone & ((b - r) > cfg.cel_blue_excess) & (luma < cfg.cel_luma_max)
    cel_plate = ndimage.binary_opening(cel_raw, iterations=1)
    cel_plate = ndimage.binary_closing(cel_plate, iterations=2)
    cel_plate = remove_small_islands(cel_plate, min_pixels=70) & ~skin_arm

    return {
        "primary": primary_plate,
        "accent": accent,
        "cel": cel_plate,
        "fg": fg,
        "sw": sw,
        "sh": sh,
    }


def build_character_svg_shapes(
    plates: dict[str, np.ndarray],
    palette: ScreenprintPalette,
    x0_u: float,
    y0_u: float,
    height_u: float,
    clip_bottom_u: float | None = None,
) -> list[dict]:
    """Vectorize extracted B/C plates and return `make_panel_artwork.py` shape dicts.

    Layers are ordered bottom-to-top just like physical silkscreen printing:
      1. Optional 3rd spot-color cel-shadow plate (Style C only, with subtle registration offset)
      2. 2nd spot-color accent plate (with `palette.reg_x / reg_y` registration offset)
      3. 1st primary dark ink plate (solid hair/garment + crisp face/fold lineart)
    """
    sh = int(plates["sh"])
    tx_scale = height_u / float(sh)

    def clip_plate(m: np.ndarray) -> np.ndarray:
        c = m.copy()
        if clip_bottom_u is not None:
            max_y = int(round((clip_bottom_u - y0_u) / tx_scale))
            if 0 <= max_y < c.shape[0]:
                c[max_y:, :] = False
        return c

    shapes: list[dict] = []

    if palette.mode == "3color" and palette.ink_cel:
        cel_d = mask_to_svg_path(
            clip_plate(plates["cel"]), tx_scale, x0_u, y0_u,
            up_scale=3, smooth_sigma=1.25, rdp_eps_src=0.60, min_area_src=12.0,
        )
        if cel_d:
            shapes.append({
                "tag": "path",
                "d": cel_d,
                "fill": palette.ink_cel,
                "fill-rule": "evenodd",
                "transform": f"translate({-palette.reg_x * 0.7:.2f} {palette.reg_y * 0.8:.2f})",
            })

    accent_d = mask_to_svg_path(
        clip_plate(plates["accent"]), tx_scale, x0_u, y0_u,
        up_scale=3, smooth_sigma=1.15, rdp_eps_src=0.55, min_area_src=8.0,
    )
    if accent_d:
        shapes.append({
            "tag": "path",
            "d": accent_d,
            "fill": palette.ink_accent,
            "fill-rule": "evenodd",
            "transform": f"translate({palette.reg_x:.2f} {palette.reg_y:.2f})",
        })

    primary_d = mask_to_svg_path(
        clip_plate(plates["primary"]), tx_scale, x0_u, y0_u,
        up_scale=3, smooth_sigma=1.0, rdp_eps_src=0.38, min_area_src=2.0,
    )
    if primary_d:
        shapes.append({
            "tag": "path",
            "d": primary_d,
            "fill": palette.ink_primary,
            "fill-rule": "evenodd",
        })

    return shapes


# ---------------------------------------------------------------------------
# Reusable Panel Layout Primitives for the "-Chan" Screenprint Series
# ---------------------------------------------------------------------------

def make_rounded_outline(w_mm: float, h_mm: float, r_mm: float = 5.0, segs: int = 16) -> list[list[float]]:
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


def build_sparkle_path(cx: float, cy: float, r: float) -> str:
    ri = r * 0.27
    pts = [
        (cx, cy - r), (cx + ri, cy - ri), (cx + r, cy), (cx + ri, cy + ri),
        (cx, cy + r), (cx - ri, cy + ri), (cx - r, cy), (cx - ri, cy - ri),
    ]
    return "M " + " L ".join(f"{x:.2f} {y:.2f}" for x, y in pts) + " Z"


def build_led_bezel_gradient() -> dict:
    return {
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


def build_led_bezel_shapes(cx: float, cy: float) -> list[dict]:
    """Physical metallic nickel LED bezel with cast shadow along shared light (0.42, 0.91)."""
    return [
        {
            "tag": "circle",
            "cx": f"{cx + 1.1:.2f}",
            "cy": f"{cy + 2.4:.2f}",
            "r": "7.8",
            "fill": "#000000",
            "fill-opacity": "0.28",
        },
        {
            "tag": "circle",
            "cx": f"{cx:.2f}",
            "cy": f"{cy:.2f}",
            "r": "7.6",
            "fill": "url(#ledBezelGrad)",
            "stroke": "#26313c",
            "stroke-width": "0.7",
        },
        {
            "tag": "circle",
            "cx": f"{cx:.2f}",
            "cy": f"{cy:.2f}",
            "r": "4.9",
            "fill": "#192028",
        },
    ]


def build_knob_scale_shapes(
    cx: float,
    cy: float,
    r_knob: float,
    palette: ScreenprintPalette,
) -> list[dict]:
    """Crisp -135..+135 deg arc + 8 radial ticks + 3 gold cardinal dots with registration offset."""
    r_arc = r_knob + 5.6
    a0 = math.radians(-135.0 - 90.0)
    a1 = math.radians(135.0 - 90.0)
    x0, y0 = cx + r_arc * math.cos(a0), cy + r_arc * math.sin(a0)
    x1, y1 = cx + r_arc * math.cos(a1), cy + r_arc * math.sin(a1)
    shapes: list[dict] = [
        {
            "tag": "path",
            "d": f"M {x0:.2f} {y0:.2f} A {r_arc:.2f} {r_arc:.2f} 0 1 1 {x1:.2f} {y1:.2f}",
            "fill": "none",
            "stroke": palette.ink_primary,
            "stroke-width": "0.9",
            "stroke-opacity": "0.45",
        }
    ]
    for i in range(11):
        deg = -135.0 + i * 27.0
        rad = math.radians(deg - 90.0)
        if i in (0, 5, 10):
            dx = cx + (r_arc + 0.4) * math.cos(rad) + palette.reg_x
            dy = cy + (r_arc + 0.4) * math.sin(rad) + palette.reg_y
            r_dot = 2.1 if i == 5 else 1.7
            shapes.append({
                "tag": "circle",
                "cx": f"{dx:.2f}",
                "cy": f"{dy:.2f}",
                "r": f"{r_dot:.2f}",
                "fill": palette.ink_accent,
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
                "stroke": palette.ink_primary,
                "stroke-width": "1.05",
                "stroke-linecap": "round",
            })
    return shapes


def build_diagonal_accent_shapes(
    x_left: float,
    y_left: float,
    x_right: float,
    y_right: float,
    palette: ScreenprintPalette,
) -> list[dict]:
    """Minimalist 2-spot-color diagonal graphic slash accent (zero gradient fills)."""
    return [
        {
            "tag": "line",
            "x1": f"{x_left + palette.reg_x:.2f}",
            "y1": f"{y_left - 4.5 + palette.reg_y:.2f}",
            "x2": f"{x_right + palette.reg_x:.2f}",
            "y2": f"{y_right - 4.5 + palette.reg_y:.2f}",
            "stroke": palette.ink_accent,
            "stroke-width": "1.55",
            "stroke-linecap": "round",
        },
        {
            "tag": "line",
            "x1": f"{x_left:.2f}",
            "y1": f"{y_left:.2f}",
            "x2": f"{x_right:.2f}",
            "y2": f"{y_right:.2f}",
            "stroke": palette.ink_primary,
            "stroke-width": "1.35",
            "stroke-linecap": "round",
        },
        {
            "tag": "line",
            "x1": f"{x_left:.2f}",
            "y1": f"{y_left + 5.0:.2f}",
            "x2": f"{x_right - 14.0:.2f}",
            "y2": f"{y_right + 8.8:.2f}",
            "stroke": palette.ink_primary,
            "stroke-width": "0.95",
            "stroke-linecap": "round",
            "stroke-opacity": "0.60",
        },
    ]


# ---------------------------------------------------------------------------
# Standalone CLI (convert any character image -> Style B or C pure SVG)
# ---------------------------------------------------------------------------

def _main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="Source character image (JPG/PNG)")
    parser.add_argument("--mode", choices=("2color", "3color"), default="2color",
                        help="2color = Style B (2-spot silkscreen), 3color = Style C (3-spot cel silkscreen)")
    parser.add_argument("--ink-primary", default="#1a304b")
    parser.add_argument("--ink-accent", default="#d3941c")
    parser.add_argument("--ink-cel", default="#81bde0")
    parser.add_argument("--out-svg", type=Path, required=True)
    args = parser.parse_args()

    plates = extract_screenprint_plates(args.image)
    sw, sh = int(plates["sw"]), int(plates["sh"])
    palette = ScreenprintPalette(
        name="cli",
        mode=args.mode,
        body_top="#e6edf3",
        body_bottom="#d6e0ea",
        ink_primary=args.ink_primary,
        ink_accent=args.ink_accent,
        ink_cel=args.ink_cel if args.mode == "3color" else None,
        knob_cap="#f4f1e8",
        knob_skirt="#20364f",
        pointer=args.ink_accent,
        led_color="#ffd552",
        reg_x=1.4,
        reg_y=-0.9,
    )
    shapes = build_character_svg_shapes(plates, palette, x0_u=0.0, y0_u=0.0, height_u=float(sh))
    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{sw}" height="{sh}" viewBox="0 0 {sw} {sh}">']
    for s in shapes:
        attrs = " ".join(f'{k}="{v}"' for k, v in s.items() if k != "tag")
        lines.append(f'  <{s["tag"]} {attrs}/>')
    lines.append("</svg>")
    args.out_svg.parent.mkdir(parents=True, exist_ok=True)
    args.out_svg.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"PASS wrote {args.mode} vector screenprint SVG: {args.out_svg}")


if __name__ == "__main__":
    _main()
