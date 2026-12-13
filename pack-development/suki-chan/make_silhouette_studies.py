"""Local programmatic screenprint silhouette generator for SUKI CHAN.

Converts the original character illustration (`suki-chan-character.jpg`) into three
production-authentic guitar-pedal spot-color silkscreen graphic studies using only
local image processing (NumPy + SciPy + Pillow) — zero cloud image generation.

Outputs (written to build/previews/suki-chan-preview/silhouettes/):
  - style_a_pure_silhouette.png      (2-color: Solid Navy Silhouette + Gold Bow + Sailor Collar Cutouts)
  - style_b_2color_screenprint.png   (2-color: Solid Hair & Skirt + Crisp Ink Face/Uniform + Gold Bow, skin knocks out to enclosure paint)
  - style_c_3color_screenprint.png   (3-color: Deep Navy + Flat Sky-Blue Shadow Plate + Gold Bow, skin knocks out to enclosure paint)
  - silhouette_comparison.png        (Side-by-side presentation on powder-coated porcelain swatch)
"""
from __future__ import annotations

import collections
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_PATH = Path(__file__).resolve().parent / "suki-chan-character.jpg"
OUT_DIR = REPO_ROOT / "build" / "previews" / "suki-chan-preview" / "silhouettes"

# Spot-color silkscreen palette (strict flat inks, zero soft gradients)
INK_NAVY = (30, 52, 78)       # #1e344e Deep sailor navy primary ink
INK_GOLD = (218, 166, 44)     # #daa62c Warm ribbon gold 2nd spot ink
INK_SKY = (138, 190, 222)     # #8abede Flat cel-shadow sky blue 3rd spot ink
SWATCH_BG = (232, 239, 245)   # Porcelain powder-coat swatch for comparison sheet


def smooth_binary_mask(mask: np.ndarray, scale: int = 3, sigma: float = 1.6, thresh: float = 0.5) -> np.ndarray:
    """Upsample a boolean mask and apply Gaussian iso-contouring for clean vector-like edges."""
    h, w = mask.shape
    up = np.array(
        Image.fromarray(np.where(mask, 255, 0).astype(np.uint8), mode="L").resize(
            (w * scale, h * scale), Image.Resampling.BILINEAR
        ),
        dtype=np.float32,
    ) / 255.0
    blurred = ndimage.gaussian_filter(up, sigma=sigma)
    # Crisp 1.5px anti-aliased edge around threshold (looks like vector silkscreen, zero jaggies)
    aa = np.clip((blurred - (thresh - 0.08)) / 0.16, 0.0, 1.0)
    return aa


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


def analyze_character(src_path: Path) -> dict[str, np.ndarray]:
    """Segment the original character illustration into clean semantic print plates."""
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

    # 2. Exterior BFS flood-fill + trapped hair sky holes (y < 422)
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
    fg = remove_small_islands(fg, min_pixels=8)

    # 3. Yellow Ribbon Bow mask (warm yellow hue: R > B+20, G > B+14 in chest region)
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

    # 4. Pleated Skirt mask (deep cool slate-blue at bottom, excluding warm skin arm)
    skirt_raw = (
        fg
        & (y_grid >= 835)
        & (luma < 142.0)
        & ((b - r) > 4.0)
    )
    skirt = ndimage.binary_closing(skirt_raw, iterations=2)
    skirt = remove_small_islands(skirt, min_pixels=150)

    # 5. Dark Hair solid mass mask (upper region y < 445, dark pixels excluding eye/face interior)
    # Exclude skin (warm bright: R > 185, R > B + 4)
    hair_raw = (
        fg
        & (y_grid < 438)
        & (luma < 142.0)
        & ~((y_grid >= 210) & (y_grid <= 365) & (x_grid >= 180) & (x_grid <= 375) & (luma > 92.0))
    )
    # Keep eyes clean for separate crisp line/iris extraction
    eye_zone = (y_grid >= 215) & (y_grid <= 305) & (x_grid >= 185) & (x_grid <= 365)
    hair_solid = hair_raw & ~eye_zone
    # Keep wispy dark strands + fill tiny pinpoint jpeg gaps inside main hair crown
    hair_crown = ndimage.binary_closing(hair_solid, iterations=1)
    hair_solid = hair_solid | (hair_crown & (luma < 168.0) & ~eye_zone)
    hair_solid = remove_small_islands(hair_solid, min_pixels=10)

    # 6. Crisp Screenprint Lineart Extraction via Multi-scale Local Darkness (DoG + Ridge)
    luma_s = ndimage.gaussian_filter(luma, sigma=0.65)
    local_bg = ndimage.gaussian_filter(luma, sigma=3.2)
    darkness = local_bg - luma_s  # positive on dark ink lines

    # Slightly stronger sensitivity on delicate facial features (eyes, nose, mouth, brows)
    face_zone = (y_grid >= 195) & (y_grid <= 385) & (x_grid >= 175) & (x_grid <= 385)
    collar_zone = (y_grid >= 415) & (y_grid <= 700) & (x_grid >= 165) & (x_grid <= 485)

    line_face = face_zone & fg & ((darkness > 11.5) | (luma_s < 112.0))
    # Preserve crisp eye specular white dots (bright pixels inside eyes stay white!)
    eye_highlight = eye_zone & (luma_s > 175.0)
    line_face = line_face & ~eye_highlight

    # Uniform/body crisp ink lines (collar stripes, sleeve folds, ribbon outline, outer contour)
    line_body = (~face_zone) & fg & (darkness > 10.5)
    # Emphasize outer silhouette contour as a crisp 2px ink line
    fg_eroded = ndimage.binary_erosion(fg, iterations=2)
    outer_contour = fg & ~fg_eroded

    # Sailor collar double stripes specifically (slightly softer dark blue lines on collar)
    collar_stripes = collar_zone & fg & (darkness > 7.5) & (luma_s < 195.0) & ~ribbon

    lineart = (line_face | line_body | collar_stripes | outer_contour) & fg
    lineart = remove_small_islands(lineart, min_pixels=6)

    # 7. Sailor Uniform cel-shadow midtone plate (for Style C 3-color print)
    # Mid-cool blue shadow folds on sailor blouse & collar (not skin, not ribbon, not skirt, not hair)
    uniform_zone = fg & (y_grid >= 410) & ~ribbon & ~skirt & ~hair_solid
    # Detect cool pale-blue shaded folds (B notably higher than R, medium brightness)
    is_cool_blue = (b - r) > 13.0
    uniform_shadow = uniform_zone & is_cool_blue & (luma < 214.0)
    uniform_shadow = ndimage.binary_opening(uniform_shadow, iterations=1)
    uniform_shadow = ndimage.binary_closing(uniform_shadow, iterations=2)
    uniform_shadow = remove_small_islands(uniform_shadow, min_pixels=60)

    # 8. Pure Silhouette interior knockout details (for Style A: crisp collar double-stripes + subtle ribbon border)
    # Extract ONLY the clean white collar lines & ribbon outline so Style A reads unmistakably as a sailor-uniform girl
    collar_cutout = (
        collar_zone
        & fg
        & (darkness > 8.5)
        & (y_grid >= 428)
        & (y_grid <= 665)
        & (x_grid >= 190)
        & (x_grid <= 468)
        & ~ribbon
    )
    collar_cutout = ndimage.binary_dilation(collar_cutout, iterations=1)
    collar_cutout = remove_small_islands(collar_cutout, min_pixels=25)

    # Neck/collar separation curve for Style A so silhouette reads gracefully
    neck_sep = (
        fg
        & (y_grid >= 390)
        & (y_grid <= 530)
        & (x_grid >= 195)
        & (x_grid <= 405)
        & (darkness > 12.0)
        & ~ribbon
    )
    neck_sep = ndimage.binary_dilation(neck_sep, iterations=1)
    neck_sep = remove_small_islands(neck_sep, min_pixels=20)

    return {
        "fg": fg,
        "ribbon": ribbon,
        "skirt": skirt,
        "hair": hair_solid,
        "lineart": lineart,
        "uniform_shadow": uniform_shadow,
        "collar_cutout": collar_cutout | neck_sep,
        "luma": luma,
    }


def composite_plate(canvas: np.ndarray, alpha: np.ndarray, rgb: tuple[int, int, int]) -> None:
    """Alpha-over composite a flat spot-color ink plate onto an RGBA float canvas (0..255)."""
    a = alpha[:, :, None]
    dst_a = canvas[:, :, 3:4] / 255.0
    out_a = a + dst_a * (1.0 - a)
    safe_a = np.maximum(out_a, 1e-6)
    ink = np.array(rgb, dtype=np.float32)[None, None, :]
    canvas[:, :, :3] = (ink * a + canvas[:, :, :3] * dst_a * (1.0 - a)) / safe_a
    canvas[:, :, 3:4] = out_a * 255.0


def build_style_a(plates: dict[str, np.ndarray], scale: int = 3) -> Image.Image:
    """Style A: Classic Solid Deep-Navy Silhouette + Butter-Gold Ribbon Accent + Crisp Sailor Collar Cutouts."""
    h, w = plates["fg"].shape
    out = np.zeros((h * scale, w * scale, 4), dtype=np.float32)

    fg_a = smooth_binary_mask(plates["fg"], scale=scale, sigma=1.4)
    ribbon_a = smooth_binary_mask(plates["ribbon"], scale=scale, sigma=1.3)
    cutout_a = smooth_binary_mask(plates["collar_cutout"], scale=scale, sigma=1.1)

    # Ribbon internal fold lines (printed in navy ink over the gold bow)
    ribbon_lines = plates["lineart"] & plates["ribbon"]
    ribbon_lines_a = smooth_binary_mask(ribbon_lines, scale=scale, sigma=1.0)

    # Knock out crisp collar lines and ribbon interior from the solid navy silhouette
    # Leave a thin 2px navy ring around the gold ribbon for tight registration feel
    ribbon_inner = ndimage.binary_erosion(plates["ribbon"], iterations=2)
    ribbon_inner_a = smooth_binary_mask(ribbon_inner, scale=scale, sigma=1.2)

    navy_a = np.clip(fg_a * (1.0 - 0.85 * cutout_a) * (1.0 - ribbon_inner_a), 0.0, 1.0)
    composite_plate(out, navy_a, INK_NAVY)
    composite_plate(out, ribbon_inner_a, INK_GOLD)
    composite_plate(out, ribbon_lines_a * ribbon_a, INK_NAVY)

    return Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8), mode="RGBA")


def build_style_b(plates: dict[str, np.ndarray], scale: int = 3) -> Image.Image:
    """Style B: 2-Color Japanese Screenprint (Solid Hair & Skirt + Crisp Face/Uniform Lineart + Gold Bow).
    Skin & sunlit blouse knock out cleanly to show the real powder-coated pedal enclosure beneath!"""
    h, w = plates["fg"].shape
    out = np.zeros((h * scale, w * scale, 4), dtype=np.float32)

    # Plate 1 (Gold): Butter-yellow ribbon bow
    ribbon_a = smooth_binary_mask(plates["ribbon"], scale=scale, sigma=1.3)
    composite_plate(out, ribbon_a, INK_GOLD)

    # Plate 2 (Deep Navy): Solid hair + solid pleated skirt + crisp face/eyes/uniform ink lines
    navy_mask = plates["hair"] | plates["skirt"] | plates["lineart"]
    navy_a = smooth_binary_mask(navy_mask, scale=scale, sigma=1.15)
    composite_plate(out, navy_a, INK_NAVY)

    return Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8), mode="RGBA")


def build_style_c(plates: dict[str, np.ndarray], scale: int = 3) -> Image.Image:
    """Style C: 3-Color Boutique Screenprint (Deep Navy + Flat Sky-Blue Cel-Shadow Plate + Gold Bow).
    Face & sunlit areas still knock out to real pedal powder-coat paint."""
    h, w = plates["fg"].shape
    out = np.zeros((h * scale, w * scale, 4), dtype=np.float32)

    # Plate 1 (Sky Blue): Flat cel-shaded uniform shadow blocks (zero soft gradient)
    sky_a = smooth_binary_mask(plates["uniform_shadow"], scale=scale, sigma=1.4)
    composite_plate(out, sky_a, INK_SKY)

    # Plate 2 (Gold): Butter-yellow ribbon bow
    ribbon_a = smooth_binary_mask(plates["ribbon"], scale=scale, sigma=1.3)
    composite_plate(out, ribbon_a, INK_GOLD)

    # Plate 3 (Deep Navy): Solid hair + pleated skirt + crisp face/eyes/uniform lineart
    navy_mask = plates["hair"] | plates["skirt"] | plates["lineart"]
    navy_a = smooth_binary_mask(navy_mask, scale=scale, sigma=1.15)
    composite_plate(out, navy_a, INK_NAVY)

    return Image.fromarray(np.clip(np.round(out), 0, 255).astype(np.uint8), mode="RGBA")


def make_comparison_sheet(imgs: list[tuple[str, str, Image.Image]], out_path: Path) -> None:
    """Present the three screenprint silhouette studies side by side on a subtle powder-coat swatch."""
    card_w, card_h = 480, 820
    pad = 36
    header_h = 84
    total_w = pad * 4 + card_w * 3
    total_h = header_h + card_h + pad * 2 + 54

    sheet = Image.new("RGBA", (total_w, total_h), (44, 34, 26, 255))
    draw = ImageDraw.Draw(sheet, "RGBA")

    font_h1 = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 28)
    font_h2 = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 19)
    font_sub = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 15)

    draw.text((pad, 24), "SUKI CHAN — Local Screenprint Silhouette Studies (0 Cloud Gen)", font=font_h1, fill=(246, 244, 238, 255))

    # Subtle powder-coat paint grain texture for the swatches
    rng = np.random.default_rng(5210)
    noise = rng.normal(0.0, 2.2, size=(card_h, card_w, 1))
    base_swatch = np.full((card_h, card_w, 3), SWATCH_BG, dtype=np.float32) + noise
    swatch_im = Image.fromarray(np.clip(np.round(base_swatch), 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")

    for i, (title, subtitle, im) in enumerate(imgs):
        cx = pad + i * (card_w + pad)
        cy = header_h
        # Rounded swatch card
        card = swatch_im.copy()
        # Fit character cleanly into card (aligned to bottom edge just like a pedal print)
        target_h = card_h - 32
        target_w = int(round(im.width * (target_h / im.height)))
        if target_w > card_w - 28:
            target_w = card_w - 28
            target_h = int(round(im.height * (target_w / im.width)))
        res = im.resize((target_w, target_h), Image.Resampling.LANCZOS)
        px = (card_w - target_w) // 2
        py = card_h - target_h
        card.alpha_composite(res, (px, py))

        sheet.alpha_composite(card, (cx, cy))
        draw.rectangle((cx, cy, cx + card_w, cy + card_h), outline=(180, 194, 206, 160), width=2)
        draw.text((cx, cy + card_h + 10), title, font=font_h2, fill=(245, 224, 152, 255))
        draw.text((cx, cy + card_h + 36), subtitle, font=font_sub, fill=(224, 228, 232, 255))

    sheet.save(out_path, format="PNG", optimize=True)
    print(f"Saved comparison sheet: {out_path}")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    plates = analyze_character(SRC_PATH)

    im_a = build_style_a(plates, scale=3)
    im_b = build_style_b(plates, scale=3)
    im_c = build_style_c(plates, scale=3)

    im_a.save(OUT_DIR / "style_a_pure_silhouette.png", optimize=True)
    im_b.save(OUT_DIR / "style_b_2color_screenprint.png", optimize=True)
    im_c.save(OUT_DIR / "style_c_3color_screenprint.png", optimize=True)

    make_comparison_sheet(
        [
            ("A. Pure Silhouette + Gold Bow", "2 专色：纯深蓝实心剪影 + 鹅黄蝴蝶结 + 领口镂空", im_a),
            ("B. 2-Color Screenprint", "2 专色：实心黑发/裙 + 锐利线稿五官 + 鹅黄结（肤色透底漆）", im_b),
            ("C. 3-Color Screenprint", "3 专色：增加平涂晴空蓝衣褶阴影（零柔焦渐变）", im_c),
        ],
        OUT_DIR / "silhouette_comparison.png",
    )
    print("Done generating local screenprint silhouette studies.")


if __name__ == "__main__":
    main()
