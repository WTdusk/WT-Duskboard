#pragma once
#include "PluginProcessor.h"
#include <optional>
#include <set>
class PedalStompboxComponent;

class RoutingCanvas : public juce::Component, private juce::Timer {
  public:
    explicit RoutingCanvas(PedalProcessor &);
    ~RoutingCanvas() override;
    void paint(juce::Graphics &) override;
    void resized() override;
    void visibilityChanged() override;
    void refresh();
    void fit();
    bool keyPressed(const juce::KeyPress &) override;
    void editCommand(int);
    bool setSelectedText(juce::String);
    void previewDrop(juce::Point<int> local, bool tool = false);
    bool dropLibrary(const pedal::PackInfo &, bool lite, juce::Point<int> local);
    void clearDrop();
    std::vector<std::string> selection() const;
    void applySelectionAction(int action);
    bool dropTool(pedal::routing::Kind, juce::Point<int> local);
    void createTool(pedal::routing::Kind kind) {
        addTool(kind);
    }
    std::function<void(juce::String, juce::Point<int>)> onPedalActions;
    std::function<void()> onDismissActions;

  private:
    class Surface : public juce::Component {
      public:
        explicit Surface(RoutingCanvas &p) : owner(p) {
            setWantsKeyboardFocus(true);
        }
        void paint(juce::Graphics &) override;
        void mouseDown(const juce::MouseEvent &) override;
        void mouseDrag(const juce::MouseEvent &) override;
        void mouseUp(const juce::MouseEvent &) override;
        void mouseWheelMove(const juce::MouseEvent &, const juce::MouseWheelDetails &) override;
        bool keyPressed(const juce::KeyPress &) override;
        RoutingCanvas &owner;
    } surface{*this};
    PedalProcessor &processor;
    pedal::routing::Graph graph;
    juce::TextButton split{"+ Splitter"}, mix{"+ Mixer"}, sum{"+ Mono Sum"}, disconnect{"Disconnect"},
        remove{"Delete tool"}, fitButton{"Fit"}, editButton{"Edit..."};
    juce::Label message;
    struct MixRow {
        juce::Label label;
        juce::Slider gain, pan;
        juce::ToggleButton phase{"Invert"}, mute{"Mute"};
        std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> gainAtt, panAtt;
        std::unique_ptr<juce::AudioProcessorValueTreeState::ButtonAttachment> phaseAtt, muteAtt;
    };
    std::array<MixRow, 4> rows;
    juce::Slider legacyDry;
    juce::Label mixerTitle;
    std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> dryAtt;
    std::string selected, dragNode, wireFrom, dropNode;
    int selectedEdge = -1, wirePort = 0, dropEdge = -1;
    float zoom = .8f;
    juce::Point<float> pan{20, 20}, start{}, pointer{}, panStart{};
    std::map<std::string, juce::Point<float>> dragOrigins;
    bool panning = false, moving = false, selecting = false;
    std::set<std::string> selectedNodes, selectionBase;
    juce::String mixerBinding;
    class QuickPedal;
    std::map<std::string, std::unique_ptr<QuickPedal>> quickPedals;
    std::unique_ptr<PedalStompboxComponent> selectedPedal;
    juce::String controlsSignature, previewSignature;
    // Geometry/labels are refreshed with the controls, never copied per cable/port hit test.
    struct PedalDisplay {
        int controls = 1;
        juce::String title;
    };
    std::map<std::string, PedalDisplay> pedalDisplay;
    juce::Image previewWood;
    void updatePedals();
    void showEditMenu();
    void showTextEditor();
    void layoutQuickControls();
    juce::Point<float> dragDelta(juce::Point<float>) const;
    void cancelGesture();
    void timerCallback() override;
    juce::Point<float> world(juce::Point<float> p) const {
        return (p - pan) / zoom;
    }
    juce::Point<float> screen(juce::Point<float> p) const {
        return p * zoom + pan;
    }
    juce::Rectangle<float> bounds(const pedal::routing::Node &) const;
    juce::Point<float> port(const pedal::routing::Node &, bool output, int index) const;
    juce::Path cable(const pedal::routing::Edge &) const;
    const pedal::routing::Node *hitNode(juce::Point<float>) const;
    int hitEdge(juce::Point<float>, bool gapOnly) const;
    void addTool(pedal::routing::Kind, std::optional<juce::Point<float>> position = {});
    bool submit(pedal::routing::Graph, bool structural = true);
    void updateMixer();
    void deleteSelection();
    bool insertPedal(pedal::routing::Graph &, const std::string &, int edge, bool movingExisting);
};
