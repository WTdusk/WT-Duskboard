#include "PedalHardwareRenderer.h"
#include <algorithm>
#include <bit>
#include <cmath>
#include <cstdint>

namespace pedal::hardware {
namespace {
void drawMountedShadow(juce::Graphics &g, const juce::Path &shape, float size) {
    const auto offset = [size](float factor) {
        return juce::Point<int>{juce::roundToInt(shadowDirX * size * factor),
                                juce::roundToInt(shadowDirY * size * factor)};
    };
    juce::DropShadow(juce::Colours::black.withAlpha(.28f), std::max(1, juce::roundToInt(size * .23f)),
                     offset(.14f)).drawForPath(g, shape);
    juce::DropShadow(juce::Colours::black.withAlpha(.48f), std::max(1, juce::roundToInt(size * .09f)),
                     offset(.05f)).drawForPath(g, shape);
}

float noise(int x, int y, int seed) {
    auto n = static_cast<uint32_t>(x) * 374761393u + static_cast<uint32_t>(y) * 668265263u +
             static_cast<uint32_t>(seed) * 982451653u;
    n = (n ^ (n >> 13)) * 1274126177u;
    return static_cast<float>((n ^ (n >> 16)) & 65535u) / 65535.f;
}
float relief(float x, float y, int seed) {
    const int ix = static_cast<int>(std::floor(x)), iy = static_cast<int>(std::floor(y));
    float u = x - ix, v = y - iy;
    u = u * u * (3 - 2 * u);
    v = v * v * (3 - 2 * v);
    return juce::jmap(v, juce::jmap(u, noise(ix, iy, seed), noise(ix + 1, iy, seed)),
                      juce::jmap(u, noise(ix, iy + 1, seed), noise(ix + 1, iy + 1, seed)));
}
juce::Path hexagon(juce::Point<float> centre, float radius) {
    juce::Path path;
    for (int i = 0; i < 6; ++i) {
        const float a = juce::MathConstants<float>::twoPi * i / 6.f;
        const auto p = centre + juce::Point<float>(std::cos(a), std::sin(a)) * radius;
        if (i == 0)
            path.startNewSubPath(p);
        else
            path.lineTo(p);
    }
    path.closeSubPath();
    return path;
}
} // namespace

juce::Image makeFinishTexture(int width, int height, int style, float amount, int seed) {
    // Share immutable images across equal recipes/instances and board rebuilds.
    // Bound density for unusually long authored outlines as well.
    width = std::clamp(width, 1, 2048);
    height = std::clamp(height, 1, 2048);
    uint64_t key = 0xa418e7d2b16c334full;
    for (const auto value :
         {static_cast<uint32_t>(width), static_cast<uint32_t>(height), static_cast<uint32_t>(style),
          std::bit_cast<uint32_t>(amount), static_cast<uint32_t>(seed)}) {
        key ^= value;
        key *= 1099511628211ull;
    }
    const auto cacheKey = static_cast<juce::int64>(key);
    if (auto cached = juce::ImageCache::getFromHashCode(cacheKey); cached.isValid())
        return cached;
    // Fixed 2x face density: stable across repaints/zoom, never random per frame
    // and never generated on the audio callback.
    juce::Image image(juce::Image::ARGB, width * 2, height * 2, true);
    juce::Image::BitmapData pixels(image, juce::Image::BitmapData::writeOnly);
    for (int y = 0; y < image.getHeight(); ++y)
        for (int x = 0; x < image.getWidth(); ++x) {
            const float fine = noise(x, y, seed) - .5f;
            float value = fine * .065f;
            if (style == 1) {
                const float px = x * .38f, py = y * .38f;
                value = (relief(px - .38f, py - .38f, seed) - relief(px + .38f, py + .38f, seed)) * .46f +
                        fine * .07f;
            } else if (style == 2) {
                value = fine > .46f ? .34f : fine < -.43f ? -.18f : fine * .05f;
            } else if (style == 3)
                value = fine * .045f;
            value *= amount;
            pixels.setPixelColour(x, y,
                                  (value > 0 ? juce::Colours::white : juce::Colours::black)
                                      .withAlpha(std::min(.5f, std::abs(value))));
        }
    juce::ImageCache::addImageToCache(image, cacheKey);
    return image;
}

juce::Image makePaintRelief(int width, int height, int seed) {
    width = std::clamp(width, 1, 2048);
    height = std::clamp(height, 1, 2048);
    const auto cacheKey = static_cast<juce::int64>(0x5041494e54524c46ull ^ (uint64_t(width) << 40) ^
                                                   (uint64_t(height) << 20) ^ uint64_t(seed));
    if (auto cached = juce::ImageCache::getFromHashCode(cacheKey); cached.isValid())
        return cached;
    juce::Image image(juce::Image::ARGB, width * 2, height * 2, true);
    juce::Image::BitmapData pixels(image, juce::Image::BitmapData::writeOnly);
    // Offsets towards / away from the key light for the peel relief.
    const float lx = shadowDirX * .55f, ly = shadowDirY * .55f;
    for (int y = 0; y < image.getHeight(); ++y)
        for (int x = 0; x < image.getWidth(); ++x) {
            const float mottle = (relief(x / 95.f, y / 95.f, seed + 11) - .5f) * .050f +
                                 (relief(x / 26.f, y / 26.f, seed + 12) - .5f) * .022f;
            const float px = x * .30f, py = y * .30f;
            const float peel = (relief(px - lx, py - ly, seed + 13) - relief(px + lx, py + ly, seed + 13)) * .060f;
            const float value = mottle + peel;
            pixels.setPixelColour(x, y, (value > 0 ? juce::Colours::white : juce::Colours::black)
                                            .withAlpha(std::min(.5f, std::abs(value))));
        }
    juce::ImageCache::addImageToCache(image, cacheKey);
    return image;
}

juce::Image makeInkWear(const juce::Drawable &artwork, int width, int height, juce::Colour paintTop,
                        juce::Colour paintBottom, int seed, juce::int64 cacheKey) {
    if (cacheKey != 0)
        if (auto cached = juce::ImageCache::getFromHashCode(cacheKey); cached.isValid())
            return cached;
    width = std::clamp(width, 1, 2048);
    height = std::clamp(height, 1, 2048);
    constexpr int density = 3;
    const int iw = width * density, ih = height * density;
    juce::Image source(juce::Image::ARGB, iw, ih, true);
    {
        juce::Graphics g(source);
        auto bounds = artwork.getDrawableBounds();
        if (auto *composite = dynamic_cast<const juce::DrawableComposite *>(&artwork))
            bounds = composite->getContentArea();
        artwork.draw(g, 1.f,
                     juce::RectanglePlacement(juce::RectanglePlacement::stretchToFit)
                         .getTransformToFit(bounds, {0.f, 0.f, float(iw), float(ih)}));
    }
    // Ink mask: saturated, mostly opaque artwork. Neutral greys (washer, bezel) and
    // faint shadow washes are not printed ink.
    std::vector<float> ink(size_t(iw) * size_t(ih), 0.f);
    {
        juce::Image::BitmapData in(source, juce::Image::BitmapData::readOnly);
        for (int y = 0; y < ih; ++y)
            for (int x = 0; x < iw; ++x) {
                const auto colour = in.getPixelColour(x, y);
                const float a = colour.getFloatAlpha();
                if (a < .2f)
                    continue;
                const float hi = std::max({colour.getFloatRed(), colour.getFloatGreen(), colour.getFloatBlue()});
                const float lo = std::min({colour.getFloatRed(), colour.getFloatGreen(), colour.getFloatBlue()});
                if (hi > 0 && (hi - lo) / hi > .22f)
                    ink[size_t(y) * size_t(iw) + size_t(x)] = a;
            }
    }
    auto at = [&](int x, int y) {
        return x < 0 || y < 0 || x >= iw || y >= ih ? 0.f : ink[size_t(y) * size_t(iw) + size_t(x)];
    };
    juce::Image image(juce::Image::ARGB, iw, ih, true);
    juce::Image::BitmapData out(image, juce::Image::BitmapData::writeOnly);
    const float norm = float(iw) * iw + float(ih) * ih;
    for (int y = 0; y < ih; ++y)
        for (int x = 0; x < iw; ++x) {
            const float m = at(x, y), up = at(x - 1, y - 2), down = at(x + 1, y + 2);
            if (m <= 0 && up <= 0)
                continue;
            // Paint showing through: rare mesh pinholes plus soft thin patches.
            const float pin = noise(x, y, seed + 21) > .985f ? .26f : 0.f;
            const float thin = std::max(0.f, relief(x * .085f, y * .085f, seed + 22) - .68f) * .28f;
            const float through = m * (pin + thin);
            const float t = std::clamp((float(x) * iw + float(y) * ih) / norm, 0.f, 1.f);
            const auto paint = paintTop.interpolatedWith(paintBottom, t);
            float r = paint.getFloatRed() * through, gr = paint.getFloatGreen() * through,
                  b = paint.getFloatBlue() * through, a = through;
            auto over = [&](float cr, float cg, float cb, float ca) {
                r = cr * ca + r * (1 - ca);
                gr = cg * ca + gr * (1 - ca);
                b = cb * ca + b * (1 - ca);
                a = ca + a * (1 - ca);
            };
            // Ink edge relief: the edge facing the light catches it, the far edge
            // is a touch darker and drops a hairline shadow onto the paint.
            if (const float lit = m * std::max(0.f, m - up) * .20f; lit > 0)
                over(1, 1, 1, lit);
            if (const float far = m * std::max(0.f, m - down) * .12f; far > 0)
                over(0, 0, 0, far);
            if (const float drop = (1 - m) * std::max(0.f, up - m) * .22f; drop > 0)
                over(0, 0, 0, drop);
            if (a <= 0)
                continue;
            out.setPixelColour(x, y, juce::Colour::fromFloatRGBA(r / a, gr / a, b / a, a));
        }
    if (cacheKey != 0)
        juce::ImageCache::addImageToCache(image, cacheKey);
    return image;
}

juce::Image makeWoodTexture() {
    constexpr juce::int64 key = 0x574f4f4453544701ll;
    if (auto cached = juce::ImageCache::getFromHashCode(key); cached.isValid())
        return cached;
    juce::Image image(juce::Image::RGB, 1024, 1024, false);
    juce::Image::BitmapData pixels(image, juce::Image::BitmapData::writeOnly);
    for (int y = 0; y < 1024; ++y)
        for (int x = 0; x < 1024; ++x) {
            const int plank = x / 171, local = x % 171;
            const float phase = noise(plank, 8, 1917) * 6.28f;
            const float warp = relief(x * .012f, y * .003f, 1917) * 12.f + std::sin(y * .006f + phase) * 4.f;
            const float grain = std::sin((x + warp) * .54f + relief(x * .06f, y * .008f, 55) * 3.f);
            const float growth = std::sin((x + warp) * .092f + phase);
            float light = 1.f + (noise(plank, 3, 1917) - .5f) * .13f + growth * .045f -
                          std::pow(std::abs(grain), 12.f) * .075f + (noise(x, y, 22) - .5f) * .035f;
            const int joint = 220 + (plank * 193) % 680;
            if (local == 0 || y == joint)
                light *= .60f;
            else if (local == 1 || y == joint + 1)
                light *= 1.08f;
            pixels.setPixelColour(x, y,
                                  juce::Colour(juce::uint8(std::clamp(151.f * light, 0.f, 255.f)),
                                               juce::uint8(std::clamp(116.f * light, 0.f, 255.f)),
                                               juce::uint8(std::clamp(78.f * light, 0.f, 255.f))));
        }
    juce::ImageCache::addImageToCache(image, key);
    return image;
}

void drawWoodenStage(juce::Graphics &g, juce::Rectangle<float> area, const juce::Image &wood) {
    juce::Path shape;
    shape.addRoundedRectangle(area, 12.f);
    {
        juce::Graphics::ScopedSaveState save(g);
        g.reduceClipRegion(shape);
        g.setTiledImageFill(wood, juce::roundToInt(area.getX()), juce::roundToInt(area.getY()), 1.f);
        g.fillRect(area);
        g.setGradientFill(juce::ColourGradient(juce::Colours::white.withAlpha(.04f), area.getX(), area.getY(),
                                               juce::Colours::black.withAlpha(.13f), area.getRight(),
                                               area.getBottom(), false));
        g.fillRect(area);
    }
    g.setColour(juce::Colour(0xff514332));
    g.strokePath(shape, juce::PathStrokeType(1.4f));
    g.setColour(juce::Colour(0x28fff0d2));
    g.drawRoundedRectangle(area.reduced(1.5f), 10.f, 1.f);
}

void drawSkirtedKnob(juce::Graphics &g, juce::Rectangle<float> b, float angle, juce::Colour cap,
                     juce::Colour skirt, juce::Colour pointer, bool planView) {
    const auto c = b.getCentre();
    const float r = std::min(b.getWidth(), b.getHeight()) * .36f;
    juce::Path body;
    body.addEllipse(c.x - r, c.y - r, 2 * r, 2 * r);
    if (planView) {
        drawMountedShadow(g, body, r);
    } else {
        juce::DropShadow(juce::Colour(0x9f000000), 8, {2, 6}).drawForPath(g, body);
        juce::DropShadow(juce::Colour(0xcf000000), 3, {0, 2}).drawForPath(g, body);
        g.setColour(skirt.darker(.3f));
        g.fillEllipse(c.x - r, c.y - r + 3, 2 * r, 2 * r);
    }
    g.setGradientFill(juce::ColourGradient(skirt.brighter(.3f), c.x - r, c.y - r, skirt.darker(.3f), c.x + r,
                                           c.y + r, false));
    g.fillPath(body);
    for (int i = 0; i < 24; ++i) {
        const float a = juce::MathConstants<float>::twoPi * i / 24.f + (planView ? angle : 0.f);
        const auto d = juce::Point<float>(std::sin(a), -std::cos(a));
        g.setColour(juce::Colour(0xff747d72).withAlpha(.35f));
        g.drawLine({c + d * (r * .83f), c + d * r}, std::max(.7f, r * .05f));
    }
    auto disk = juce::Rectangle<float>(c.x - r * .67f, c.y - r * .67f, r * 1.34f, r * 1.34f);
    g.setColour(juce::Colours::black.withAlpha(.75f));
    g.fillEllipse(disk.expanded(1.5f));
    g.setGradientFill(juce::ColourGradient(cap.brighter(.30f), disk.getX(), disk.getY(), cap.darker(.23f),
                                           disk.getRight(), disk.getBottom(), false));
    g.fillEllipse(disk);
    {
        juce::Graphics::ScopedSaveState save(g);
        juce::Path clip;
        clip.addEllipse(disk);
        g.reduceClipRegion(clip);
        for (int i = 0; i < 48; ++i) {
            const float a = juce::MathConstants<float>::twoPi * i / 48.f;
            const auto d = juce::Point<float>(std::cos(a), std::sin(a));
            g.setColour(i % 2 ? juce::Colours::white.withAlpha(.10f) : juce::Colours::black.withAlpha(.06f));
            g.drawLine({c, c + d * r}, .45f);
        }
        g.setColour(cap.brighter(.5f).withAlpha(.65f));
        g.drawEllipse(disk.reduced(.5f), .7f);
        // Pointer is on the black skirt, separate from the brushed gold cap.
    }
    const auto d = juce::Point<float>(std::sin(angle), -std::cos(angle));
    g.setColour(pointer);
    g.drawLine({c + d * (r * .73f), c + d * (r * .97f)}, std::max(1.7f, r * .09f));
}

void drawRubberTreadle(juce::Graphics &g, juce::Rectangle<float> b, bool planView) {
    juce::Path body;
    body.addRoundedRectangle(b, 4.f);
    const auto centre = b.getCentre();
    const juce::Point<float> lightDirection(shadowDirX, shadowDirY);
    const float span = b.getWidth() * shadowDirX + b.getHeight() * shadowDirY;
    if (planView) {
        const float height = std::clamp(std::min(b.getWidth(), b.getHeight()) * .10f, 8.f, 16.f);
        drawCastShadow(g, body, height);
        juce::ColourGradient bevel(juce::Colour(0xff9da496), centre - lightDirection * (span * .5f),
                                    juce::Colour(0xff141a16), centre + lightDirection * (span * .5f), false);
        bevel.addColour(.44, juce::Colour(0xff5b6459));
        g.setGradientFill(bevel);
    } else {
        juce::DropShadow(juce::Colour(0xa8000000), 9, {2, 5}).drawForPath(g, body);
        g.setGradientFill(juce::ColourGradient(juce::Colour(0xff8b9187), b.getX(), b.getY(),
                                               juce::Colour(0xff242b28), b.getRight(), b.getBottom(), false));
    }
    g.fillPath(body);
    auto pad = b.reduced(planView ? 6.5f : 4.f);
    if (planView) {
        g.setColour(juce::Colour(0xff212821));
        g.fillRoundedRectangle(pad.expanded(1.25f), 3.5f);
    }
    g.setGradientFill(juce::ColourGradient(juce::Colour(0xff41463f), pad.getX(), pad.getY(),
                                           juce::Colour(0xff202622), pad.getRight(), pad.getBottom(), false));
    g.fillRoundedRectangle(pad, 2.f);
    {
        juce::Graphics::ScopedSaveState save(g);
        juce::Path shape;
        shape.addRoundedRectangle(pad, 2.f);
        g.reduceClipRegion(shape);
        g.drawImage(makeFinishTexture(250, 180, 0, .9f, 971), pad);
    }
    g.setColour(juce::Colour(0x665d655c));
    g.drawRoundedRectangle(pad.reduced(1.f), 2.f, .8f);
    if (planView) {
        juce::Path lip;
        lip.startNewSubPath(b.getX() + 1.4f, b.getBottom() - 5.f);
        lip.lineTo(b.getX() + 1.4f, b.getY() + 5.f);
        lip.quadraticTo(b.getX() + 1.4f, b.getY() + 1.4f, b.getX() + 5.f, b.getY() + 1.4f);
        lip.lineTo(b.getRight() - 5.f, b.getY() + 1.4f);
        g.setColour(juce::Colour(0x80ccd1c1));
        g.strokePath(lip, juce::PathStrokeType(1.1f));
    }
}

void drawPanelStep(juce::Graphics &g, juce::Rectangle<float> face, float position, juce::Colour paint, bool planView) {
    const float y = face.getY() + face.getHeight() * position;
    if (planView) {
        const auto left = face.getX() + 6.f;
        const auto right = face.getRight() - 6.f;
        g.setGradientFill(juce::ColourGradient(paint.brighter(.40f).withAlpha(.74f), 0, y,
                                                paint.withAlpha(0.f), 0, y - 4.f, false));
        g.fillRect(left, y - 4.f, right - left, 4.f);
        const juce::Point<float> offset(shadowDirX * 6.f, shadowDirY * 6.f);
        juce::Path shadow;
        shadow.addQuadrilateral(left, y, right, y, right + offset.x, y + offset.y,
                                left + offset.x, y + offset.y);
        g.setGradientFill(juce::ColourGradient(juce::Colours::black.withAlpha(.56f), 0, y,
                                                juce::Colours::transparentBlack, 0, y + offset.y, false));
        g.fillPath(shadow);
        return;
    }
    g.setGradientFill(juce::ColourGradient(juce::Colours::black.withAlpha(.5f), 0, y - 5,
                                           juce::Colours::black.withAlpha(0.f), 0, y + 7, false));
    g.fillRect(face.getX() + 4, y - 5, face.getWidth() - 8, 12.f);
    g.setColour(paint.brighter(.8f).withAlpha(.6f));
    g.drawHorizontalLine(juce::roundToInt(y), face.getX() + 4, face.getRight() - 4);
    g.setColour(paint.darker(.4f));
    g.drawHorizontalLine(juce::roundToInt(y + 2), face.getX() + 4, face.getRight() - 4);
}

void drawFoldedRims(juce::Graphics &g, juce::Rectangle<float> b, juce::Colour top, juce::Colour bottom) {
    for (const bool right : {false, true}) {
        auto lip = juce::Rectangle<float>(right ? b.getRight() - 7.f : b.getX(), b.getY() + 2.f, 7.f,
                                          b.getHeight() - 4.f);
        g.setGradientFill(juce::ColourGradient(bottom.darker(.5f), lip.getX(), 0, top.brighter(.18f),
                                               lip.getRight(), 0, false));
        g.fillRoundedRectangle(lip, 2.2f);
        g.setColour(juce::Colours::black.withAlpha(.7f));
        g.drawVerticalLine(static_cast<int>(right ? lip.getX() - 1.f : lip.getRight() + 1.f), b.getY() + 5.f,
                           b.getBottom() - 5.f);
        g.setColour(top.brighter(.5f).withAlpha(.55f));
        g.drawVerticalLine(static_cast<int>(right ? lip.getRight() - 2.f : lip.getX() + 2.f), b.getY() + 4.f,
                           b.getBottom() - 4.f);
    }
    g.setColour(juce::Colours::black.withAlpha(.8f));
    g.drawHorizontalLine(static_cast<int>(b.getY() + 6.f), b.getX() + 8.f, b.getRight() - 8.f);
    g.setColour(top.brighter(.65f).withAlpha(.45f));
    g.drawHorizontalLine(static_cast<int>(b.getY() + 5.f), b.getX() + 8.f, b.getRight() - 8.f);
    g.setColour(juce::Colours::black.withAlpha(.6f));
    g.drawHorizontalLine(static_cast<int>(b.getBottom() - 4.f), b.getX() + 7.f, b.getRight() - 7.f);
}

void drawKnurledKnob(juce::Graphics &g, juce::Rectangle<float> b, float angle, juce::Colour cap,
                     juce::Colour skirt, juce::Colour pointer, bool planView, bool fluted) {
    const auto c = b.getCentre();
    const float r = std::min(b.getWidth(), b.getHeight()) * .36f;
    const int grooves = fluted ? 8 : 48;
    juce::Path silhouette;
    if (fluted) {
        for (int i = 0; i < 160; ++i) {
            const float a = juce::MathConstants<float>::twoPi * i / 160.f;
            const float cut = std::max(0.f, std::cos(grooves * (a - angle)));
            const auto p = c + juce::Point<float>(std::sin(a), -std::cos(a)) * (r * (1.f - .09f * cut));
            if (i == 0)
                silhouette.startNewSubPath(p);
            else
                silhouette.lineTo(p);
        }
        silhouette.closeSubPath();
    } else {
        silhouette.addEllipse(c.x - r, c.y - r, 2 * r, 2 * r);
    }
    if (planView) {
        drawMountedShadow(g, silhouette, r);
    } else {
        juce::DropShadow(juce::Colour(0xb0000000), 9, {3, 7}).drawForPath(g, silhouette);
        juce::DropShadow(juce::Colour(0xe0000000), 3, {0, 2}).drawForPath(g, silhouette);
        g.setColour(skirt.darker(.3f));
        g.fillEllipse(c.x - r, c.y - r + 4.f, 2 * r, 2 * r);
    }
    g.setGradientFill(juce::ColourGradient(skirt.brighter(.7f), c.x - r, c.y - r, skirt.darker(.3f), c.x + r,
                                           c.y + r, false));
    if (fluted)
        g.fillPath(silhouette);
    else
        g.fillEllipse(c.x - r, c.y - r, 2 * r, 2 * r);
    for (int i = 0; i < grooves; ++i) {
        const float a = juce::MathConstants<float>::twoPi * i / grooves + (planView ? angle : 0.f);
        const auto direction = juce::Point<float>(std::sin(a), -std::cos(a));
        const float light = planView ? -direction.x * shadowDirX - direction.y * shadowDirY
                                     : -direction.x - direction.y;
        g.setColour(juce::Colours::white.withAlpha(.10f + .14f * std::max(0.f, light)));
        const auto p = c + direction * (r * (fluted ? .76f : .88f));
        const auto q = c + direction * (r * (fluted ? .90f : 1.f));
        g.drawLine({p, q}, std::max(.65f, r * .027f));
    }
    const float capDiameter = r * (fluted ? 1.52f : 1.76f);
    auto face = b.withSizeKeepingCentre(capDiameter, capDiameter);
    g.setGradientFill(juce::ColourGradient(cap.brighter(.12f), face.getX(), face.getY(), cap.darker(.32f),
                                           face.getRight(), face.getBottom(), false));
    g.fillEllipse(face);
    g.setColour(juce::Colours::black.withAlpha(.7f));
    g.drawEllipse(face, .9f);
    g.setColour(juce::Colours::white.withAlpha(.13f));
    g.drawEllipse(face.reduced(.9f), .55f);
    const auto direction = juce::Point<float>(std::sin(angle), -std::cos(angle));
    g.setColour(pointer);
    g.drawLine({c + direction * (r * .37f), c + direction * (r * .80f)}, std::max(1.8f, r * .075f));
}

void drawSmoothKnob(juce::Graphics &g, juce::Rectangle<float> b, float angle, juce::Colour cap,
                    juce::Colour skirt, juce::Colour pointer, bool planView) {
    const auto c = b.getCentre();
    const float r = std::min(b.getWidth(), b.getHeight()) * .36f;
    juce::Path body;
    body.addEllipse(c.x - r, c.y - r, 2 * r, 2 * r);
    if (planView) {
        drawMountedShadow(g, body, r);
    } else {
        juce::DropShadow(juce::Colour(0x90000000), 8, {2, 6}).drawForPath(g, body);
        juce::DropShadow(juce::Colour(0xcf000000), 3, {0, 2}).drawForPath(g, body);
        g.setColour(skirt.darker(.45f));
        g.fillEllipse(c.x - r, c.y - r + 3, 2 * r, 2 * r);
    }
    g.setGradientFill(juce::ColourGradient(cap.brighter(.22f), c.x - r, c.y - r, skirt.darker(.3f), c.x + r,
                                           c.y + r, false));
    g.fillPath(body);
    auto face = juce::Rectangle<float>(c.x - r * .88f, c.y - r * .88f, r * 1.76f, r * 1.76f);
    g.setGradientFill(juce::ColourGradient(cap.brighter(.11f), face.getX(), face.getY(), cap.darker(.16f),
                                           face.getRight(), face.getBottom(), false));
    g.fillEllipse(face);
    g.setColour(juce::Colours::white.withAlpha(.15f));
    g.drawEllipse(face, .65f);
    g.setColour(juce::Colours::black.withAlpha(.6f));
    g.drawEllipse(b.withSizeKeepingCentre(r * 2, r * 2), .8f);
    const auto d = juce::Point<float>(std::sin(angle), -std::cos(angle));
    g.setColour(pointer);
    g.drawLine({c + d * (r * .38f), c + d * (r * .83f)}, std::max(1.6f, r * .065f));
}

void drawAcrylicKnob(juce::Graphics &g, juce::Rectangle<float> b, float angle, juce::Colour cap,
                     juce::Colour skirt, juce::Colour pointer, bool planView) {
    const auto c = b.getCentre();
    const float r = std::min(b.getWidth(), b.getHeight()) * .36f;
    // Ten rounded lobes form the moulded grip. Lighting stays in panel space
    // while the grip and index turn together with the physical control.
    juce::Path body;
    for (int i = 0; i < 240; ++i) {
        const float a = juce::MathConstants<float>::twoPi * i / 240.f;
        const float radius = r * (.94f + .06f * std::cos(10.f * (a - angle)));
        const auto p = c + juce::Point<float>(std::sin(a), -std::cos(a)) * radius;
        if (i == 0) body.startNewSubPath(p);
        else body.lineTo(p);
    }
    body.closeSubPath();
    if (planView) {
        drawMountedShadow(g, body, r);
    } else {
        juce::DropShadow(juce::Colour(0x65000000), 7, {2, 4}).drawForPath(g, body);
        auto lower = body;
        lower.applyTransform(juce::AffineTransform::translation(0, 2.f));
        g.setColour(skirt.withAlpha(.38f));
        g.fillPath(lower);
    }
    g.setGradientFill(juce::ColourGradient(cap.brighter(.32f).withAlpha(.68f), c.x - r, c.y - r,
                                           skirt.withAlpha(.44f), c.x + r, c.y + r, false));
    g.fillPath(body);
    g.setColour(juce::Colours::white.withAlpha(.65f));
    g.strokePath(body, juce::PathStrokeType(.85f));
    for (int i = 0; i < 10; ++i) {
        const float a = angle + juce::MathConstants<float>::twoPi * i / 10.f;
        const auto d = juce::Point<float>(std::sin(a), -std::cos(a));
        g.setColour(juce::Colours::white.withAlpha(.30f));
        g.drawLine({c + d * (r * .72f), c + d * (r * .93f)}, std::max(.8f, r * .065f));
    }
    auto hub = b.withSizeKeepingCentre(r * 1.22f, r * 1.22f);
    g.setGradientFill(juce::ColourGradient(cap.withAlpha(.86f), hub.getX(), hub.getY(),
                                           skirt.withAlpha(.72f), hub.getRight(), hub.getBottom(), false));
    g.fillEllipse(hub);
    g.setColour(juce::Colours::white.withAlpha(.48f));
    g.drawEllipse(hub, .75f);
    g.setColour(juce::Colours::white.withAlpha(.18f));
    g.fillEllipse(c.x - r * .40f, c.y - r * .44f, r * .45f, r * .22f);
    const auto d = juce::Point<float>(std::sin(angle), -std::cos(angle));
    g.setColour(pointer);
    g.drawLine({c + d * (r * .22f), c + d * (r * .88f)}, std::max(1.5f, r * .065f));
}

void drawScallopedKnob(juce::Graphics &g, juce::Rectangle<float> b, float angle, juce::Colour cap,
                       juce::Colour skirt, juce::Colour pointer) {
    const auto c = b.getCentre();
    const float r = std::min(b.getWidth(), b.getHeight()) * .36f;
    constexpr int flutes = 18;
    // Shallow rounded grooves cut into a round grip. Geometry follows the shaft.
    juce::Path grip;
    for (int i = 0; i < 264; ++i) {
        const float a = juce::MathConstants<float>::twoPi * i / 264.f;
        const float groove = std::pow(std::max(0.f, std::cos(flutes * (a - angle))), 3.f);
        const auto p = c + juce::Point<float>(std::sin(a), -std::cos(a)) * (r * (1.f - .035f * groove));
        if (i == 0)
            grip.startNewSubPath(p);
        else
            grip.lineTo(p);
    }
    grip.closeSubPath();
    // Shadows stay inside the control bounds (radius + offset < 0.39 r) so they never clip square.
    juce::DropShadow(juce::Colour(0x48000000), juce::roundToInt(r * .22f),
                     {juce::roundToInt(r * .07f), juce::roundToInt(r * .14f)})
        .drawForPath(g, grip);
    juce::DropShadow(juce::Colour(0x9c000000), juce::roundToInt(r * .12f), {1, juce::roundToInt(r * .09f)})
        .drawForPath(g, grip);
    juce::DropShadow(juce::Colour(0xc8000000), 2, {1, 2}).drawForPath(g, grip);
    // Strict plan view: the grip's side wall is hidden under its own top; height
    // reads from the shadows above (same upper-left key light as the enclosure).
    // The grip takes the skirt colour; the domed top takes the cap colour.
    g.setGradientFill(juce::ColourGradient(skirt.brighter(.55f), c.x - r, c.y - r, skirt.darker(.25f), c.x + r,
                                           c.y + r, false));
    g.fillPath(grip);
    for (int i = 0; i < flutes; ++i) {
        const float a = angle + juce::MathConstants<float>::twoPi * i / flutes;
        const auto d = juce::Point<float>(std::sin(a), -std::cos(a));
        const float lit = std::max(0.f, -d.x * .7f - d.y * .7f);
        g.setColour(juce::Colours::black.withAlpha(.10f + .10f * (1.f - lit)));
        g.drawLine({c + d * (r * .80f), c + d * (r * .975f)}, std::max(1.f, r * .075f));
        const auto side = juce::Point<float>(-d.y, d.x) * std::max(.8f, r * .06f);
        g.setColour(juce::Colours::white.withAlpha(.04f + .12f * lit));
        g.drawLine({c + side + d * (r * .81f), c + side + d * (r * .96f)}, std::max(.6f, r * .04f));
    }
    g.setColour(juce::Colours::white.withAlpha(.22f));
    g.drawEllipse(b.withSizeKeepingCentre(r * 1.92f, r * 1.92f), .6f);
    // Domed top stands proud of the grip and casts onto it.
    auto dome = b.withSizeKeepingCentre(r * 1.42f, r * 1.42f);
    juce::Path domePath;
    domePath.addEllipse(dome);
    juce::DropShadow(juce::Colour(0x90000000), juce::roundToInt(std::max(2.f, r * .16f)),
                     {juce::roundToInt(r * .05f), juce::roundToInt(std::max(1.f, r * .10f))})
        .drawForPath(g, domePath);
    g.setColour(skirt.darker(.5f).withAlpha(.8f));
    g.drawEllipse(dome.expanded(.6f), std::max(.8f, r * .04f));
    juce::ColourGradient top(cap.brighter(.42f), c.x - r * .30f, c.y - r * .36f, cap.darker(.22f),
                             c.x + r * .62f, c.y + r * .70f, true);
    top.addColour(.55, cap);
    g.setGradientFill(top);
    g.fillEllipse(dome);
    g.setColour(juce::Colours::white.withAlpha(.30f));
    g.drawEllipse(dome.reduced(.6f), .6f);
    g.setColour(juce::Colours::white.withAlpha(.16f));
    g.fillEllipse(c.x - r * .46f, c.y - r * .50f, r * .48f, r * .26f);
    const auto d = juce::Point<float>(std::sin(angle), -std::cos(angle));
    const float width = std::max(1.8f, r * .11f);
    g.setColour(juce::Colours::black.withAlpha(.28f));
    g.drawLine({c + d * (r * .24f) + juce::Point<float>(.5f, .8f), c + d * (r * .68f) + juce::Point<float>(.5f, .8f)},
               width);
    g.setColour(pointer);
    juce::Path line;
    line.startNewSubPath(c + d * (r * .24f));
    line.lineTo(c + d * (r * .68f));
    g.strokePath(line, juce::PathStrokeType(width, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
}

void drawSideJack(juce::Graphics &g, juce::Rectangle<float> housing, bool rightSide, bool brass, float castLength) {
    // Plated metal reads by its reflections, not by being pale: a bright sliver on
    // the facet that faces the upper-left key light, a dim body, and the warm floor
    // mirrored in the facet that faces down. Nickel here is deliberately grey.
    const auto hi = brass ? juce::Colour(0xfff3e2a6) : juce::Colour(0xffe9ecec);
    const auto lit = brass ? juce::Colour(0xffc9a45a) : juce::Colour(0xffa9b0b3);
    const auto body = brass ? juce::Colour(0xff9a7a3c) : juce::Colour(0xff7c8488);
    const auto low = brass ? juce::Colour(0xff4f3a1a) : juce::Colour(0xff3c4246);
    const auto floor = juce::Colour(0xff7a5d3e);
    const float w = housing.getWidth(), h = housing.getHeight();
    const float out = rightSide ? 1.f : -1.f;
    const float wall = rightSide ? housing.getX() + 2.f : housing.getRight() - 2.f;
    const float reach = std::max(1.f, w - 2.f);
    // Spans measured outward from the side wall: washer, hex nut, threaded bushing.
    auto span = [&](float from, float length, float height) {
        const float a = wall + out * from, b = wall + out * (from + length);
        return juce::Rectangle<float>(std::min(a, b), housing.getCentreY() - height * .5f, std::abs(b - a), height);
    };
    const auto washer = span(-2.f, 2.f + reach * .10f, h * 1.10f);
    const auto nut = span(reach * .10f, reach * .44f, h);
    const auto bushing = span(reach * .52f, reach * .48f, h * .62f);
    juce::Path silhouette;
    silhouette.addRectangle(washer);
    silhouette.addRoundedRectangle(nut, .5f);
    silhouette.addRoundedRectangle(bushing, .4f);
    if (castLength > 0) {
        // The jack sits half way up the wall, so its shadow lands well down and to
        // the right of it, soft and with no contact line.
        const auto along = [&](float k) {
            return juce::Point<int>(juce::roundToInt(shadowDirX * castLength * k),
                                    juce::roundToInt(shadowDirY * castLength * k));
        };
        juce::DropShadow(juce::Colours::black.withAlpha(.30f), juce::roundToInt(castLength * .55f), along(.55f))
            .drawForPath(g, silhouette);
        juce::DropShadow(juce::Colours::black.withAlpha(.22f), juce::roundToInt(castLength * .25f), along(.22f))
            .drawForPath(g, silhouette);
    } else {
        juce::DropShadow(juce::Colour(0x8a000000), 5, {1, 3}).drawForPath(g, silhouette);
    }
    // Washer: a thin dark ring pressed against the wall.
    g.setGradientFill(juce::ColourGradient(lit.darker(.25f), 0, washer.getY(), low.darker(.3f), 0, washer.getBottom(),
                                           false));
    g.fillRect(washer);
    // Threaded bushing: a cylinder, so a smooth roll-off with one soft highlight.
    {
        juce::ColourGradient roll(low, 0, bushing.getY(), low.interpolatedWith(floor, .35f), 0, bushing.getBottom(),
                                  false);
        roll.addColour(.18, hi.withMultipliedAlpha(.95f).interpolatedWith(lit, .35f));
        roll.addColour(.42, lit);
        roll.addColour(.72, body.darker(.35f));
        g.setGradientFill(roll);
        g.fillRoundedRectangle(bushing, .4f);
        const float pitch = std::max(.9f, h * .065f);
        for (float x = bushing.getX() + pitch * .5f; x < bushing.getRight() - pitch * .3f; x += pitch) {
            g.setColour(juce::Colours::black.withAlpha(.30f));
            g.drawLine(x, bushing.getY() + .3f, x, bushing.getBottom() - .3f, .45f);
            g.setColour(juce::Colours::white.withAlpha(.16f));
            g.drawLine(x - pitch * .4f, bushing.getY() + .3f, x - pitch * .4f, bushing.getCentreY(), .35f);
        }
        // Mouth of the bushing: the end face is edge-on from above, a dark hairline.
        const float tip = rightSide ? bushing.getRight() - .35f : bushing.getX() + .35f;
        g.setColour(juce::Colours::black.withAlpha(.55f));
        g.drawLine(tip, bushing.getY() + .2f, tip, bushing.getBottom() - .2f, .7f);
    }
    // Hex nut lying on its side with a flat on top: seen from above that is a
    // narrow upper facet, the broad top flat and a narrow lower facet.
    {
        const float y0 = nut.getY(), y1 = nut.getBottom();
        juce::ColourGradient facets(lit, 0, y0, low.interpolatedWith(floor, .45f), 0, y1, false);
        auto hard = [&](double t, juce::Colour a, juce::Colour b) {
            facets.addColour(t - .004, a);
            facets.addColour(t + .004, b);
        };
        facets.addColour(.10, hi);
        facets.addColour(.20, lit.interpolatedWith(hi, .4f));
        hard(.25, lit.interpolatedWith(hi, .25f), body.brighter(.10f));
        facets.addColour(.45, body.brighter(.18f));
        facets.addColour(.62, body);
        hard(.75, body.darker(.12f), low);
        g.setGradientFill(facets);
        g.fillRoundedRectangle(nut, .5f);
        // Chamfered outer corners of the nut catch a little light or fall dark.
        const float chamfer = std::max(.5f, nut.getWidth() * .12f);
        auto outer = rightSide ? nut.withTrimmedLeft(nut.getWidth() - chamfer) : nut.withWidth(chamfer);
        g.setColour(juce::Colours::black.withAlpha(.16f));
        g.fillRect(outer);
        g.setColour(juce::Colours::white.withAlpha(.35f));
        g.drawLine(nut.getX() + .4f, y0 + nut.getHeight() * .25f, nut.getRight() - .4f, y0 + nut.getHeight() * .25f,
                   .35f);
        g.setColour(juce::Colours::black.withAlpha(.45f));
        g.drawRoundedRectangle(nut, .5f, .45f);
    }
    // Occlusion where the nut meets the washer and the washer meets the wall.
    const float seam = rightSide ? nut.getX() : nut.getRight();
    g.setColour(juce::Colours::black.withAlpha(.40f));
    g.drawLine(seam, nut.getY(), seam, nut.getBottom(), .6f);
}

void drawCastShadow(juce::Graphics &g, const juce::Path &silhouette, float length) {
    length = std::max(1.f, length);
    const auto along = [&](float k) {
        return juce::Point<int>(juce::roundToInt(shadowDirX * length * k), juce::roundToInt(shadowDirY * length * k));
    };
    // Broad occlusion, the key-light shadow and the floor contact all share one direction.
    juce::DropShadow(juce::Colours::black.withAlpha(.26f), juce::roundToInt(length * 1.1f), along(.16f))
        .drawForPath(g, silhouette);
    juce::DropShadow(juce::Colours::black.withAlpha(.40f), juce::roundToInt(length * .42f), along(.34f))
        .drawForPath(g, silhouette);
    juce::DropShadow(juce::Colours::black.withAlpha(.62f), std::max(2, juce::roundToInt(length * .07f)),
                     along(.05f))
        .drawForPath(g, silhouette);
}

void drawCastTop(juce::Graphics &g, const std::vector<juce::Point<float>> &outline, float fillet,
                 juce::Colour top, juce::Colour bottom, juce::Rectangle<float> face) {
    const size_t n = outline.size();
    if (n < 3)
        return;
    juce::Path shape;
    shape.startNewSubPath(outline[0]);
    for (size_t i = 1; i < n; ++i)
        shape.lineTo(outline[i]);
    shape.closeSubPath();
    // Paint tint follows the key light: the upper left of the lid is the lit end.
    g.setGradientFill(juce::ColourGradient(top, face.getX(), face.getY(), bottom, face.getRight(), face.getBottom(),
                                           false));
    g.fillPath(shape);
    if (fillet <= 0)
        return;
    juce::Point<float> centre;
    for (const auto &p : outline)
        centre += p;
    centre /= static_cast<float>(n);
    auto unit = [](juce::Point<float> p) {
        const float length = std::hypot(p.x, p.y);
        return length > 1e-6f ? p / length : juce::Point<float>();
    };
    std::vector<juce::Point<float>> segment(n), vertex(n);
    for (size_t i = 0; i < n; ++i) {
        const auto a = outline[i], b = outline[(i + 1) % n];
        auto inward = unit({a.y - b.y, b.x - a.x});
        if (inward.getDotProduct(centre - (a + b) * .5f) < 0)
            inward = -inward;
        segment[i] = inward;
    }
    for (size_t i = 0; i < n; ++i)
        vertex[i] = unit(segment[(i + n - 1) % n] + segment[i]);
    // Key light 50 degrees above the board, arriving from the upper left.
    const float elevation = juce::degreesToRadians(50.f);
    const float lx = -shadowDirX * std::cos(elevation), ly = -shadowDirY * std::cos(elevation),
                lz = std::sin(elevation);
    const auto halfPi = juce::MathConstants<float>::halfPi;
    constexpr int samples = 10;
    for (size_t i = 0; i < n; ++i) {
        // One facet per outline segment, shaded across the round from the vertical
        // wall (outer edge) to the flat lid with a smooth gradient: no banding.
        const size_t j = (i + 1) % n;
        const auto out = -segment[i];
        const auto mid = (outline[i] + outline[j]) * .5f;
        juce::ColourGradient shade(juce::Colours::transparentBlack, mid.x, mid.y, juce::Colours::transparentBlack,
                                   mid.x + segment[i].x * fillet, mid.y + segment[i].y * fillet, false);
        shade.clearColours();
        for (int s = 0; s <= samples; ++s) {
            const float phi = halfPi * (1.f - float(s) / samples); // 90 deg at the wall, 0 on the lid
            const float nx = out.x * std::sin(phi), ny = out.y * std::sin(phi), nz = std::cos(phi);
            const float lit = std::max(0.f, nx * lx + ny * ly + nz * lz) / lz; // 1 == flat lid
            const auto colour = lit >= 1.f ? juce::Colours::white.withAlpha(std::min(.42f, (lit - 1.f) * .55f))
                                           : juce::Colours::black.withAlpha(std::min(.55f, (1.f - lit) * .48f));
            shade.addColour(std::clamp(1.f - std::sin(phi), 0.f, 1.f), colour);
        }
        juce::Path facet;
        facet.startNewSubPath(outline[i]);
        facet.lineTo(outline[j]);
        facet.lineTo(outline[j] + vertex[j] * fillet);
        facet.lineTo(outline[i] + vertex[i] * fillet);
        facet.closeSubPath();
        g.setGradientFill(shade);
        g.fillPath(facet);
    }
    // The wall itself is edge-on from above: only a hairline where the lid ends.
    g.setColour(juce::Colours::black.withAlpha(.30f));
    g.strokePath(shape, juce::PathStrokeType(.7f));
}

void drawToggleSwitch(juce::Graphics &g, juce::Rectangle<float> b, TogglePosition position, bool planView) {
    const auto c = b.getCentre();
    const float r = std::min(b.getWidth(), b.getHeight()) * .32f;
    const auto nut = hexagon(c, r);
    if (planView)
        drawMountedShadow(g, nut, r);
    else
        juce::DropShadow(juce::Colour(0xa0000000), 5, {2, 3}).drawForPath(g, nut);
    g.setGradientFill(juce::ColourGradient(juce::Colour(0xffe1e5dd), c.x - r, c.y - r,
                                           juce::Colour(0xff666f6d), c.x + r, c.y + r, false));
    g.fillPath(nut);
    g.setColour(juce::Colour(0xffe7ece4).withAlpha(.6f));
    g.strokePath(nut, juce::PathStrokeType(.7f));
    g.setColour(juce::Colour(0xff111b18));
    g.fillEllipse(c.x - r * .65f, c.y - r * .65f, r * 1.3f, r * 1.3f);
    const auto direction = static_cast<float>(static_cast<int>(position) - 1);
    const auto tip = c + juce::Point<float>(0, direction * r * .68f);
    g.setColour(juce::Colour(0xff4f5d59));
    g.drawLine({c, tip}, r * .48f);
    g.setColour(juce::Colour(0xffe4eae3));
    g.drawLine({c + juce::Point<float>(-1, -1), tip + juce::Point<float>(-1, -1)}, r * .23f);
    g.setGradientFill(juce::ColourGradient(juce::Colour(0xffd3dad2), tip.x - r * .2f, tip.y - r * .23f,
                                           juce::Colour(0xff727e78), tip.x + r * .2f, tip.y + r * .23f,
                                           false));
    g.fillEllipse(tip.x - r * .24f, tip.y - r * .26f, r * .48f, r * .52f);
}

void drawMetalFootswitch(juce::Graphics &g, juce::Rectangle<float> b, bool brass, bool planView) {
    const auto c = b.getCentre();
    const float r = std::min(b.getWidth(), b.getHeight()) * .5f;
    auto nut = hexagon(c, r);
    const auto along = [&](float k) {
        return juce::Point<int>(juce::roundToInt(shadowDirX * r * k), juce::roundToInt(shadowDirY * r * k));
    };
    if (planView) {
        // A ~3 mm nut on the washer: short key-light shadow plus a tight contact line.
        // Its sides are hidden from straight above, so no lower copy of the nut.
        juce::DropShadow(juce::Colours::black.withAlpha(.42f), juce::roundToInt(r * .22f), along(.16f))
            .drawForPath(g, nut);
        juce::DropShadow(juce::Colours::black.withAlpha(.50f), 2, along(.04f)).drawForPath(g, nut);
    } else {
        juce::DropShadow(juce::Colour(0xac000000), 9, {3, 6}).drawForPath(g, nut);
        juce::DropShadow(juce::Colour(0xd0000000), 3, {0, 2}).drawForPath(g, nut);
        g.setColour(juce::Colour(0xff55534a));
        g.fillEllipse(b.reduced(r * .06f).translated(0, 2));
        auto lower = nut;
        lower.applyTransform(juce::AffineTransform::translation(0, 3));
        g.setColour(brass ? juce::Colour(0xff554c36) : juce::Colour(0xff444b50));
        g.fillPath(lower);
    }
    g.setGradientFill(juce::ColourGradient(
        brass ? juce::Colour(0xffd2c7a8) : juce::Colour(0xffe2e7e8), c.x - r, c.y - r,
        brass ? juce::Colour(0xff84734f) : juce::Colour(0xff737e84), c.x + r, c.y + r, false));
    g.fillPath(nut);
    g.setColour(juce::Colour(0xffeee8d8).withAlpha(.55f));
    g.strokePath(nut, juce::PathStrokeType(.8f));
    for (int i = 0; i < 6; ++i) {
        const float a = juce::MathConstants<float>::twoPi * i / 6.f;
        const auto p = c + juce::Point<float>(std::cos(a), std::sin(a)) * (r * .91f);
        g.setColour(juce::Colours::black.withAlpha(.14f));
        g.drawLine({p, c + (p - c) * .74f}, .8f);
    }
    g.setColour(juce::Colour(0xff343b3c));
    g.fillEllipse(b.reduced(r * .25f));
    auto collar = b.reduced(r * .31f);
    g.setGradientFill(juce::ColourGradient(juce::Colour(0xffeef0e9), collar.getX(), collar.getY(),
                                           juce::Colour(0xff707b7c), collar.getRight(), collar.getBottom(),
                                           false));
    g.fillEllipse(collar);
    g.setColour(juce::Colour(0xff414b4e));
    g.drawEllipse(collar, .8f);
    auto cap = b.reduced(r * .43f).translated(0, planView ? 0.f : -1.5f);
    if (planView) {
        // The plunger stands proud of the collar; its shadow falls down-right onto it.
        juce::Path plunger;
        plunger.addEllipse(cap);
        juce::DropShadow(juce::Colours::black.withAlpha(.45f), juce::roundToInt(r * .14f), along(.10f))
            .drawForPath(g, plunger);
    }
    g.setGradientFill(juce::ColourGradient(juce::Colour(0xffe4e9e6), cap.getX(), cap.getY(),
                                           juce::Colour(0xff8c9697), cap.getRight(), cap.getBottom(), false));
    g.fillEllipse(cap);
    g.setColour(juce::Colours::white.withAlpha(.55f));
    g.drawEllipse(cap.reduced(.6f), .7f);
    g.setColour(juce::Colours::black.withAlpha(.10f));
    for (int i = 0; i < 7; ++i) {
        const float y = c.y - r * .20f + i * r * .06f;
        g.drawLine(c.x - r * .24f, y, c.x + r * .19f, y - .8f, .45f);
    }
}

void drawPushButton(juce::Graphics &g, juce::Rectangle<float> b, bool active, bool planView) {
    const float radius = std::min(4.f, std::min(b.getWidth(), b.getHeight()) * .22f);
    const auto bezel = b.reduced(1.f);
    juce::Path bezelPath;
    bezelPath.addRoundedRectangle(bezel, radius);
    if (planView)
        drawMountedShadow(g, bezelPath, std::min(bezel.getWidth(), bezel.getHeight()) * .25f);
    else
        juce::DropShadow(juce::Colour(0x90000000), 4, {1, 2}).drawForPath(g, bezelPath);
    g.setColour(juce::Colour(0xff14181c));
    g.fillPath(bezelPath);
    g.setColour(juce::Colours::white.withAlpha(.14f));
    g.strokePath(bezelPath, juce::PathStrokeType(.8f));

    const auto cap = bezel.reduced(std::max(1.5f, std::min(bezel.getWidth(), bezel.getHeight()) * .10f));
    const auto capRadius = std::max(1.5f, radius - 1.f);
    const auto topCol = active ? juce::Colour(0xff3c4650) : juce::Colour(0xff4c555f);
    const auto botCol = active ? juce::Colour(0xff1e242b) : juce::Colour(0xff272e35);
    g.setGradientFill(juce::ColourGradient(topCol, cap.getX(), cap.getY(), botCol, cap.getRight(), cap.getBottom(), false));
    g.fillRoundedRectangle(cap, capRadius);
    g.setColour(active ? juce::Colour(0xff58f0d0).withAlpha(.65f) : juce::Colours::white.withAlpha(.20f));
    g.drawRoundedRectangle(cap.reduced(.4f), capRadius, active ? 1.1f : .7f);
}

void drawLinearFader(juce::Graphics &g, juce::Rectangle<float> b, float normalizedValue, bool vertical,
                     juce::Colour capColour, juce::Colour skirtColour, juce::Colour pointerColour,
                     bool planView) {
    const float value = std::clamp(normalizedValue, 0.f, 1.f);
    const float minor = std::min(b.getWidth(), b.getHeight());
    const float slotW = std::clamp(minor * .22f, 2.5f, 5.f);
    const float margin = std::clamp(minor * .36f, 6.f, 16.f);

    // Recessed metal dust channel & slot
    auto channel = vertical
                       ? juce::Rectangle<float>(b.getCentreX() - slotW * .95f, b.getY() + margin * .55f,
                                                slotW * 1.9f, std::max(8.f, b.getHeight() - margin * 1.1f))
                       : juce::Rectangle<float>(b.getX() + margin * .55f, b.getCentreY() - slotW * .95f,
                                                std::max(8.f, b.getWidth() - margin * 1.1f), slotW * 1.9f);
    g.setColour(juce::Colour(0xff1b2026));
    g.fillRoundedRectangle(channel, slotW * .5f);
    g.setColour(juce::Colours::white.withAlpha(.12f));
    g.drawRoundedRectangle(channel, slotW * .5f, .7f);

    auto slot = vertical
                    ? juce::Rectangle<float>(b.getCentreX() - slotW * .42f, b.getY() + margin, slotW * .84f,
                                             std::max(6.f, b.getHeight() - margin * 2.f))
                    : juce::Rectangle<float>(b.getX() + margin, b.getCentreY() - slotW * .42f,
                                             std::max(6.f, b.getWidth() - margin * 2.f), slotW * .84f);
    g.setColour(juce::Colour(0xff06080a));
    g.fillRoundedRectangle(slot, slotW * .35f);

    // Fader cap geometry along travel
    const float capLength = std::clamp(minor * .58f, 9.f, 18.f);
    const float capBreadth = std::clamp(minor * .84f, 12.f, 34.f);
    const float cx = vertical ? b.getCentreX() : slot.getX() + value * slot.getWidth();
    const float cy = vertical ? slot.getBottom() - value * slot.getHeight() : b.getCentreY();
    auto cap = vertical ? juce::Rectangle<float>(capBreadth, capLength).withCentre({cx, cy})
                        : juce::Rectangle<float>(capLength, capBreadth).withCentre({cx, cy});

    juce::Path capPath;
    capPath.addRoundedRectangle(cap, 2.2f);
    if (planView)
        drawCastShadow(g, capPath, std::clamp(minor * .24f, 3.f, 7.f));
    else
        juce::DropShadow(juce::Colour(0xa0000000), 5, {1, 3}).drawForPath(g, capPath);

    g.setGradientFill(juce::ColourGradient(capColour.brighter(.22f), cap.getX(), cap.getY(),
                                           skirtColour.darker(.25f), cap.getRight(), cap.getBottom(), false));
    g.fillPath(capPath);
    g.setColour(juce::Colours::white.withAlpha(.18f));
    g.strokePath(capPath, juce::PathStrokeType(.8f));

    // Recessed finger saddle + pointer line
    const auto saddle = vertical ? cap.reduced(1.5f, cap.getHeight() * .26f)
                                 : cap.reduced(cap.getWidth() * .26f, 1.5f);
    g.setColour(skirtColour.darker(.4f).withAlpha(.65f));
    g.fillRoundedRectangle(saddle, 1.f);

    g.setColour(pointerColour);
    if (vertical)
        g.fillRect(cap.getX() + 1.2f, cap.getCentreY() - .85f, cap.getWidth() - 2.4f, 1.7f);
    else
        g.fillRect(cap.getCentreX() - .85f, cap.getY() + 1.2f, 1.7f, cap.getHeight() - 2.4f);
}
} // namespace pedal::hardware
