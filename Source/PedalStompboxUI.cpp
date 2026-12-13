#include "PedalHardwareRenderer.h"
#include "PluginEditor.h"
#include <algorithm>
#include <cmath>
#include <set>

namespace {
constexpr float sideJackProtrusionMm = 5.5f; // Nut plus sleeve beyond a side wall.
juce::Colour c(uint32_t v) {
    return juce::Colour(v);
}
juce::String packName(const pedal::PackInfo &p) {
    return p.name.empty() ? juce::String("Pedal") : juce::String::fromUTF8(p.name.c_str());
}
class RotaryChoiceLabel final : public juce::Button {
  public:
    RotaryChoiceLabel(const juce::String &name, bool printed) : Button(name), printedOnPanel(printed) {}
    void paintButton(juce::Graphics &g, bool over, bool down) override {
        if (printedOnPanel)
            return;
        if (getToggleState() || over || down) {
            g.setColour(juce::Colour(0xff102c3a).withAlpha(.85f));
            g.fillRoundedRectangle(getLocalBounds().toFloat(), 2.f);
        }
        g.setColour(getToggleState()?juce::Colour(0xffffdf96):juce::Colour(0xffedf3e9));
        g.setFont(juce::FontOptions(6.5f,juce::Font::bold));
        g.drawFittedText(getName(),getLocalBounds().reduced(1,0),juce::Justification::centred,1);
    }
  private:
    const bool printedOnPanel;
};

class LoaderDisplayWidget final : public juce::Component,
                                  public juce::FileDragAndDropTarget,
                                  public juce::SettableTooltipClient {
  public:
    LoaderDisplayWidget(PedalProcessor &proc, const PedalProcessor::NodeSnapshot &snap, juce::Colour accent)
        : processor(proc), instanceID(snap.instanceID), kind(snap.info.loaderKind),
          currentPath(snap.userFile), isLoading(snap.loading), isFailed(snap.failed),
          errorText(snap.error), accentColour(accent) {
        setComponentID("hardware-loader-display");
        setMouseCursor(juce::MouseCursor::PointingHandCursor);
        updateTooltip();
    }

    void paint(juce::Graphics &g) override {
        const auto b = getLocalBounds().toFloat();
        // Recessed aluminum bezel
        g.setColour(juce::Colour(0xff0b0e12));
        g.fillRoundedRectangle(b, 5.f);
        g.setColour(juce::Colours::white.withAlpha(.12f));
        g.drawRoundedRectangle(b.reduced(.5f), 5.f, 1.f);

        // Dark OLED glass area
        const auto screen = b.reduced(2.5f);
        g.setGradientFill(juce::ColourGradient(juce::Colour(0xff090f15), screen.getX(), screen.getY(),
                                               juce::Colour(0xff0d151d), screen.getX(), screen.getBottom(), false));
        g.fillRoundedRectangle(screen, 3.5f);
        g.setColour(dragOver ? accentColour : accentColour.withAlpha(hovered ? .55f : .26f));
        g.drawRoundedRectangle(screen.reduced(.5f), 3.5f, dragOver ? 1.5f : .8f);

        // Subtle glass sheen
        g.setGradientFill(juce::ColourGradient(juce::Colours::white.withAlpha(.06f), screen.getX(), screen.getY(),
                                               juce::Colours::transparentWhite, screen.getX(), screen.getCentreY(), false));
        g.fillRoundedRectangle(screen.withHeight(screen.getHeight() * .48f), 3.f);

        const auto prevR = prevBounds();
        const auto nextR = nextBounds();
        const auto clearR = clearBounds();
        const auto hasFile = currentPath.isNotEmpty();

        auto drawNavBtn = [&](juce::Rectangle<float> r, const juce::String &glyph, bool active, bool over) {
            if (over && active) {
                g.setColour(accentColour.withAlpha(.18f));
                g.fillRoundedRectangle(r.reduced(1.f), 2.5f);
            }
            g.setColour(active ? (over ? accentColour : accentColour.withAlpha(.78f))
                               : accentColour.withAlpha(.22f));
            g.setFont(juce::FontOptions(11.f, juce::Font::bold));
            g.drawText(glyph, r.toNearestInt(), juce::Justification::centred, false);
        };
        drawNavBtn(prevR, "<", hasFile, hoverZone == 1);
        drawNavBtn(nextR, ">", hasFile, hoverZone == 2);
        if (hasFile)
            drawNavBtn(clearR, "x", true, hoverZone == 3);

        // Main OLED text area
        auto textArea = screen.withTrimmedLeft(prevR.getWidth() + 2.f)
                              .withTrimmedRight(nextR.getWidth() + (hasFile ? clearR.getWidth() : 0.f) + 2.f)
                              .reduced(2.f, 2.f);

        const juce::String header = kind == pedal::PackInfo::LoaderKind::IR ? "IR" : "NAM";
        const juce::String extHint = kind == pedal::PackInfo::LoaderKind::IR ? "CLICK TO LOAD .WAV" : "CLICK TO LOAD .NAM";

        juce::String title;
        juce::Colour titleCol = accentColour;
        if (isLoading) {
            title = "LOADING...";
            titleCol = accentColour.withAlpha(.85f);
        } else if (isFailed) {
            title = errorText.isNotEmpty() ? errorText : "LOAD FAILED";
            titleCol = juce::Colour(0xffff6b6b);
        } else if (hasFile) {
            title = juce::File(currentPath).getFileNameWithoutExtension();
        } else {
            title = extHint;
            titleCol = accentColour.withAlpha(.62f);
        }

        // Top micro-tag
        auto topLine = textArea.removeFromTop(10.f);
        g.setColour(accentColour.withAlpha(.55f));
        g.setFont(juce::FontOptions(7.2f, juce::Font::bold));
        g.drawText(hasFile ? (header + " LOADED") : (header + " EMPTY"), topLine.toNearestInt(),
                   juce::Justification::centredLeft, false);

        // Main filename line
        g.setColour(titleCol);
        g.setFont(juce::FontOptions(hasFile ? 10.5f : 8.5f, juce::Font::bold));
        g.drawText(title, textArea.toNearestInt(), juce::Justification::centredLeft, true);
    }

    void mouseMove(const juce::MouseEvent &e) override {
        const int zone = zoneAt(e.position);
        if (zone != hoverZone || !hovered) {
            hoverZone = zone;
            hovered = true;
            repaint();
        }
    }
    void mouseExit(const juce::MouseEvent &) override {
        hovered = false;
        hoverZone = 0;
        repaint();
    }
    void mouseDown(const juce::MouseEvent &e) override {
        if (!e.mods.isLeftButtonDown())
            return;
        const int zone = zoneAt(e.position);
        if (zone == 1 && currentPath.isNotEmpty()) {
            stepSiblingFile(-1);
        } else if (zone == 2 && currentPath.isNotEmpty()) {
            stepSiblingFile(+1);
        } else if (zone == 3 && currentPath.isNotEmpty()) {
            processor.setPedalNodeUserFile(instanceID, {});
        } else {
            openFileChooser();
        }
    }

    bool isInterestedInFileDrag(const juce::StringArray &files) override {
        if (files.isEmpty())
            return false;
        const auto ext = juce::File(files[0]).getFileExtension().toLowerCase();
        return kind == pedal::PackInfo::LoaderKind::IR ? (ext == ".wav") : (ext == ".nam");
    }
    void fileDragEnter(const juce::StringArray &, int, int) override {
        dragOver = true;
        repaint();
    }
    void fileDragExit(const juce::StringArray &) override {
        dragOver = false;
        repaint();
    }
    void filesDropped(const juce::StringArray &files, int, int) override {
        dragOver = false;
        repaint();
        if (!files.isEmpty())
            processor.setPedalNodeUserFile(instanceID, juce::File(files[0]));
    }

  private:
    juce::Rectangle<float> prevBounds() const {
        const auto s = getLocalBounds().toFloat().reduced(2.5f);
        return {s.getX(), s.getY(), 18.f, s.getHeight()};
    }
    juce::Rectangle<float> nextBounds() const {
        const auto s = getLocalBounds().toFloat().reduced(2.5f);
        return {s.getRight() - 18.f, s.getY(), 18.f, s.getHeight()};
    }
    juce::Rectangle<float> clearBounds() const {
        const auto s = getLocalBounds().toFloat().reduced(2.5f);
        return {s.getRight() - 34.f, s.getY(), 16.f, s.getHeight()};
    }
    int zoneAt(juce::Point<float> p) const {
        if (prevBounds().contains(p))
            return 1;
        if (nextBounds().contains(p))
            return 2;
        if (currentPath.isNotEmpty() && clearBounds().contains(p))
            return 3;
        return 0;
    }
    void updateTooltip() {
        const juce::String typeName = kind == pedal::PackInfo::LoaderKind::IR ? "IR (.wav)" : "NAM (.nam)";
        if (isFailed && errorText.isNotEmpty())
            setTooltip("Error: " + errorText + "\nClick to choose another " + typeName + " file");
        else if (currentPath.isNotEmpty())
            setTooltip(currentPath + "\nClick to browse | < > previous/next in folder | x clear | Drag & drop supported");
        else
            setTooltip("Click or drop a " + typeName + " file to load");
    }
    void openFileChooser() {
        const bool isIR = kind == pedal::PackInfo::LoaderKind::IR;
        const juce::String title = isIR ? "Load Impulse Response (.wav)" : "Load NAM Model (.nam)";
        const juce::String pattern = isIR ? "*.wav" : "*.nam";
        juce::File initial = currentPath.isNotEmpty()
                                 ? juce::File(currentPath).getParentDirectory()
                                 : juce::File::getSpecialLocation(juce::File::userDocumentsDirectory);
        chooser = std::make_unique<juce::FileChooser>(title, initial, pattern);
        chooser->launchAsync(
            juce::FileBrowserComponent::openMode | juce::FileBrowserComponent::canSelectFiles,
            [proc = &processor, id = instanceID](const juce::FileChooser &fc) {
                const auto f = fc.getResult();
                if (f.existsAsFile())
                    proc->setPedalNodeUserFile(id, f);
            });
    }
    void stepSiblingFile(int delta) {
        const juce::File cur(currentPath);
        const auto dir = cur.getParentDirectory();
        if (!dir.isDirectory())
            return;
        const juce::String pattern = kind == pedal::PackInfo::LoaderKind::IR ? "*.wav" : "*.nam";
        auto siblings = dir.findChildFiles(juce::File::findFiles, false, pattern);
        if (siblings.size() <= 1)
            return;
        siblings.sort();
        int idx = 0;
        for (int i = 0; i < siblings.size(); ++i) {
            if (siblings[i].getFullPathName().equalsIgnoreCase(cur.getFullPathName())) {
                idx = i;
                break;
            }
        }
        const int nextIdx = (idx + delta + siblings.size()) % siblings.size();
        processor.setPedalNodeUserFile(instanceID, siblings[nextIdx]);
    }

    PedalProcessor &processor;
    juce::String instanceID;
    pedal::PackInfo::LoaderKind kind;
    juce::String currentPath;
    bool isLoading = false;
    bool isFailed = false;
    juce::String errorText;
    juce::Colour accentColour;
    bool hovered = false;
    bool dragOver = false;
    int hoverZone = 0;
    std::unique_ptr<juce::FileChooser> chooser;
};

class NativeDisplayWidget final : public juce::Component, private juce::Timer {
  public:
    NativeDisplayWidget(PedalProcessor &proc, int slot, juce::Colour accent)
        : processor(proc), slotIndex(slot), accentColour(accent) {
        setComponentID("hardware-native-display");
        setInterceptsMouseClicks(false, false);
        startTimerHz(30);
    }
    ~NativeDisplayWidget() override { stopTimer(); }

    void paint(juce::Graphics &g) override {
        const auto b = getLocalBounds().toFloat();
        g.setColour(juce::Colour(0xff0b0e12));
        g.fillRoundedRectangle(b, 5.f);
        g.setColour(juce::Colours::white.withAlpha(.12f));
        g.drawRoundedRectangle(b.reduced(.5f), 5.f, 1.f);

        const auto screen = b.reduced(2.5f);
        g.setGradientFill(juce::ColourGradient(juce::Colour(0xff090f15), screen.getX(), screen.getY(),
                                               juce::Colour(0xff0d151d), screen.getX(), screen.getBottom(), false));
        g.fillRoundedRectangle(screen, 3.5f);
        const bool valid = (state.flags & PEDAL_DISPLAY_FLAG_VALID) != 0;
        const bool muted = (state.flags & PEDAL_DISPLAY_FLAG_MUTED) != 0;
        const bool inTune = (state.flags & PEDAL_DISPLAY_FLAG_IN_TUNE) != 0;
        g.setColour(accentColour.withAlpha(valid ? .48f : .22f));
        g.drawRoundedRectangle(screen.reduced(.5f), 3.5f, .9f);

        auto area = screen.reduced(4.f, 3.f);
        if (state.mode == PEDAL_DISPLAY_TUNER) {
            auto barArea = area.removeFromTop(std::max(10.f, area.getHeight() * .26f));
            constexpr int segments = 21;
            const int mid = segments / 2;
            const float segGap = 1.6f;
            const float segW = std::max(1.5f, (barArea.getWidth() - segGap * (segments - 1)) / segments);
            const float segH = std::max(4.f, barArea.getHeight() - 2.f);
            const int activeIdx = valid ? std::clamp(mid + juce::roundToInt(state.value_primary / 5.f), 0, segments - 1)
                                        : -1;
            for (int i = 0; i < segments; ++i) {
                const float x = barArea.getX() + i * (segW + segGap);
                const bool isCenter = (i == mid);
                const bool lit = valid && (i == activeIdx || (inTune && std::abs(i - mid) <= 1));
                juce::Colour col = isCenter ? juce::Colour(0xff4bf2a1)
                                 : (std::abs(i - mid) <= 3 ? juce::Colour(0xfff5c84b) : juce::Colour(0xffff5d5d));
                g.setColour(lit ? col : col.withAlpha(isCenter ? .22f : .12f));
                g.fillRoundedRectangle(x, barArea.getY() + (isCenter ? 0.f : 1.5f), segW,
                                       isCenter ? segH : segH - 2.f, 1.f);
            }
            auto footer = area.removeFromBottom(std::max(10.f, area.getHeight() * .26f));
            g.setFont(juce::FontOptions(8.5f, juce::Font::bold));
            g.setColour(accentColour.withAlpha(.72f));
            const juce::String sub = state.subtext[0] ? juce::String::fromUTF8(state.subtext)
                                                      : (state.reference_hz > 0.f
                                                             ? ("A4=" + juce::String(state.reference_hz, 0) + "Hz")
                                                             : juce::String());
            g.drawText(sub, footer.toNearestInt(), juce::Justification::centredLeft, true);
            if (muted) {
                g.setColour(juce::Colour(0xffff6b6b));
                g.drawText("MUTE", footer.toNearestInt(), juce::Justification::centredRight, false);
            }
            const juce::String noteText = (valid && state.text[0]) ? juce::String::fromUTF8(state.text) : "--";
            g.setColour(valid ? (inTune ? juce::Colour(0xff4bf2a1) : juce::Colours::white)
                              : accentColour.withAlpha(.42f));
            g.setFont(juce::FontOptions(std::clamp(area.getHeight() * .72f, 14.f, 34.f), juce::Font::bold));
            g.drawText(noteText, area.toNearestInt(), juce::Justification::centred, false);
        } else if (state.mode == PEDAL_DISPLAY_METER) {
            auto top = area.removeFromTop(std::max(10.f, area.getHeight() * .42f));
            g.setFont(juce::FontOptions(8.5f, juce::Font::bold));
            g.setColour(accentColour.withAlpha(.75f));
            g.drawText(juce::String::fromUTF8(state.subtext), top.toNearestInt(), juce::Justification::centredLeft, true);
            g.setColour(juce::Colours::white);
            g.drawText(juce::String::fromUTF8(state.text), top.toNearestInt(), juce::Justification::centredRight, true);
            auto meter = area.reduced(0.f, 2.f);
            g.setColour(juce::Colour(0xff141c24));
            g.fillRoundedRectangle(meter, 2.f);
            const float norm = std::clamp(state.value_primary, 0.f, 1.f);
            g.setColour(accentColour);
            g.fillRoundedRectangle(meter.withWidth(meter.getWidth() * norm), 2.f);
        } else {
            auto topLine = area.removeFromTop(11.f);
            g.setColour(accentColour.withAlpha(.62f));
            g.setFont(juce::FontOptions(7.5f, juce::Font::bold));
            g.drawText(juce::String::fromUTF8(state.subtext), topLine.toNearestInt(),
                       juce::Justification::centredLeft, true);
            g.setColour(valid ? juce::Colours::white : accentColour.withAlpha(.75f));
            g.setFont(juce::FontOptions(11.5f, juce::Font::bold));
            g.drawText(state.text[0] ? juce::String::fromUTF8(state.text) : "--", area.toNearestInt(),
                       juce::Justification::centredLeft, true);
        }
    }

  private:
    void timerCallback() override {
        PedalDisplayState next{};
        if (!processor.readSlotDisplayState(slotIndex, next))
            return;
        if (std::memcmp(&next, &state, sizeof(PedalDisplayState)) != 0) {
            state = next;
            repaint();
        }
    }

    PedalProcessor &processor;
    int slotIndex = 0;
    juce::Colour accentColour;
    PedalDisplayState state{};
};
} // namespace

PedalStompboxComponent::Theme PedalStompboxComponent::themeForPack(const std::string &id,
                                                                   const std::string &fallback) {
    if (id == "boss-bd2w")
        return {c(0xff159bd4),
                c(0xff0a5b8c),
                c(0xff111512),
                c(0xffe9d760),
                c(0xfff5e9bd),
                c(0xfff0d47e),
                c(0xff1e201d),
                c(0xffffffff),
                c(0xffe9253a),
                "BOSS",
                "BLUES DRIVER BD-2w",
                "WAZA CRAFT",
                1,
                1,
                0,
                1};
    if (id == "animals-push-pull")
        return {c(0xff59bac3),
                c(0xff3e96a0),
                c(0xffe2e0d5),
                c(0xfff0a08f),
                c(0xff22242a),
                c(0xffd6dee0),
                c(0xff8d979d),
                c(0xff22242a),
                c(0xffff4b3a),
                "ANIMALS PEDALS",
                "PUSH & PULL",
                "DISTORTION",
                2,
                0,
                4,
                2};
    if (id == "jhs-wanderer")
        return {c(0xffc4c1b9),
                c(0xff8e8a84),
                c(0xff282724),
                c(0xff6e1f2a),
                c(0xff242321),
                c(0xff121312),
                c(0xff121312),
                c(0xffad1924),
                c(0xffe8322c),
                "JHS PEDALS",
                "WANDERER",
                "NOTAKLON / MORNING GLORY",
                0,
                2,
                2,
                3};
    if (id == "proco-rat2")
        return {c(0xff25292e),
                c(0xff0b0d10),
                c(0xff101112),
                c(0xffefede3),
                c(0xffefede3),
                c(0xff0b0d0f),
                c(0xff0b0d0f),
                c(0xfff5f3ea),
                c(0xffd8302a),
                "PROCO",
                "RAT 2",
                "DISTORTION",
                0,
                3,
                1,
                4};
    if (id == "wampler-tcd")
        return {c(0xffadaaa6),
                c(0xff8a8781),
                c(0xff191816),
                c(0xff1b1a17),
                c(0xff1b1a17),
                c(0xff131412),
                c(0xff131412),
                c(0xfff4f1e8),
                c(0xff37e2f0),
                "WAMPLER",
                "TCD",
                "THE COMPULSION DRIVE",
                3,
                0,
                3,
                5};
    auto n = fallback.empty() ? "PEDAL" : fallback;
    return {c(0xff596b8c),
            c(0xff283650),
            c(0xff151c26),
            c(0xff67e4cb),
            c(0xffeef4fa),
            c(0xff394655),
            c(0xff151a20),
            c(0xffffffff),
            c(0xff67e4cb),
            "PEDAL",
            n,
            "SMOOTH",
            0,
            0,
            0,
            0};
}

PedalStompboxComponent::Theme PedalStompboxComponent::themeForPack(const pedal::PackInfo &pack) {
    auto theme = themeForPack(pack.id, pack.name);
    const auto &r = pack.visual.render;
    if (r.authored) {
        theme.bodyTop = c(r.bodyTop);
        theme.bodyBottom = c(r.bodyBottom);
        theme.text = c(r.silk);
        theme.knobCap = c(r.knobCap);
        theme.knobSkirt = c(r.knobSkirt);
        theme.pointerColor = c(r.pointer);
        if (r.ledColor != 0)
            theme.ledColor = c(r.ledColor);
        theme.finishStyle = r.finish == "crinkle"       ? 1
                            : r.finish == "sparkle"     ? 2
                            : r.finish == "bead"        ? 3
                            : r.finish == "illustrated" ? 4
                                                        : 0;
        theme.knobStyle = r.knobStyle == "knurled"     ? 4
                          : r.knobStyle == "boss"      ? 1
                          : r.knobStyle == "acrylic"   ? 2
                          : r.knobStyle == "smooth"    ? 3
                          : r.knobStyle == "scalloped" ? 5
                                                       : 0;
        theme.stompStyle = r.footswitchStyle == "rubber"  ? 1
                           : r.footswitchStyle == "brass" ? 3
                           : r.footswitchStyle == "button" ? 4
                                                           : 0;
    }
    return theme;
}

PedalStompboxComponent::PedalStompboxComponent(PedalProcessor &p, const PedalProcessor::NodeSnapshot &s,
                                               const std::vector<pedal::PackInfo> &packs, int order,
                                               int total)
    : processor(p), node(s), availablePacks(packs), chainOrder(order), chainTotal(total),
      theme(themeForPack(s.info)) {
    setComponentID("pedal-" + node.instanceID);
    getProperties().set("instanceID", node.instanceID);
    addAndMakeVisible(hardwareFace);
    hardwareFace.setComponentID("hardware-face");
    if (node.info.visual.hasStomp) {
        hardwareFace.addAndMakeVisible(footswitch);
        footswitch.setAlpha(0.f);
        footswitch.setComponentID("hardware-enabled");
        footswitchAttachment = std::make_unique<juce::AudioProcessorValueTreeState::ButtonAttachment>(
            processor.parameters, PedalProcessor::paramIDForSlot(node.slotIndex, "enabled"), footswitch);
    } else {
        footswitch.setVisible(false);
    }
    if (!node.info.visual.artwork.empty())
        artwork = juce::Drawable::createFromImageFile(
            juce::File(juce::String(node.info.visual.artwork.wstring().c_str())));
    if (!node.info.visual.hardwareArtwork.empty())
        hardwareArtwork = juce::Drawable::createFromImageFile(
            juce::File(juce::String(node.info.visual.hardwareArtwork.wstring().c_str())));
    finishTexture = pedal::hardware::makeFinishTexture(
        300, juce::roundToInt(300.f * node.info.visual.heightMm / node.info.visual.widthMm),
        theme.finishStyle, node.info.visual.render.authored ? node.info.visual.render.grain : .5f,
        node.info.visual.render.seed);
    if (node.info.visual.render.edge == "cast") {
        // Production imperfection for strict plan view lids: enamel mottling and
        // orange peel, plus a porous, faintly raised silkscreen ink film.
        const int faceH = juce::roundToInt(300.f * node.info.visual.heightMm / node.info.visual.widthMm);
        paintRelief = pedal::hardware::makePaintRelief(300, faceH, node.info.visual.render.seed);
        if (artwork) {
            const auto key = juce::String(node.info.visual.artwork.wstring().c_str()).hashCode64() ^
                             (static_cast<juce::int64>(node.info.visual.render.seed) << 32) ^ 0x494e4b57;
            inkWear = pedal::hardware::makeInkWear(*artwork, 300, faceH, theme.bodyTop, theme.bodyBottom,
                                                   node.info.visual.render.seed, key);
        }
    }
    buildControls();
}
PedalStompboxComponent::~PedalStompboxComponent() = default;

void PedalStompboxComponent::buildControls() {
    const auto &v = node.info.visual;
    for (const auto &physical : v.hardware) {
        const auto it = std::find_if(node.info.controls.begin(), node.info.controls.end(),
                                     [&](const auto &c) { return c.id == physical.id; });
        if (it == node.info.controls.end())
            continue;
        const auto &c = *it;
        if (c.kind != pedal::ControlKind::Switch || physical.style=="rotary") {
            BoundKnob knob;
            knob.role = c.id;
            knob.label = juce::String::fromUTF8(physical.label.c_str());
            const bool isFaderV = physical.style == "fader_v";
            const bool isFaderH = physical.style == "fader_h";
            const bool isFader = isFaderV || isFaderH;
            const auto sliderStyle = isFaderV   ? juce::Slider::LinearVertical
                                     : isFaderH ? juce::Slider::LinearHorizontal
                                                : juce::Slider::RotaryHorizontalVerticalDrag;
            knob.slider = std::make_unique<PedalParameterSlider>(sliderStyle, juce::Slider::NoTextBox);
            knob.slider->setComponentID("hardware-" + knob.role);
            knob.slider->getProperties().set("physicalHardware", true);
            knob.slider->getProperties().set("planHardware", v.render.edge == "cast");
            if (isFader)
                knob.slider->getProperties().set("physicalFaderStyle", juce::String(physical.style));
            knob.slider->setScrollWheelEnabled(true);
            knob.slider->getProperties().set("pedalKnobStyle", theme.knobStyle);
            knob.slider->getProperties().set("pedalKnobCap", theme.knobCap.toString());
            knob.slider->getProperties().set("pedalKnobSkirt", theme.knobSkirt.toString());
            knob.slider->getProperties().set("pedalPointer", theme.pointerColor.toString());
            knob.slider->setPopupDisplayEnabled(true, true, this);
            knob.slider->setTooltip(knob.label + " | Double-click: reset; Shift: fine adjustment");
            if (!isFader)
                knob.slider->setVelocityModeParameters(1, 1, .08, true, juce::ModifierKeys::shiftModifier);
            hardwareFace.addAndMakeVisible(*knob.slider);
            const bool genericSwitch = (c.kind == pedal::ControlKind::Switch && pedal::genericControlIndex(c.id) >= 0);
            const int numChoices = std::max(2, static_cast<int>(c.choices.size()));
            if (!genericSwitch) {
                knob.attachment = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(
                    processor.parameters, PedalProcessor::paramIDForSlot(node.slotIndex, c.id.c_str()),
                    *knob.slider);
            }
            if (!c.unit.empty() && c.kind == pedal::ControlKind::Knob) {
                const double slotMax = (c.id == "gain" || c.id == "tone") ? 99.0 : 100.0;
                knob.slider->textFromValueFunction =
                    [slotMax, unit = juce::String(c.unit), min = c.minValue, max = c.maxValue](double value) {
                        return juce::String(min + (max - min) * (value / slotMax), 1) + " " + unit;
                    };
            }
            if(c.kind==pedal::ControlKind::Switch) {
                knob.slider->setRange(0, double(numChoices - 1), 1);
                knob.slider->setMouseDragSensitivity(std::max(66,int(numChoices-1)*9));
                knob.slider->setRotaryParameters(juce::degreesToRadians(physical.rotaryAngles[0]),
                                                 juce::degreesToRadians(physical.rotaryAngles[1]),true);
                knob.slider->textFromValueFunction=[choices=c.choices](double value) {
                    const int index=juce::jlimit(0,int(choices.size())-1,juce::roundToInt(value));
                    return juce::String::fromUTF8(choices[size_t(index)].c_str());
                };
                if (genericSwitch) {
                    if (auto *parameter = processor.parameters.getParameter(
                            PedalProcessor::paramIDForSlot(node.slotIndex, c.id.c_str()))) {
                        knob.choiceAttachment = std::make_unique<juce::ParameterAttachment>(
                            *parameter, [this, ptr = knob.slider.get(), numChoices](float plainVal) {
                                const int idx = juce::jlimit(0, numChoices - 1,
                                                             juce::roundToInt(plainVal * float(numChoices - 1) / 100.f));
                                ptr->setValue(double(idx), juce::dontSendNotification);
                                refreshLiveState();
                            });
                        knob.choiceAttachment->sendInitialUpdate();
                        knob.slider->onDragStart = [att = knob.choiceAttachment.get()] { att->beginGesture(); };
                        knob.slider->onDragEnd = [att = knob.choiceAttachment.get()] { att->endGesture(); };
                        knob.slider->onValueChange = [this, ptr = knob.slider.get(),
                                                      att = knob.choiceAttachment.get(), numChoices] {
                            const int idx = juce::jlimit(0, numChoices - 1, juce::roundToInt(ptr->getValue()));
                            const float pv = 100.f * float(idx) / float(numChoices - 1);
                            if (ptr->isMouseButtonDown())
                                att->setValueAsPartOfGesture(pv);
                            else
                                att->setValueAsCompleteGesture(pv);
                            refreshLiveState();
                        };
                    }
                }
                for(size_t index=0;index<physical.choiceLabels.size();++index) {
                    auto label = std::make_unique<RotaryChoiceLabel>(
                        juce::String::fromUTF8(c.choices[index].c_str()),
                        physical.choiceLabelsPrinted.value_or(v.render.edge == "cast" && v.render.labels == "artwork"));
                    label->setComponentID("hardware-"+knob.role+"-choice-"+juce::String(int(index)));
                    label->setTooltip(juce::String::fromUTF8(c.choices[index].c_str()));
                    if (genericSwitch && knob.choiceAttachment) {
                        label->onClick=[this,att=knob.choiceAttachment.get(),index,numChoices] {
                            att->setValueAsCompleteGesture(100.f * float(index) / float(numChoices - 1));
                            refreshLiveState();
                        };
                    } else {
                        label->onClick=[this,slider=knob.slider.get(),role=knob.role,index] {
                            auto *parameter=processor.parameters.getParameter(PedalProcessor::paramIDForSlot(node.slotIndex,role.toRawUTF8()));
                            if(parameter) parameter->beginChangeGesture();
                            slider->setValue(double(index),juce::sendNotificationSync);
                            if(parameter) parameter->endChangeGesture();
                            refreshLiveState();
                        };
                    }
                    hardwareFace.addAndMakeVisible(*label);
                    knob.choiceLabels.push_back(std::move(label));
                }
            }
            const float norm = (c.defaultValue - c.minValue) / std::max(.00001f, c.maxValue - c.minValue);
            knob.slider->setDoubleClickReturnValue(
                true, c.kind == pedal::ControlKind::PostLevelDb || c.kind==pedal::ControlKind::Switch
                          ? c.defaultValue
                          : norm * (c.id == "gain" || c.id == "tone" ? 99.f : 100.f));
            knobs.push_back(std::move(knob));
        } else {
            BoundSwitch sw;
            sw.role = c.id;
            sw.label = juce::String::fromUTF8(physical.label.c_str());
            const bool isGeneric = pedal::genericControlIndex(c.id) >= 0;
            if (c.id == "mode" || c.id=="ir_type" || isGeneric) {
                auto combo = std::make_unique<PedalParameterComboBox>();
                for (size_t i = 0; i < c.choices.size(); ++i)
                    combo->addItem(juce::String::fromUTF8(c.choices[i].c_str()), static_cast<int>(i) + 1);
                const bool lever = physical.style == "toggle3";
                if (lever) {
                    combo->setTitle(sw.label);
                    combo->setTooltip(sw.label);
                }
                hardwareFace.addAndMakeVisible(*combo);
                if (auto *parameter = processor.parameters.getParameter(
                        PedalProcessor::paramIDForSlot(node.slotIndex, c.id.c_str()))) {
                    // Bind actual choice indices: packs may expose fewer modes than
                    // the shared host parameter. Do not poll over pending UI edits.
                    const int numChoices = std::max(2, static_cast<int>(c.choices.size()));
                    sw.choiceAttachment = std::make_unique<juce::ParameterAttachment>(
                        *parameter, [ptr = combo.get(), label = sw.label, lever, isGeneric, numChoices](float value) {
                            const int index = isGeneric
                                                  ? juce::jlimit(0, numChoices - 1,
                                                                 juce::roundToInt(value * float(numChoices - 1) / 100.f))
                                                  : juce::roundToInt(value);
                            ptr->setSelectedId((lever ? std::clamp(index, 0, 2) : index) + 1,
                                               juce::dontSendNotification);
                            if (lever)
                                ptr->setTooltip(label + " · " + ptr->getText());
                        });
                    sw.choiceAttachment->sendInitialUpdate();
                    if (physical.momentary) {
                        combo->onMomentaryChange = [ptr = combo.get(), attachment = sw.choiceAttachment.get(),
                                                    isGeneric](bool pressed) {
                            const float value = pressed ? (isGeneric ? 100.f : 1.f) : 0.f;
                            ptr->setSelectedId(pressed ? 2 : 1, juce::dontSendNotification);
                            if (pressed) {
                                attachment->beginGesture();
                                attachment->setValueAsPartOfGesture(value);
                            } else {
                                attachment->setValueAsPartOfGesture(value);
                                attachment->endGesture();
                            }
                        };
                    } else {
                        combo->onChange = [ptr = combo.get(), attachment = sw.choiceAttachment.get(), isGeneric,
                                           numChoices] {
                            const float idx = static_cast<float>(ptr->getSelectedId() - 1);
                            attachment->setValueAsCompleteGesture(isGeneric ? (100.f * idx / float(numChoices - 1)) : idx);
                        };
                    }
                }
                combo->getProperties().set("physicalSwitchStyle", juce::String(physical.style));
                combo->getProperties().set("momentary", physical.momentary);
                combo->getProperties().set("planHardware", v.render.edge == "cast");
                combo->setComponentID("hardware-"+sw.role);
                if (lever) {
                    combo->getProperties().set("hardwareInk", theme.text.toString());
                    combo->getProperties().set("legendInArtwork", node.info.visual.render.labels == "artwork");
                }
                combo->setScrollWheelEnabled(true);
                combo->getProperties().set("physicalHardware", true);
                sw.box = std::move(combo);
            } else {
                auto toggleBtn = std::make_unique<PedalParameterToggleButton>(sw.label);
                toggleBtn->setComponentID("hardware-" + sw.role);
                toggleBtn->getProperties().set("physicalHardware", true);
                toggleBtn->getProperties().set("physicalSwitchStyle", juce::String(physical.style));
                toggleBtn->getProperties().set("momentary", physical.momentary);
                toggleBtn->getProperties().set("planHardware", v.render.edge == "cast");
                toggleBtn->setColour(juce::ToggleButton::textColourId, theme.text);
                hardwareFace.addAndMakeVisible(*toggleBtn);
                if (physical.momentary) {
                    if (auto *parameter = processor.parameters.getParameter(
                            PedalProcessor::paramIDForSlot(node.slotIndex, c.id.c_str()))) {
                        sw.choiceAttachment = std::make_unique<juce::ParameterAttachment>(
                            *parameter, [ptr = toggleBtn.get()](float value) {
                                ptr->setToggleState(value >= 0.5f, juce::dontSendNotification);
                            });
                        sw.choiceAttachment->sendInitialUpdate();
                        toggleBtn->onMomentaryChange = [ptr = toggleBtn.get(),
                                                        attachment = sw.choiceAttachment.get()](bool pressed) {
                            ptr->setToggleState(pressed, juce::dontSendNotification);
                            if (pressed) {
                                attachment->beginGesture();
                                attachment->setValueAsPartOfGesture(1.f);
                            } else {
                                attachment->setValueAsPartOfGesture(0.f);
                                attachment->endGesture();
                            }
                        };
                    }
                } else {
                    sw.buttonAttachment = std::make_unique<juce::AudioProcessorValueTreeState::ButtonAttachment>(
                        processor.parameters, PedalProcessor::paramIDForSlot(node.slotIndex, c.id.c_str()),
                        *toggleBtn);
                }
                sw.toggle = std::move(toggleBtn);
            }
            switches.push_back(std::move(sw));
        }
    }
    if (v.displaySlot) {
        const auto accent = theme.ledColor.getPerceivedBrightness() > .2f ? theme.ledColor : juce::Colour(0xff58f0d0);
        if (node.info.hasLoader()) {
            loaderDisplay = std::make_unique<LoaderDisplayWidget>(processor, node, accent);
            hardwareFace.addAndMakeVisible(*loaderDisplay);
        } else if (node.info.hasNativeModule()) {
            loaderDisplay = std::make_unique<NativeDisplayWidget>(processor, node.slotIndex, accent);
            hardwareFace.addAndMakeVisible(*loaderDisplay);
        }
    }
    refreshLiveState();
}
void PedalStompboxComponent::setSelected(bool value) {
    selected = value;
    repaint();
}
void PedalStompboxComponent::refreshLiveState() {
    for(auto &knob:knobs)
        for(size_t i=0;i<knob.choiceLabels.size();++i)
            knob.choiceLabels[i]->setToggleState(juce::roundToInt(knob.slider->getValue())==int(i),juce::dontSendNotification);
    repaint();
}

void PedalStompboxComponent::resized() {
    const auto &v = node.info.visual;
    faceWidth = 300;
    faceHeight = faceWidth * v.heightMm / v.widthMm;
    // Strict plan view: no shear, yaw or depth-dependent displacement. The same
    // uniform transform is used for surface artwork and inverse control hit testing.
    // Side jacks protrude past the shell, so reserve their width inside the bounds.
    const bool hasSideJacks = !v.sideJackLeftY.empty() || !v.sideJackRightY.empty();
    const float jackMm = hasSideJacks ? sideJackProtrusionMm : 0.f;
    const float scale =
        std::min((getWidth() - 32.f) / (v.widthMm + 2.f * jackMm), (getHeight() - 64.f) / v.heightMm);
    meshScale = scale;
    lowerWallPixels = v.render.edge == "cast" ? 0.f : std::clamp(v.depthMm * scale * .12f, 10.f, 18.f);
    meshOrigin = {(getWidth() - v.widthMm * scale) * .5f,
                  (getHeight() - v.heightMm * scale - lowerWallPixels - 18.f) * .5f};
    const float faceScale = scale * v.widthMm / faceWidth;
    faceTransform = juce::AffineTransform::scale(faceScale).translated(meshOrigin.x, meshOrigin.y);
    getProperties().set("planView", true);
    hardwareFace.setBounds(0, 0, static_cast<int>(faceWidth), static_cast<int>(faceHeight));
    hardwareFace.setTransform(faceTransform);
    topOutline.clear();
    auto outline = v.outline;
    if (outline.empty())
        outline = {{{0, 0}}, {{1, 0}}, {{1, 1}}, {{0, 1}}};
    for (size_t i = 0; i < outline.size(); ++i) {
        const auto &pt = outline[i];
        if (i == 0)
            topOutline.startNewSubPath(pt[0] * faceWidth, pt[1] * faceHeight);
        else
            topOutline.lineTo(pt[0] * faceWidth, pt[1] * faceHeight);
    }
    topOutline.closeSubPath();
    for (auto &knob : knobs)
        for (const auto &h : v.hardware)
            if (knob.role.toStdString() == h.id) {
                if (h.style == "fader_v" || h.style == "fader_h") {
                    const bool vertical = h.style == "fader_v";
                    int w = 0, height = 0;
                    if (h.faderSize) {
                        w = std::clamp(juce::roundToInt(h.faderSize->at(0) * faceWidth), 12, 640);
                        height = std::clamp(juce::roundToInt(h.faderSize->at(1) * faceHeight), 12, 640);
                    } else {
                        const int major = std::clamp(juce::roundToInt(h.size * faceWidth * 1.35f), 28, 320);
                        const int minor = std::clamp(juce::roundToInt(h.size * faceWidth * 0.48f), 14, 160);
                        w = vertical ? minor : major;
                        height = vertical ? major : minor;
                    }
                    knob.slider->setBounds(juce::roundToInt(h.x * faceWidth) - w / 2,
                                           juce::roundToInt(h.y * faceHeight) - height / 2, w, height);
                    knob.labelBounds = {
                        juce::roundToInt(h.x * faceWidth) - 60,
                        std::max(6, juce::roundToInt(h.y * faceHeight) - height / 2 - 15), 120, 15};
                } else {
                    const int size = static_cast<int>(h.size * faceWidth * 1.4f);
                    knob.slider->setBounds(static_cast<int>(h.x * faceWidth) - size / 2,
                                           static_cast<int>(h.y * faceHeight) - size / 2, size, size);
                    for(size_t i=0;i<knob.choiceLabels.size();++i) {
                        const auto &b=h.choiceLabels[i];
                        knob.choiceLabels[i]->setBounds(juce::roundToInt(b[0]*faceWidth),juce::roundToInt(b[1]*faceHeight),
                                                        juce::roundToInt(b[2]*faceWidth),juce::roundToInt(b[3]*faceHeight));
                    }
                    knob.labelBounds = {
                        static_cast<int>(h.x * faceWidth) - 60,
                        std::max(6, static_cast<int>(h.y * faceHeight) - static_cast<int>(size * .36f) - 15), 120,
                        15};
                }
            }
    for (auto &sw : switches)
        for (const auto &h : v.hardware)
            if (sw.role.toStdString() == h.id) {
                auto r = juce::Rectangle<int>(static_cast<int>(h.x * faceWidth) - 44,
                                              static_cast<int>(h.y * faceHeight) - 18, 88, 36);
                if (sw.box) {
                    if (h.style == "toggle3") {
                        const int w = std::clamp(juce::roundToInt(h.size * faceWidth), 12, 160);
                        const int height = std::max(12, juce::roundToInt(w * .74f));
                        r = {juce::roundToInt(h.x * faceWidth) - w / 2,
                             juce::roundToInt(h.y * faceHeight) - height / 2, w, height};
                    } else if (h.style == "slide" || h.style == "toggle" || h.style == "footswitch" ||
                               h.style == "footswitch_brass" || h.style == "button") {
                        const int w = std::clamp(juce::roundToInt(h.size * faceWidth), 12, 160);
                        const int height = h.style == "slide" ? std::max(12, w / 2)
                                           : h.style == "button" ? std::max(12, juce::roundToInt(w * .78f))
                                                                 : w;
                        r = {juce::roundToInt(h.x * faceWidth) - w / 2,
                             juce::roundToInt(h.y * faceHeight) - height / 2, w, height};
                    }
                    sw.box->setBounds(r);
                }
                if (sw.toggle && (v.render.edge == "cast" || h.style != "default")) {
                    const int w = std::clamp(juce::roundToInt(h.size * faceWidth), 12, 160);
                    const int height = h.style == "slide" ? std::max(12, w / 2)
                                       : h.style == "button" ? std::max(12, juce::roundToInt(w * .78f))
                                                             : w;
                    sw.toggle->setBounds(r.withSizeKeepingCentre(w, height));
                } else if (sw.toggle) {
                    sw.toggle->setBounds(r);
                }
            }
    if (loaderDisplay && v.displaySlot) {
        const auto [dx, dy, dw, dh] = *v.displaySlot;
        loaderDisplay->setBounds(juce::roundToInt(dx * faceWidth), juce::roundToInt(dy * faceHeight),
                                 juce::roundToInt(dw * faceWidth), juce::roundToInt(dh * faceHeight));
    }
    if (v.hasStomp) {
        int stompWidth = theme.stompStyle == 1 ? 240
                         : v.render.authored   ? juce::roundToInt(v.metalStompRatio() * faceWidth)
                                               : 54;
        int stompHeight = v.render.authored && theme.stompStyle != 1
                              ? (theme.stompStyle == 4 ? std::max(12, juce::roundToInt(stompWidth * .78f)) : stompWidth)
                              : 48;
        if (v.treadleSize[0] > 0) {
            stompWidth = juce::roundToInt(v.treadleSize[0] * faceWidth);
            stompHeight = juce::roundToInt(v.treadleSize[1] * faceHeight);
        }
        stompHardwareBounds = {static_cast<int>(v.stomp[0] * faceWidth) - stompWidth / 2,
                               static_cast<int>(v.stomp[1] * faceHeight) - stompHeight / 2, stompWidth,
                               stompHeight};
        auto stompHitBounds = stompHardwareBounds.expanded(5);
        if (v.stompHitArea) {
            const auto [x, y, width, height] = *v.stompHitArea;
            const auto hit = juce::Rectangle<float>(x * faceWidth, y * faceHeight,
                                                    width * faceWidth, height * faceHeight);
            stompHitBounds = hit.getSmallestIntegerContainer().getIntersection(hardwareFace.getLocalBounds());
        }
        footswitch.setBounds(stompHitBounds);
    } else {
        stompHardwareBounds = {};
        footswitch.setBounds(0, 0, 0, 0);
    }
    ledBounds = {static_cast<int>(v.led[0] * faceWidth) - 5, static_cast<int>(v.led[1] * faceHeight) - 5, 10,
                 10};
    nameplateBounds = {30, static_cast<int>(faceHeight * .42f), 240, 75};
}
void PedalStompboxComponent::drawFinishOverlay(juce::Graphics &g, juce::Rectangle<float> body) {
    if (finishTexture.isValid())
        g.drawImage(finishTexture, body);
    if (paintRelief.isValid())
        g.drawImage(paintRelief, body);
}
void PedalStompboxComponent::drawSurfaceArt(juce::Graphics &g, juce::Drawable *image) {
    if (!image)
        return;
    auto source = image->getDrawableBounds();
    if (auto *composite = dynamic_cast<juce::DrawableComposite *>(image))
        source = composite->getContentArea();
    image->draw(g, 1.f,
                juce::RectanglePlacement(juce::RectanglePlacement::stretchToFit)
                    .getTransformToFit(source, {0, 0, faceWidth, faceHeight}));
}
void PedalStompboxComponent::drawSilkArtwork(juce::Graphics &g, juce::Rectangle<float>,
                                             juce::Rectangle<float>) {
    if (artwork) {
        drawSurfaceArt(g, artwork.get());
        if (inkWear.isValid())
            g.drawImage(inkWear, {0, 0, faceWidth, faceHeight});
    } else {
        g.setColour(theme.text);
        g.setFont(juce::FontOptions(21.f, juce::Font::bold));
        g.drawFittedText(theme.modelHeadline, nameplateBounds, juce::Justification::centred, 2);
    }
}
void PedalStompboxComponent::drawEnclosure(juce::Graphics &g) {
    const auto &v = node.info.visual;
    auto outline = v.outline;
    if (outline.empty())
        outline = {{{0, 0}}, {{1, 0}}, {{1, 1}}, {{0, 1}}};
    // Keep the face strictly top-down. A separate, rounded lower shell is visible
    // below it, with two shadow scales: soft cast shadow and tight floor contact.
    auto edge = topOutline;
    edge.applyTransform(faceTransform);
    // "cast": strict plan view of a die-cast box. No side wall is visible; the
    // shadow and the filleted lid rim follow the shared upper-left key light.
    const bool cast = v.render.edge == "cast";
    if (cast)
        pedal::hardware::drawCastShadow(g, edge, v.depthMm * meshScale * .25f);
    if (!v.sideJackLeftY.empty() || !v.sideJackRightY.empty()) {
        // Jacks leave the side walls half way down the shell, under the face edge.
        juce::Graphics::ScopedSaveState save(g);
        g.addTransform(juce::AffineTransform::translation(0, lowerWallPixels * .45f).followedBy(faceTransform));
        const float unitsPerMm = faceWidth / v.widthMm;
        const float out = sideJackProtrusionMm * unitsPerMm, tall = 13.f * unitsPerMm;
        const float jackShadow = cast ? v.depthMm * .125f * unitsPerMm : 0.f;
        for (float y : v.sideJackLeftY)
            pedal::hardware::drawSideJack(g, {-out, y * faceHeight - tall * .5f, out + 2.f, tall}, false,
                                          v.sideJackBrass, jackShadow);
        for (float y : v.sideJackRightY)
            pedal::hardware::drawSideJack(g, {faceWidth - 2.f, y * faceHeight - tall * .5f, out + 2.f, tall}, true,
                                          v.sideJackBrass, jackShadow);
    }
    auto lowerShell = edge;
    lowerShell.applyTransform(juce::AffineTransform::translation(0, lowerWallPixels));
    const auto faceBounds = edge.getBounds();
    if (!cast) {
        juce::DropShadow(c(0x96000000), 21, {3, 9}).drawForPath(g, lowerShell);
        juce::DropShadow(c(0xc0000000), 6, {0, 4}).drawForPath(g, lowerShell);
        g.setGradientFill(juce::ColourGradient(theme.bodyTop.darker(.06f), faceBounds.getCentreX(),
                                               faceBounds.getBottom() - 3.f, theme.bodyBottom.darker(.20f),
                                               faceBounds.getCentreX(), faceBounds.getBottom() + lowerWallPixels,
                                               false));
        g.fillPath(lowerShell);
        g.setColour(juce::Colours::black.withAlpha(.30f));
        g.strokePath(lowerShell, juce::PathStrokeType(1.2f));
        g.setColour(theme.bodyTop.brighter(.26f));
        g.fillPath(edge);
    }
    {
        juce::Graphics::ScopedSaveState save(g);
        g.addTransform(faceTransform);
        if (cast) {
            std::vector<juce::Point<float>> lid;
            for (const auto &pt : outline)
                lid.push_back({pt[0] * faceWidth, pt[1] * faceHeight});
            pedal::hardware::drawCastTop(g, lid, v.bevelMm * faceWidth / v.widthMm, theme.bodyTop,
                                         theme.bodyBottom, {0, 0, faceWidth, faceHeight});
            g.reduceClipRegion(topOutline);
        } else {
            g.reduceClipRegion(topOutline);
            g.setGradientFill(juce::ColourGradient(theme.bodyTop.brighter(.15f), 0, 0, theme.bodyBottom,
                                                   faceWidth, faceHeight, false));
            g.fillPath(topOutline);
            g.setColour(juce::Colours::white.withAlpha(v.render.authored ? .11f : .30f));
            const float bevel = v.render.authored ? std::clamp(v.bevelMm * faceWidth / v.widthMm, .6f, 3.f) : 5.f;
            g.strokePath(topOutline, juce::PathStrokeType(bevel));
            auto inner = topOutline;
            inner.applyTransform(
                juce::AffineTransform::scale(.982f, .988f).translated(faceWidth * .009f, faceHeight * .006f));
            g.setColour(theme.bodyBottom.withAlpha(.35f));
            g.strokePath(inner, juce::PathStrokeType(1.2f));
        }
        drawFinishOverlay(g, {0, 0, faceWidth, faceHeight});
        if (v.render.edge == "folded")
            pedal::hardware::drawFoldedRims(g, {0, 0, faceWidth, faceHeight}, theme.bodyTop,
                                            theme.bodyBottom);
        if (v.panelBreak > 0)
            pedal::hardware::drawPanelStep(g, {0, 0, faceWidth, faceHeight}, v.panelBreak, theme.bodyTop, cast);
        drawSilkArtwork(g, {0, 0, faceWidth, faceHeight}, nameplateBounds.toFloat());
        // A rounded paint roll catches light just above the front shell, while
        // the darker side wall remains below the artwork and all hardware.
        if (!cast) {
            const float rollHeight = 10.f / (meshScale * v.widthMm / faceWidth);
            g.setGradientFill(juce::ColourGradient(
                juce::Colours::white.withAlpha(0.f), 0, faceHeight - rollHeight,
                juce::Colours::white.withAlpha(v.render.authored ? .065f : .18f), 0, faceHeight, false));
            g.fillRect(0.f, faceHeight - rollHeight, faceWidth, rollHeight);
        }
        if (v.render.labels != "artwork")
            for (const auto &knob : knobs) {
                g.setColour(theme.text);
                g.setFont(juce::FontOptions(11.f, juce::Font::bold));
                g.drawFittedText(knob.label, knob.labelBounds, juce::Justification::centred, 1);
            }
    }
    g.setColour(dropHighlighted     ? pedal::ui::colour::target
                : selected          ? pedal::ui::colour::signal
                : v.render.authored ? c(0x12ffffff)
                                    : c(0x55ffffff));
    g.strokePath(edge, juce::PathStrokeType(dropHighlighted ? 3.5f : selected ? 2.f : 1.f));
}
void PedalStompboxComponent::drawFootswitchAndLed(juce::Graphics &g) {
    const auto params = processor.readSlotParameters(node.slotIndex);
    const bool on = params.enabled;
    const auto drawLed = [&](juce::Rectangle<float> r, juce::Colour col, bool lit) {
        const auto centre = r.getCentre();
        const float radius = std::min(r.getWidth(), r.getHeight()) * .5f;
        if (lit) {
            const float glow = std::max(8.f, radius * 2.4f);
            g.setGradientFill(juce::ColourGradient(col.withAlpha(.65f), centre.x, centre.y,
                                                   col.withAlpha(0.f), centre.x + glow,
                                                   centre.y + glow, true));
            g.fillEllipse(r.expanded(glow));
        }
        g.setColour(c(0xff777c80));
        g.fillEllipse(r);
        g.setColour(lit ? col : c(0xffb3b7b9));
        g.fillEllipse(r.reduced(std::max(1.f, radius * .4f)));
        g.setColour(juce::Colours::white.withAlpha(.75f));
        const float spec = std::max(1.2f, radius * .4f);
        g.fillEllipse(r.getX() + radius * .4f, r.getY() + radius * .4f, spec, spec);
    };
    if (node.info.visual.hasLed)
        drawLed(ledBounds.toFloat(), theme.ledColor, on);
    if (!node.info.visual.leds.empty()) {
        for (const auto &led : node.info.visual.leds) {
            bool lit = on;
            if (led.bind != "enabled") {
                const auto it = std::find_if(node.info.controls.begin(), node.info.controls.end(),
                                             [&](const auto &ctrl) { return ctrl.id == led.bind; });
                if (it != node.info.controls.end()) {
                    float norm = 0.f;
                    int choiceIdx = 0;
                    if (led.bind == "gain") norm = params.gain / 99.f;
                    else if (led.bind == "tone") norm = params.tone / 99.f;
                    else if (led.bind == "level") norm = std::clamp((params.levelDb - it->minValue) / std::max(1.e-5f, it->maxValue - it->minValue), 0.f, 1.f);
                    else if (led.bind == "aux1") norm = params.aux1 * 0.01f;
                    else if (led.bind == "aux2") norm = params.aux2 * 0.01f;
                    else if (led.bind == "mix") norm = params.mix * 0.01f;
                    else if (led.bind == "mode") { choiceIdx = params.mode; norm = params.mode > 0 ? 1.f : 0.f; }
                    else if (led.bind == "sw1") { choiceIdx = params.sw1; norm = params.sw1 > 0 ? 1.f : 0.f; }
                    else if (led.bind == "sw2") { choiceIdx = params.sw2; norm = params.sw2 > 0 ? 1.f : 0.f; }
                    else if (led.bind == "ir_type") { choiceIdx = params.irType; norm = params.irType > 0 ? 1.f : 0.f; }
                    else if (const int gi = pedal::genericControlIndex(led.bind); gi >= 0) {
                        norm = std::clamp(params.generic[static_cast<size_t>(gi)], 0.f, 1.f);
                        if (it->kind == pedal::ControlKind::Switch && it->choices.size() >= 2)
                            choiceIdx = juce::jlimit(0, static_cast<int>(it->choices.size()) - 1,
                                                     juce::roundToInt(norm * float(it->choices.size() - 1)));
                    }
                    lit = on && (led.choice.has_value() ? (choiceIdx == *led.choice) : (norm > 0.5f));
                } else {
                    lit = false;
                }
            }
            const float d = led.size > 0.f ? led.size * faceWidth : 10.f;
            const juce::Rectangle<float> r(led.position[0] * faceWidth - d * .5f,
                                           led.position[1] * faceHeight - d * .5f, d, d);
            drawLed(r, led.color != 0 ? c(led.color) : theme.ledColor, lit);
        }
    }
    if (!node.info.visual.hasStomp)
        return;
    const auto sw = stompHardwareBounds.toFloat();
    if (node.info.visual.render.authored && theme.stompStyle == 4) {
        pedal::hardware::drawPushButton(g, sw, on, node.info.visual.render.edge == "cast");
        return;
    }
    if (node.info.visual.render.authored && theme.stompStyle != 1) {
        pedal::hardware::drawMetalFootswitch(g, sw, theme.stompStyle == 3,
                                             node.info.visual.render.edge == "cast");
        return;
    }
    if (node.info.visual.render.authored && theme.stompStyle == 1) {
        pedal::hardware::drawRubberTreadle(g, sw, node.info.visual.render.edge == "cast");
        return;
    }
    juce::Path stompShadow;
    if (theme.stompStyle == 1)
        stompShadow.addRoundedRectangle(sw.expanded(0, 20), 8);
    else
        stompShadow.addEllipse(sw.getCentreX() - 21, sw.getCentreY() - 21, 42, 42);
    juce::DropShadow(c(0x99000000), 9, {2, 5}).drawForPath(g, stompShadow);
    juce::DropShadow(c(0xbb000000), 3, {0, 2}).drawForPath(g, stompShadow);
    if (theme.stompStyle == 1) {
        g.setGradientFill(juce::ColourGradient(c(0xff333632), sw.getX(), sw.getY(), c(0xff0b0d0c),
                                               sw.getRight(), sw.getBottom(), false));
        g.fillRoundedRectangle(sw.expanded(0, 20), 8);
        for (float y = sw.getY() - 12; y < sw.getBottom() + 10; y += 4) {
            g.setColour(c(0xff41453f));
            g.drawHorizontalLine(static_cast<int>(y), sw.getX() + 7, sw.getRight() - 7);
        }
        g.setColour(c(0xff797e70));
        g.setFont(juce::FontOptions(27.f, juce::Font::bold));
        g.drawText("BOSS", sw.toNearestInt(), juce::Justification::centred);
    } else {
        const auto centre = sw.getCentre();
        const float r = 20;
        juce::Path hex;
        for (int i = 0; i < 6; ++i) {
            const float a = juce::MathConstants<float>::twoPi * i / 6;
            auto p = centre + juce::Point<float>(std::cos(a) * r, std::sin(a) * r);
            if (i == 0)
                hex.startNewSubPath(p);
            else
                hex.lineTo(p);
        }
        hex.closeSubPath();
        g.setGradientFill(juce::ColourGradient(c(0xfff6f8f9), centre.x - r, centre.y - r,
                                               theme.stompStyle == 3 ? c(0xff8f7c54) : c(0xff65717c),
                                               centre.x + r, centre.y + r, false));
        g.fillPath(hex);
        g.setColour(c(0xff424b54));
        g.fillEllipse(centre.x - 13, centre.y - 13, 26, 26);
        g.setGradientFill(juce::ColourGradient(c(0xfff4f7fa), centre.x - 8, centre.y - 11, c(0xff8d9aa7),
                                               centre.x + 9, centre.y + 10, false));
        g.fillEllipse(centre.x - 10, centre.y - 12, 20, 20);
    }
}
void PedalStompboxComponent::paint(juce::Graphics &g) {
    drawEnclosure(g);
    juce::Graphics::ScopedSaveState save(g);
    g.addTransform(faceTransform);
    drawFootswitchAndLed(g);
    drawSurfaceArt(g, hardwareArtwork.get());
}
void PedalStompboxComponent::mouseDown(const juce::MouseEvent &e) {
    if (e.mods.isLeftButtonDown() && onSelect)
        onSelect(node.instanceID);
}
void PedalStompboxComponent::mouseDrag(const juce::MouseEvent &) {}
void PedalStompboxComponent::mouseUp(const juce::MouseEvent &) {}
