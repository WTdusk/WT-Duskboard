#pragma once
#include "PluginProcessor.h"
#include "SettingsPanel.h"
#include "UITheme.h"
#include <set>


// Left-sidebar visual Pedal Library Card with thumbnail, color swatch, brand badge, and one-click [+ Add] /
// [Swap]
class LibraryPedalCard : public juce::Component {
  public:
    LibraryPedalCard(const pedal::PackInfo &pack, const juce::Image &thumb, juce::Colour accent,
                     const juce::String &brandName, const juce::String &shortModel);
    void paint(juce::Graphics &) override;
    void resized() override;
    void mouseDown(const juce::MouseEvent &) override;
    void mouseDoubleClick(const juce::MouseEvent &) override;
    void mouseEnter(const juce::MouseEvent &) override;
    void mouseExit(const juce::MouseEvent &) override;
    int preferredHeight() const { return info.builtinTool >= 0 ? 100 : 118; }

    void setLocked(bool value) {
        getProperties().set("locked", value);
        setEnabled(!value);
        addBtn.setButtonText(value ? "Locked" : "+ Add");
    }
    std::function<void()> onAddClicked;

  private:
    pedal::PackInfo info;
    juce::Image thumbnail;
    juce::Colour accentColour;
    juce::String brand;
    juce::String modelTitle;
    bool hovered = false;
    juce::TextButton addBtn{"+ Add"};
};

// Ordinary wheels retain parameter editing; Ctrl+wheel is forwarded to the board.
class PedalParameterSlider : public juce::Slider {
  public:
    using juce::Slider::Slider;
    void mouseWheelMove(const juce::MouseEvent &event, const juce::MouseWheelDetails &wheel) override {
        if (event.mods.isCtrlDown() || event.mods.isCommandDown())
            juce::Component::mouseWheelMove(event, wheel);
        else
            juce::Slider::mouseWheelMove(event, wheel);
    }
};
class PedalParameterComboBox : public juce::ComboBox {
  public:
    std::function<void(bool)> onMomentaryChange;
    void mouseDown(const juce::MouseEvent &event) override {
        const auto style = getProperties()["physicalSwitchStyle"].toString();
        const bool momentary = static_cast<bool>(getProperties().getWithDefault("momentary", false));
        if (momentary && (style == "slide" || style == "toggle" || style == "footswitch" ||
                          style == "footswitch_brass" || style == "button")) {
            if (event.mods.isLeftButtonDown() && getNumItems() >= 2) {
                grabKeyboardFocus();
                momentaryHeld = true;
                if (onMomentaryChange)
                    onMomentaryChange(true);
                else
                    setSelectedItemIndex(1, juce::sendNotificationSync);
            }
            return;
        }
        if (style == "toggle3") {
            if (event.mods.isLeftButtonDown() && getHeight() > 0) {
                grabKeyboardFocus();
                const int index = (event.y >= getHeight() / 3) + (event.y >= 2 * getHeight() / 3);
                setSelectedItemIndex(index, juce::sendNotificationSync);
            }
        } else if (style == "slide" || style == "toggle") {
            if (event.mods.isLeftButtonDown())
                setSelectedItemIndex(getSelectedItemIndex() == 0 ? 1 : 0, juce::sendNotificationSync);
        } else if (style == "footswitch" || style == "footswitch_brass" || style == "button") {
            if (event.mods.isLeftButtonDown() && getNumItems() > 0) {
                grabKeyboardFocus();
                setSelectedItemIndex((getSelectedItemIndex() + 1) % getNumItems(), juce::sendNotificationSync);
            }
        } else
            juce::ComboBox::mouseDown(event);
    }
    void mouseUp(const juce::MouseEvent &event) override {
        if (momentaryHeld) {
            momentaryHeld = false;
            if (onMomentaryChange)
                onMomentaryChange(false);
            else
                setSelectedItemIndex(0, juce::sendNotificationSync);
            return;
        }
        juce::ComboBox::mouseUp(event);
    }
    void mouseWheelMove(const juce::MouseEvent &event, const juce::MouseWheelDetails &wheel) override {
        if (event.mods.isCtrlDown() || event.mods.isCommandDown())
            juce::Component::mouseWheelMove(event, wheel);
        else if (!static_cast<bool>(getProperties().getWithDefault("momentary", false)))
            juce::ComboBox::mouseWheelMove(event, wheel);
    }

  private:
    bool momentaryHeld = false;
};
class PedalParameterToggleButton : public juce::ToggleButton {
  public:
    using juce::ToggleButton::ToggleButton;
    std::function<void(bool)> onMomentaryChange;
    void mouseDown(const juce::MouseEvent &event) override {
        if (static_cast<bool>(getProperties().getWithDefault("momentary", false))) {
            if (event.mods.isLeftButtonDown()) {
                grabKeyboardFocus();
                momentaryHeld = true;
                if (onMomentaryChange)
                    onMomentaryChange(true);
            }
            return;
        }
        juce::ToggleButton::mouseDown(event);
    }
    void mouseUp(const juce::MouseEvent &event) override {
        if (momentaryHeld) {
            momentaryHeld = false;
            if (onMomentaryChange)
                onMomentaryChange(false);
            return;
        }
        juce::ToggleButton::mouseUp(event);
    }
    void mouseWheelMove(const juce::MouseEvent &event, const juce::MouseWheelDetails &wheel) override {
        if (event.mods.isCtrlDown() || event.mods.isCommandDown())
            juce::Component::mouseWheelMove(event, wheel);
        else
            juce::ToggleButton::mouseWheelMove(event, wheel);
    }

  private:
    bool momentaryHeld = false;
};
// Plain wheel scrolls empty board space; Ctrl+wheel zooms around the pointer.
class PedalBoardViewport : public juce::Viewport {
  public:
    std::function<void(const juce::MouseEvent &, const juce::MouseWheelDetails &)> onZoomWheel;
    void mouseWheelMove(const juce::MouseEvent &event, const juce::MouseWheelDetails &wheel) override {
        if (event.mods.isCtrlDown() || event.mods.isCommandDown()) {
            if (onZoomWheel)
                onZoomWheel(event, wheel);
        } else
            juce::Viewport::mouseWheelMove(event, wheel);
    }
};

// Dashed "+ Add Pedal" slot card directly on the pedalboard stage
class EmptyAddSlotCard : public juce::Component {
  public:
    EmptyAddSlotCard();
    void paint(juce::Graphics &) override;
    void mouseDown(const juce::MouseEvent &) override;
    void mouseEnter(const juce::MouseEvent &) override;
    void mouseExit(const juce::MouseEvent &) override;

    void setSlotSummary(int usedSlots, int maxSlots);
    std::function<void(juce::Component *)> onClicked;

  private:
    int currentUsed = 0;
    int currentMax = 8;
    bool hovered = false;
};

// Dedicated skeuomorphic Parallel Splitter / Stereo Mixer utility module on the pedalboard!
class ParallelMixerCard : public juce::Component {
  public:
    explicit ParallelMixerCard(PedalProcessor &proc);
    ~ParallelMixerCard() override;

    void paint(juce::Graphics &) override;
    void resized() override;
    void refreshLiveState();

  private:
    PedalProcessor &processor;
    PedalParameterSlider gainAKnob, panAKnob, gainBKnob, panBKnob, dryBlendKnob;
    juce::ToggleButton phaseABtn{"INV PHASE"}, muteABtn{"MUTE"}, phaseBBtn{"INV PHASE"}, muteBBtn{"MUTE"};

    std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> gainAAtt, panAAtt, gainBAtt,
        panBAtt, dryAtt;
    std::unique_ptr<juce::AudioProcessorValueTreeState::ButtonAttachment> phaseAAtt, muteAAtt, phaseBAtt,
        muteBAtt;
};

// Compact in-editor context menu. Quality is the only submenu.
class PedalOptionsMenu : public juce::Component {
  public:
    PedalOptionsMenu();
    void paint(juce::Graphics &) override;
    void visibilityChanged() override;
    bool keyPressed(const juce::KeyPress &) override;
    void mouseMove(const juce::MouseEvent &) override;
    void mouseDown(const juce::MouseEvent &) override;
    bool hitTest(int x, int y) override;
    void setState(bool bypassed, bool full, bool supportsQuality);
    std::function<void(int)> onAction;

  private:
    bool bypass = false, fullQuality = false, qualityOpen = false, hasQuality = false;
    int hovered = -1;
};

// Skeuomorphic 3D-modeled pedal enclosure component:
// Distinctive brand nameplate, model-specific knob caps & stomp hardware, in-place model switcher & branch
// routing!
class PedalStompboxComponent : public juce::Component {
  public:
    struct Theme {
        juce::Colour bodyTop, bodyBottom, nameplateBg, trim, text, knobCap, knobSkirt, pointerColor, ledColor;
        juce::String brandLine, modelHeadline, subtitleLine;
        int knobStyle = 0;   // 0: Fluted pointer, 1: BOSS skirted gold-cap, 2: Frosted scalloped acrylic, 3:
                             // Smooth conical + 8 dots
        int stompStyle = 0;  // 0: 3PDT chrome hex stomp, 1: BOSS ribbed rubber treadle + Waza badge, 2: Dual
                             // 3PDT white-washer, 3: Aged brass hex 3PDT
        int finishStyle = 0; // 0: Matte powder, 1: Crinkle black, 2: Sparkle silver, 3: Bead-blasted
                             // aluminum, 4: Illustrated cream-border
        int iconType =
            0; // 0: Generic, 1: BD-2w Waza, 2: Animals Push&Pull, 3: JHS UFO, 4: ProCo RAT, 5: Wampler TCD
    };

    PedalStompboxComponent(PedalProcessor &proc, const PedalProcessor::NodeSnapshot &snap,
                           const std::vector<pedal::PackInfo> &libraryPacks, int orderIdx, int totalCount);
    ~PedalStompboxComponent() override;

    void paint(juce::Graphics &) override;
    void resized() override;
    void mouseDown(const juce::MouseEvent &) override;
    void mouseDrag(const juce::MouseEvent &) override;
    void mouseUp(const juce::MouseEvent &) override;

    const juce::String &instanceID() const {
        return node.instanceID;
    }
    int slotIndex() const {
        return node.slotIndex;
    }
    pedal::BranchAssignment branch() const {
        return node.branch;
    }

    std::function<void(const juce::String &)> onSelect;
    std::function<void(const juce::String &, int deltaOrder)> onReorderStep;
    std::function<void(const juce::String &, int screenX)> onDragReorderFinish;
    std::function<void(const juce::String &)> onDuplicate;
    std::function<void(const juce::String &)> onRemove;
    std::function<void(const juce::String &, const pedal::PackInfo &)> onReplaceModel;

    void setSelected(bool sel);
    void setDropHighlight(bool value) {
        dropHighlighted = value;
        repaint();
    }
    float aspectRatio() const {
        return node.info.visual.widthMm / node.info.visual.heightMm;
    }
    void refreshLiveState();

    static Theme themeForPack(const std::string &packID, const std::string &fallbackName = {});
    static Theme themeForPack(const pedal::PackInfo &pack);

  private:
    struct BoundKnob {
        juce::String role;
        juce::String label;
        std::unique_ptr<juce::Slider> slider;
        std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> attachment;
        std::unique_ptr<juce::ParameterAttachment> choiceAttachment;
        std::vector<std::unique_ptr<juce::Button>> choiceLabels;
        std::vector<float> captureDetents01;
        juce::Rectangle<int> labelBounds;
    };

    struct BoundSwitch {
        juce::String role;
        juce::String label;
        std::unique_ptr<juce::ComboBox> box;
        std::unique_ptr<juce::ParameterAttachment> choiceAttachment;
        std::unique_ptr<juce::ToggleButton> toggle;
        std::unique_ptr<juce::AudioProcessorValueTreeState::ButtonAttachment> buttonAttachment;
        juce::Rectangle<int> labelBounds;
    };

    PedalProcessor &processor;
    PedalProcessor::NodeSnapshot node;
    std::vector<pedal::PackInfo> availablePacks;
    int chainOrder = 0;
    int chainTotal = 1;
    bool selected = false;
    bool draggingHeader = false;
    juce::Point<int> dragStartScreen{};
    Theme theme;

    std::vector<BoundKnob> knobs;
    std::vector<BoundSwitch> switches;
    std::unique_ptr<juce::Component> loaderDisplay;

    juce::Component hardwareFace;
    juce::AffineTransform faceTransform;
    std::unique_ptr<juce::Drawable> artwork, hardwareArtwork;
    juce::Image finishTexture, paintRelief, inkWear; // the latter two: "cast" lids only
    juce::Path topOutline;
    bool dropHighlighted = false;
    float faceWidth = 300, faceHeight = 500;
    float meshScale = 1.f;
    float lowerWallPixels = 12.f;
    juce::Point<float> meshOrigin;
    juce::ToggleButton footswitch{""};
    std::unique_ptr<juce::AudioProcessorValueTreeState::ButtonAttachment> footswitchAttachment;
    juce::Rectangle<int> dragHandleBounds;
    juce::Rectangle<int> nameplateBounds;
    juce::Rectangle<int> ledBounds;
    juce::Rectangle<int> stompHardwareBounds;

    void drawSurfaceArt(juce::Graphics &, juce::Drawable *);
    void buildControls();
    void drawEnclosure(juce::Graphics &g);
    void drawFinishOverlay(juce::Graphics &g, juce::Rectangle<float> body);
    void drawSilkArtwork(juce::Graphics &g, juce::Rectangle<float> body, juce::Rectangle<float> artZone);
    void drawFootswitchAndLed(juce::Graphics &g);
};

class RoutingCanvas;

class PedalEditor : public juce::AudioProcessorEditor, private juce::Timer {
  public:
    explicit PedalEditor(PedalProcessor &);
    ~PedalEditor() override;
    void paint(juce::Graphics &) override;
    void resized() override;
    void mouseDown(const juce::MouseEvent &) override;
    void mouseDrag(const juce::MouseEvent &) override;
    void mouseUp(const juce::MouseEvent &) override;
    bool keyPressed(const juce::KeyPress &) override;
    void paintOverChildren(juce::Graphics &) override;
    void attachStandalone(SettingsPanel::Standalone);

  private:
    PedalProcessor &processor;
    std::unique_ptr<RoutingCanvas> routingCanvas;
    juce::TextButton routingButton{"Routing"}, clearButton{"Clear board"};
    PedalLook look;

    juce::TextButton undoButton{"Undo"}, redoButton{"Redo"}, presetsButton{"Presets..."};
    juce::String workspaceNotice;
    void syncWorkspaceView();
    void choosePreset(bool save);

    // Top workbench bar
    juce::Slider inputTrimKnob, masterOutKnob;
    std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> inputTrimAtt, masterOutAtt;
    juce::ToggleButton defaultLiteToggle{"Default: Lite"};
    SettingsPanel::Standalone standalone;
    std::unique_ptr<SettingsPanel> settingsPanel;
    juce::TextButton settingsButton{"Settings"};
    std::unique_ptr<juce::Button> minimiseWindow, closeWindow;
    void showSettings();
    void dismissSettings();
    void chooseLibraryFolder();
    juce::Label statusLabel;

    // Left Visual Pedal Library Drawer (always clear & clickable!)
    juce::Viewport libraryViewport;
    struct LibraryContent final : juce::Component {
        std::vector<juce::Rectangle<int>> groups;
        void paint(juce::Graphics &) override;
    } libraryContent;
    std::vector<std::unique_ptr<LibraryPedalCard>> libraryCards;
    std::map<std::string, juce::Image> cachedThumbs;
    std::vector<pedal::PackInfo> libraryEntries;
    juce::String libraryError;
    juce::TextEditor librarySearch;
    juce::ComboBox libraryGrouping, libraryFilter;
    std::vector<std::unique_ptr<juce::TextButton>> libraryFolders;
    std::set<std::string> closedFolders;
    void layoutLibrary();
    void addLibraryEntry(const pedal::PackInfo &);

    // Center skeuomorphic pedalboard viewport (horizontal scrolling + Parallel Mixer + "+ Add Pedal" slot
    // card)
    PedalBoardViewport boardViewport;
    juce::Component boardContent, boardScene;
    juce::Image boardWoodTexture;
    float boardZoom = 1.f;
    int boardNaturalWidth = 0;
    juce::TextButton zoomOutButton{"-"}, zoomResetButton{"100%"}, zoomInButton{"+"}, zoomFitButton{"Fit"};
    std::vector<std::unique_ptr<PedalStompboxComponent>> pedalBoxes;
    std::unique_ptr<ParallelMixerCard> parallelMixerCard;
    std::unique_ptr<EmptyAddSlotCard> addSlotCard;

    PedalOptionsMenu optionsMenu;
    juce::String menuInstanceID;
    struct DragState {
        bool pending = false, active = false, fromLibrary = false;
        int packIndex = -1, insertIndex = 0;
        juce::String instanceID, replaceID;
        juce::Point<int> point, start;
        std::vector<std::pair<juce::String, juce::Rectangle<int>>> routeAnchors, boardAnchors;
        bool onRoute = false;
        int markerX = 0;
        std::vector<juce::Rectangle<int>> dropZones, routeUtilities;
        juce::Rectangle<int> routeInput, routeOutput;
        pedal::BranchAssignment branch = pedal::BranchAssignment::Serial;
        bool overTarget = false;
    } drag;
    // Bottom Routing Graph area
    juce::Rectangle<int> sidebarBounds, statusBounds;
    juce::Rectangle<int> routingBarBounds;
    std::vector<std::pair<juce::String, juce::Rectangle<int>>> routingNodeHitBoxes;
    juce::Rectangle<int> routingMixerHitBox, routingInputBox, routingOutputBox;
    std::vector<juce::Rectangle<int>> routingUtilities;
    juce::Rectangle<int> routingAddHitBox;

    juce::String selectedInstanceID;
    juce::String lastChainSignature, lastLibraryPath;
    int libraryPollTicks = 0;
    std::unique_ptr<juce::FileChooser> chooser;
    juce::TooltipWindow tooltipWindow{this, 450};

    void refreshLibrary();
    void rebuildLibraryCards();
    void rebuildBoardIfNeeded();
    void showQuickAddPopup(juce::Component *target);
    void openActions(const juce::String &id, juce::Point<int> position);
    void refreshOptionsMenu();
    void updateDrag(juce::Point<int> position);
    void setBoardZoom(float zoom, juce::Point<int> anchor);
    void fitBoard();
    void finishDrag();
    std::vector<PedalProcessor::NodeSnapshot> displaySnapshots() const;
    void layoutBoardContent();
    void drawRoutingGraph(juce::Graphics &g, const std::vector<PedalProcessor::NodeSnapshot> &snaps);
    void timerCallback() override;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(PedalEditor)
};
