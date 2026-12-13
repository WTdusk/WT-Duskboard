"""Local vector silkscreen silhouette generator & physical pedal previewer for SUKI CHAN.

Draws a clean, production-authentic vector SVG silhouette of SUKI CHAN using only
local programmatic tools (NumPy + SciPy + contourpy/matplotlib + Pillow + fontTools
+ PedalHostCheck --panel). Zero cloud image generation.

Does NOT modify `Pedal Pack/` — all outputs stay strictly inside:
    build/previews/suki-chan-preview/silhouettes-v2/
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
OUT_ROOT = REPO_ROOT / "build" / "previews" / "suki-chan-preview" / "silhouettes-v2"

# Enclosure geometry (70 x 120 x 36 mm cast die-cast box)
WIDTH_MM = 70.0
HEIGHT_MM = 120.0
DEPTH_MM = 36.0
CORNER_R_MM = 5.0
BEVEL_MM = 2.8

CANVAS_W = 300.0
CANVAS_H = round(CANVAS_W * HEIGHT_MM / WIDTH_MM, 4)  # 514.2857

# Authentic screenprint 2nd-ink registration offset (~0.18 mm in 300-unit face space)
REG_X = 0.45
REG_Y = -0.30

# Hardware layout (matches SUKI CHAN / Timmy V2 4-knob + 3-way Clip toggle)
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


# ---------------------------------------------------------------------------
# Geometric & Vectorization Utilities (Local Pure-Math Bezier Tracing)
# ---------------------------------------------------------------------------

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


def sample_cubic_bezier(p0, p1, p2, p3, n: int = 48) -> list[tuple[float, float]]:
    pts = []
    for i in range(n + 1):
        t = i / n
        mt = 1.0 - t
        x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
        y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def sample_catmull_rom(ctrl_pts: list[tuple[float, float]], seg_steps: int = 24) -> list[tuple[float, float]]:
    """Evaluate an open smooth Catmull-Rom spline passing through all control points."""
    if len(ctrl_pts) < 2:
        return list(ctrl_pts)
    ext = [ctrl_pts[0]] + list(ctrl_pts) + [ctrl_pts[-1]]
    out: list[tuple[float, float]] = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for s in range(seg_steps):
            t = s / seg_steps
            t2 = t * t
            t3 = t2 * t
            x = 0.5 * (
                2 * p1[0]
                + (-p0[0] + p2[0]) * t
                + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3
            )
            y = 0.5 * (
                2 * p1[1]
                + (-p0[1] + p2[1]) * t
                + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3
            )
            out.append((x, y))
    out.append(ctrl_pts[-1])
    return out


def draw_tapered_stroke(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    w_start: float,
    w_mid: float,
    w_end: float,
    scale: float,
    value: int = 255,
) -> None:
    """Draw a smooth variable-width calligraphic stroke onto a high-res L mask."""
    n = len(pts)
    if n < 2:
        return
    # Cumulative arc length for smooth width interpolation
    dists = [0.0]
    for i in range(1, n):
        dx = pts[i][0] - pts[i - 1][0]
        dy = pts[i][1] - pts[i - 1][1]
        dists.append(dists[-1] + math.hypot(dx, dy))
    total = max(dists[-1], 1e-6)
    for i in range(n):
        u = dists[i] / total
        if u <= 0.5:
            t = u * 2.0
            w = w_start + (w_mid - w_start) * (0.5 - 0.5 * math.cos(math.pi * t))
        else:
            t = (u - 0.5) * 2.0
            w = w_mid + (w_end - w_mid) * (0.5 - 0.5 * math.cos(math.pi * t))
        r = max(0.5, (w * 0.5) * scale)
        cx, cy = pts[i][0] * scale, pts[i][1] * scale
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=value)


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


def polygon_area(pts: np.ndarray) -> float:
    x, y = pts[:, 0], pts[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def mask_to_svg_path(
    mask_float: np.ndarray,
    tx_scale: float,
    tx_x0: float,
    tx_y0: float,
    src_scale: float,
    rdp_eps_src: float = 0.75,
    min_area_src: float = 16.0,
    smooth_sigma: float = 1.25,
) -> str:
    """Convert a 2D float mask (0..1) into a clean, closed SVG Cubic Bezier path string."""
    # Pad by 2px of zeros so contours touching the bottom border close cleanly!
    pad = 2
    padded = np.pad(mask_float.astype(np.float32), pad_width=pad, mode="constant", constant_values=0.0)
    if smooth_sigma > 0:
        padded = ndimage.gaussian_filter(padded, sigma=smooth_sigma)

    cg = contourpy.contour_generator(z=padded)
    lines = cg.lines(0.5)

    subpaths: list[str] = []
    for line in lines:
        if len(line) < 4:
            continue
        # Remove padding and convert back to source-pixel coordinates
        pts = (line - pad) / src_scale
        # Ensure closed loop without duplicate endpoint
        if np.hypot(*(pts[0] - pts[-1])) < 1e-3:
            pts = pts[:-1]
        if len(pts) < 3:
            continue
        area = abs(polygon_area(pts))
        if area < min_area_src:
            continue

        # Simplify closed loop by splitting at farthest point from index 0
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

        # Map to target face coordinates
        fx = simp[:, 0] * tx_scale + tx_x0
        fy = simp[:, 1] * tx_scale + tx_y0
        m = len(simp)

        # Catmull-Rom to Cubic Bezier (tension 0.16 keeps crisp corners at hair tips & collar points)
        cmds = [f"M {fx[0]:.2f} {fy[0]:.2f}"]
        for i in range(m):
            p_prev = (fx[(i - 1) % m], fy[(i - 1) % m])
            p0 = (fx[i], fy[i])
            p1 = (fx[(i + 1) % m], fy[(i + 1) % m])
            p_next = (fx[(i + 2) % m], fy[(i + 2) % m])

            # Reduce tangent smoothly at sharp corners (hair tips, collar tip) so no overshoot loops!
            v_in = (p0[0] - p_prev[0], p0[1] - p_prev[1])
            v_seg = (p1[0] - p0[0], p1[1] - p0[1])
            v_out = (p_next[0] - p1[0], p_next[1] - p1[1])
            l_in = math.hypot(*v_in)
            l_seg = math.hypot(*v_seg)
            l_out = math.hypot(*v_out)

            # Corner sharpness factor at p0 and p1
            cos0 = (v_in[0] * v_seg[0] + v_in[1] * v_seg[1]) / max(l_in * l_seg, 1e-6)
            cos1 = (v_seg[0] * v_out[0] + v_seg[1] * v_out[1]) / max(l_seg * l_out, 1e-6)
            s0 = 0.16 * max(0.0, (cos0 + 0.25) / 1.25)
            s1 = 0.16 * max(0.0, (cos1 + 0.25) / 1.25)

            c1x = p0[0] + (p1[0] - p_prev[0]) * s0
            c1y = p0[1] + (p1[1] - p_prev[1]) * s0
            c2x = p1[0] - (p_next[0] - p0[0]) * s1
            c2y = p1[1] - (p_next[1] - p0[1]) * s1

            cmds.append(f"C {c1x:.2f} {c1y:.2f} {c2x:.2f} {c2y:.2f} {p1[0]:.2f} {p1[1]:.2f}")
        cmds.append("Z")
        subpaths.append(" ".join(cmds))

    return " ".join(subpaths)


# ---------------------------------------------------------------------------
# Character Silhouette & Curated Graphic Cutout Plate Extraction
# ---------------------------------------------------------------------------

def extract_clean_character_plates(src_path: Path, up_scale: int = 3) -> dict[str, np.ndarray]:
    """Build ultra-clean, silkscreen-ready silhouette & ribbon plates from suki-chan-character.jpg.

    All internal sailor-collar & garment cutouts are drawn from clean hand-authored
    Bezier splines aligned to the character geometry — zero noisy pixel-thresholding!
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
    is_sky = diff < 15.5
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
    trapped_hair_sky = (y_grid < 425) & (diff < 26.0) & ((b - r) > 13.0)
    fg = ~(visited | trapped_hair_sky)

    # Keep ONLY the main connected body silhouette (eliminates floating stray wisps like left-side parenthesis strand)
    fg_clean = ndimage.binary_opening(fg, iterations=1)
    # Restore cute top ahoge connected to crown
    ahoge_zone = (y_grid < 80) & (x_grid >= 275) & (x_grid <= 395) & fg
    fg_clean = fg_clean | ahoge_zone
    # Keep strictly the largest single connected component so zero detached specks/strands float around hair
    labeled_fg, num_fg = ndimage.label(fg_clean)
    if num_fg > 0:
        fg_sizes = ndimage.sum(fg_clean, labeled_fg, range(1, num_fg + 1))
        main_idx = int(np.argmax(fg_sizes)) + 1
        fg_clean = labeled_fg == main_idx
    # Fill tiny internal pinholes (< 140 px) inside the silhouette so it reads as solid print ink
    inv_fg = ~fg_clean
    labeled_h, num_h = ndimage.label(inv_fg)
    if num_h > 0:
        h_sizes = ndimage.sum(inv_fg, labeled_h, range(1, num_h + 1))
        for idx, sz in enumerate(h_sizes, start=1):
            if sz < 140:
                fg_clean[labeled_h == idx] = True

    # 3. Clean Golden Ribbon Bow mask
    ribbon_raw = (
        fg
        & (y_grid >= 498)
        & (y_grid <= 748)
        & (x_grid >= 104)
        & (x_grid <= 282)
        & ((r - b) > 22.0)
        & ((g - b) > 14.0)
        & (luma > 115.0)
    )
    ribbon = ndimage.binary_closing(ribbon_raw, iterations=2)
    ribbon = ndimage.binary_fill_holes(ribbon)
    ribbon = remove_small_islands(ribbon, min_pixels=180)
    # Smooth ribbon slightly at base resolution
    ribbon = ndimage.binary_opening(ribbon, iterations=1)
    ribbon = ndimage.binary_closing(ribbon, iterations=1)

    # Upsample masks to high-res (3x) for crisp Bezier cutout subtraction
    uh, uw = sh * up_scale, sw * up_scale

    def up_mask(m: np.ndarray, sigma: float = 1.6) -> np.ndarray:
        im = Image.fromarray(np.where(m, 255, 0).astype(np.uint8), mode="L").resize(
            (uw, uh), Image.Resampling.BILINEAR
        )
        arr_f = np.array(im, dtype=np.float32) / 255.0
        arr_f = ndimage.gaussian_filter(arr_f, sigma=sigma)
        return (arr_f >= 0.5).astype(np.float32)

    fg_hi = up_mask(fg_clean, sigma=1.9)
    ribbon_hi = up_mask(ribbon, sigma=1.6)
    # Slight collar/ribbon knockout gap (~1.7 src px) around the gold ribbon for crisp silkscreen separation
    ribbon_pad_im = Image.fromarray(np.where(ribbon, 255, 0).astype(np.uint8), mode="L").resize(
        (uw, uh), Image.Resampling.BILINEAR
    )
    ribbon_dil = ndimage.binary_dilation(np.array(ribbon_pad_im) >= 128, iterations=int(round(1.75 * up_scale)))
    ribbon_halo_hi = ndimage.gaussian_filter(ribbon_dil.astype(np.float32), sigma=1.1) >= 0.5

    # 4. Curated Hand-Authored Graphic Bezier Cutouts (exact coordinates from char_grid.png!)
    # Every curve is intentionally designed like a real Japanese silkscreen / vinyl-sleeve graphic.
    cutout_img = Image.new("L", (uw, uh), 0)
    cdraw = ImageDraw.Draw(cutout_img)

    # 4a. Graceful neck-to-sailor-collar upper separation curve (clean sweep, zero hair collision!)
    neck_collar_curve = sample_catmull_rom([
        (396, 424), (350, 434), (305, 454), (264, 483), (222, 520), (186, 560),
    ])
    draw_tapered_stroke(cdraw, neck_collar_curve, 3.0, 5.2, 3.4, up_scale)

    # 4b. Front-left collar upper edge & subtle V-neck under-collar line
    left_collar_curve = sample_catmull_rom([
        (272, 424), (242, 444), (214, 474), (190, 514), (174, 558),
    ])
    draw_tapered_stroke(cdraw, left_collar_curve, 2.4, 4.4, 2.8, up_scale)

    vneck_bar = sample_catmull_rom([
        (225, 474), (245, 480), (264, 484),
    ])
    draw_tapered_stroke(cdraw, vneck_bar, 2.2, 3.4, 2.2, up_scale)

    # 4c. Iconic Sailor Collar DOUBLE STRIPES (bold, unmistakable, parallel sweeping arcs!)
    # Outer stripe along the back cape & sweeping around the shoulder to the ribbon
    stripe_outer = sample_catmull_rom([
        (461, 638), (442, 578), (420, 520), (397, 478),
        (372, 466), (336, 473), (288, 492), (240, 521), (198, 554),
    ])
    draw_tapered_stroke(cdraw, stripe_outer, 2.6, 5.6, 3.6, up_scale)

    # Inner stripe (parallel, ~15 px inward)
    stripe_inner = sample_catmull_rom([
        (447, 622), (430, 570), (410, 522), (389, 488),
        (366, 480), (334, 487), (292, 505), (250, 530), (214, 556),
    ])
    draw_tapered_stroke(cdraw, stripe_inner, 2.4, 5.0, 3.2, up_scale)

    # 4d. Sailor collar bottom edge (separating the back flap cleanly from the rolled sleeve)
    collar_bottom = sample_catmull_rom([
        (417, 626), (415, 572), (404, 526), (386, 498),
        (356, 496), (312, 514), (268, 540),
    ])
    draw_tapered_stroke(cdraw, collar_bottom, 2.4, 4.8, 2.6, up_scale)

    # 4e. Subtle single blouse sleeve-fold & rolled-cuff separation (keeps posture crisp!)
    sleeve_fold = sample_catmull_rom([
        (268, 588), (248, 650), (235, 706), (218, 756), (206, 788),
    ])
    draw_tapered_stroke(cdraw, sleeve_fold, 1.8, 3.8, 2.2, up_scale)

    sleeve_cuff_top = sample_catmull_rom([
        (214, 804), (252, 814), (290, 834), (318, 846),
    ])
    draw_tapered_stroke(cdraw, sleeve_cuff_top, 2.0, 4.2, 2.2, up_scale)

    sleeve_cuff_bot = sample_catmull_rom([
        (224, 834), (256, 846), (294, 864),
    ])
    draw_tapered_stroke(cdraw, sleeve_cuff_bot, 2.4, 4.4, 2.4, up_scale)

    # 4f. Clean waist hem & slender forearm separation from pleated skirt
    hem_left = sample_catmull_rom([
        (114, 848), (156, 861), (204, 875),
    ])
    draw_tapered_stroke(cdraw, hem_left, 2.4, 4.4, 2.4, up_scale)

    hem_right = sample_catmull_rom([
        (300, 886), (344, 891), (386, 886), (416, 874),
    ])
    draw_tapered_stroke(cdraw, hem_right, 2.4, 4.4, 2.4, up_scale)

    arm_left = sample_catmull_rom([
        (225, 846), (208, 910), (192, 976), (178, 1024),
    ])
    draw_tapered_stroke(cdraw, arm_left, 2.8, 4.6, 3.6, up_scale)

    arm_right = sample_catmull_rom([
        (294, 868), (277, 932), (260, 988), (247, 1024),
    ])
    draw_tapered_stroke(cdraw, arm_right, 2.8, 4.6, 3.6, up_scale)

    cutout_hi = (np.array(cutout_img, dtype=np.float32) / 255.0) >= 0.5

    # 5. Clean Ribbon Bow Inner Detail Lines (drawn cleanly inside the gold bow!)
    rib_detail_img = Image.new("L", (uw, uh), 0)
    rdraw = ImageDraw.Draw(rib_detail_img)
    # Center knot box outline (subtle rounded knot loop)
    knot_loop = sample_catmull_rom([
        (158, 580), (172, 581), (176, 594), (170, 608), (157, 606), (152, 594), (158, 580),
    ])
    draw_tapered_stroke(rdraw, knot_loop, 2.2, 3.0, 2.2, up_scale)
    # Left bow loop crease
    draw_tapered_stroke(rdraw, sample_catmull_rom([(152, 593), (138, 597), (126, 606)]), 1.6, 2.8, 1.4, up_scale)
    # Right bow loop crease
    draw_tapered_stroke(rdraw, sample_catmull_rom([(176, 596), (194, 606), (208, 618)]), 1.6, 2.8, 1.4, up_scale)
    # Tail center separation crease
    draw_tapered_stroke(rdraw, sample_catmull_rom([(159, 608), (152, 646), (147, 686)]), 1.8, 3.2, 1.6, up_scale)
    # Right tail inner pleat
    draw_tapered_stroke(rdraw, sample_catmull_rom([(171, 610), (174, 650), (172, 690)]), 1.4, 2.6, 1.4, up_scale)
    # Left tail outer edge separation
    draw_tapered_stroke(rdraw, sample_catmull_rom([(148, 607), (134, 642), (126, 676)]), 1.4, 2.6, 1.4, up_scale)

    ribbon_lines_hi = ((np.array(rib_detail_img, dtype=np.float32) / 255.0) >= 0.5) & (ribbon_hi >= 0.5)

    # Final primary silhouette plate = clean outer silhouette MINUS curated cutouts MINUS ribbon halo
    silhouette_plate = np.where((fg_hi >= 0.5) & (~cutout_hi) & (~ribbon_halo_hi), 1.0, 0.0).astype(np.float32)
    # Final gold ribbon plate = clean ribbon MINUS inner crease lines (so base paint/navy reads crisply)
    ribbon_plate = np.where((ribbon_hi >= 0.5) & (~ribbon_lines_hi), 1.0, 0.0).astype(np.float32)

    return {
        "silhouette": silhouette_plate,
        "ribbon": ribbon_plate,
        "ribbon_lines": ribbon_lines_hi.astype(np.float32),
        "sw": sw,
        "sh": sh,
        "up_scale": up_scale,
    }


# ---------------------------------------------------------------------------
# Three Physical Boutique Silkscreen Pedal Concepts
# ---------------------------------------------------------------------------

CONCEPTS = {
    "concept_a_cream_navy": {
        "title": "A. Ceramic Ivory + Deep Navy Silhouette",
        "subtitle": "陶瓷暖白粉体壳 · 深海蓝实心剪影 + 缎带金（2 专色丝印）",
        "body_top": "#ebe7dd",
        "body_bottom": "#dcd7ca",
        "ink1": "#182d47",       # Deep sailor navy (HSV sat 0.66 > 0.22 -> full ink relief)
        "ink2": "#cf911c",       # Warm ribbon gold (HSV sat 0.86 > 0.22 -> full ink relief)
        "ink3": None,
        "knob_cap": "#f4f0e6",
        "knob_skirt": "#21364f",
        "pointer": "#cf911c",
        "led_color": "#ffd452",
        "seed": 5301,
        "style": "diagonal_minimal",
    },
    "concept_b_navy_cream": {
        "title": "B. Deep Sailor-Navy + Vintage Cream Silhouette",
        "subtitle": "深海蓝粉体壳 · 暖米白反白剪影 + 缎带金（2 专色丝印）",
        "body_top": "#1c3450",
        "body_bottom": "#152840",
        "ink1": "#f3e3b8",       # Vintage cream (HSV sat 0.246 > 0.22 -> full ink relief!)
        "ink2": "#e2a628",       # Warm ribbon gold
        "ink3": None,
        "knob_cap": "#20242b",
        "knob_skirt": "#12151a",
        "pointer": "#f3e3b8",
        "led_color": "#ffd966",
        "seed": 5302,
        "style": "diagonal_minimal",
    },
    "concept_c_sky_halo": {
        "title": "C. Matte Clear-Sky Shell + Cream Halo + Navy Silhouette",
        "subtitle": "哑光晴空蓝粉体壳 · 暖白圆环 + 深海蓝剪影 + 缎带金（3 专色丝印）",
        "body_top": "#5b8bb3",
        "body_bottom": "#4c7ba3",
        "ink1": "#15283e",       # Deep sailor navy silhouette
        "ink2": "#e6aa28",       # Warm ribbon gold
        "ink3": "#f4e6be",       # Flat sunlit cream halo & crisp title contrast (HSV sat 0.225 > 0.22)
        "knob_cap": "#f3efe4",
        "knob_skirt": "#1c3047",
        "pointer": "#e0a222",
        "led_color": "#ffe066",
        "seed": 5303,
        "style": "sun_halo",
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
    sil_path_d: str,
    rib_path_d: str,
    rib_lines_d: str,
    char_clip_y_bot: float,
) -> dict:
    """Build a pure-vector panel recipe JSON for tools/make_panel_artwork.py."""
    ink1 = cfg["ink1"]
    ink2 = cfg["ink2"]
    ink3 = cfg["ink3"]
    style = cfg["style"]

    # For Concept C (medium sky-blue shell), use deep navy for primary dials/silhouette and cream for secondary contrast
    text_main = ink1
    text_sub = ink3 if ink3 else ink1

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

    # --- 1. Background Graphic Accent (100% Flat Spot Silkscreen, ZERO Gradients!) ---
    if style == "sun_halo" and ink3:
        # Crisp flat sunlit cream graphic circle framing Suki-chan's head & collar from behind
        # Sized cleanly so left edge (x=136) has generous breathing room from SUKI / CHAN typography!
        halo_cx, halo_cy, halo_r = 207.0, 290.0, 71.0
        shapes.append({
            "tag": "circle",
            "cx": f"{halo_cx:.2f}",
            "cy": f"{halo_cy:.2f}",
            "r": f"{halo_r:.2f}",
            "fill": ink3,
        })
        # Thin outer concentric gold ring with authentic registration offset
        shapes.append({
            "tag": "circle",
            "cx": f"{halo_cx + REG_X:.2f}",
            "cy": f"{halo_cy + REG_Y:.2f}",
            "r": f"{halo_r + 5.5:.2f}",
            "fill": "none",
            "stroke": ink2,
            "stroke-width": "1.25",
        })
        # Clean horizontal horizon accent under the title block
        shapes.append({
            "tag": "line",
            "x1": "22.0",
            "y1": "334.0",
            "x2": "116.0",
            "y2": "334.0",
            "stroke": ink3,
            "stroke-width": "1.2",
        })
    else:
        # Clean minimalist 2-spot-color diagonal horizon accent BEHIND the silhouette
        # Sweeps cleanly from left y=354 up to right y=276 (matches sailor collar energy, zero heavy fill!)
        x_l, y_l = 16.0, 354.0
        x_r, y_r = 284.0, 276.0
        # Gold accent line (with authentic 2nd-ink registration offset)
        shapes.append({
            "tag": "line",
            "x1": f"{x_l + REG_X:.2f}",
            "y1": f"{y_l - 4.8 + REG_Y:.2f}",
            "x2": f"{x_r + REG_X:.2f}",
            "y2": f"{y_r - 4.8 + REG_Y:.2f}",
            "stroke": ink2,
            "stroke-width": "1.55",
            "stroke-linecap": "round",
        })
        # Crisp double sailor-stripe primary ink lines
        shapes.append({
            "tag": "line",
            "x1": f"{x_l:.2f}",
            "y1": f"{y_l:.2f}",
            "x2": f"{x_r:.2f}",
            "y2": f"{y_r:.2f}",
            "stroke": ink1,
            "stroke-width": "1.35",
            "stroke-linecap": "round",
        })
        shapes.append({
            "tag": "line",
            "x1": f"{x_l:.2f}",
            "y1": f"{y_l + 5.2:.2f}",
            "x2": f"{x_r:.2f}",
            "y2": f"{y_r + 5.2:.2f}",
            "stroke": ink1,
            "stroke-width": "0.95",
            "stroke-linecap": "round",
            "stroke-opacity": "0.65",
        })

    # --- 2. Vector Silkscreen Silhouette of SUKI CHAN (pure flat spot inks!) ---
    # Primary silhouette plate (closed multi-subpath Bezier with true transparent cutouts)
    shapes.append({
        "tag": "path",
        "d": sil_path_d,
        "fill": ink1,
        "fill-rule": "evenodd",
    })
    # Secondary spot ink: fluttering Ribbon Bow (with authentic 0.18 mm silkscreen registration offset!)
    shapes.append({
        "tag": "path",
        "d": rib_path_d,
        "fill": ink2,
        "fill-rule": "evenodd",
        "transform": f"translate({REG_X:.2f} {REG_Y:.2f})",
    })

    # --- 3. Upper-Right Corner Accent Lines (subtle graphic echo, clear of GAIN) ---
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
        "stroke": ink3 if ink3 else ink1,
        "stroke-width": "1.1",
        "stroke-linecap": "round",
    })

    # --- 4. Top-Center 9V DC & Physical Metallic LED Bezel ---
    texts.append({
        "font": "label",
        "text": "9V DC",
        "box": [128.0, 16.5, 44.0, 6.6],
        "fill": ink3 if ink3 else ink1,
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

    # --- 5. Compact 2x2 Knob Scales (Crisp Arc + Radial Ticks + Gold Cardinal Dots) ---
    r_knob = (KNOB_SIZE_NORM * CANVAS_W) / 2.0  # 32.1
    r_arc = r_knob + 5.6
    dial_ink = ink3 if ink3 else ink1
    for ctrl_id in ("aux2", "gain", "aux1", "tone"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        # Sweep arc from -135 deg to +135 deg
        a0 = math.radians(-135.0 - 90.0)
        a1 = math.radians(135.0 - 90.0)
        x0, y0 = cx + r_arc * math.cos(a0), cy + r_arc * math.sin(a0)
        x1, y1 = cx + r_arc * math.cos(a1), cy + r_arc * math.sin(a1)
        shapes.append({
            "tag": "path",
            "d": f"M {x0:.2f} {y0:.2f} A {r_arc:.2f} {r_arc:.2f} 0 1 1 {x1:.2f} {y1:.2f}",
            "fill": "none",
            "stroke": dial_ink,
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
                    "stroke": dial_ink,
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
            "fill": dial_ink,
            "tracking": 120,
        })
    for ctrl_id in ("aux1", "tone"):
        cx = KNOB_POS[ctrl_id][0] * CANVAS_W
        cy = KNOB_POS[ctrl_id][1] * CANVAS_H
        texts.append({
            "font": "label",
            "text": KNOB_LABELS[ctrl_id],
            "box": [cx - 38.0, cy + r_knob + 10.6, 76.0, 8.2],
            "fill": dial_ink,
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
            "stroke": dial_ink,
            "stroke-width": "1.05",
            "stroke-linecap": "round",
        })
        texts.append({
            "font": "label",
            "text": lbl,
            "box": [tcx + 19.5, y - 3.3, 24.0, 6.4],
            "fill": dial_ink,
            "tracking": 60,
            "align": "left",
        })

    # --- 7. Editorial Left-Aligned Title Block (SUKI CHAN / スキちゃん / OVERDRIVE) ---
    tx = 22.0
    pill_fill = ink1
    pill_text = cfg["body_top"] if style != "sun_halo" else ink3
    shapes.append({
        "tag": "rect",
        "x": f"{tx:.2f}",
        "y": "224.0",
        "width": "62.0",
        "height": "15.0",
        "rx": "3.0",
        "fill": pill_fill,
    })
    texts.append({
        "font": "jp",
        "text": "スキちゃん",
        "box": [tx + 4.5, 227.2, 53.0, 8.6],
        "fill": pill_text,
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
        "fill": text_sub if style == "sun_halo" else text_main,
        "tracking": 110,
        "align": "left",
    })
    texts.append({
        "font": "brand",
        "text": "CHAN",
        "box": [tx, 275.0, 92.0, 21.5],
        "fill": text_sub if style == "sun_halo" else text_main,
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
        "fill": text_sub if style == "sun_halo" else text_main,
        "tracking": 160,
        "align": "left",
    })

    # Minimalist crisp 4-point sparkles
    shapes.append({"tag": "path", "d": build_sparkle_path(122.0 + REG_X, 214.0 + REG_Y, 2.6), "fill": ink2})
    shapes.append({"tag": "path", "d": build_sparkle_path(274.0 + REG_X, 228.0 + REG_Y, 3.1), "fill": ink2})
    shapes.append({"tag": "path", "d": build_sparkle_path(84.0 + REG_X, 392.0 + REG_Y, 2.9), "fill": ink2})

    # --- 8. Side Jack Indicators (aligned to JACK_Y_NORM = 0.715) ---
    jy = JACK_Y_NORM * CANVAS_H
    jack_ink = ink3 if ink3 else ink1
    shapes.append({
        "tag": "path",
        "d": f"M 18.5 {jy:.2f} L 24.5 {jy - 3.1:.2f} L 24.5 {jy + 3.1:.2f} Z",
        "fill": jack_ink,
    })
    texts.append({
        "font": "label",
        "text": "OUT",
        "box": [27.5, jy - 3.4, 24.0, 6.8],
        "fill": jack_ink,
        "tracking": 90,
        "align": "left",
    })
    shapes.append({
        "tag": "path",
        "d": f"M 275.5 {jy:.2f} L 281.5 {jy - 3.1:.2f} L 281.5 {jy + 3.1:.2f} Z",
        "fill": jack_ink,
    })
    texts.append({
        "font": "label",
        "text": "IN",
        "box": [254.0, jy - 3.4, 18.0, 6.8],
        "fill": jack_ink,
        "tracking": 90,
    })

    # --- 9. Factory Footer Badge (centered cleanly at bottom edge) ---
    badge_bg = ink1
    badge_fg = cfg["body_top"] if style != "sun_halo" else ink3
    shapes.append({
        "tag": "rect",
        "x": "101.0",
        "y": "489.0",
        "width": "98.0",
        "height": "11.5",
        "rx": "2.6",
        "fill": badge_bg,
    })
    texts.append({
        "font": "label",
        "text": "PEDAL LAB FACTORY",
        "box": [107.0, 491.7, 86.0, 6.0],
        "fill": badge_fg,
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
            "silk": cfg["ink1"],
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


def save_standalone_silhouette_assets(plates: dict[str, np.ndarray], out_dir: Path) -> None:
    """Save standalone vector SVG and high-res PNG of the clean SUKI CHAN silhouette graphic."""
    sw, sh = plates["sw"], plates["sh"]
    up = plates["up_scale"]
    sil_d = mask_to_svg_path(plates["silhouette"], 1.0, 0.0, 0.0, up, rdp_eps_src=0.65, min_area_src=14.0)
    rib_d = mask_to_svg_path(plates["ribbon"], 1.0, 0.0, 0.0, up, rdp_eps_src=0.65, min_area_src=14.0)

    svg_text = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{sw}" height="{sh}" viewBox="0 0 {sw} {sh}">\n'
        f'  <path fill="#182d47" fill-rule="evenodd" d="{sil_d}"/>\n'
        f'  <path fill="#cf911c" fill-rule="evenodd" transform="translate(1.4 -0.9)" d="{rib_d}"/>\n'
        f'</svg>\n'
    )
    (out_dir / "suki-chan-silhouette-vector.svg").write_text(svg_text, encoding="utf-8")

    # Crisp 2x high-res standalone PNG on warm ceramic card + transparent version
    uh, uw = plates["silhouette"].shape
    rgba = np.zeros((uh, uw, 4), dtype=np.uint8)
    sil_smooth = np.clip((ndimage.gaussian_filter(plates["silhouette"], sigma=0.9) - 0.38) / 0.24, 0.0, 1.0)
    rib_smooth = np.clip((ndimage.gaussian_filter(plates["ribbon"], sigma=0.9) - 0.38) / 0.24, 0.0, 1.0)

    # Composite navy silhouette then gold ribbon
    navy = np.array([24, 45, 71], dtype=np.float32)
    gold = np.array([207, 145, 28], dtype=np.float32)
    a_out = np.clip(sil_smooth + rib_smooth * (1.0 - sil_smooth), 0.0, 1.0)
    rgb_out = np.zeros((uh, uw, 3), dtype=np.float32)
    safe_a = np.maximum(a_out, 1e-6)
    rgb_out = (gold[None, None, :] * rib_smooth[:, :, None] + navy[None, None, :] * sil_smooth[:, :, None] * (1.0 - rib_smooth[:, :, None])) / safe_a[:, :, None]
    rgba[:, :, :3] = np.clip(np.round(rgb_out), 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(np.round(a_out * 255.0), 0, 255).astype(np.uint8)
    im_trans = Image.fromarray(rgba, mode="RGBA").resize((sw * 2, sh * 2), Image.Resampling.LANCZOS)
    im_trans.save(out_dir / "suki-chan-silhouette-transparent.png", optimize=True)
    print(f"PASS standalone silhouette SVG & PNG -> {out_dir}")


def render_concept_pack(name: str, cfg: dict, sil_d: str, rib_d: str, rib_lines_d: str) -> Path:
    """Create isolated preview pack in OUT_ROOT/<name>/pack and render with PedalHostCheck --panel."""
    cdir = OUT_ROOT / name
    pdir = cdir / "pack"
    vdir = pdir / "visual"
    vdir.mkdir(parents=True, exist_ok=True)

    # Copy metadata & runtime DLL from source pack (never modifying Pedal Pack!)
    if not (pdir / "runtime").exists():
        shutil.copytree(SOURCE_PACK / "runtime", pdir / "runtime")
    for fname in ("pack.json", "Description.txt", "LICENSE", "thumbnail.png"):
        src_f = SOURCE_PACK / fname
        if src_f.exists() and not (pdir / fname).exists():
            shutil.copy2(src_f, pdir / fname)

    # Update pack.json name for clean preview
    pj = json.loads((pdir / "pack.json").read_text(encoding="utf-8-sig"))
    pj["name"] = "SUKI CHAN"
    pj["manufacturer"] = "Pedal Lab Factory"
    (pdir / "pack.json").write_text(json.dumps(pj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Write visual.json
    (vdir / "visual.json").write_text(
        json.dumps(build_visual_json(cfg), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # Build pure-vector font-independent artwork.svg via tools/make_panel_artwork.py
    recipe = build_panel_recipe(cfg, sil_d, rib_d, rib_lines_d, char_clip_y_bot=505.0)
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

    # Render real cast pedal via PedalHostCheck --panel
    render_dir = cdir / "renders"
    render_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(HOST_CHECK), "--panel", str(pdir), str(render_dir)], check=True)

    # Composite onto dark wood stage matching IRIS lineup presentation
    im2 = Image.open(render_dir / "front-2x.png").convert("RGBA")
    pad = 40
    board = Image.new("RGBA", (im2.width + pad * 2, im2.height + pad * 2), (54, 40, 29, 255))
    board.alpha_composite(im2, (pad, pad))
    out_board = OUT_ROOT / f"{name}-board-2x.png"
    board.save(out_board, optimize=True)
    print(f"PASS rendered real cast preview: {out_board}")
    return render_dir / "front-2x.png"


def build_lineup_and_detail(front_paths: list[tuple[str, dict, Path]]) -> None:
    """Create side-by-side 3-concept lineup sheet and 2x silkscreen/cast detail comparison."""
    ims = [Image.open(p).convert("RGBA") for _, _, p in front_paths]
    pw, ph = ims[0].size
    pad_x = 44
    pad_top = 86
    pad_bot = 88
    total_w = pad_x * (len(ims) + 1) + pw * len(ims)
    total_h = pad_top + ph + pad_bot

    sheet = Image.new("RGBA", (total_w, total_h), (48, 36, 27, 255))
    draw = ImageDraw.Draw(sheet, "RGBA")
    font_h1 = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 34)
    font_h2 = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 22)
    font_sub = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 17)

    draw.text(
        (pad_x, 26),
        "SUKI CHAN — Vector Silkscreen Silhouette Concepts (edge=cast · Pure Local Vector SVG)",
        font=font_h1,
        fill=(244, 240, 232, 255),
    )

    for i, ((_, cfg, _), im) in enumerate(zip(front_paths, ims)):
        x = pad_x + i * (pw + pad_x)
        y = pad_top
        sheet.alpha_composite(im, (x, y))
        draw.text((x + 12, y + ph + 14), cfg["title"], font=font_h2, fill=(244, 212, 126, 255))
        draw.text((x + 12, y + ph + 44), cfg["subtitle"], font=font_sub, fill=(226, 224, 218, 255))

    lineup_path = OUT_ROOT / "suki-chan-silhouette-lineup.png"
    sheet.save(lineup_path, optimize=True)
    print(f"PASS saved lineup: {lineup_path}")

    # Detail crop around character head, sailor collar, ribbon & title (middle-lower half)
    # Crop each front-2x at 100% pixel scale so silkscreen edge & powder-coat relief are crystal clear!
    crops = []
    for _, cfg, p in front_paths:
        im = Image.open(p).convert("RGBA")
        w, h = im.size
        # Focus on title + character head/collar/ribbon + footswitch
        box = (int(w * 0.14), int(h * 0.36), int(w * 0.86), int(h * 0.90))
        bg = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]), (48, 36, 27, 255))
        bg.alpha_composite(im.crop(box))
        crops.append((cfg["title"], bg))

    cw, ch = crops[0][1].size
    dp = 28
    det = Image.new("RGBA", (dp * 4 + cw * 3, ch + 100), (40, 30, 22, 255))
    ddraw = ImageDraw.Draw(det, "RGBA")
    ddraw.text((dp, 20), "1:1 Silkscreen & Powder-Coat Detail Inspection (Head / Sailor Collar / Ribbon / Footswitch)", font=font_h2, fill=(244, 240, 232, 255))
    for i, (t, cim) in enumerate(crops):
        x = dp + i * (cw + dp)
        det.alpha_composite(cim, (x, 58))
        ddraw.text((x + 6, 58 + ch + 8), t, font=font_sub, fill=(244, 212, 126, 255))

    det_path = OUT_ROOT / "suki-chan-silhouette-detail.png"
    det.save(det_path, optimize=True)
    print(f"PASS saved detail: {det_path}")


def main() -> None:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    plates = extract_clean_character_plates(SRC_CHAR, up_scale=3)
    save_standalone_silhouette_assets(plates, OUT_ROOT)

    # Position silhouette cleanly on the 300 x 514.2857 pedal face:
    # Placed at x0=112, y0=191, height=313 -> comfortable gap below TREBLE, bottom clipped cleanly at y=503.5
    sw, sh, up = plates["sw"], plates["sh"], plates["up_scale"]
    char_h_u = 313.0
    tx_scale = char_h_u / sh
    char_x0_u = 112.0
    char_y0_u = 191.0

    # Clip bottom of silhouette plate cleanly at flat-face bottom edge (y=503.5 in face units)
    max_y_src = int(round(((503.5 - char_y0_u) / tx_scale) * up))
    sil_clipped = plates["silhouette"].copy()
    rib_clipped = plates["ribbon"].copy()
    if max_y_src < sil_clipped.shape[0]:
        sil_clipped[max_y_src:, :] = 0.0
        rib_clipped[max_y_src:, :] = 0.0

    sil_d = mask_to_svg_path(sil_clipped, tx_scale, char_x0_u, char_y0_u, up, rdp_eps_src=0.70, min_area_src=14.0)
    rib_d = mask_to_svg_path(rib_clipped, tx_scale, char_x0_u, char_y0_u, up, rdp_eps_src=0.65, min_area_src=14.0)
    rib_lines_d = ""

    front_paths: list[tuple[str, dict, Path]] = []
    for name, cfg in CONCEPTS.items():
        fp = render_concept_pack(name, cfg, sil_d, rib_d, rib_lines_d)
        front_paths.append((name, cfg, fp))

    build_lineup_and_detail(front_paths)
    print("ALL DONE.")


if __name__ == "__main__":
    main()
