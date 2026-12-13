#include "UITheme.h"
#include "PedalHardwareRenderer.h"
#include <algorithm>
#include <cmath>

namespace pedal::ui {
namespace {
using namespace colour;

juce::String firstInstalled(std::initializer_list<const char *> candidates) {
    static const auto installed = juce::Font::findAllTypefaceNames();
    for (const auto *name : candidates)
        if (installed.contains(name, true))
            return name;
    return {};
}
const juce::String &sansFace() {
    static const auto face = firstInstalled({"Segoe UI", "Helvetica Neue", "Inter", "DejaVu Sans"});
    return face;
}
const juce::String &numericFace() {
    static const auto face =
        firstInstalled({"Bahnschrift", "DIN Alternate", "Segoe UI", "DejaVu Sans Condensed", "DejaVu Sans"});
    return face;
}
juce::FontOptions face(const juce::String &name, float size, int style) {
    return name.isEmpty() ? juce::FontOptions(size, style) : juce::FontOptions(name, size, style);
}
} // namespace

juce::FontOptions display(float size) {
    return text(size, true);
}
juce::FontOptions text(float size, bool strong) {
    return face(sansFace(), size, strong ? juce::Font::bold : juce::Font::plain);
}
juce::FontOptions caps(float size) {
    return face(sansFace(), size, juce::Font::bold).withKerningFactor(.14f);
}
juce::FontOptions numeric(float size, bool strong) {
    return face(numericFace(), size, strong ? juce::Font::bold : juce::Font::plain);
}

void fillWindow(juce::Graphics &g, juce::Rectangle<int> area) {
    g.setGradientFill(juce::ColourGradient(windowTop, 0.f, float(area.getY()), windowBottom, 0.f,
                                           float(area.getBottom()), false));
    g.fillRect(area);
}

void drawHeader(juce::Graphics &g, juce::Rectangle<int> area) {
    g.setColour(header);
    g.fillRect(area);
    g.setColour(line);
    g.fillRect(area.removeFromBottom(1));
}

void drawPanel(juce::Graphics &g, juce::Rectangle<float> r, float radius, juce::Colour fill, juce::Colour outline) {
    g.setColour(fill);
    g.fillRoundedRectangle(r, radius);
    g.setColour(outline);
    g.drawRoundedRectangle(r.reduced(.5f), radius, 1.f);
}

void drawCapsule(juce::Graphics &g, juce::Rectangle<float> r) {
    const float radius = std::min(9.f, r.getHeight() * .5f);
    g.setColour(inset.withAlpha(.85f));
    g.fillRoundedRectangle(r, radius);
    g.setColour(line);
    g.drawRoundedRectangle(r.reduced(.5f), radius, 1.f);
}

void drawInsetField(juce::Graphics &g, juce::Rectangle<float> r, bool focused) {
    g.setColour(inset);
    g.fillRoundedRectangle(r, 7.f);
    g.setColour(focused ? brandBlue.withAlpha(.75f) : line);
    g.drawRoundedRectangle(r.reduced(.5f), 7.f, 1.f);
}

void drawDivider(juce::Graphics &g, float x, float top, float bottom) {
    g.setColour(line);
    g.drawVerticalLine(juce::roundToInt(x), top, bottom);
}

void drawCaps(juce::Graphics &g, const juce::String &label, juce::Rectangle<int> area, juce::Colour c, float size,
              juce::Justification j) {
    g.setColour(c);
    g.setFont(caps(size));
    g.drawText(label.toUpperCase(), area, j, true);
}

void drawLogo(juce::Graphics &g, juce::Rectangle<float> area, const juce::String &version) {
    const auto c = juce::Point<float>(area.getX() + 14.f, area.getCentreY());
    g.setColour(pedalLabel);
    g.fillRoundedRectangle(c.x - 13.f, c.y - 13.f, 26.f, 26.f, 8.f);
    g.setColour(brandBlue);
    g.drawEllipse(c.x - 5.f, c.y - 5.f, 10.f, 10.f, 1.6f);
    g.fillEllipse(c.x - 1.8f, c.y - 1.8f, 3.6f, 3.6f);
    juce::Path arc;
    arc.addCentredArc(c.x, c.y, 7.5f, 7.5f, 0.f, .55f, 2.05f, true);
    g.setColour(signal);
    g.strokePath(arc, juce::PathStrokeType(1.4f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));

    const float textX = area.getX() + 34.f;
    g.setColour(ink);
    g.setFont(display(17.5f));
    g.drawText("WT Duskboard", juce::Rectangle<float>(textX, area.getY() + 1.f, area.getRight() - textX + 4.f, 24.f),
               juce::Justification::centredLeft, false);
    g.setColour(brandBlue);
    g.setFont(numeric(10.f, true));
    g.drawText("v" + version, juce::Rectangle<float>(textX + 1.f, area.getY() + 24.f, 48.f, 12.f),
               juce::Justification::centredLeft, false);
}

void drawStageShadow(juce::Graphics &g, juce::Rectangle<float> stage) {
    juce::Path p;
    p.addRoundedRectangle(stage, 12.f);
    juce::DropShadow(juce::Colours::black.withAlpha(.55f), 18, {0, 6}).drawForPath(g, p);
}

void drawStageFrame(juce::Graphics &g, juce::Rectangle<float> stage, juce::Rectangle<int> windowArea) {
    // Mask the square corners of whatever view sits in the stage, then frame it.
    juce::Path corners;
    corners.addRectangle(stage.expanded(1.f));
    juce::Path rounded;
    rounded.addRoundedRectangle(stage, 12.f);
    corners.setUsingNonZeroWinding(false);
    corners.addPath(rounded);
    g.setGradientFill(juce::ColourGradient(windowTop, 0.f, float(windowArea.getY()), windowBottom, 0.f,
                                           float(windowArea.getBottom()), false));
    g.fillPath(corners);
    g.setColour(line);
    g.drawRoundedRectangle(stage.reduced(.5f), 12.f, 1.f);
}

void drawCanvasGrid(juce::Graphics &g, juce::Rectangle<float> area, juce::Point<float> origin, float spacing) {
    if (spacing <= 0.f)
        return;
    while (spacing < 24.f)
        spacing *= 2.f;
    const float startX = area.getX() + std::fmod(origin.x - area.getX(), spacing) - spacing;
    const float startY = area.getY() + std::fmod(origin.y - area.getY(), spacing) - spacing;
    g.setColour(grid);
    for (float y = startY; y < area.getBottom(); y += spacing)
        g.drawHorizontalLine(juce::roundToInt(y), area.getX(), area.getRight());
    for (float x = startX; x < area.getRight(); x += spacing)
        g.drawVerticalLine(juce::roundToInt(x), area.getY(), area.getBottom());
}

void drawSearchGlyph(juce::Graphics &g, juce::Point<float> c, juce::Colour col) {
    g.setColour(col);
    g.drawEllipse(c.x - 5.f, c.y - 5.f, 9.f, 9.f, 1.4f);
    g.drawLine(c.x + 2.6f, c.y + 2.6f, c.x + 6.f, c.y + 6.f, 1.6f);
}

void drawChevron(juce::Graphics &g, juce::Rectangle<float> r, bool open, juce::Colour col) {
    const auto c = r.getCentre();
    juce::Path p;
    if (open) {
        p.startNewSubPath(c.x - 3.5f, c.y - 1.5f);
        p.lineTo(c.x, c.y + 2.f);
        p.lineTo(c.x + 3.5f, c.y - 1.5f);
    } else {
        p.startNewSubPath(c.x - 1.5f, c.y - 3.5f);
        p.lineTo(c.x + 2.f, c.y);
        p.lineTo(c.x - 1.5f, c.y + 3.5f);
    }
    g.setColour(col);
    g.strokePath(p, juce::PathStrokeType(1.5f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
}

void drawLock(juce::Graphics &g, juce::Rectangle<float> r, juce::Colour col) {
    const float w = std::min(r.getWidth(), r.getHeight());
    const auto c = r.getCentre();
    juce::Rectangle<float> body(c.x - w * .32f, c.y - w * .05f, w * .64f, w * .46f);
    juce::Path shackle;
    shackle.addCentredArc(c.x, body.getY(), w * .2f, w * .24f, 0.f, -juce::MathConstants<float>::halfPi,
                          juce::MathConstants<float>::halfPi, true);
    g.setColour(col);
    g.strokePath(shackle, juce::PathStrokeType(std::max(1.2f, w * .07f)));
    g.fillRoundedRectangle(body, w * .06f);
    g.setColour(inset);
    g.fillEllipse(c.x - w * .05f, body.getCentreY() - w * .07f, w * .1f, w * .1f);
}

void drawPlus(juce::Graphics &g, juce::Point<float> c, float size, float thickness, juce::Colour col) {
    g.setColour(col);
    g.fillRoundedRectangle(c.x - size * .5f, c.y - thickness * .5f, size, thickness, thickness * .5f);
    g.fillRoundedRectangle(c.x - thickness * .5f, c.y - size * .5f, thickness, size, thickness * .5f);
}

void drawCheck(juce::Graphics &g, juce::Point<float> s, juce::Colour col) {
    juce::Path check;
    check.startNewSubPath(s);
    check.lineTo(s.x + 4.f, s.y + 4.f);
    check.lineTo(s.x + 11.f, s.y - 5.f);
    g.setColour(col);
    g.strokePath(check, juce::PathStrokeType(1.7f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
}

void drawStatusDot(juce::Graphics &g, juce::Point<float> c, juce::Colour col) {
    g.setColour(col.withAlpha(.22f));
    g.fillEllipse(c.x - 5.f, c.y - 5.f, 10.f, 10.f);
    g.setColour(col);
    g.fillEllipse(c.x - 2.5f, c.y - 2.5f, 5.f, 5.f);
}

void drawMeter(juce::Graphics &g, juce::Rectangle<int> area, const juce::String &label, float peak) {
    const float db = peak > 0.001f ? std::max(-60.f, 20.f * std::log10(peak)) : -60.f;
    auto r = area;
    drawCaps(g, label, r.removeFromLeft(28), muted, 9.f);
    g.setColour(peak > 1.f ? danger : inkSoft);
    g.setFont(numeric(11.5f));
    g.drawText(juce::String(db, 1) + " dB", r.removeFromLeft(58), juce::Justification::centredRight, false);
    r.removeFromLeft(10);
    auto track = r.withSizeKeepingCentre(r.getWidth(), 6).toFloat();
    g.setColour(inset);
    g.fillRoundedRectangle(track, 3.f);
    g.setColour(line);
    g.drawRoundedRectangle(track.reduced(.5f), 3.f, .8f);
    const float level = juce::jlimit(0.f, 1.f, (db + 60.f) / 60.f);
    if (level > 0.f) {
        auto fill = track.reduced(1.f).withWidth(std::max(2.f, (track.getWidth() - 2.f) * level));
        // Fixed to the full track so colour encodes level: mint body, blue above -9 dB, red at 0 dB.
        juce::ColourGradient grad(signalDeep, track.getX(), 0.f, danger, track.getRight(), 0.f, false);
        grad.addColour(.55, signal);
        grad.addColour(.86, brandBlue);
        grad.addColour(.96, brandBlue.interpolatedWith(danger, .4f));
        g.setGradientFill(grad);
        g.fillRoundedRectangle(fill, 2.f);
    }
    // -48 / -36 / -24 / -12 dB graduations.
    g.setColour(juce::Colours::black.withAlpha(.45f));
    for (int i = 1; i < 5; ++i)
        g.drawVerticalLine(juce::roundToInt(track.getX() + track.getWidth() * i / 5.f), track.getY() + 1.f,
                           track.getBottom() - 1.f);
}

void drawStat(juce::Graphics &g, juce::Rectangle<int> area, const juce::String &label, const juce::String &value) {
    g.setFont(numeric(12.f, true));
    const int valueWidth = juce::GlyphArrangement::getStringWidthInt(g.getCurrentFont(), value) + 2;
    g.setColour(ink);
    g.drawText(value, area.removeFromRight(valueWidth), juce::Justification::centredRight, false);
    area.removeFromRight(7);
    drawCaps(g, label, area, muted, 9.f, juce::Justification::centredRight);
}

void drawWire(juce::Graphics &g, juce::Point<float> a, juce::Point<float> b, bool live) {
    g.setColour((live ? signal : faint).withAlpha(.75f));
    g.drawLine({a, b}, 1.4f);
    g.fillEllipse(a.x - 2.f, a.y - 2.f, 4.f, 4.f);
    g.fillEllipse(b.x - 2.f, b.y - 2.f, 4.f, 4.f);
}

void drawRoutePill(juce::Graphics &g, juce::Rectangle<float> r, const juce::String &title,
                   const juce::String &detail, PillKind kind, juce::Colour accent, PillState state) {
    const float radius = 7.f;
    const auto fill = kind == PillKind::Pedal ? panelRaised : panel;
    g.setGradientFill(juce::ColourGradient(fill.brighter(.05f), r.getX(), r.getY(), fill.darker(.08f), r.getX(),
                                           r.getBottom(), false));
    g.fillRoundedRectangle(r, radius);
    juce::Colour edge = kind == PillKind::Endpoint  ? brandBlue.withAlpha(.5f)
                        : kind == PillKind::Utility ? signal.withAlpha(.42f)
                                                    : lineStrong;
    float thickness = 1.f;
    if (state.selected)
        edge = signal, thickness = 1.5f;
    if (state.target)
        edge = target, thickness = 2.f;
    if (state.selected || state.target) {
        g.setColour(edge.withAlpha(.16f));
        g.drawRoundedRectangle(r.expanded(2.f), radius + 2.f, 3.f);
    }
    g.setColour(edge);
    g.drawRoundedRectangle(r.reduced(.5f), radius, thickness);
    auto content = r.reduced(6.f, 3.f);
    if (kind == PillKind::Pedal) {
        g.setColour(state.bypassed ? accent.withSaturation(.1f).withAlpha(.5f) : accent);
        g.fillRoundedRectangle(r.getX() + 4.f, r.getY() + 6.f, 3.f, r.getHeight() - 12.f, 1.5f);
        content.removeFromLeft(4.f);
    }
    const auto titleColour = kind == PillKind::Endpoint  ? brandBright
                             : kind == PillKind::Utility ? signal
                             : state.bypassed            ? muted
                                                         : ink;
    g.setColour(titleColour);
    g.setFont(kind == PillKind::Pedal ? text(10.5f, true) : caps(9.5f));
    g.drawFittedText(kind == PillKind::Pedal ? title : title.toUpperCase(),
                     content.removeFromTop(content.getHeight() * .55f).toNearestInt(),
                     juce::Justification::centredBottom, 1, .8f);
    g.setColour(state.bypassed ? faint : muted);
    g.setFont(numeric(9.f));
    g.drawFittedText(detail, content.toNearestInt(), juce::Justification::centredTop, 1, .8f);
}

void drawDragBadge(juce::Graphics &g, juce::Rectangle<float> r, const juce::String &label, juce::Colour edgeColour) {
    juce::Path p;
    p.addRoundedRectangle(r, 9.f);
    juce::DropShadow(juce::Colours::black.withAlpha(.6f), 14, {0, 5}).drawForPath(g, p);
    g.setColour(panelRaised.withAlpha(.97f));
    g.fillPath(p);
    g.setColour(edgeColour);
    g.strokePath(p, juce::PathStrokeType(1.3f));
    drawStatusDot(g, {r.getX() + 16.f, r.getCentreY()}, edgeColour);
    g.setColour(ink);
    g.setFont(text(12.5f, true));
    g.drawText(label, r.withTrimmedLeft(28.f).reduced(6.f, 0.f), juce::Justification::centredLeft, true);
}

void drawLibraryCard(juce::Graphics &g, juce::Rectangle<float> bounds, const juce::Image &thumb, juce::Colour accent,
                     const juce::String &brand, const juce::String &title, const juce::String &meta,
                     const juce::String &buildType, bool hovered, bool locked) {
    const auto card = bounds.reduced(1.f);
    drawPanel(g, card, 10.f, locked ? libraryCardLocked : hovered ? libraryCardHover : libraryCard, libraryCardEdge);

    const juce::Rectangle<float> plate(card.getX() + 9.f, card.getY() + 9.f, 56.f, card.getHeight() - 18.f);
    g.setColour(libraryCardInset);
    g.fillRoundedRectangle(plate, 7.f);
    if (thumb.isValid()) {
        g.drawImageWithin(thumb, juce::roundToInt(plate.getX() + 3.f), juce::roundToInt(plate.getY() + 3.f),
                          juce::roundToInt(plate.getWidth() - 6.f), juce::roundToInt(plate.getHeight() - 6.f),
                          juce::RectanglePlacement::centred | juce::RectanglePlacement::onlyReduceInSize);
    } else {
        auto body = plate.reduced(11.f, 10.f);
        g.setColour(accent);
        g.fillRoundedRectangle(body, 5.f);
        g.setColour(juce::Colours::black.withAlpha(.55f));
        g.fillEllipse(body.getX() + 5.f, body.getY() + 7.f, 8.f, 8.f);
        g.fillEllipse(body.getRight() - 13.f, body.getY() + 7.f, 8.f, 8.f);
        g.setColour(ink.withAlpha(.8f));
        g.fillEllipse(body.getCentreX() - 4.f, body.getBottom() - 15.f, 8.f, 8.f);
    }
    const float textX = plate.getRight() + 11.f;
    const int textW = std::max(0, juce::roundToInt(card.getRight() - textX - 8.f));
    g.setColour(accent);
    g.fillEllipse(textX, card.getY() + 14.f, 6.f, 6.f);
    g.setColour(juce::Colours::black.withAlpha(.4f));
    g.drawEllipse(textX, card.getY() + 14.f, 6.f, 6.f, .6f);
    drawCaps(g, brand, {juce::roundToInt(textX + 10.f), juce::roundToInt(card.getY() + 10.f), textW - 10, 14}, libraryCardMuted,
             8.5f);
    g.setColour(libraryCardInk);
    g.setFont(text(13.f, true));
    g.drawFittedText(title, {juce::roundToInt(textX), juce::roundToInt(card.getY() + 26.f), textW, 18},
                     juce::Justification::centredLeft, 1, .85f);
    g.setFont(text(10.f));
    const auto chipText = locked ? juce::String("Canvas only") : meta;
    const int chipW =
        std::min(textW, juce::GlyphArrangement::getStringWidthInt(g.getCurrentFont(), chipText) + 14);
    const juce::Rectangle<float> chip(textX, card.getY() + 47.f, float(chipW), 16.f);
    g.setColour(libraryCardChip);
    g.fillRoundedRectangle(chip, 8.f);
    g.setColour(libraryCardMuted);
    g.drawFittedText(chipText, chip.toNearestInt().reduced(7, 0), juce::Justification::centredLeft, 1, .8f);

    if (buildType.isNotEmpty()) {
        g.setFont(text(11.f, true));
        const int badgeWidth =
            std::min(textW, juce::GlyphArrangement::getStringWidthInt(g.getCurrentFont(), buildType) + 14);
        const juce::Rectangle<int> badge(juce::roundToInt(textX), juce::roundToInt(card.getY()) + 65,
                                         badgeWidth, 16);
        g.setColour(libraryCardInset);
        g.fillRoundedRectangle(badge.toFloat(), 4.f);
        g.setColour(ink);
        g.drawFittedText(buildType, badge.reduced(7, 0), juce::Justification::centredLeft, 1, .85f);
    }

    if (locked) {
        g.setColour(libraryCardInset.withAlpha(.65f));
        g.fillRoundedRectangle(plate, 7.f);
        drawLock(g, plate.withSizeKeepingCentre(24.f, 26.f), inkSoft);
    }
}

void drawAddSlot(juce::Graphics &g, juce::Rectangle<float> bounds, bool hovered, bool enabled, int used, int maximum) {
    const auto body = bounds.reduced(9.f, 7.f);
    const bool hot = hovered && enabled;
    g.setGradientFill(juce::ColourGradient(juce::Colours::black.withAlpha(hot ? .30f : .38f), body.getX(),
                                           body.getY(), juce::Colours::black.withAlpha(hot ? .40f : .50f),
                                           body.getX(), body.getBottom(), false));
    g.fillRoundedRectangle(body, 14.f);
    juce::Path border, dashed;
    border.addRoundedRectangle(body.reduced(.5f), 14.f);
    const float dashLengths[]{5.f, 5.f};
    juce::PathStrokeType(1.2f).createDashedStroke(dashed, border, dashLengths, 2);
    g.setColour(hot ? brandBlue : ink.withAlpha(.32f));
    g.fillPath(dashed);

    const float cx = body.getCentreX(), cy = body.getCentreY() - 36.f;
    g.setColour(juce::Colours::black.withAlpha(.35f));
    g.fillEllipse(cx - 24.f, cy - 23.f, 48.f, 48.f);
    g.setColour(hot ? brandBlue.withAlpha(.2f) : panel.withAlpha(.9f));
    g.fillEllipse(cx - 24.f, cy - 24.f, 48.f, 48.f);
    g.setColour(enabled ? brandBlue.withAlpha(hot ? 1.f : .7f) : faint);
    g.drawEllipse(cx - 23.f, cy - 23.f, 46.f, 46.f, 1.3f);
    drawPlus(g, {cx, cy}, 18.f, 2.f, enabled ? brandBright : muted);

    g.setColour(ink);
    g.setFont(display(17.f));
    g.drawText(enabled ? "Add Pedal" : "Board Full",
               juce::Rectangle<float>(body.getX(), cy + 34.f, body.getWidth(), 24.f), juce::Justification::centred,
               false);
    // Slot pips: one per automation slot, filled when used.
    const int cols = std::max(1, std::min(maximum, 8));
    const int rows = (maximum + cols - 1) / cols;
    const float pip = 5.f, gap = 5.f;
    const float gridW = cols * pip + (cols - 1) * gap;
    for (int i = 0; i < maximum; ++i) {
        const float x = cx - gridW * .5f + (i % cols) * (pip + gap);
        const float y = cy + 66.f + (i / cols) * (pip + gap);
        g.setColour(i < used ? brandBlue : ink.withAlpha(.16f));
        g.fillEllipse(x, y, pip, pip);
    }
    const float infoY = cy + 66.f + rows * (pip + gap) + 4.f;
    g.setColour(inkSoft);
    g.setFont(numeric(11.f));
    g.drawText(juce::String(used) + " / " + juce::String(maximum) + " slots",
               juce::Rectangle<float>(body.getX(), infoY, body.getWidth(), 16.f), juce::Justification::centred, false);
    drawCaps(g, "from library", juce::Rectangle<float>(body.getX(), infoY + 18.f, body.getWidth(), 14.f).toNearestInt(),
             faint, 8.f, juce::Justification::centred);
}

void drawMenuPanel(juce::Graphics &g, juce::Rectangle<int> r) {
    juce::Path p;
    p.addRoundedRectangle(r.toFloat(), 8.f);
    juce::DropShadow(juce::Colours::black.withAlpha(.6f), 12, {0, 4}).drawForPath(g, p);
    g.setColour(pedalMenu);
    g.fillPath(p);
    g.setColour(pedalMenuOutline);
    g.strokePath(p, juce::PathStrokeType(1.f));
}

void drawMenuRow(juce::Graphics &g, juce::Rectangle<int> r, const juce::String &label, bool hovered, bool checked,
                 bool submenu, bool dangerous) {
    if (hovered) {
        g.setColour(pedalMenuHover);
        g.fillRoundedRectangle(r.toFloat().reduced(3.f, 1.f), 5.f);
    }
    if (checked)
        drawCheck(g, {r.getX() + 8.f, float(r.getCentreY())}, pedalMenuAccent);
    g.setColour(dangerous ? pedalMenuDanger : pedalMenuInk);
    g.setFont(text(13.f));
    g.drawText(label, r.withTrimmedLeft(25), juce::Justification::centredLeft);
    if (submenu)
        drawChevron(g, juce::Rectangle<float>(float(r.getRight() - 16), float(r.getY()), 10.f, float(r.getHeight())),
                    false, pedalMenuAccent);
}

void drawCanvasNode(juce::Graphics &g, juce::Rectangle<float> b, const juce::String &title, PillKind kind,
                    PillState state, float zoom) {
    const float px = 1.f / std::max(.05f, zoom);
    const auto fill = state.selected ? panelHover : panelRaised;
    g.setColour(fill);
    g.fillRoundedRectangle(b, 10.f);
    g.setColour(state.target ? target : state.selected ? signal : lineStrong);
    g.drawRoundedRectangle(b, 10.f, (state.selected || state.target ? 1.8f : 1.f) * px);

    const auto label = b.reduced(7.f, 0.f).withY(b.getY() + 6.f).withHeight(24.f);
    const auto category = kind == PillKind::Pedal ? pedalLabel
                          : kind == PillKind::Endpoint ? endpointLabel : utilityLabel;
    g.setColour(state.bypassed ? inset : category);
    g.fillRoundedRectangle(label, 7.f);
    g.setColour(state.bypassed ? inkSoft : ink);
    g.setFont(text(13.f, true));
    g.drawFittedText(title, label.toNearestInt().reduced(8, 0), juce::Justification::centredLeft, 1, .85f);
}

void drawPort(juce::Graphics &g, juce::Point<float> c, bool output, const juce::String &label) {
    const auto dot = juce::Rectangle<float>(8.f, 8.f).withCentre(c);
    g.setColour(output ? signal : canvas);
    g.fillEllipse(dot);
    if (!output) {
        g.setColour(brandBlue);
        g.drawEllipse(dot.reduced(.6f), 1.4f);
    }
    g.setColour(inkSoft);
    g.setFont(numeric(10.5f));
    g.drawText(label, juce::Rectangle<float>(c.x + (output ? -57.f : 10.f), c.y - 8.f, 47.f, 16.f),
               output ? juce::Justification::centredRight : juce::Justification::centredLeft, false);
}

void drawModuleChassis(juce::Graphics &g, juce::Rectangle<float> body) {
    juce::Path chassis;
    chassis.addRoundedRectangle(body, 13.f);
    juce::DropShadow(juce::Colours::black.withAlpha(.65f), 14, {0, 6}).drawForPath(g, chassis);
    g.setColour(juce::Colour(0xff07090c));
    g.fillRoundedRectangle(body.translated(0.f, 4.f), 13.f);
    g.setGradientFill(juce::ColourGradient(juce::Colour(0xff2a2f36), body.getX(), body.getY(),
                                           juce::Colour(0xff13161b), body.getRight(), body.getBottom(), false));
    g.fillPath(chassis);
    // Brushed anodised grain.
    g.setColour(juce::Colours::white.withAlpha(.022f));
    for (float y = body.getY() + 6.f; y < body.getBottom() - 6.f; y += 3.f)
        g.drawHorizontalLine(juce::roundToInt(y), body.getX() + 5.f, body.getRight() - 5.f);
    g.setColour(juce::Colours::white.withAlpha(.08f));
    g.drawRoundedRectangle(body.reduced(1.f), 12.f, 1.f);
    // Brass corner screws.
    for (auto p : {body.getTopLeft() + juce::Point<float>(11.f, 11.f), body.getTopRight() + juce::Point<float>(-11.f, 11.f),
                   body.getBottomLeft() + juce::Point<float>(11.f, -11.f),
                   body.getBottomRight() + juce::Point<float>(-11.f, -11.f)}) {
        g.setGradientFill(juce::ColourGradient(brandBright, p.x - 3.f, p.y - 3.f, brandDeep, p.x + 3.f, p.y + 3.f, false));
        g.fillEllipse(p.x - 3.5f, p.y - 3.5f, 7.f, 7.f);
        g.setColour(juce::Colours::black.withAlpha(.55f));
        g.drawLine(p.x - 2.f, p.y + 1.5f, p.x + 2.f, p.y - 1.5f, .9f);
    }
}

void drawChannelStrip(juce::Graphics &g, juce::Rectangle<float> r, const juce::String &title, juce::Colour accent) {
    g.setColour(juce::Colours::black.withAlpha(.32f));
    g.fillRoundedRectangle(r, 8.f);
    g.setColour(juce::Colours::white.withAlpha(.05f));
    g.drawRoundedRectangle(r.reduced(.5f), 8.f, 1.f);
    drawStatusDot(g, {r.getX() + 12.f, r.getY() + 12.f}, accent);
    drawCaps(g, title, juce::Rectangle<float>(r.getX() + 22.f, r.getY() + 4.f, r.getWidth() - 30.f, 16.f).toNearestInt(),
             accent, 9.f);
}

} // namespace pedal::ui

//==============================================================================================
// PedalLook
namespace {
using namespace pedal::ui::colour;
juce::Colour c(uint32_t v) {
    return juce::Colour(v);
}
bool isPhysical(juce::Component &component) {
    return static_cast<bool>(component.getProperties().getWithDefault("physicalHardware", false));
}
juce::String uiStyle(juce::Component &component) {
    return component.getProperties()["ui"].toString();
}

// Pack hardware renderers, unchanged from the pre-theme LookAndFeel.
void drawHardwareKnob(juce::Graphics &g, int x, int y, int w, int h, float pos, float start, float end,
                      juce::Slider &s) {
    auto b = juce::Rectangle<float>((float)x, (float)y, (float)w, (float)h);
    auto centre = b.getCentre();
    const float r = std::min(b.getWidth(), b.getHeight()) * .36f;
    const float angle = start + pos * (end - start);
    const int style = (int)s.getProperties().getWithDefault("pedalKnobStyle", 0);
    const bool plan = static_cast<bool>(s.getProperties().getWithDefault("planHardware", false));
    const auto cap = juce::Colour::fromString(
        s.getProperties().getWithDefault("pedalKnobCap", juce::String("ff434952")).toString());
    const auto skirt = juce::Colour::fromString(
        s.getProperties().getWithDefault("pedalKnobSkirt", juce::String("ff111317")).toString());
    const auto pointer = juce::Colour::fromString(
        s.getProperties().getWithDefault("pedalPointer", juce::String("fff5f3ea")).toString());
    if (style == 1 && static_cast<bool>(s.getProperties()["physicalHardware"])) {
        pedal::hardware::drawSkirtedKnob(g, b, angle, cap, skirt, pointer, plan);
        return;
    }
    if (style == 2 && static_cast<bool>(s.getProperties()["physicalHardware"])) {
        pedal::hardware::drawAcrylicKnob(g, b, angle, cap, skirt, pointer, plan);
        return;
    }
    if (style == 3 && static_cast<bool>(s.getProperties()["physicalHardware"])) {
        pedal::hardware::drawSmoothKnob(g, b, angle, cap, skirt, pointer, plan);
        return;
    }
    if (style == 4) {
        pedal::hardware::drawKnurledKnob(g, b, angle, cap, skirt, pointer, plan);
        return;
    }
    if (style == 5 && static_cast<bool>(s.getProperties()["physicalHardware"])) {
        pedal::hardware::drawScallopedKnob(g, b, angle, cap, skirt, pointer);
        return;
    }
    if (plan) {
        pedal::hardware::drawKnurledKnob(g, b, angle, cap, skirt, pointer, true, true);
        return;
    }
    juce::Path shadow;
    shadow.addEllipse(centre.x - r, centre.y - r, 2 * r, 2 * r);
    juce::DropShadow(juce::Colour(0x98000000), 9, {3, 6}).drawForPath(g, shadow);
    juce::DropShadow(juce::Colour(0xcc000000), 3, {0, 2}).drawForPath(g, shadow);
    g.setGradientFill(juce::ColourGradient(skirt.brighter(.12f), centre.x, centre.y, skirt.darker(.35f),
                                           centre.x, centre.y + r + 3, false));
    g.fillEllipse(centre.x - r, centre.y - r + 3.f, 2 * r, 2 * r);
    // reference-style 24 tick ring, kept outside the knob
    for (int i = 0; i < (s.getProperties().getWithDefault("physicalHardware", false) ? 0 : 24); ++i) {
        const float a = start + (end - start) * (float)i / 23.f;
        const float rr = r * 1.18f;
        g.setColour(juce::Colour(0x5affffff));
        g.drawLine(centre.x + std::sin(a) * rr, centre.y - std::cos(a) * rr,
                   centre.x + std::sin(a) * (rr + (i % 4 == 0 ? 3.5f : 2.f)),
                   centre.y - std::cos(a) * (rr + (i % 4 == 0 ? 3.5f : 2.f)), i % 4 == 0 ? 1.1f : .7f);
    }
    if (auto *detents = s.getProperties()["captureDetents"].getArray())
        for (const auto &value : *detents) {
            const float a = start + static_cast<float>(value) * (end - start);
            g.setColour(juce::Colour(0xff67e4cb));
            g.fillEllipse(centre.x + std::sin(a) * r * 1.35f - 1.5f,
                          centre.y - std::cos(a) * r * 1.35f - 1.5f, 3.f, 3.f);
        }
    if (style == 2) {
        g.setColour(skirt.withAlpha(.85f));
        g.fillEllipse(centre.x - r, centre.y - r, 2 * r, 2 * r);
        for (int i = 0; i < 12; ++i) {
            const float a = juce::MathConstants<float>::twoPi * i / 12.f;
            g.setColour(c(0x66ffffff));
            g.fillEllipse(centre.x + std::sin(a) * r * .9f - 2, centre.y - std::cos(a) * r * .9f - 2, 4, 4);
        }
        g.setGradientFill(juce::ColourGradient(cap.brighter(.30f), centre.x - r * .5f, centre.y - r * .6f,
                                               cap.darker(.12f), centre.x + r * .6f, centre.y + r * .6f,
                                               false));
        g.fillEllipse(centre.x - r * .72f, centre.y - r * .72f, 1.44f * r, 1.44f * r);
    } else if (style == 1) {
        g.setColour(skirt);
        g.fillEllipse(centre.x - r, centre.y - r, 2 * r, 2 * r);
        for (int i = 0; i < 18; ++i) {
            float a = juce::MathConstants<float>::twoPi * i / 18.f;
            g.setColour(c(0x559aa09d));
            g.drawLine(centre.x + std::sin(a) * r * .84f, centre.y - std::cos(a) * r * .84f,
                       centre.x + std::sin(a) * r * .98f, centre.y - std::cos(a) * r * .98f, 1.f);
        }
        g.setGradientFill(juce::ColourGradient(cap.brighter(.35f), centre.x - r * .5f, centre.y - r * .6f,
                                               cap.darker(.18f), centre.x + r * .6f, centre.y + r * .6f,
                                               false));
        g.fillEllipse(centre.x - r * .68f, centre.y - r * .68f, 1.36f * r, 1.36f * r);
    } else {
        juce::ColourGradient grad(cap.brighter(.18f), centre.x - r * .6f, centre.y - r * .75f, skirt,
                                  centre.x + r, centre.y + r, false);
        g.setGradientFill(grad);
        g.fillEllipse(centre.x - r, centre.y - r, 2 * r, 2 * r);
        if (style == 3)
            for (int i = 0; i < 8; ++i) {
                float a = juce::MathConstants<float>::twoPi * i / 8.f;
                g.setColour(c(0x99999999));
                g.fillEllipse(centre.x + std::sin(a) * r * 1.08f - 1, centre.y - std::cos(a) * r * 1.08f - 1,
                              2, 2);
            }
    }
    g.setColour(juce::Colours::white.withAlpha(.16f));
    g.drawEllipse(centre.x - r + .6f, centre.y - r + .6f, 2 * r - 1.2f, 2 * r - 1.2f, .8f);
    const float pw = std::max(2.f, r * .09f);
    juce::Path p;
    p.addRoundedRectangle(-pw * .5f, -r * .82f, pw, r * .5f, pw * .4f);
    g.setColour(s.isEnabled() ? pointer : pointer.withAlpha(.35f));
    g.fillPath(p, juce::AffineTransform::rotation(angle).translated(centre.x, centre.y));
}

bool drawHardwareCombo(juce::Graphics &g, int width, int height, juce::ComboBox &box) {
    const auto style = box.getProperties()["physicalSwitchStyle"].toString();
    const bool plan = static_cast<bool>(box.getProperties().getWithDefault("planHardware", false));
    using pedal::hardware::TogglePosition;
    if (style == "toggle3") {
        const int selected = std::clamp(box.getSelectedItemIndex(), 0, 2);
        const auto bounds = juce::Rectangle<int>(width, height);
        auto lever = bounds.withWidth(width * 45 / 100).toFloat();
        pedal::hardware::drawToggleSwitch(g, lever, static_cast<TogglePosition>(selected), plan);
        const auto ink = juce::Colour::fromString(box.getProperties()["hardwareInk"].toString());
        // Light silk keeps the dark chip. Dark silk on a pale panel is a printed
        // legend: ink never changes with the lever. Packs that print the legend in
        // their artwork get the lever only; otherwise all three names share one ink.
        const bool darkInk = ink.getPerceivedBrightness() < .5f;
        if ((darkInk || plan) && static_cast<bool>(box.getProperties().getWithDefault("legendInArtwork", false)))
            return true;
        const auto chip = c(0xff0d2832).withAlpha(.65f);
        g.setFont(juce::FontOptions(10.f, juce::Font::bold));
        for (int i = 0; i < 3; ++i) {
            auto label = bounds.withTrimmedLeft(int(lever.getRight()))
                             .withY(i * height / 3).withHeight((i + 1) * height / 3 - i * height / 3)
                             .reduced(1, 2);
            if (i == selected && !darkInk) {
                g.setColour(chip);
                g.fillRoundedRectangle(label.toFloat(), 3.f);
            }
            g.setColour(darkInk || i == selected ? ink : ink.withMultipliedAlpha(.78f));
            g.drawFittedText(box.getItemText(i), label, juce::Justification::centred, 1);
        }
        return true;
    }
    if (style == "footswitch" || style == "footswitch_brass") {
        pedal::hardware::drawMetalFootswitch(g, {0, 0, static_cast<float>(width), static_cast<float>(height)},
                                             style == "footswitch_brass", plan);
        return true;
    }
    if (style == "button") {
        pedal::hardware::drawPushButton(g, {0, 0, static_cast<float>(width), static_cast<float>(height)},
                                        box.getSelectedItemIndex() > 0, plan);
        return true;
    }
    if (style == "toggle") {
        pedal::hardware::drawToggleSwitch(g, {0, 0, static_cast<float>(width), static_cast<float>(height)},
                                          box.getSelectedItemIndex() == 1 ? TogglePosition::Up
                                                                          : TogglePosition::Down, plan);
        return true;
    }
    if (style == "slide") {
        auto slot = juce::Rectangle<float>(width * .16f, height * .32f, width * .68f, height * .35f);
        juce::Path p;
        p.addRoundedRectangle(slot, 2.f);
        if (plan)
            pedal::hardware::drawCastShadow(g, p, 2.f);
        else
            juce::DropShadow(c(0x80000000), 3, {1, 2}).drawForPath(g, p);
        g.setColour(c(0xff63757a));
        g.fillRoundedRectangle(slot.expanded(1.f), 2.f);
        g.setColour(c(0xff0b151a));
        g.fillPath(p);
        const float x = box.getSelectedItemIndex() == 0 ? slot.getX() + 2.f
                                                        : slot.getRight() - slot.getWidth() * .35f - 2.f;
        auto lever =
            juce::Rectangle<float>(x, slot.getY() - 1.f, slot.getWidth() * .35f, slot.getHeight() + 2.f);
        g.setGradientFill(juce::ColourGradient(c(0xffd9e0da), lever.getX(), lever.getY(), c(0xff5c6765),
                                               lever.getRight(), lever.getBottom(), false));
        g.fillRoundedRectangle(lever, 1.f);
        return true;
    }
    if (static_cast<bool>(box.getProperties().getWithDefault("physicalHardware", false))) {
        auto r = juce::Rectangle<float>(4, 3, width - 8.f, height - 11.f);
        juce::Path mount;
        mount.addRoundedRectangle(r, 4.f);
        juce::DropShadow(c(0xbb000000), 4, {1, 3}).drawForPath(g, mount);
        g.setGradientFill(juce::ColourGradient(c(0xff727c83), r.getX(), r.getY(), c(0xff22292f), r.getRight(),
                                               r.getBottom(), false));
        g.fillPath(mount);
        g.setColour(c(0xff1d252b));
        g.fillRoundedRectangle(r.reduced(2), 3);
        g.setColour(c(0x887f8b95));
        g.strokePath(mount, juce::PathStrokeType(.8f));
        g.setColour(c(0xffe5edf1));
        juce::Path arrow;
        arrow.addTriangle(r.getRight() - 12, r.getCentreY() - 2, r.getRight() - 4, r.getCentreY() - 2,
                          r.getRight() - 8, r.getCentreY() + 3);
        g.fillPath(arrow);
        return true;
    }
    return false;
}

bool drawHardwareToggle(juce::Graphics &g, juce::ToggleButton &b) {
    if (static_cast<bool>(b.getProperties().getWithDefault("physicalHardware", false))) {
        const auto style = b.getProperties()["physicalSwitchStyle"].toString();
        const bool plan = static_cast<bool>(b.getProperties().getWithDefault("planHardware", false));
        const auto bounds = b.getLocalBounds().toFloat();
        if (style == "footswitch" || style == "footswitch_brass") {
            pedal::hardware::drawMetalFootswitch(g, bounds, style == "footswitch_brass", plan);
            return true;
        }
        if (style == "button") {
            pedal::hardware::drawPushButton(g, bounds, b.getToggleState(), plan);
            return true;
        }
        if (style == "slide") {
            auto slot = juce::Rectangle<float>(bounds.getWidth() * .16f, bounds.getHeight() * .32f,
                                               bounds.getWidth() * .68f, bounds.getHeight() * .35f);
            juce::Path p;
            p.addRoundedRectangle(slot, 2.f);
            if (plan)
                pedal::hardware::drawCastShadow(g, p, 2.f);
            else
                juce::DropShadow(c(0x80000000), 3, {1, 2}).drawForPath(g, p);
            g.setColour(c(0xff63757a));
            g.fillRoundedRectangle(slot.expanded(1.f), 2.f);
            g.setColour(c(0xff0b151a));
            g.fillPath(p);
            const float x = !b.getToggleState() ? slot.getX() + 2.f
                                                : slot.getRight() - slot.getWidth() * .35f - 2.f;
            auto lever =
                juce::Rectangle<float>(x, slot.getY() - 1.f, slot.getWidth() * .35f, slot.getHeight() + 2.f);
            g.setGradientFill(juce::ColourGradient(c(0xffd9e0da), lever.getX(), lever.getY(), c(0xff5c6765),
                                                   lever.getRight(), lever.getBottom(), false));
            g.fillRoundedRectangle(lever, 1.f);
            return true;
        }
        if (plan || style == "toggle") {
            using pedal::hardware::TogglePosition;
            pedal::hardware::drawToggleSwitch(g, bounds,
                                              b.getToggleState() ? TogglePosition::Up : TogglePosition::Down, plan);
            return true;
        }
        const auto centre = juce::Point<float>(14.f, b.getHeight() * .5f - 1);
        juce::Path base;
        base.addEllipse(centre.x - 9, centre.y - 9, 18, 18);
        juce::DropShadow(c(0xa8000000), 5, {2, 4}).drawForPath(g, base);
        g.setGradientFill(juce::ColourGradient(c(0xffeef0f1), centre.x - 7, centre.y - 8, c(0xff69747d),
                                               centre.x + 8, centre.y + 8, false));
        g.fillPath(base);
        g.setColour(c(0xff222a30));
        g.fillEllipse(centre.x - 5, centre.y - 5, 10, 10);
        const float tipX = centre.x + (b.getToggleState() ? 4.f : -4.f), tipY = centre.y - 7;
        g.setColour(c(0xffadb8c0));
        g.drawLine(centre.x, centre.y, tipX, tipY, 4.f);
        g.setColour(c(0xfff7fafb));
        g.fillEllipse(tipX - 2.5f, tipY - 2.5f, 5, 5);
        g.setColour(b.findColour(juce::ToggleButton::textColourId));
        g.setFont(juce::FontOptions(10.f, juce::Font::bold));
        g.drawFittedText(b.getButtonText(), {27, 0, std::max(1, b.getWidth() - 29), b.getHeight()},
                         juce::Justification::centredLeft, 1);
        return true;
    }
    return false;
}
} // namespace

PedalLook::PedalLook() {
    setColour(juce::ResizableWindow::backgroundColourId, windowBottom);
    setColour(juce::ComboBox::backgroundColourId, inset);
    setColour(juce::ComboBox::outlineColourId, line);
    setColour(juce::ComboBox::textColourId, ink);
    setColour(juce::ComboBox::arrowColourId, inkSoft);
    // JUCE uses the alpha to choose a transparent popup host. Paint the face opaque.
    setColour(juce::PopupMenu::backgroundColourId, panelRaised.withAlpha(.99f));
    setColour(juce::PopupMenu::textColourId, ink);
    setColour(juce::PopupMenu::headerTextColourId, brandBlue);
    setColour(juce::PopupMenu::highlightedBackgroundColourId, brandBlue.withAlpha(.16f));
    setColour(juce::PopupMenu::highlightedTextColourId, brandBright);
    setColour(juce::TextButton::buttonColourId, panelRaised);
    setColour(juce::TextButton::buttonOnColourId, brandBlue);
    setColour(juce::TextButton::textColourOffId, ink);
    setColour(juce::TextButton::textColourOnId, onBrand);
    setColour(juce::ToggleButton::textColourId, ink);
    setColour(juce::ToggleButton::tickColourId, brandBlue);
    setColour(juce::Slider::textBoxTextColourId, ink);
    setColour(juce::Slider::textBoxOutlineColourId, juce::Colours::transparentBlack);
    setColour(juce::Slider::textBoxBackgroundColourId, juce::Colours::transparentBlack);
    setColour(juce::Slider::textBoxHighlightColourId, brandBlue.withAlpha(.35f));
    setColour(juce::Slider::thumbColourId, ink);
    setColour(juce::Slider::trackColourId, brandBlue);
    setColour(juce::Slider::backgroundColourId, inset);
    setColour(juce::Slider::rotarySliderFillColourId, brandBlue);
    setColour(juce::Slider::rotarySliderOutlineColourId, line);
    setColour(juce::Label::textColourId, ink);
    setColour(juce::ListBox::backgroundColourId, inset);
    setColour(juce::ListBox::outlineColourId, lineStrong);
    setColour(juce::ListBox::textColourId, inkSoft);
    setColour(juce::TextEditor::backgroundColourId, inset);
    setColour(juce::TextEditor::textColourId, ink);
    setColour(juce::TextEditor::highlightColourId, brandBlue.withAlpha(.32f));
    setColour(juce::TextEditor::highlightedTextColourId, ink);
    setColour(juce::TextEditor::outlineColourId, line);
    setColour(juce::TextEditor::focusedOutlineColourId, brandBlue.withAlpha(.75f));
    setColour(juce::CaretComponent::caretColourId, brandBright);
    setColour(juce::ScrollBar::thumbColourId, lineStrong);
    setColour(juce::TooltipWindow::backgroundColourId, panelRaised);
    setColour(juce::TooltipWindow::textColourId, ink);
    setColour(juce::TooltipWindow::outlineColourId, lineStrong);
    setColour(juce::BubbleComponent::backgroundColourId, panelRaised);
    setColour(juce::BubbleComponent::outlineColourId, brandBlue.withAlpha(.5f));
}

juce::Button *PedalLook::createDocumentWindowButton(int type) {
    const bool closing = type == juce::DocumentWindow::closeButton;
    const bool minimising = type == juce::DocumentWindow::minimiseButton;
    auto button = std::make_unique<juce::ShapeButton>(closing ? "Close" : minimising ? "Minimise" : "Maximise",
                                                     inkSoft, closing ? danger : ink, brandBlue);
    juce::Path icon;
    if (closing) {
        icon.addLineSegment({2.f, 2.f, 10.f, 10.f}, 1.4f);
        icon.addLineSegment({10.f, 2.f, 2.f, 10.f}, 1.4f);
    } else if (minimising) {
        icon.addRectangle(1.f, 8.f, 10.f, 1.4f);
    } else {
        icon.addRectangle(1.f, 1.f, 10.f, 10.f);
        icon.addRectangle(2.4f, 2.4f, 7.2f, 7.2f);
        icon.setUsingNonZeroWinding(false);
    }
    button->setBorderSize(juce::BorderSize<int>(7));
    button->setShape(icon, false, true, false);
    return button.release();
}

void PedalLook::drawDocumentWindowTitleBar(juce::DocumentWindow &window, juce::Graphics &g, int width, int height,
                                          int textX, int textWidth, const juce::Image *, bool left) {
    pedal::ui::drawHeader(g, {0, 0, width, height});
    g.setColour(window.isActiveWindow() ? ink : muted);
    g.setFont(pedal::ui::text(13.f, true));
    g.drawFittedText(window.getName(), {textX + 5, 0, std::max(0, textWidth - 10), height},
                     left ? juce::Justification::centredLeft : juce::Justification::centred, 1);
}

void PedalLook::drawResizableWindowBorder(juce::Graphics &g, int width, int height,
                                         const juce::BorderSize<int> &border, juce::ResizableWindow &) {
    const auto bounds = juce::Rectangle<int>(width, height);
    juce::Graphics::ScopedSaveState state(g);
    g.excludeClipRegion(border.subtractedFrom(bounds));
    g.fillAll(header);
    g.setColour(lineStrong);
    g.drawRect(bounds);
}

void PedalLook::drawCornerResizer(juce::Graphics &g, int width, int height, bool hover, bool down) {
    g.setColour(down ? brandBlue : hover ? inkSoft : lineStrong);
    for (float offset : {5.f, 9.f, 13.f})
        g.drawLine(float(width) - offset, float(height) - 2.f, float(width) - 2.f, float(height) - offset, 1.f);
}

void PedalLook::drawLevelMeter(juce::Graphics &g, int width, int height, float level) {
    const auto frame = juce::Rectangle<float>(float(width), float(height)).reduced(1.f, height * .26f);
    pedal::ui::drawInsetField(g, frame);
    auto track = frame.reduced(3.f);
    g.setColour(signal);
    g.fillRoundedRectangle(track.withWidth(track.getWidth() * std::clamp(level, 0.f, 1.f)), 2.f);
}

void PedalLook::drawRotarySlider(juce::Graphics &g, int x, int y, int w, int h, float pos, float start, float end,
                                 juce::Slider &s) {
    if (isPhysical(s) || static_cast<int>(s.getProperties().getWithDefault("pedalKnobStyle", 0)) != 0) {
        drawHardwareKnob(g, x, y, w, h, pos, start, end, s);
        return;
    }
    // Shell rotary control uses a flat cap and a value arc.
    const auto bounds = juce::Rectangle<float>(float(x), float(y), float(w), float(h));
    const auto centre = bounds.getCentre();
    const float arcR = std::max(6.f, std::min(bounds.getWidth(), bounds.getHeight()) * .5f - 2.5f);
    const float arcW = std::clamp(arcR * .12f, 1.8f, 3.2f);
    const float angle = start + pos * (end - start);
    const float alpha = s.isEnabled() ? 1.f : .4f;

    juce::Path track;
    track.addCentredArc(centre.x, centre.y, arcR, arcR, 0.f, start, end, true);
    g.setColour(inset.withAlpha(alpha));
    g.strokePath(track, juce::PathStrokeType(arcW + 1.5f, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
    g.setColour(line.withAlpha(alpha));
    g.strokePath(track, juce::PathStrokeType(arcW, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));

    // Bipolar ranges (pan, ±dB) fill from their zero point.
    float from = start;
    if (s.getMinimum() < 0.0 && s.getMaximum() > 0.0)
        from = start + float(s.valueToProportionOfLength(0.0)) * (end - start);
    if (std::abs(angle - from) > .01f) {
        juce::Path value;
        value.addCentredArc(centre.x, centre.y, arcR, arcR, 0.f, std::min(from, angle), std::max(from, angle), true);
        g.setColour(brandBlue.withAlpha(alpha));
        g.strokePath(value, juce::PathStrokeType(arcW, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
    }
    if (auto *detents = s.getProperties()["captureDetents"].getArray())
        for (const auto &value : *detents) {
            const float a = start + static_cast<float>(value) * (end - start);
            g.setColour(pedal::ui::colour::signal);
            g.fillEllipse(centre.x + std::sin(a) * (arcR + arcW + 1.5f) - 1.5f,
                          centre.y - std::cos(a) * (arcR + arcW + 1.5f) - 1.5f, 3.f, 3.f);
        }

    const float r = std::max(1.f, arcR - arcW - 2.f);
    const auto cap = juce::Rectangle<float>(2.f * r, 2.f * r).withCentre(centre);
    g.setColour(panelRaised.withAlpha(alpha));
    g.fillEllipse(cap);
    g.setColour(lineStrong.withAlpha(alpha));
    g.drawEllipse(cap, 1.f);

    // Pointer.
    juce::Path pointer;
    const float pw = std::max(1.8f, r * .13f);
    pointer.addRoundedRectangle(-pw * .5f, -r * .92f, pw, r * .52f, pw * .5f);
    g.setColour(ink.withAlpha(alpha));
    g.fillPath(pointer, juce::AffineTransform::rotation(angle).translated(centre.x, centre.y));
}

void PedalLook::drawLinearSlider(juce::Graphics &g, int x, int y, int w, int h, float pos, float minPos, float maxPos,
                                 juce::Slider::SliderStyle style, juce::Slider &s) {
    if (isPhysical(s)) {
        const auto faderStyle = s.getProperties()["physicalFaderStyle"].toString();
        const bool vertical = faderStyle == "fader_v" || style == juce::Slider::LinearVertical;
        const bool plan = static_cast<bool>(s.getProperties().getWithDefault("planHardware", false));
        auto colourProp = [&](const char *key, juce::Colour fallback) {
            const auto v = s.getProperties()[key].toString();
            return v.isNotEmpty() ? juce::Colour::fromString(v) : fallback;
        };
        const auto cap = colourProp("pedalKnobCap", c(0xff15181c));
        const auto skirt = colourProp("pedalKnobSkirt", c(0xff07090b));
        const auto pointer = colourProp("pedalPointer", ink);
        const float norm = static_cast<float>(s.valueToProportionOfLength(s.getValue()));
        pedal::hardware::drawLinearFader(g, {float(x), float(y), float(w), float(h)}, norm, vertical, cap, skirt,
                                         pointer, plan);
        return;
    }
    if (style != juce::Slider::LinearHorizontal) {
        juce::LookAndFeel_V4::drawLinearSlider(g, x, y, w, h, pos, minPos, maxPos, style, s);
        return;
    }
    const float cy = y + h * .5f;
    const juce::Rectangle<float> track(float(x), cy - 2.5f, float(w), 5.f);
    g.setColour(inset);
    g.fillRoundedRectangle(track, 2.5f);
    g.setColour(line);
    g.drawRoundedRectangle(track.reduced(.5f), 2.5f, .8f);
    float from = float(x);
    if (s.getMinimum() < 0.0 && s.getMaximum() > 0.0)
        from = float(x) + float(s.valueToProportionOfLength(0.0)) * float(w);
    g.setColour(brandBlue.withAlpha(s.isEnabled() ? 1.f : .4f));
    g.fillRoundedRectangle(std::min(from, pos), cy - 1.5f, std::abs(pos - from), 3.f, 1.5f);
    juce::Path thumb;
    thumb.addEllipse(pos - 6.5f, cy - 6.5f, 13.f, 13.f);
    juce::DropShadow(juce::Colours::black.withAlpha(.6f), 4, {0, 1}).drawForPath(g, thumb);
    g.setGradientFill(juce::ColourGradient(ink, pos, cy - 6.f, inkSoft.darker(.3f), pos, cy + 6.f, false));
    g.fillPath(thumb);
    g.setColour(brandDeep);
    g.strokePath(thumb, juce::PathStrokeType(1.f));
}

void PedalLook::drawComboBox(juce::Graphics &g, int width, int height, bool down, int, int, int, int,
                             juce::ComboBox &box) {
    if (drawHardwareCombo(g, width, height, box))
        return;
    const auto r = juce::Rectangle<float>(float(width), float(height)).reduced(.5f);
    const bool hot = box.isMouseOver(true) || down;
    if (uiStyle(box) == "library-filter") {
        pedal::ui::drawPanel(g, r, 10.f, libraryField, box.hasKeyboardFocus(true) || hot ? signal : libraryEdge);
        pedal::ui::drawChevron(g, {width - 22.f, 0.f, 14.f, float(height)}, true, hot ? signal : inkSoft);
        return;
    }
    g.setColour(inset);
    g.fillRoundedRectangle(r, 7.f);
    g.setColour(box.hasKeyboardFocus(true) ? brandBlue.withAlpha(.7f) : hot ? lineStrong : line);
    g.drawRoundedRectangle(r, 7.f, 1.f);
    pedal::ui::drawChevron(g, juce::Rectangle<float>(width - 22.f, 0.f, 14.f, float(height)), true,
                           hot ? brandBright : inkSoft);
}
juce::Font PedalLook::getComboBoxFont(juce::ComboBox &box) {
    if (isPhysical(box))
        return juce::LookAndFeel_V4::getComboBoxFont(box);
    return pedal::ui::text(12.5f);
}
juce::PopupMenu::Options PedalLook::getOptionsForComboBoxPopupMenu(juce::ComboBox &box, juce::Label &label) {
    const auto options = juce::LookAndFeel_V4::getOptionsForComboBoxPopupMenu(box, label);
    return uiStyle(box) == "library-filter" ? options.withParentComponent(box.getParentComponent()) : options;
}

void PedalLook::positionComboBoxText(juce::ComboBox &box, juce::Label &label) {
    const auto style = box.getProperties()["physicalSwitchStyle"].toString();
    if (style == "slide" || style == "toggle" || style == "toggle3" ||
        style == "footswitch" || style == "footswitch_brass" || style == "button")
        label.setBounds(0, 0, 0, 0);
    else if (isPhysical(box))
        juce::LookAndFeel_V4::positionComboBoxText(box, label);
    else {
        label.setBounds(4, 1, box.getWidth() - 28, box.getHeight() - 2);
        label.setFont(getComboBoxFont(box));
    }
}

void PedalLook::drawButtonBackground(juce::Graphics &g, juce::Button &b, const juce::Colour &bg, bool hi, bool down) {
    auto r = b.getLocalBounds().toFloat().reduced(.5f);
    const auto style = uiStyle(b);
    const bool on = b.getToggleState();
    const float radius = std::min(7.f, r.getHeight() * .5f);
    if (style == "folder") {
        const auto fill = down ? libraryGroup : hi ? librarySurface : libraryFolder;
        pedal::ui::drawPanel(g, r, 7.f, fill, libraryDivider);
        return;
    }
    if (style == "flat") {
        if (on || hi || down) {
            g.setColour(on ? brandBlue.withAlpha(.16f) : juce::Colours::white.withAlpha(down ? .08f : .05f));
            g.fillRoundedRectangle(r.reduced(1.f), 6.f);
        }
        return;
    }
    if (style == "primary") {
        g.setColour(down ? brandBlue : brandBright);
        g.fillRoundedRectangle(r, radius);
        g.setColour(brandDeep);
        g.drawRoundedRectangle(r, radius, 1.f);
        return;
    }
    if (style == "ghost") {
        const auto fill = !b.isEnabled() ? actionDisabled
                          : down ? actionPressed
                          : on ? actionSelected
                          : hi ? actionHover : actionFill;
        g.setColour(fill);
        g.fillRoundedRectangle(r, radius);
        g.setColour(b.isEnabled() ? actionOutline : actionDisabled.brighter(.25f));
        g.drawRoundedRectangle(r, radius, 1.f);
        return;
    }
    auto face = bg == findColour(juce::TextButton::buttonColourId) ? panelRaised : bg;
    g.setColour(down ? face.darker(.12f) : hi ? face.brighter(.1f) : face);
    g.fillRoundedRectangle(r, radius);
    g.setColour(on ? brandBlue.withAlpha(.7f) : hi ? lineStrong.brighter(.15f) : lineStrong);
    g.drawRoundedRectangle(r, radius, 1.f);
}

void PedalLook::drawButtonText(juce::Graphics &g, juce::TextButton &b, bool hi, bool down) {
    const auto style = uiStyle(b);
    const float alpha = b.isEnabled() || style == "ghost" ? 1.f : .38f;
    if (style == "folder") {
        auto r = b.getLocalBounds();
        const bool open = static_cast<bool>(b.getProperties()["open"]);
        const bool locked = static_cast<bool>(b.getProperties()["locked"]);
        const auto title = b.getProperties()["title"].toString();
        const auto count = b.getProperties()["count"].toString();
        auto glyph = r.removeFromLeft(20).toFloat();
        if (locked)
            pedal::ui::drawLock(g, glyph.withSizeKeepingCentre(11.f, 12.f), faint);
        else
            pedal::ui::drawChevron(g, glyph, open, hi ? ink : signal);
        g.setFont(pedal::ui::numeric(10.5f));
        const int countW = juce::GlyphArrangement::getStringWidthInt(g.getCurrentFont(), count) + 12;
        auto badge = r.removeFromRight(countW + 4).withSizeKeepingCentre(countW, 16).toFloat();
        g.setColour(juce::Colours::white.withAlpha(.05f));
        g.fillRoundedRectangle(badge, 8.f);
        g.setColour(locked ? faint : muted);
        g.drawText(count, badge, juce::Justification::centred, false);
        pedal::ui::drawCaps(g, title, r.withTrimmedRight(4), locked ? faint : hi ? ink : inkSoft, 9.5f);
        return;
    }
    const bool on = b.getToggleState();
    const auto actionText = !b.isEnabled() ? actionDisabledInk
                            : b.isColourSpecified(juce::TextButton::textColourOffId)
                                ? b.findColour(juce::TextButton::textColourOffId) : actionInk;
    juce::Colour colour = style == "primary" ? onBrand
                          : style == "ghost" ? actionText
                          : style == "flat" && on ? brandBright
                          : b.findColour(on ? juce::TextButton::textColourOnId : juce::TextButton::textColourOffId);
    if (style != "primary" && (hi || down) && b.isEnabled() && colour == ink)
        colour = juce::Colours::white;
    g.setColour(colour.withMultipliedAlpha(alpha));
    g.setFont(getTextButtonFont(b, b.getHeight()));
    g.drawFittedText(b.getButtonText(), b.getLocalBounds().reduced(4, 1), juce::Justification::centred, 1, .85f);
}

juce::Font PedalLook::getTextButtonFont(juce::TextButton &b, int height) {
    const auto style = uiStyle(b);
    if (style == "ghost")
        return pedal::ui::text(std::min({16.f, height * .20f + 10.5f, height * .70f}), true);
    return pedal::ui::text(std::min(13.f, height * .5f + 1.f), style == "primary");
}

void PedalLook::drawToggleButton(juce::Graphics &g, juce::ToggleButton &b, bool hi, bool down) {
    if (drawHardwareToggle(g, b))
        return;
    auto r = b.getLocalBounds().toFloat().reduced(1.f);
    const bool on = b.getToggleState();
    const auto accentProperty = b.getProperties()["accent"].toString();
    const auto ac = accentProperty.isNotEmpty() ? juce::Colour::fromString(accentProperty)
                                                : b.findColour(juce::ToggleButton::tickColourId);
    const float radius = std::min(8.f, r.getHeight() * .5f);
    g.setColour(on ? ac.withAlpha(.12f) : inset);
    g.fillRoundedRectangle(r, radius);
    g.setColour(on ? ac.withAlpha(.6f) : hi || down ? lineStrong : line);
    g.drawRoundedRectangle(r.reduced(.5f), radius, 1.f);
    // Pilot lamp.
    const auto lamp = juce::Point<float>(r.getX() + 12.f, r.getCentreY());
    if (on) {
        g.setGradientFill(juce::ColourGradient(ac.withAlpha(.5f), lamp.x, lamp.y, ac.withAlpha(0.f), lamp.x + 8.f,
                                               lamp.y, true));
        g.fillEllipse(lamp.x - 8.f, lamp.y - 8.f, 16.f, 16.f);
    }
    g.setColour(on ? ac : faint);
    g.fillEllipse(lamp.x - 3.5f, lamp.y - 3.5f, 7.f, 7.f);
    g.setColour(juce::Colours::black.withAlpha(.4f));
    g.drawEllipse(lamp.x - 3.5f, lamp.y - 3.5f, 7.f, 7.f, .7f);
    g.setColour(b.findColour(juce::ToggleButton::textColourId).withMultipliedAlpha(b.isEnabled() ? 1.f : .4f));
    g.setFont(pedal::ui::text(std::min(11.5f, r.getHeight() * .5f), true));
    g.drawFittedText(b.getButtonText(), r.withTrimmedLeft(22.f).withTrimmedRight(5.f).toNearestInt(),
                     juce::Justification::centred, 1, .85f);
}

void PedalLook::fillTextEditorBackground(juce::Graphics &g, int width, int height, juce::TextEditor &editor) {
    const auto bounds = juce::Rectangle<float>(float(width), float(height)).reduced(.5f);
    const bool focused = editor.hasKeyboardFocus(true);
    if (uiStyle(editor) == "library-filter")
        pedal::ui::drawPanel(g, bounds, 10.f, libraryField, focused ? signal : libraryEdge);
    else
        pedal::ui::drawInsetField(g, bounds, focused);
}
void PedalLook::drawTextEditorOutline(juce::Graphics &, int, int, juce::TextEditor &) {
    // The outline is part of fillTextEditorBackground().
}

void PedalLook::drawScrollbar(juce::Graphics &g, juce::ScrollBar &bar, int x, int y, int width, int height,
                              bool vertical, int thumbStart, int thumbSize, bool over, bool down) {
    juce::ignoreUnused(bar);
    juce::Rectangle<float> thumb;
    if (vertical)
        thumb = {float(x) + width * .5f - 2.f, float(thumbStart), 4.f, float(thumbSize)};
    else
        thumb = {float(thumbStart), float(y) + height * .5f - 2.f, float(thumbSize), 4.f};
    if (over || down)
        thumb = thumb.expanded(vertical ? 1.f : 0.f, vertical ? 0.f : 1.f);
    g.setColour(down ? brandBlue : over ? brandBlue.withAlpha(.7f) : juce::Colour(0x66ffffff).interpolatedWith(lineStrong, .6f));
    g.fillRoundedRectangle(thumb, 2.5f);
}

void PedalLook::drawPopupMenuBackground(juce::Graphics &g, int width, int height) {
    pedal::ui::drawPanel(g, {0.f, 0.f, float(width), float(height)}, 10.f, panelRaised, lineStrong);
}
juce::Font PedalLook::getPopupMenuFont() {
    return pedal::ui::text(13.5f);
}

void PedalLook::drawBubble(juce::Graphics &g, juce::BubbleComponent &, const juce::Point<float> &,
                           const juce::Rectangle<float> &body) {
    g.setColour(panelRaised);
    g.fillRoundedRectangle(body, 6.f);
    g.setColour(brandBlue.withAlpha(.55f));
    g.drawRoundedRectangle(body.reduced(.5f), 6.f, 1.f);
}
juce::Font PedalLook::getSliderPopupFont(juce::Slider &) {
    return pedal::ui::numeric(13.f, true);
}
juce::Font PedalLook::getLabelFont(juce::Label &label) {
    if (dynamic_cast<juce::Slider *>(label.getParentComponent()) != nullptr &&
        !isPhysical(*label.getParentComponent()))
        return pedal::ui::numeric(13.f);
    return juce::LookAndFeel_V4::getLabelFont(label);
}
void PedalLook::drawTooltip(juce::Graphics &g, const juce::String &tip, int width, int height) {
    const juce::Rectangle<float> r{0.f, 0.f, float(width), float(height)};
    g.setColour(panelRaised);
    g.fillRoundedRectangle(r, 5.f);
    g.setColour(lineStrong);
    g.drawRoundedRectangle(r.reduced(.5f), 5.f, 1.f);
    g.setColour(ink);
    g.setFont(pedal::ui::text(12.5f));
    g.drawFittedText(tip, r.toNearestInt().reduced(8, 3), juce::Justification::centredLeft, 4);
}
