#pragma once
#include <juce_gui_basics/juce_gui_basics.h>

// Shell colours, typography and painters. Physical pedal controls use their Pack renderers.
namespace pedal::ui {

namespace colour {
inline const juce::Colour windowTop{0xff1b2546}, windowBottom{0xff11182b};
inline const juce::Colour header{0xff141e36};
inline const juce::Colour panel{0xff19243d}, panelRaised{0xff23314f}, panelHover{0xff2c3d60};
inline const juce::Colour inset{0xff10182c}, canvas{0xff111c34}, grid{0xff203150};
inline const juce::Colour line{0xff303f60}, lineStrong{0xff4a5e86};
inline const juce::Colour ink{0xfff4f7ff}, inkSoft{0xffc9d5ed}, muted{0xffa7b9d8}, faint{0xff7d91b6};
inline const juce::Colour brandBlue{0xff93b5ff}, brandBright{0xffc6d8ff}, brandDeep{0xff36578f};
inline const juce::Colour actionFill{0xffc7dda4}, actionHover{0xffd8eab9}, actionPressed{0xffa9c287},
    actionSelected{0xffe1efc4}, actionOutline{0xffdeedbf}, actionDisabled{0xff4a5545};
inline const juce::Colour actionInk{0xff222d19}, actionDangerInk{0xff591f2a}, actionDisabledInk{0xffc9d0c0};
inline const juce::Colour onBrand{0xff111d35};
inline const juce::Colour signal{0xff69e0c3}, signalDeep{0xff266456};
inline const juce::Colour pedalLabel{0xff345cca}, endpointLabel{0xff1a654f}, utilityLabel{0xff6846a7};
inline const juce::Colour librarySurface{0xff345f69}, libraryEdge{0xff85b7b6}, libraryDivider{0xff6b939b};
inline const juce::Colour libraryGroup{0xff25464f}, libraryFolder{0xff365963}, libraryField{0xff203c46};
inline const juce::Colour libraryCard{0xffd8d2ed}, libraryCardHover{0xffe6dff6}, libraryCardLocked{0xffa5a7bb},
    libraryCardEdge{0xffaca3ca}, libraryCardInset{0xff342c46}, libraryCardChip{0xffc8bfdf},
    libraryCardInk{0xff262039}, libraryCardMuted{0xff48405e};
inline const juce::Colour pedalMenu{0xffdceee7}, pedalMenuOutline{0xff79a79b}, pedalMenuHover{0xffb8dbcf},
    pedalMenuInk{0xff193c35}, pedalMenuAccent{0xff256759}, pedalMenuDanger{0xff842b42};
inline const juce::Colour target{0xffffc861};
inline const juce::Colour danger{0xffff8598};
} // namespace colour

// Type. Faces are resolved once against the installed fonts with sensible fallbacks
// (Windows: Segoe UI / Bahnschrift).
juce::FontOptions display(float size);
juce::FontOptions text(float size, bool strong = false); // UI body
juce::FontOptions caps(float size);                     // tracked uppercase labels
juce::FontOptions numeric(float size, bool strong = false); // readouts and counters

// Shared painters ------------------------------------------------------------------------------
void fillWindow(juce::Graphics &, juce::Rectangle<int> area);
void drawHeader(juce::Graphics &, juce::Rectangle<int> area);
void drawPanel(juce::Graphics &, juce::Rectangle<float> r, float radius = 10.f,
               juce::Colour fill = colour::panel, juce::Colour outline = colour::line);
void drawCapsule(juce::Graphics &, juce::Rectangle<float> r);
void drawInsetField(juce::Graphics &, juce::Rectangle<float> r, bool focused = false);
void drawDivider(juce::Graphics &, float x, float top, float bottom);
void drawCaps(juce::Graphics &, const juce::String &, juce::Rectangle<int>, juce::Colour = colour::muted,
              float size = 9.5f, juce::Justification = juce::Justification::centredLeft);
void drawLogo(juce::Graphics &, juce::Rectangle<float> area, const juce::String &version);
void drawStageShadow(juce::Graphics &, juce::Rectangle<float> stage);
void drawStageFrame(juce::Graphics &, juce::Rectangle<float> stage, juce::Rectangle<int> windowArea);
void drawCanvasGrid(juce::Graphics &, juce::Rectangle<float> area, juce::Point<float> origin, float spacing);
void drawSearchGlyph(juce::Graphics &, juce::Point<float> centre, juce::Colour);
void drawChevron(juce::Graphics &, juce::Rectangle<float> r, bool open, juce::Colour);
void drawLock(juce::Graphics &, juce::Rectangle<float> r, juce::Colour);
void drawPlus(juce::Graphics &, juce::Point<float> centre, float size, float thickness, juce::Colour);
void drawCheck(juce::Graphics &, juce::Point<float> start, juce::Colour);
void drawStatusDot(juce::Graphics &, juce::Point<float> centre, juce::Colour);
void drawMeter(juce::Graphics &, juce::Rectangle<int> area, const juce::String &label, float peakGain);
void drawStat(juce::Graphics &, juce::Rectangle<int> area, const juce::String &label, const juce::String &value);
void drawWire(juce::Graphics &, juce::Point<float> from, juce::Point<float> to, bool live = true);

enum class PillKind { Endpoint, Utility, Pedal };
struct PillState {
    bool selected = false, target = false, bypassed = false;
};
void drawRoutePill(juce::Graphics &, juce::Rectangle<float>, const juce::String &title,
                   const juce::String &detail, PillKind, juce::Colour accent, PillState);
void drawDragBadge(juce::Graphics &, juce::Rectangle<float>, const juce::String &text, juce::Colour edge);

void drawLibraryCard(juce::Graphics &, juce::Rectangle<float> bounds, const juce::Image &thumbnail,
                     juce::Colour accent, const juce::String &brand, const juce::String &title,
                     const juce::String &meta, const juce::String &buildType, bool hovered, bool locked);
void drawAddSlot(juce::Graphics &, juce::Rectangle<float> bounds, bool hovered, bool enabled, int used,
                 int maximum);

// Compact in-editor context menu panel (geometry is owned by PedalOptionsMenu).
void drawMenuPanel(juce::Graphics &, juce::Rectangle<int>);
void drawMenuRow(juce::Graphics &, juce::Rectangle<int>, const juce::String &label, bool hovered, bool checked,
                 bool submenu, bool danger = false);

void drawCanvasNode(juce::Graphics &, juce::Rectangle<float>, const juce::String &title, PillKind, PillState, float zoom);
void drawPort(juce::Graphics &, juce::Point<float> centre, bool output, const juce::String &label);

// Utility module chassis (parallel mixer) on the wooden board.
void drawModuleChassis(juce::Graphics &, juce::Rectangle<float> body);
void drawChannelStrip(juce::Graphics &, juce::Rectangle<float> r, const juce::String &title, juce::Colour accent);

} // namespace pedal::ui

// Shared LookAndFeel. Hardware widgets (property "physicalHardware") keep the pack renderers; every
// other widget gets the shell style. Optional TextButton property "ui":
//   "flat"    borderless button that lives inside a drawCapsule() group
//   "primary" filled call to action
//   "ghost"   filled secondary action with an outline
//   "folder"  Library disclosure row; also reads "open", "title", "count", "locked"
class PedalLook : public juce::LookAndFeel_V4 {
  public:
    PedalLook();
    juce::Button *createDocumentWindowButton(int) override;
    void drawDocumentWindowTitleBar(juce::DocumentWindow &, juce::Graphics &, int, int, int, int,
                                    const juce::Image *, bool) override;
    void drawResizableWindowBorder(juce::Graphics &, int, int, const juce::BorderSize<int> &,
                                   juce::ResizableWindow &) override;
    void drawCornerResizer(juce::Graphics &, int, int, bool, bool) override;
    void drawLevelMeter(juce::Graphics &, int, int, float) override;
    void drawRotarySlider(juce::Graphics &, int, int, int, int, float, float, float, juce::Slider &) override;
    void drawLinearSlider(juce::Graphics &, int, int, int, int, float, float, float, juce::Slider::SliderStyle,
                          juce::Slider &) override;
    void drawComboBox(juce::Graphics &, int, int, bool, int, int, int, int, juce::ComboBox &) override;
    juce::Font getComboBoxFont(juce::ComboBox &) override;
    void positionComboBoxText(juce::ComboBox &, juce::Label &) override;
    juce::PopupMenu::Options getOptionsForComboBoxPopupMenu(juce::ComboBox &, juce::Label &) override;
    void drawButtonBackground(juce::Graphics &, juce::Button &, const juce::Colour &, bool, bool) override;
    void drawButtonText(juce::Graphics &, juce::TextButton &, bool, bool) override;
    juce::Font getTextButtonFont(juce::TextButton &, int buttonHeight) override;
    void drawToggleButton(juce::Graphics &, juce::ToggleButton &, bool, bool) override;
    void fillTextEditorBackground(juce::Graphics &, int, int, juce::TextEditor &) override;
    void drawTextEditorOutline(juce::Graphics &, int, int, juce::TextEditor &) override;
    void drawScrollbar(juce::Graphics &, juce::ScrollBar &, int, int, int, int, bool, int, int, bool,
                       bool) override;
    int getDefaultScrollbarWidth() override {
        return 8;
    }
    void drawPopupMenuBackground(juce::Graphics &, int, int) override;
    int getPopupMenuBorderSize() override { return 7; }
    juce::Font getPopupMenuFont() override;
    void drawBubble(juce::Graphics &, juce::BubbleComponent &, const juce::Point<float> &,
                    const juce::Rectangle<float> &) override;
    juce::Font getSliderPopupFont(juce::Slider &) override;
    juce::Font getLabelFont(juce::Label &) override;
    void drawTooltip(juce::Graphics &, const juce::String &, int, int) override;
};
