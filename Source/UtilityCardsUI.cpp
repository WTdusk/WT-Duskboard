#include "PluginEditor.h"
#include <algorithm>
#include <cmath>

namespace {
const juce::Colour utilityInk = pedal::ui::colour::ink, utilityMuted = pedal::ui::colour::muted;
const juce::Colour channelAColour = pedal::ui::colour::signal, channelBColour = pedal::ui::colour::brandBlue;
void utilityText(juce::Graphics &g, const juce::String &text, juce::Rectangle<int> area, float size,
                 juce::Colour colour, bool bold = false,
                 juce::Justification alignment = juce::Justification::centred) {
    g.setColour(colour);
    g.setFont(pedal::ui::text(size, bold));
    g.drawText(text, area, alignment, true);
}
juce::String panReadout(double pan) {
    if (std::abs(pan) < 0.005)
        return "CENTRE";
    return juce::String(static_cast<int>(std::round(std::abs(pan) * 100.0))) + (pan < 0.0 ? "% L" : "% R");
}
} // namespace

LibraryPedalCard::LibraryPedalCard(const pedal::PackInfo &pack, const juce::Image &thumb, juce::Colour accent,
                                   const juce::String &brandName, const juce::String &shortModel)
    : info(pack), thumbnail(thumb), accentColour(accent), brand(brandName), modelTitle(shortModel) {
    setTitle(juce::String::fromUTF8(pack.name.c_str()));
    setDescription(info.buildTypeLabel());
    setMouseCursor(juce::MouseCursor::PointingHandCursor);
    addAndMakeVisible(addBtn);
    addBtn.getProperties().set("ui", "ghost");
    addBtn.setTooltip("Add an independent instance to the pedalboard");
    addBtn.onClick = [this] {
        if (onAddClicked)
            onAddClicked();
    };
}
void LibraryPedalCard::resized() {
    addBtn.setBounds(77, getHeight() - 31, std::min(116, std::max(0, getWidth() - 86)), 22);
}
void LibraryPedalCard::paint(juce::Graphics &g) {
    const bool locked = bool(getProperties()["locked"]);
    const auto metadata = info.builtinTool >= 0  ? juce::String("Tool / canvas")
                          : info.effectTypes.empty() ? juce::String("Uncategorized")
                                                     : juce::String(info.effectTypes.front());
    pedal::ui::drawLibraryCard(g, getLocalBounds().toFloat(), thumbnail, accentColour, brand, modelTitle,
                               metadata, getDescription(), hovered, locked);
}
void LibraryPedalCard::mouseDown(const juce::MouseEvent &) {
    // Only the explicit button or double-click adds, so a double-click adds just once.
}
void LibraryPedalCard::mouseDoubleClick(const juce::MouseEvent &event) {
    if (event.mods.isLeftButtonDown() && onAddClicked)
        onAddClicked();
}
void LibraryPedalCard::mouseEnter(const juce::MouseEvent &) {
    hovered = true;
    repaint();
}
void LibraryPedalCard::mouseExit(const juce::MouseEvent &) {
    hovered = false;
    repaint();
}

EmptyAddSlotCard::EmptyAddSlotCard() {
    setMouseCursor(juce::MouseCursor::PointingHandCursor);
}
void EmptyAddSlotCard::setSlotSummary(int usedSlots, int maxSlots) {
    currentMax = std::max(0, maxSlots);
    currentUsed = std::clamp(usedSlots, 0, currentMax);
    setEnabled(currentUsed < currentMax);
    repaint();
}
void EmptyAddSlotCard::paint(juce::Graphics &g) {
    pedal::ui::drawAddSlot(g, getLocalBounds().toFloat(), hovered, isEnabled(), currentUsed, currentMax);
}
void EmptyAddSlotCard::mouseDown(const juce::MouseEvent &event) {
    if (isEnabled() && event.mods.isLeftButtonDown() && onClicked)
        onClicked(this);
}
void EmptyAddSlotCard::mouseEnter(const juce::MouseEvent &) {
    hovered = true;
    repaint();
}
void EmptyAddSlotCard::mouseExit(const juce::MouseEvent &) {
    hovered = false;
    repaint();
}

ParallelMixerCard::ParallelMixerCard(PedalProcessor &proc) : processor(proc) {
    for (auto *knob : {&gainAKnob, &panAKnob, &gainBKnob, &panBKnob, &dryBlendKnob}) {
        addAndMakeVisible(knob);
        knob->setSliderStyle(juce::Slider::RotaryHorizontalVerticalDrag);
        knob->setScrollWheelEnabled(true);
        knob->setTextBoxStyle(juce::Slider::NoTextBox, false, 0, 0);
        knob->setPopupDisplayEnabled(true, true, this);
        knob->setDoubleClickReturnValue(true, 0.0);
        knob->onValueChange = [this] { repaint(); };
    }
    gainAKnob.setTextValueSuffix(" dB");
    gainBKnob.setTextValueSuffix(" dB");
    dryBlendKnob.setTextValueSuffix(" %");
    gainAKnob.setTooltip("Branch A gain; double-click resets to 0 dB");
    gainBKnob.setTooltip("Branch B gain; double-click resets to 0 dB");
    panAKnob.setTooltip("Branch A stereo position; double-click centres");
    panBKnob.setTooltip("Branch B stereo position; double-click centres");
    dryBlendKnob.setTooltip("Blend in the dry signal from the split point");
    for (auto *button : {&phaseABtn, &muteABtn, &phaseBBtn, &muteBBtn}) {
        addAndMakeVisible(button);
        button->setColour(juce::ToggleButton::textColourId, utilityInk);
        button->setColour(juce::ToggleButton::tickColourId,
                          (button == &phaseABtn || button == &muteABtn) ? channelAColour : channelBColour);
        button->onClick = [this] { repaint(); };
    }
    phaseABtn.setTooltip("Invert branch A polarity");
    phaseBBtn.setTooltip("Invert branch B polarity");
    muteABtn.setTooltip("Mute branch A");
    muteBBtn.setTooltip("Mute branch B");
    using SliderAttachment = juce::AudioProcessorValueTreeState::SliderAttachment;
    using ButtonAttachment = juce::AudioProcessorValueTreeState::ButtonAttachment;
    gainAAtt = std::make_unique<SliderAttachment>(processor.parameters, "mix_a_gain", gainAKnob);
    panAAtt = std::make_unique<SliderAttachment>(processor.parameters, "mix_a_pan", panAKnob);
    gainBAtt = std::make_unique<SliderAttachment>(processor.parameters, "mix_b_gain", gainBKnob);
    panBAtt = std::make_unique<SliderAttachment>(processor.parameters, "mix_b_pan", panBKnob);
    dryAtt = std::make_unique<SliderAttachment>(processor.parameters, "mix_dry_blend", dryBlendKnob);
    phaseAAtt = std::make_unique<ButtonAttachment>(processor.parameters, "mix_a_phase", phaseABtn);
    muteAAtt = std::make_unique<ButtonAttachment>(processor.parameters, "mix_a_mute", muteABtn);
    phaseBAtt = std::make_unique<ButtonAttachment>(processor.parameters, "mix_b_phase", phaseBBtn);
    muteBAtt = std::make_unique<ButtonAttachment>(processor.parameters, "mix_b_mute", muteBBtn);
}
ParallelMixerCard::~ParallelMixerCard() = default;
void ParallelMixerCard::resized() {
    const int extra = std::max(0, getHeight() - 510);
    const int channelATop = 70, channelBTop = 205 + extra / 3, dryTop = 340 + 2 * extra / 3;
    const int leftCentre = getWidth() / 2 - 45, rightCentre = getWidth() / 2 + 45;
    auto layoutChannel = [&](int top, juce::Slider &gain, juce::Slider &pan, juce::ToggleButton &phase,
                             juce::ToggleButton &mute) {
        gain.setBounds(leftCentre - 32, top + 22, 64, 64);
        pan.setBounds(rightCentre - 32, top + 22, 64, 64);
        phase.setBounds(getWidth() / 2 - 89, top + 106, 91, 24);
        mute.setBounds(getWidth() / 2 + 7, top + 106, 80, 24);
    };
    layoutChannel(channelATop, gainAKnob, panAKnob, phaseABtn, muteABtn);
    layoutChannel(channelBTop, gainBKnob, panBKnob, phaseBBtn, muteBBtn);
    dryBlendKnob.setBounds(getWidth() / 2 - 33, dryTop + 23, 66, 66);
}
void ParallelMixerCard::paint(juce::Graphics &g) {
    using namespace pedal::ui::colour;
    const auto body = getLocalBounds().toFloat().reduced(9.f, 7.f);
    pedal::ui::drawModuleChassis(g, body);
    g.setColour(ink);
    g.setFont(pedal::ui::display(16.f));
    g.drawText("Parallel Mixer", juce::Rectangle<int>(18, 20, getWidth() - 36, 20), juce::Justification::centred);
    pedal::ui::drawCaps(g, "split  /  A + B  /  sum", {18, 42, getWidth() - 36, 14}, muted, 8.f,
                        juce::Justification::centred);
    auto drawChannel = [&](juce::Slider &gain, juce::Slider &pan, const juce::String &title,
                           juce::Colour accent) {
        const int top = gain.getY() - 22;
        pedal::ui::drawChannelStrip(g, {18.f, static_cast<float>(top - 3), getWidth() - 36.f, 134.f}, title, accent);
        pedal::ui::drawCaps(g, "Gain", {gain.getX(), gain.getY() - 1, gain.getWidth(), 13}, muted, 8.f,
                            juce::Justification::centred);
        pedal::ui::drawCaps(g, "Pan", {pan.getX(), pan.getY() - 1, pan.getWidth(), 13}, muted, 8.f,
                            juce::Justification::centred);
        g.setColour(inkSoft);
        g.setFont(pedal::ui::numeric(11.f));
        g.drawText(juce::String(gain.getValue(), 1) + " dB",
                   juce::Rectangle<int>(gain.getX() - 5, gain.getBottom() + 1, gain.getWidth() + 10, 16),
                   juce::Justification::centred);
        g.drawText(panReadout(pan.getValue()),
                   juce::Rectangle<int>(pan.getX() - 5, pan.getBottom() + 1, pan.getWidth() + 10, 16),
                   juce::Justification::centred);
    };
    drawChannel(gainAKnob, panAKnob, "Channel A", channelAColour);
    drawChannel(gainBKnob, panBKnob, "Channel B", channelBColour);
    pedal::ui::drawCaps(g, "Dry blend", {20, dryBlendKnob.getY() - 21, getWidth() - 40, 18}, brandBlue, 9.f,
                        juce::Justification::centred);
    g.setColour(inkSoft);
    g.setFont(pedal::ui::numeric(11.5f));
    g.drawText(juce::String(dryBlendKnob.getValue(), 0) + " %",
               juce::Rectangle<int>(20, dryBlendKnob.getBottom() + 1, getWidth() - 40, 18), juce::Justification::centred);
    g.setColour(muted);
    g.setFont(pedal::ui::text(9.5f));
    g.drawText("Post-merge pedals sum to mono", juce::Rectangle<int>(17, getHeight() - 47, getWidth() - 34, 16),
               juce::Justification::centred);
    const bool split = processor.isSplitEnabled();
    pedal::ui::drawStatusDot(g, {getWidth() * .5f - 62.f, getHeight() - 23.f}, split ? signal : faint);
    pedal::ui::drawCaps(g, split ? "A / B routing active" : "Serial routing", {getWidth() / 2 - 52, getHeight() - 30, 120, 14},
                        split ? signal : muted, 8.5f);
}
void ParallelMixerCard::refreshLiveState() {
    repaint();
}

PedalOptionsMenu::PedalOptionsMenu() {
    setComponentID("pedal-options");
    setTitle("Pedal options");
    setWantsKeyboardFocus(true);
}
void PedalOptionsMenu::setState(bool bypassed, bool full, bool supportsQuality) {
    hasQuality = supportsQuality;
    if (!hasQuality)
        qualityOpen = false;
    bypass = bypassed;
    fullQuality = full;
    repaint();
}
bool PedalOptionsMenu::hitTest(int x, int y) {
    return juce::Rectangle<int>(4, 4, 160, hasQuality ? 128 : 96).contains(x, y) ||
           (qualityOpen && juce::Rectangle<int>(168, 68, 156, 64).contains(x, y));
}
void PedalOptionsMenu::paint(juce::Graphics &g) {
    // Geometry (rows of 32 px, submenu at x 168) is shared with hit testing below.
    pedal::ui::drawMenuPanel(g, {4, 4, 160, hasQuality ? 128 : 96});
    const juce::String labels[]{"Bypass", "Delete", hasQuality ? "Quality" : "Initialize", "Initialize"};
    for (int row = 0; row < (hasQuality ? 4 : 3); ++row) {
        const auto r = juce::Rectangle<int>(5, 5 + row * 32, 158, 30);
        const bool submenu = hasQuality && row == 2;
        pedal::ui::drawMenuRow(g, r, labels[row], hovered == row || (submenu && qualityOpen), row == 0 && bypass,
                               submenu, row == 1);
        if (row == 0 || (hasQuality && row == 1)) {
            g.setColour(pedal::ui::colour::line);
            g.drawHorizontalLine(r.getBottom() + 1, r.getX() + 10.f, r.getRight() - 10.f);
        }
    }
    if (qualityOpen) {
        pedal::ui::drawMenuPanel(g, {168, 68, 156, 64});
        for (int row = 0; row < 2; ++row)
            pedal::ui::drawMenuRow(g, {169, 69 + row * 32, 154, 30}, row == 0 ? "Lite" : "Full", hovered == row + 4,
                                   (row == 1) == fullQuality, false);
    }
}
void PedalOptionsMenu::mouseMove(const juce::MouseEvent &e) {
    const auto p = e.getPosition();
    hovered = -1;
    if (juce::Rectangle<int>(4, 4, 160, hasQuality ? 128 : 96).contains(p)) {
        hovered = (p.y - 4) / 32;
        qualityOpen = hasQuality && hovered == 2;
    } else if (qualityOpen && juce::Rectangle<int>(168, 68, 156, 64).contains(p))
        hovered = 4 + (p.y - 68) / 32;
    repaint();
}
void PedalOptionsMenu::mouseDown(const juce::MouseEvent &e) {
    if (!e.mods.isLeftButtonDown())
        return;
    const auto p = e.getPosition();
    if (juce::Rectangle<int>(4, 4, 160, hasQuality ? 128 : 96).contains(p)) {
        const int row = (p.y - 4) / 32;
        if (hasQuality && row == 2) {
            qualityOpen = true;
            repaint();
            return;
        }
        if (onAction)
            onAction(row >= 2 ? 5 : row + 1);
    } else if (qualityOpen && juce::Rectangle<int>(168, 68, 156, 64).contains(p)) {
        if (onAction)
            onAction(3 + (p.y - 68) / 32);
    }
}

void PedalOptionsMenu::visibilityChanged() {
    if (!isVisible()) {
        qualityOpen = false;
        hovered = -1;
    }
}
bool PedalOptionsMenu::keyPressed(const juce::KeyPress &key) {
    if (key == juce::KeyPress::escapeKey) {
        setVisible(false);
        return true;
    }
    return false;
}
