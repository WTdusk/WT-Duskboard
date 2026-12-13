// Linux-only plan-view preview of one pack face without PedalProcessor.
// Mirrors PedalStompboxComponent::resized/drawEnclosure/drawFootswitchAndLed and uses
// the production PedalHardwareRenderer, PedalLook and PackLibrary validation.
// Windows acceptance still uses: PedalHostCheck --panel <pack> <previews>.
//
// usage: PedalFacePreview <pack folder> <out.png> [width height] [scale] [bypass|on] [nowood]
#include "PackLibrary.h"
#include "PedalHardwareRenderer.h"
#include "UITheme.h"
#include <iostream>

namespace {
juce::Colour c(uint32_t v) { return juce::Colour(v); }
constexpr float sideJackProtrusionMm = 5.5f;

struct Face : juce::Component {
    pedal::PackInfo info;
    PedalLook look;
    juce::Component hardwareFace;
    juce::OwnedArray<juce::Slider> knobs;
    juce::OwnedArray<juce::ComboBox> boxes;
    juce::OwnedArray<juce::ToggleButton> toggles;
    std::unique_ptr<juce::Drawable> artwork, hardwareArtwork;
    juce::Image finish, paintRelief, inkWear;
    juce::Path topOutline;
    juce::AffineTransform faceTransform;
    float faceWidth = 300, faceHeight = 300, meshScale = 1, lowerWallPixels = 10;
    juce::Point<float> meshOrigin;
    juce::Rectangle<int> stompBounds, ledBounds;
    bool on = true;
    juce::Colour bodyTop, bodyBottom, silk, cap, skirt, pointer, led;
    int knobStyle = 0, stompStyle = 0, finishStyle = 0;

    explicit Face(pedal::PackInfo p) : info(std::move(p)) {
        setLookAndFeel(&look);
        const auto &r = info.visual.render;
        bodyTop = c(r.bodyTop); bodyBottom = c(r.bodyBottom); silk = c(r.silk);
        cap = c(r.knobCap); skirt = c(r.knobSkirt); pointer = c(r.pointer);
        led = r.ledColor ? c(r.ledColor) : c(0xff67e4cb);
        finishStyle = r.finish == "crinkle" ? 1 : r.finish == "sparkle" ? 2 : r.finish == "bead" ? 3
                    : r.finish == "illustrated" ? 4 : 0;
        knobStyle = r.knobStyle == "knurled" ? 4 : r.knobStyle == "boss" ? 1 : r.knobStyle == "acrylic" ? 2
                  : r.knobStyle == "smooth" ? 3 : r.knobStyle == "scalloped" ? 5 : 0;
        stompStyle = r.footswitchStyle == "rubber" ? 1 : r.footswitchStyle == "brass" ? 3 : 0;
        addAndMakeVisible(hardwareFace);
        if (!info.visual.artwork.empty())
            artwork = juce::Drawable::createFromImageFile(juce::File(juce::String(info.visual.artwork.string())));
        if (!info.visual.hardwareArtwork.empty())
            hardwareArtwork =
                juce::Drawable::createFromImageFile(juce::File(juce::String(info.visual.hardwareArtwork.string())));
        finish = pedal::hardware::makeFinishTexture(
            300, juce::roundToInt(300.f * info.visual.heightMm / info.visual.widthMm), finishStyle, r.grain, r.seed);
        if (r.edge == "cast") {
            const int fh = juce::roundToInt(300.f * info.visual.heightMm / info.visual.widthMm);
            paintRelief = pedal::hardware::makePaintRelief(300, fh, r.seed);
            if (artwork)
                inkWear = pedal::hardware::makeInkWear(*artwork, 300, fh, bodyTop, bodyBottom, r.seed, 0);
        }
        for (const auto &h : info.visual.hardware) {
            auto it = std::find_if(info.controls.begin(), info.controls.end(), [&](auto &x) { return x.id == h.id; });
            if (it == info.controls.end()) continue;
            if (it->kind != pedal::ControlKind::Switch || h.style == "rotary") {
                auto *s = knobs.add(new juce::Slider(juce::Slider::RotaryHorizontalVerticalDrag, juce::Slider::NoTextBox));
                s->setComponentID(h.id);
                s->getProperties().set("physicalHardware", true);
                s->getProperties().set("planHardware", r.edge == "cast");
                s->getProperties().set("pedalKnobStyle", knobStyle);
                s->getProperties().set("pedalKnobCap", cap.toString());
                s->getProperties().set("pedalKnobSkirt", skirt.toString());
                s->getProperties().set("pedalPointer", pointer.toString());
                s->setRange(0, 1);
                s->setValue((it->defaultValue - it->minValue) / std::max(1e-5f, it->maxValue - it->minValue));
                if (h.style == "rotary")
                    s->setRotaryParameters(juce::degreesToRadians(h.rotaryAngles[0]),
                                           juce::degreesToRadians(h.rotaryAngles[1]), true);
                hardwareFace.addAndMakeVisible(s);
            } else if (h.id == "mode" || h.id == "ir_type") {
                auto *b = boxes.add(new juce::ComboBox());
                b->setComponentID(h.id);
                for (size_t i = 0; i < it->choices.size(); ++i) b->addItem(it->choices[i], int(i) + 1);
                b->setSelectedItemIndex(int(it->defaultValue), juce::dontSendNotification);
                b->getProperties().set("physicalSwitchStyle", juce::String(h.style));
                b->getProperties().set("physicalHardware", true);
                b->getProperties().set("planHardware", r.edge == "cast");
                b->getProperties().set("hardwareInk", silk.toString());
                b->getProperties().set("legendInArtwork", info.visual.render.labels == "artwork");
                hardwareFace.addAndMakeVisible(b);
            } else {
                auto *toggle = toggles.add(new juce::ToggleButton(h.label));
                toggle->setComponentID(h.id);
                toggle->getProperties().set("physicalHardware", true);
                toggle->getProperties().set("planHardware", r.edge == "cast");
                toggle->setToggleState(it->defaultValue > .5f, juce::dontSendNotification);
                hardwareFace.addAndMakeVisible(toggle);
            }
        }
    }
    ~Face() override { setLookAndFeel(nullptr); }

    void resized() override {
        const auto &v = info.visual;
        faceWidth = 300; faceHeight = faceWidth * v.heightMm / v.widthMm;
        const float jackMm = v.sideJackY.front() >= 0 ? sideJackProtrusionMm : 0.f;
        const float scale = std::min((getWidth() - 32.f) / (v.widthMm + 2.f * jackMm), (getHeight() - 64.f) / v.heightMm);
        meshScale = scale;
        lowerWallPixels = v.render.edge == "cast" ? 0.f : std::clamp(v.depthMm * scale * .12f, 10.f, 18.f);
        meshOrigin = {(getWidth() - v.widthMm * scale) * .5f, (getHeight() - v.heightMm * scale - lowerWallPixels - 18.f) * .5f};
        faceTransform = juce::AffineTransform::scale(scale * v.widthMm / faceWidth).translated(meshOrigin.x, meshOrigin.y);
        hardwareFace.setBounds(0, 0, int(faceWidth), int(faceHeight));
        hardwareFace.setTransform(faceTransform);
        topOutline.clear();
        for (size_t i = 0; i < v.outline.size(); ++i) {
            auto p = v.outline[i];
            if (i == 0) topOutline.startNewSubPath(p[0] * faceWidth, p[1] * faceHeight);
            else topOutline.lineTo(p[0] * faceWidth, p[1] * faceHeight);
        }
        topOutline.closeSubPath();
        for (auto *k : knobs)
            for (auto &h : v.hardware)
                if (k->getComponentID().toStdString() == h.id) {
                    const int size = int(h.size * faceWidth * 1.4f);
                    k->setBounds(int(h.x * faceWidth) - size / 2, int(h.y * faceHeight) - size / 2, size, size);
                }
        for (auto *b : boxes)
            for (auto &h : v.hardware)
                if (b->getComponentID().toStdString() == h.id) {
                    juce::Rectangle<int> r(int(h.x * faceWidth) - 44, int(h.y * faceHeight) - 18, 88, 36);
                    if (h.style == "toggle3") {
                        const int w = juce::roundToInt(h.size * faceWidth), hh = juce::roundToInt(w * .74f);
                        r = {juce::roundToInt(h.x * faceWidth) - w / 2, juce::roundToInt(h.y * faceHeight) - hh / 2, w, hh};
                    } else if (h.style == "slide" || h.style == "toggle") {
                        const int w = std::clamp(juce::roundToInt(h.size * faceWidth), 18, 60);
                        r = r.withSizeKeepingCentre(w, h.style == "toggle" ? w : std::max(16, w / 2));
                    }
                    b->setBounds(r);
                }
        for (auto *toggle : toggles)
            for (const auto &h : v.hardware)
                if (toggle->getComponentID().toStdString() == h.id) {
                    const int size = std::clamp(juce::roundToInt(h.size * faceWidth), 18, 60);
                    auto bounds = juce::Rectangle<int>(int(h.x * faceWidth) - 44, int(h.y * faceHeight) - 18, 88, 36);
                    toggle->setBounds(v.render.edge == "cast" ? bounds.withSizeKeepingCentre(size, size) : bounds);
                }
        int sw = stompStyle == 1 ? 240 : juce::roundToInt(v.metalStompRatio() * faceWidth);
        int sh = stompStyle != 1 ? sw : 48;
        if (v.treadleSize[0] > 0) {
            sw = juce::roundToInt(v.treadleSize[0] * faceWidth);
            sh = juce::roundToInt(v.treadleSize[1] * faceHeight);
        }
        stompBounds = {int(v.stomp[0] * faceWidth) - sw / 2, int(v.stomp[1] * faceHeight) - sh / 2, sw, sh};
        ledBounds = {int(v.led[0] * faceWidth) - 5, int(v.led[1] * faceHeight) - 5, 10, 10};
    }

    void drawArt(juce::Graphics &g, juce::Drawable *image) {
        if (!image) return;
        auto source = image->getDrawableBounds();
        if (auto *composite = dynamic_cast<juce::DrawableComposite *>(image)) source = composite->getContentArea();
        image->draw(g, 1.f, juce::RectanglePlacement(juce::RectanglePlacement::stretchToFit)
                                .getTransformToFit(source, {0, 0, faceWidth, faceHeight}));
    }

    void paint(juce::Graphics &g) override {
        const auto &v = info.visual;
        auto edge = topOutline;
        edge.applyTransform(faceTransform);
        const bool cast = v.render.edge == "cast";
        if (cast) pedal::hardware::drawCastShadow(g, edge, v.depthMm * meshScale * .25f);
        if (v.sideJackY.front() >= 0) {
            juce::Graphics::ScopedSaveState save(g);
            g.addTransform(juce::AffineTransform::translation(0, lowerWallPixels * .45f).followedBy(faceTransform));
            const float unitsPerMm = faceWidth / v.widthMm;
            const float out = sideJackProtrusionMm * unitsPerMm, tall = 13.f * unitsPerMm;
            const float left = v.sideJackY[0] * faceHeight - tall * .5f;
            const float right = v.sideJackY[1] * faceHeight - tall * .5f;
            const float jackShadow = cast ? v.depthMm * .125f * unitsPerMm : 0.f;
            pedal::hardware::drawSideJack(g, {-out, left, out + 2.f, tall}, false, v.sideJackBrass, jackShadow);
            pedal::hardware::drawSideJack(g, {faceWidth - 2.f, right, out + 2.f, tall}, true, v.sideJackBrass, jackShadow);
        }
        auto lowerShell = edge;
        lowerShell.applyTransform(juce::AffineTransform::translation(0, lowerWallPixels));
        if (!cast) {
            juce::DropShadow(c(0x96000000), 21, {3, 9}).drawForPath(g, lowerShell);
            juce::DropShadow(c(0xc0000000), 6, {0, 4}).drawForPath(g, lowerShell);
            const auto fb = edge.getBounds();
            g.setGradientFill(juce::ColourGradient(bodyTop.darker(.06f), fb.getCentreX(), fb.getBottom() - 3.f,
                                                   bodyBottom.darker(.20f), fb.getCentreX(), fb.getBottom() + lowerWallPixels, false));
            g.fillPath(lowerShell);
            g.setColour(juce::Colours::black.withAlpha(.30f));
            g.strokePath(lowerShell, juce::PathStrokeType(1.2f));
            g.setColour(bodyTop.brighter(.26f));
            g.fillPath(edge);
        }
        {
            juce::Graphics::ScopedSaveState save(g);
            g.addTransform(faceTransform);
            if (cast) {
                std::vector<juce::Point<float>> lid;
                for (const auto &pt : v.outline) lid.push_back({pt[0] * faceWidth, pt[1] * faceHeight});
                pedal::hardware::drawCastTop(g, lid, v.bevelMm * faceWidth / v.widthMm, bodyTop, bodyBottom,
                                             {0, 0, faceWidth, faceHeight});
                g.reduceClipRegion(topOutline);
            } else {
                g.reduceClipRegion(topOutline);
                g.setGradientFill(juce::ColourGradient(bodyTop.brighter(.15f), 0, 0, bodyBottom, faceWidth, faceHeight, false));
                g.fillPath(topOutline);
                g.setColour(juce::Colours::white.withAlpha(.11f));
                g.strokePath(topOutline, juce::PathStrokeType(std::clamp(v.bevelMm * faceWidth / v.widthMm, .6f, 3.f)));
                auto inner = topOutline;
                inner.applyTransform(juce::AffineTransform::scale(.982f, .988f).translated(faceWidth * .009f, faceHeight * .006f));
                g.setColour(bodyBottom.withAlpha(.35f));
                g.strokePath(inner, juce::PathStrokeType(1.2f));
            }
            if (finish.isValid()) g.drawImage(finish, {0, 0, faceWidth, faceHeight});
            if (paintRelief.isValid()) g.drawImage(paintRelief, {0, 0, faceWidth, faceHeight});
            if (v.render.edge == "folded")
                pedal::hardware::drawFoldedRims(g, {0, 0, faceWidth, faceHeight}, bodyTop, bodyBottom);
            if (v.panelBreak > 0)
                pedal::hardware::drawPanelStep(g, {0, 0, faceWidth, faceHeight}, v.panelBreak, bodyTop, cast);
            drawArt(g, artwork.get());
            if (inkWear.isValid()) g.drawImage(inkWear, {0, 0, faceWidth, faceHeight});
            if (!cast) {
                const float rollHeight = 10.f / (meshScale * v.widthMm / faceWidth);
                g.setGradientFill(juce::ColourGradient(juce::Colours::white.withAlpha(0.f), 0, faceHeight - rollHeight,
                                                       juce::Colours::white.withAlpha(.065f), 0, faceHeight, false));
                g.fillRect(0.f, faceHeight - rollHeight, faceWidth, rollHeight);
            }
        }
        g.setColour(c(0x12ffffff));
        g.strokePath(edge, juce::PathStrokeType(1.f));
    }
    void paintOverChildren(juce::Graphics &g) override {
        // Production draws these in paint() under the hardwareFace children; the
        // footswitch and LED never overlap knobs, so ordering is equivalent here.
        juce::Graphics::ScopedSaveState save(g);
        g.addTransform(faceTransform);
        if (info.visual.hasLed) {
            auto r = ledBounds.toFloat();
            auto centre = r.getCentre();
            if (on) {
                g.setGradientFill(juce::ColourGradient(led.withAlpha(.65f), centre.x, centre.y, led.withAlpha(0.f),
                                                       centre.x + 15, centre.y + 15, true));
                g.fillEllipse(r.expanded(12));
            }
            g.setColour(c(0xff777c80));
            g.fillEllipse(r);
            g.setColour(on ? led : c(0xffb3b7b9));
            g.fillEllipse(r.reduced(2));
            g.setColour(juce::Colours::white.withAlpha(.75f));
            g.fillEllipse(r.getX() + 2, r.getY() + 2, 2, 2);
        }
        if (stompStyle == 1)
            pedal::hardware::drawRubberTreadle(g, stompBounds.toFloat(), info.visual.render.edge == "cast");
        else pedal::hardware::drawMetalFootswitch(g, stompBounds.toFloat(), stompStyle == 3, info.visual.render.edge == "cast");
        drawArt(g, hardwareArtwork.get());
    }
};
} // namespace

int main(int argc, char **argv) {
    juce::ScopedJuceInitialiser_GUI init;
    if (argc < 3) { std::cerr << "usage: PedalFacePreview pack out.png [w h] [scale] [bypass]\n"; return 2; }
    try {
        auto info = pedal::inspectPack(argv[1]);
        const int w = argc > 4 ? std::atoi(argv[3]) : 420, h = argc > 4 ? std::atoi(argv[4]) : 480;
        const float scale = argc > 5 ? float(std::atof(argv[5])) : 2.f;
        Face face(info);
        face.on = !(argc > 6 && std::string(argv[6]) == "bypass");
        face.setBounds(0, 0, w, h);
        juce::Image wood = pedal::hardware::makeWoodTexture();
        juce::Image out(juce::Image::ARGB, int(w * scale), int(h * scale), true);
        {
            juce::Graphics g(out);
            g.addTransform(juce::AffineTransform::scale(scale));
            if (!(argc > 7 && std::string(argv[7]) == "nowood")) // transparent, for thumbnails
                pedal::hardware::drawWoodenStage(g, face.getLocalBounds().toFloat(), wood);
            face.paintEntireComponent(g, true);
        }
        juce::File file(juce::File::getCurrentWorkingDirectory().getChildFile(argv[2]));
        file.deleteFile();
        juce::FileOutputStream stream(file);
        juce::PNGImageFormat().writeImageToStream(out, stream);
        std::cout << "PASS preview " << file.getFullPathName() << "\n";
    } catch (const std::exception &e) {
        std::cerr << "FAIL " << e.what() << "\n";
        return 1;
    }
    return 0;
}
