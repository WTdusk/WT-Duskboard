#include "RoutingCanvas.h"
#include "PedalHardwareRenderer.h"
#include "PluginEditor.h"
#include <set>
using namespace pedal::routing;
namespace {
juce::Point<float> vacantPosition(const Graph &g, juce::Point<float> preferred) {
    preferred.x = std::clamp(preferred.x, 0.f, 9600.f);
    preferred.y = std::clamp(preferred.y, 0.f, 9600.f);
    for (int attempt = 0; attempt < 2500; ++attempt) {
        const float x = std::fmod(preferred.x + (attempt % 40) * 190.f, 9700.f);
        const float y = std::fmod(preferred.y + (attempt / 40) * 180.f, 9700.f);
        const juce::Rectangle<float> candidate(x - 14, y - 14, 238, 308);
        if (std::none_of(g.nodes.begin(), g.nodes.end(), [&](const auto &n) {
                return candidate.intersects(juce::Rectangle<float>(
                    n.x, n.y, n.kind == Kind::Pedal ? 210.f : 150.f,
                    n.kind == Kind::Pedal ? 280.f
                                          : float(std::max(inputs(n.kind), outputs(n.kind)) * 24 + 38)));
            }))
            return {x, y};
    }
    return preferred;
}
} // namespace
class RoutingCanvas::QuickPedal : public juce::Component {
  public:
    struct Control {
        juce::Label label;
        std::unique_ptr<juce::Slider> knob;
        std::unique_ptr<juce::TextButton> button;
        std::unique_ptr<juce::AudioProcessorValueTreeState::SliderAttachment> sliderAttachment;
        std::unique_ptr<juce::ParameterAttachment> attachment;
    };
    class MomentaryButton final : public juce::TextButton {
      public:
        std::function<void(bool)> onMomentary;
        void mouseDown(const juce::MouseEvent &e) override {
            if (e.mods.isLeftButtonDown()) {
                held = true;
                if (onMomentary)
                    onMomentary(true);
            }
        }
        void mouseUp(const juce::MouseEvent &) override {
            if (held) {
                held = false;
                if (onMomentary)
                    onMomentary(false);
            }
        }

      private:
        bool held = false;
    };
    juce::Viewport viewport;
    juce::Component content;
    std::vector<std::unique_ptr<Control>> controls;
    std::function<void()> onSelect;
    void mouseDown(const juce::MouseEvent &) override {
        if (onSelect)
            onSelect();
    }
    QuickPedal(PedalProcessor &processor, const PedalProcessor::NodeSnapshot &node) {
        getProperties().set("instanceID", node.instanceID);
        setInterceptsMouseClicks(false, true);
        content.setInterceptsMouseClicks(false, true);
        viewport.setViewedComponent(&content, false);
        viewport.setScrollBarsShown(false, false);
        viewport.setScrollBarThickness(6);
        addAndMakeVisible(viewport);
        addMouseListener(this, true);
        auto add = [&](const std::string &id, juce::String label, bool switched, int choices, bool momentary = false,
                       const std::vector<std::string> &names = std::vector<std::string>{}) {
            auto *parameter =
                processor.parameters.getParameter(PedalProcessor::paramIDForSlot(node.slotIndex, id.c_str()));
            if (!parameter)
                return;
            auto c = std::make_unique<Control>();
            c->label.setText(label, juce::dontSendNotification);
            c->label.setJustificationType(juce::Justification::centred);
            c->label.setFont(pedal::ui::caps(8.5f));
            c->label.setColour(juce::Label::textColourId, pedal::ui::colour::muted);
            content.addAndMakeVisible(c->label);
            if (!switched) {
                c->knob = std::make_unique<PedalParameterSlider>(juce::Slider::RotaryHorizontalVerticalDrag,
                                                                 juce::Slider::NoTextBox);
                c->knob->setComponentID("quick-" + node.instanceID + "-" + id);
                c->knob->setTooltip(label);
                content.addAndMakeVisible(*c->knob);
                c->sliderAttachment = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(
                    processor.parameters, parameter->paramID, *c->knob);
            } else {
                if (momentary) {
                    auto mb = std::make_unique<MomentaryButton>();
                    mb->setComponentID("quick-" + node.instanceID + "-" + id);
                    content.addAndMakeVisible(*mb);
                    const bool isGeneric = pedal::genericControlIndex(id) >= 0;
                    const int numChoices = std::max(2, choices);
                    c->attachment = std::make_unique<juce::ParameterAttachment>(
                        *parameter, [b = mb.get(), parameter, names, isGeneric, numChoices](float v) {
                            const int index = isGeneric
                                                  ? juce::jlimit(0, numChoices - 1,
                                                                 juce::roundToInt(v * float(numChoices - 1) / 100.f))
                                                  : juce::roundToInt(v);
                            b->getProperties().set("choice", index);
                            b->setButtonText(index >= 0 && index < int(names.size())
                                                 ? juce::String(names[index])
                                                 : parameter->getText(parameter->convertTo0to1(v), 12));
                            b->setToggleState(index > 0, juce::dontSendNotification);
                        });
                    c->attachment->sendInitialUpdate();
                    mb->onMomentary = [a = c->attachment.get(), isGeneric](bool pressed) {
                        const float v = pressed ? (isGeneric ? 100.f : 1.f) : 0.f;
                        if (pressed) {
                            a->beginGesture();
                            a->setValueAsPartOfGesture(v);
                        } else {
                            a->setValueAsPartOfGesture(v);
                            a->endGesture();
                        }
                    };
                    c->button = std::move(mb);
                } else {
                    c->button = std::make_unique<juce::TextButton>();
                    c->button->setComponentID("quick-" + node.instanceID + "-" + id);
                    content.addAndMakeVisible(*c->button);
                    const bool isGeneric = pedal::genericControlIndex(id) >= 0;
                    const int numChoices = std::max(2, choices);
                    c->attachment = std::make_unique<juce::ParameterAttachment>(
                        *parameter, [b = c->button.get(), parameter, names, isGeneric, numChoices](float v) {
                            const int index = isGeneric
                                                  ? juce::jlimit(0, numChoices - 1,
                                                                 juce::roundToInt(v * float(numChoices - 1) / 100.f))
                                                  : juce::roundToInt(v);
                            b->getProperties().set("choice", index);
                            b->setButtonText(index >= 0 && index < int(names.size())
                                                 ? juce::String(names[index])
                                                 : parameter->getText(parameter->convertTo0to1(v), 12));
                            b->setToggleState(index > 0, juce::dontSendNotification);
                        });
                    c->attachment->sendInitialUpdate();
                    c->button->onClick = [b = c->button.get(), a = c->attachment.get(), isGeneric, numChoices] {
                        const int next = (int(b->getProperties()["choice"]) + 1) % numChoices;
                        a->setValueAsCompleteGesture(
                            isGeneric ? (100.f * float(next) / float(numChoices - 1)) : float(next));
                    };
                }
            }
            controls.push_back(std::move(c));
        };
        for (const auto &hw : node.info.visual.hardware)
            for (const auto &c : node.info.controls)
                if (c.id == hw.id)
                    add(c.id, juce::String(hw.label), c.kind == pedal::ControlKind::Switch,
                        int(c.choices.size()), hw.momentary, c.choices);
        add("enabled", "Active", true, 2);
    }
    void resized() override {
        viewport.setBounds(getLocalBounds());
        const int count = int(controls.size());
        const int rows = (count + 3) / 4;
        const int neededHeight = rows * 72;
        const bool scrollable = neededHeight > getHeight();
        viewport.setScrollBarsShown(scrollable, false);
        const int contentW = std::max(1, getWidth() - (scrollable ? 6 : 0));
        content.setBounds(0, 0, contentW, std::max(getHeight(), neededHeight));
        for (int i = 0; i < count; ++i) {
            const int row = i / 4;
            const int columns = std::clamp(count - 4 * row, 3, 4);
            const int width = contentW / columns;
            auto cell = juce::Rectangle<int>((i % 4) * width, row * 72, width, 70);
            auto &c = *controls[i];
            c.label.setBounds(cell.removeFromBottom(18));
            if (c.knob)
                c.knob->setBounds(cell);
            if (c.button)
                c.button->setBounds(cell.reduced(2, 12));
        }
    }
};
RoutingCanvas::RoutingCanvas(PedalProcessor &p) : processor(p) {
    previewWood = pedal::hardware::makeWoodTexture();
    setComponentID("free-routing");
    for (auto *c : std::initializer_list<juce::Component *>{&surface, &split, &mix, &sum, &disconnect,
                                                            &remove, &fitButton, &editButton, &message, &mixerTitle})
        addAndMakeVisible(c);
    split.setComponentID("routing-add-splitter");
    mix.setComponentID("routing-add-mixer");
    sum.setComponentID("routing-add-mono");
    disconnect.setComponentID("routing-disconnect");
    remove.setComponentID("routing-delete-tool");
    fitButton.setComponentID("routing-fit");
    editButton.setComponentID("routing-edit");
    editButton.onClick = [this] { showEditMenu(); };
    surface.setComponentID("routing-canvas");
    split.onClick = [this] { addTool(Kind::Splitter); };
    mix.onClick = [this] { addTool(Kind::Mixer); };
    sum.onClick = [this] { addTool(Kind::MonoSum); };
    fitButton.onClick = [this] { fit(); };
    disconnect.onClick = [this] {
        if (selectedEdge >= 0 && selectedEdge < int(graph.edges.size())) {
            auto g = graph;
            g.edges.erase(g.edges.begin() + selectedEdge);
            selectedEdge = -1;
            submit(g);
        }
    };
    remove.onClick = [this] { deleteSelection(); };
    message.setFont(pedal::ui::text(12.f));
    message.setColour(juce::Label::textColourId, pedal::ui::colour::muted);
    mixerTitle.setColour(juce::Label::textColourId, pedal::ui::colour::brandBlue);
    mixerTitle.setFont(pedal::ui::caps(10.f));
    split.getProperties().set("ui", "ghost");
    mix.getProperties().set("ui", "ghost");
    sum.getProperties().set("ui", "ghost");
    for (int i = 0; i < 4; ++i) {
        auto &row = rows[i];
        for (auto *c :
             std::initializer_list<juce::Component *>{&row.label, &row.gain, &row.pan, &row.phase, &row.mute})
            addChildComponent(c);
        row.label.setText("Input " + juce::String(i + 1), juce::dontSendNotification);
        for (auto *s : {&row.gain, &row.pan}) {
            s->setSliderStyle(juce::Slider::LinearHorizontal);
            s->setTextBoxStyle(juce::Slider::TextBoxRight, false, 62, 20);
        }
        row.gain.setTextValueSuffix(" dB");
        row.pan.setTooltip("Stereo balance / mono pan: -1 left, 0 center, +1 right");
    }
    addChildComponent(legacyDry);
    legacyDry.setSliderStyle(juce::Slider::LinearHorizontal);
    legacyDry.setTextBoxStyle(juce::Slider::TextBoxRight, false, 65, 20);
    legacyDry.setTextValueSuffix("% dry");
    message.setText("Drag an output to an input. Ctrl+wheel: zoom; wheel or Alt+drag: pan. Unconnected "
                    "inputs are silent.",
                    juce::dontSendNotification);
    refresh();
    startTimerHz(10);
}
RoutingCanvas::~RoutingCanvas() {
    stopTimer();
}
void RoutingCanvas::updatePedals() {
    const auto snaps = processor.chainSnapshot();
    pedalDisplay.clear();
    for (const auto &sn : snaps)
        pedalDisplay.emplace(
            sn.instanceID.toStdString(),
            PedalDisplay{1 + int(sn.info.visual.hardware.size()), juce::String(sn.info.name)});
    juce::String signature;
    for (const auto &sn : snaps)
        signature += sn.instanceID + ":" + juce::String(sn.info.id) + ":" + juce::String(int(sn.lite)) + ":" +
                     juce::String(int(sn.failed)) + ":" + juce::String(int(sn.loading)) + ":" + sn.userFile + ":" + sn.error + "|";
    if (signature != controlsSignature) {
        quickPedals.clear();
        for (const auto &sn : snaps) {
            auto control = std::make_unique<QuickPedal>(processor, sn);
            control->onSelect = [this, id = sn.instanceID.toStdString()] {
                if (onDismissActions)
                    onDismissActions();
                selected = id;
                if (!selectedNodes.contains(id))
                    selectedNodes = {id};
                selectedEdge = -1;
                updateMixer();
                surface.repaint();
            };
            surface.addAndMakeVisible(*control);
            quickPedals.emplace(sn.instanceID.toStdString(), std::move(control));
        }
        controlsSignature = signature;
    }
    const auto found = std::find_if(snaps.begin(), snaps.end(),
                                    [&](const auto &sn) { return sn.instanceID.toStdString() == selected; });
    const auto previewKey = found == snaps.end() ? juce::String() : juce::String(selected) + signature;
    if (previewKey != previewSignature) {
        selectedPedal.reset();
        if (found != snaps.end()) {
            selectedPedal = std::make_unique<PedalStompboxComponent>(processor, *found,
                                                                     std::vector<pedal::PackInfo>{}, 0, 1);
            selectedPedal->setComponentID("routing-pedal-preview");
            addAndMakeVisible(*selectedPedal);
        }
        previewSignature = previewKey;
        repaint();
    }
    if (selectedPedal)
        selectedPedal->refreshLiveState();
    layoutQuickControls();
}
void RoutingCanvas::layoutQuickControls() {
    for (auto &[id, control] : quickPedals) {
        const auto *n = graph.find(id);
        control->setVisible(n != nullptr);
        if (!n)
            continue;
        const auto b = bounds(*n);
        control->setBounds(0, 0, int(b.getWidth()) - 16, int(b.getHeight()) - 64);
        const auto pos = screen({n->x + 8, n->y + 60});
        control->setTransform(juce::AffineTransform::scale(zoom).translated(pos));
    }
}
void RoutingCanvas::timerCallback() {
    if (isVisible() && dragNode.empty() && wireFrom.empty() && !panning && !selecting)
        refresh();
}
juce::Point<float> RoutingCanvas::dragDelta(juce::Point<float> position) const {
    auto delta = (position - start) / zoom;
    // Clamp one shared displacement so boundary hits preserve the group's spacing.
    if (!dragOrigins.empty()) {
        float minX = 9800.f, minY = 9800.f, maxX = 0.f, maxY = 0.f;
        for (const auto &[id, origin] : dragOrigins) {
            minX = std::min(minX, origin.x);
            minY = std::min(minY, origin.y);
            maxX = std::max(maxX, origin.x);
            maxY = std::max(maxY, origin.y);
        }
        delta.x = std::clamp(delta.x, -minX, 9800.f - maxX);
        delta.y = std::clamp(delta.y, -minY, 9800.f - maxY);
    }
    return delta;
}
void RoutingCanvas::cancelGesture() {
    wireFrom.clear();
    dragNode.clear();
    dragOrigins.clear();
    selecting = moving = panning = false;
    dropEdge = -1;
    surface.repaint();
}
void RoutingCanvas::visibilityChanged() {
    if (!isVisible())
        cancelGesture();
}
void RoutingCanvas::refresh() {
    const auto previousEdge = selectedEdge >= 0 && selectedEdge < int(graph.edges.size())
        ? std::optional<Edge>(graph.edges[size_t(selectedEdge)]) : std::nullopt;
    graph = processor.routingSnapshot();
    selectedEdge = -1;
    if (previousEdge)
        for (size_t i = 0; i < graph.edges.size(); ++i) {
            const auto &e = graph.edges[i];
            if (e.from == previousEdge->from && e.to == previousEdge->to && e.out == previousEdge->out && e.in == previousEdge->in) {
                selectedEdge = int(i); break;
            }
        }
    std::erase_if(selectedNodes, [&](const auto &id) { return graph.find(id) == nullptr; });
    if (!graph.find(selected))
        selected.clear();
    getProperties().set("selectionCount", int(selectedNodes.size()));
    updatePedals();
    updateMixer();
    surface.repaint();
}
void RoutingCanvas::paint(juce::Graphics &g) {
    using namespace pedal::ui::colour;
    // Tool strip and hint line share the panel colour of the rest of the shell.
    g.setColour(panel);
    g.fillRect(getLocalBounds());
    g.setColour(line);
    g.drawHorizontalLine(71, 0.f, float(getWidth()));
    if (surface.getBottom() < getHeight() - 2) {
        g.setColour(panel.darker(.15f));
        g.fillRect(0, surface.getBottom(), surface.getWidth(), getHeight() - surface.getBottom());
        g.setColour(line);
        g.drawHorizontalLine(surface.getBottom(), 0.f, float(surface.getWidth()));
    }
    if (selectedPedal)
        pedal::hardware::drawWoodenStage(g,
                                         juce::Rectangle<float>(float(surface.getRight()), 72.f,
                                                                float(getWidth() - surface.getRight()),
                                                                float(getHeight() - 72)),
                                         previewWood);
}
void RoutingCanvas::resized() {
    auto top = getLocalBounds().reduced(8).removeFromTop(30);
    for (auto *b : {&split, &mix, &sum, &disconnect, &remove, &fitButton, &editButton}) {
        b->setBounds(top.removeFromLeft(b == &sum ? 108 : b == &fitButton ? 44 : 94).reduced(2));
    }
    const bool mixer = graph.find(selected) && graph.find(selected)->kind == Kind::Mixer;
    message.setBounds(10, 40, getWidth() - 20, 30);
    const int previewWidth = selectedPedal ? std::clamp(getWidth() / 3, 200, 280) : 0;
    surface.setBounds(0, 72, getWidth() - previewWidth, std::max(80, getHeight() - 72 - (mixer ? 182 : 0)));
    if (selectedPedal) {
        const int height = std::max(100, getHeight() - 92);
        const int width = std::min(previewWidth - 20, int(height * selectedPedal->aspectRatio()));
        selectedPedal->setBounds(surface.getRight() + (previewWidth - width) / 2, 82, width, height);
    }
    layoutQuickControls();
    int y = surface.getBottom();
    mixerTitle.setBounds(12, y + 2, getWidth() - 24, 23);
    for (auto &row : rows) {
        y += 30;
        row.label.setBounds(12, y, 60, 26);
        row.gain.setBounds(74, y, 228, 26);
        row.pan.setBounds(310, y, 210, 26);
        row.phase.setBounds(526, y, 78, 26);
        row.mute.setBounds(608, y, 66, 26);
    }
    legacyDry.setBounds(300, surface.getBottom() + 2, 250, 24);
}
juce::Rectangle<float> RoutingCanvas::bounds(const Node &n) const {
    if (n.kind == Kind::Pedal) {
        const auto display = pedalDisplay.find(n.id);
        const int count = display == pedalDisplay.end() ? 1 : display->second.controls;
        return {n.x, n.y, 210.f, 64.f + float((count + 3) / 4) * 72.f};
    }
    return {n.x, n.y, 150.f, float(std::max(inputs(n.kind), outputs(n.kind)) * 24 + 38)};
}
juce::Point<float> RoutingCanvas::port(const Node &n, bool output, int index) const {
    return {n.x + (output ? bounds(n).getWidth() : 0.f), n.y + 42 + index * 24.f};
}
juce::Path RoutingCanvas::cable(const Edge &e) const {
    juce::Path path;
    const auto *a = graph.find(e.from);
    const auto *b = graph.find(e.to);
    if (!a || !b)
        return path;
    const auto x = port(*a, true, e.out), y = port(*b, false, e.in);
    const float bend = std::max(35.f, std::abs(y.x - x.x) * .45f);
    path.startNewSubPath(x);
    path.cubicTo(x.x + bend, x.y, y.x - bend, y.y, y.x, y.y);
    return path;
}
const Node *RoutingCanvas::hitNode(juce::Point<float> p) const {
    for (auto it = graph.nodes.rbegin(); it != graph.nodes.rend(); ++it)
        if (bounds(*it).contains(p))
            return &*it;
    return nullptr;
}
int RoutingCanvas::hitEdge(juce::Point<float> p, bool gapOnly) const {
    if (hitNode(p))
        return -1;
    for (size_t i = 0; i < graph.edges.size(); ++i) {
        const auto path = cable(graph.edges[i]);
        if (gapOnly) {
            const auto mid = path.getPointAlongPath(path.getLength() * .5f);
            if (std::abs(p.x - mid.x) * zoom <= 18 && std::abs(p.y - mid.y) * zoom <= 8)
                return int(i);
        } else {
            juce::Point<float> near;
            path.getNearestPoint(p, near);
            if (near.getDistanceFrom(p) * zoom <= 7)
                return int(i);
        }
    }
    return -1;
}
void RoutingCanvas::Surface::paint(juce::Graphics &g) {
    using namespace pedal::ui::colour;
    auto &o = owner;
    g.fillAll(canvas);
    pedal::ui::drawCanvasGrid(g, getLocalBounds().toFloat(), o.pan, 32.f * o.zoom);
    g.addTransform(juce::AffineTransform::scale(o.zoom).translated(o.pan));
    for (size_t i = 0; i < o.graph.edges.size(); ++i) {
        const auto path = o.cable(o.graph.edges[i]);
        getProperties().set("gap-" + juce::String(int(i)),
                            o.screen(path.getPointAlongPath(path.getLength() * .5f)).toString());
        const auto &edge = o.graph.edges[i];
        const bool connected = o.selectedNodes.contains(edge.from) || o.selectedNodes.contains(edge.to);
        getProperties().set("highlight-" + juce::String(int(i)), connected);
        const bool chosen = int(i) == o.selectedEdge;
        if (chosen || connected) {
            g.setColour(signal.withAlpha(.16f));
            g.strokePath(path, juce::PathStrokeType(7.f / o.zoom, juce::PathStrokeType::curved,
                                                    juce::PathStrokeType::rounded));
        }
        g.setColour(chosen || connected ? signal : signal.withAlpha(.45f));
        g.strokePath(path, juce::PathStrokeType((connected || chosen ? 2.6f : 1.8f) / o.zoom,
                                                juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
        if (!edge.note.empty()) {
            const auto mid = path.getPointAlongPath(path.getLength() * .5f);
            const juce::Rectangle<float> badge(mid.x - 95, mid.y - 29, 190, 22);
            g.setColour(panelRaised.withAlpha(.95f));
            g.fillRoundedRectangle(badge, 6);
            g.setColour(lineStrong);
            g.drawRoundedRectangle(badge, 6, 1.f / o.zoom);
            g.setColour(ink);
            g.setFont(pedal::ui::text(12.f));
            g.drawFittedText(juce::String::fromUTF8(edge.note.c_str()), badge.toNearestInt().reduced(4, 0), juce::Justification::centred, 1);
        }
        if (int(i) == o.dropEdge) {
            auto mid = path.getPointAlongPath(path.getLength() * .5f);
            g.setColour(target);
            g.drawLine(mid.x, mid.y - 14 / o.zoom, mid.x, mid.y + 14 / o.zoom, 3 / o.zoom);
        }
    }
    for (const auto &n : o.graph.nodes) {
        const auto b = o.bounds(n);
        getProperties().set("node-" + juce::String(n.id),
                            juce::Rectangle<float>(o.screen(b.getPosition()).x, o.screen(b.getPosition()).y,
                                                   b.getWidth() * o.zoom, b.getHeight() * o.zoom)
                                .toString());
        for (bool output : {false, true})
            for (int index = 0; index < (output ? outputs(n.kind) : inputs(n.kind)); ++index)
                getProperties().set("port-" + juce::String(n.id) + (output ? "-out" : "-in") +
                                        juce::String(index),
                                    o.screen(o.port(n, output, index)).toString());
        juce::String title = name(n.kind);
        if (n.bypass)
            title += " [Bypass]";
        if (n.kind == Kind::Mixer)
            title += " " + juce::String(n.slot + 1) + (n.legacyMixer ? " / A-B" : "");
        if (n.kind == Kind::Pedal)
            if (const auto display = o.pedalDisplay.find(n.id); display != o.pedalDisplay.end())
                title = display->second.title;
        if (!n.label.empty())
            title = juce::String::fromUTF8(n.label.c_str());
        using pedal::ui::PillKind;
        const auto kind = n.kind == Kind::Pedal ? PillKind::Pedal
                          : n.kind == Kind::Input || n.kind == Kind::Output ? PillKind::Endpoint : PillKind::Utility;
        pedal::ui::drawCanvasNode(g, b, title, kind, {o.selectedNodes.contains(n.id), n.id == o.dropNode, n.bypass},
                                 o.zoom);
        for (bool out : {false, true})
            for (int i = 0; i < (out ? outputs(n.kind) : inputs(n.kind)); ++i)
                pedal::ui::drawPort(g, o.port(n, out, i), out,
                                    juce::String(out ? "OUT " : "IN ") + juce::String(i + 1));
    }
    if (!o.wireFrom.empty())
        if (const auto *n = o.graph.find(o.wireFrom)) {
            const auto a = o.port(*n, true, o.wirePort), b = o.world(o.pointer);
            g.setColour(signal);
            g.drawLine(a.x, a.y, b.x, b.y, 2 / o.zoom);
        }
    if (o.selecting) {
        const juce::Rectangle<float> rect(o.world(o.start), o.world(o.pointer));
        g.setColour(signal.withAlpha(.12f));
        g.fillRect(rect);
        g.setColour(signal);
        g.drawRect(rect, 1.f / o.zoom);
    }
    if (o.moving)
        for (const auto &[id, origin] : o.dragOrigins)
            if (const auto *n = o.graph.find(id)) {
                g.setColour(signal.withAlpha(.5f));
                g.drawRoundedRectangle(o.bounds(*n).withPosition(origin + o.dragDelta(o.pointer)), 8,
                                       2 / o.zoom);
            }
}
void RoutingCanvas::Surface::mouseDown(const juce::MouseEvent &e) {
    if (owner.onDismissActions)
        owner.onDismissActions();
    grabKeyboardFocus();
    auto &o = owner;
    o.start = o.pointer = e.position;
    o.panStart = o.pan;
    o.moving = o.selecting = false;
    o.dragNode.clear();
    o.dragOrigins.clear();
    o.dropEdge = -1;
    o.wireFrom.clear();
    o.panning = e.mods.isMiddleButtonDown() || e.mods.isAltDown();
    if (o.panning)
        return;
    auto p = o.world(e.position);
    for (const auto &n : o.graph.nodes)
        for (int i = 0; i < outputs(n.kind); ++i)
            if (e.mods.isLeftButtonDown() && o.port(n, true, i).getDistanceFrom(p) * o.zoom < 10) {
                o.wireFrom = n.id;
                o.wirePort = i;
                return;
            }
    if (const auto *n = o.hitNode(p)) {
        if (!o.selectedNodes.contains(n->id)) {
            if (!e.mods.isShiftDown() && !e.mods.isCtrlDown())
                o.selectedNodes.clear();
            o.selectedNodes.insert(n->id);
        } else if (e.mods.isLeftButtonDown() && (e.mods.isShiftDown() || e.mods.isCtrlDown())) {
            o.selectedNodes.erase(n->id);
        }
        o.selected = o.selectedNodes.contains(n->id) ? n->id : std::string();
        o.selectedEdge = -1;
        o.updateMixer();
        if (e.mods.isPopupMenu() && o.onPedalActions) {
            o.onPedalActions(juce::String(n->id), e.getEventRelativeTo(&o).getPosition());
            return;
        }
        if (e.mods.isLeftButtonDown() && o.selectedNodes.contains(n->id)) {
            o.dragNode = n->id;
            for (const auto &node : o.graph.nodes)
                if (o.selectedNodes.contains(node.id))
                    o.dragOrigins.emplace(node.id, juce::Point<float>(node.x, node.y));
        }
    } else {
        o.selected.clear();
        o.selectedEdge = o.hitEdge(p, false);
        if (!e.mods.isShiftDown() && !e.mods.isCtrlDown())
            o.selectedNodes.clear();
        o.selectionBase = o.selectedNodes;
        o.selecting = e.mods.isLeftButtonDown() && o.selectedEdge < 0;
        o.updateMixer();
    }
    repaint();
}
void RoutingCanvas::Surface::mouseDrag(const juce::MouseEvent &e) {
    auto &o = owner;
    o.pointer = e.position;
    if (o.selecting) {
        o.selectedNodes = o.selectionBase;
        const juce::Rectangle<float> rect(o.world(o.start), o.world(e.position));
        for (const auto &n : o.graph.nodes)
            if (rect.intersects(o.bounds(n)))
                o.selectedNodes.insert(n.id);
        o.selected = o.selectedNodes.empty() ? std::string() : *o.selectedNodes.begin();
        o.getProperties().set("selectionCount", int(o.selectedNodes.size()));
    } else if (o.panning)
        o.pan = o.panStart + e.position - o.start;
    else if (!o.dragNode.empty() && e.position.getDistanceFrom(o.start) > 5) {
        o.moving = true;
        const auto *node = o.graph.find(o.dragNode);
        o.dropEdge = o.dragOrigins.size() == 1 && node && node->kind == Kind::Pedal
                         ? o.hitEdge(o.world(e.position), true)
                         : -1;
    }
    o.layoutQuickControls();
    repaint();
}
void RoutingCanvas::Surface::mouseUp(const juce::MouseEvent &e) {
    auto &o = owner;
    auto g = o.graph;
    if (!o.wireFrom.empty()) {
        const auto p = o.world(e.position);
        bool hit = false;
        for (const auto &n : g.nodes)
            for (int i = 0; i < inputs(n.kind); ++i)
                if (o.port(n, false, i).getDistanceFrom(p) * o.zoom < 12) {
                    std::erase_if(g.edges, [&](const auto &edge) { return edge.to == n.id && edge.in == i; });
                    g.edges.push_back({o.wireFrom, n.id, o.wirePort, i});
                    hit = true;
                    break;
                }
        if (hit)
            o.submit(g);
        o.wireFrom.clear();
    } else if (o.moving) {
        if (o.dropEdge >= 0) {
            if (o.insertPedal(g, o.dragNode, o.dropEdge, true))
                o.submit(g);
        } else {
            for (auto &n : g.nodes)
                if (const auto origin = o.dragOrigins.find(n.id); origin != o.dragOrigins.end()) {
                    auto pos = origin->second + o.dragDelta(e.position);
                    n.x = pos.x;
                    n.y = pos.y;
                }
            o.submit(g, false);
        }
    }
    if (o.selecting)
        o.updateMixer();
    o.cancelGesture();
    repaint();
}
void RoutingCanvas::Surface::mouseWheelMove(const juce::MouseEvent &e, const juce::MouseWheelDetails &w) {
    auto &o = owner;
    if (!o.dragNode.empty() || !o.wireFrom.empty() || o.selecting || o.panning)
        return;
    if (e.mods.isCtrlDown()) {
        const auto anchor = o.world(e.position);
        o.zoom = std::clamp(o.zoom * std::exp(w.deltaY), .2f, 2.f);
        o.pan = e.position - anchor * o.zoom;
    } else
        o.pan += juce::Point<float>{w.deltaX * 140, w.deltaY * 140};
    o.layoutQuickControls();
    repaint();
}
bool RoutingCanvas::Surface::keyPressed(const juce::KeyPress &k) {
    if (owner.keyPressed(k))
        return true;
    if (k == juce::KeyPress::deleteKey || k == juce::KeyPress::backspaceKey) {
        if (owner.selectedEdge >= 0)
            owner.disconnect.triggerClick();
        else
            owner.deleteSelection();
        return true;
    }
    if (k == juce::KeyPress::escapeKey) {
        if (owner.onDismissActions)
            owner.onDismissActions();
        owner.cancelGesture();
        owner.selectedNodes.clear();
        owner.selected.clear();
        owner.updateMixer();
        repaint();
        return true;
    }
    return false;
}
void RoutingCanvas::fit() {
    refresh();
    juce::Rectangle<float> all;
    for (const auto &n : graph.nodes)
        all = all.getUnion(bounds(n));
    zoom = std::clamp(std::min((surface.getWidth() - 40) / std::max(1.f, all.getWidth()),
                               (surface.getHeight() - 40) / std::max(1.f, all.getHeight())),
                      .2f, 1.2f);
    pan = juce::Point<float>(20, 20) - all.getPosition() * zoom;
    layoutQuickControls();
    surface.repaint();
}
bool RoutingCanvas::submit(Graph g, bool structure) {
    juce::String error;
    if (!processor.commitRouting(std::move(g), error, structure)) {
        message.setText(error, juce::dontSendNotification);
        return false;
    }
    message.setText(structure ? "Connected. Drag an output to an input; select a cable to disconnect."
                              : "Layout saved.",
                    juce::dontSendNotification);
    refresh();
    return true;
}
void RoutingCanvas::addTool(Kind kind, std::optional<juce::Point<float>> position) {
    refresh();
    auto g = graph;
    int slot = -1;
    if (kind == Kind::Output) {
        message.setText("Connect to the existing main Output using IN 1-4.", juce::dontSendNotification);
        return;
    }
    if (kind == Kind::Mixer) {
        // The processor checks tombstones as well as currently visible slots.
        for (int m = 0; m < 8; ++m) {
            if (std::any_of(g.nodes.begin(), g.nodes.end(),
                            [&](const auto &n) { return n.kind == kind && n.slot == m; }))
                continue;
            auto candidate = g;
            auto id = juce::Uuid().toString().toStdString();
            auto pos = vacantPosition(g, position.value_or(world({float(surface.getWidth()) * .5f,
                                                                  float(surface.getHeight()) * .5f})));
            candidate.nodes.push_back(
                {id, kind, m, std::clamp(pos.x, 0.f, 9800.f), std::clamp(pos.y, 0.f, 9800.f)});
            juce::String error;
            if (processor.commitRouting(candidate, error)) {
                selected = id;
                selectedNodes = {id};
                refresh();
                return;
            }
        }
        message.setText("All eight mixer automation slots have been used in this project.",
                        juce::dontSendNotification);
        return;
    }
    const auto id = juce::Uuid().toString().toStdString();
    auto pos = vacantPosition(
        g, position.value_or(world({float(surface.getWidth()) * .5f, float(surface.getHeight()) * .5f})));
    g.nodes.push_back(
        {id, kind, slot, std::clamp(pos.x, 0.f, 9800.f), std::clamp(pos.y, 0.f, 9800.f), false, 0});
    selected = id;
    selectedNodes = {id};
    submit(g);
}
std::vector<std::string> RoutingCanvas::selection() const {
    std::vector<std::string> ids;
    if (!selected.empty() && selectedNodes.contains(selected))
        ids.push_back(selected);
    for (const auto &id : selectedNodes)
        if (id != selected)
            ids.push_back(id);
    return ids;
}
void RoutingCanvas::applySelectionAction(int action) {
    processor.routingAction(selection(), action);
    if (action == 2) {
        selectedNodes.clear();
        selected.clear();
    }
    refresh();
}
void RoutingCanvas::deleteSelection() {
    applySelectionAction(2);
}
bool RoutingCanvas::dropTool(Kind kind, juce::Point<int> local) {
    PedalProcessor::Edit edit(processor, "Add tool");
    refresh();
    if (!surface.getBounds().contains(local))
        return false;
    auto point = world(surface.getLocalPoint(this, local).toFloat());
    if (hitNode(point))
        return false;
    if (std::any_of(graph.nodes.begin(), graph.nodes.end(),
                    [&](const auto &n) { return bounds(n).expanded(12.f / zoom).contains(point); }))
        return false;
    auto count = graph.nodes.size();
    addTool(kind, point);
    clearDrop();
    return graph.nodes.size() > count;
}
void RoutingCanvas::updateMixer() {
    updatePedals();
    const auto *n = graph.find(selected);
    const bool visible = n && n->kind == Kind::Mixer;
    remove.setEnabled(n && n->kind != Kind::Pedal && n->kind != Kind::Input &&
                      !(n->kind == Kind::Output && n->outputBus == 0));
    disconnect.setEnabled(selectedEdge >= 0);
    const auto binding = visible ? juce::String(n->id) : juce::String();
    if (binding == mixerBinding) {
        resized();
        return;
    }
    mixerBinding = binding;
    dryAtt.reset();
    legacyDry.setVisible(visible && n->legacyMixer);
    if (visible && n->legacyMixer)
        dryAtt = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(
            processor.parameters, "mix_dry_blend", legacyDry);
    mixerTitle.setVisible(visible);
    mixerTitle.setText(visible ? "Mixer " + juce::String(n->slot + 1) +
                                     (n->legacyMixer ? " / existing A-B automation"
                                                     : " / four inputs: Gain (dB), Pan, Invert, Mute")
                               : "",
                       juce::dontSendNotification);
    for (int i = 0; i < 4; ++i) {
        auto &row = rows[i];
        row.gainAtt.reset();
        row.panAtt.reset();
        row.phaseAtt.reset();
        row.muteAtt.reset();
        const bool show = visible && (!n->legacyMixer || i < 2 || i == 3);
        for (auto *c :
             std::initializer_list<juce::Component *>{&row.label, &row.gain, &row.pan, &row.phase, &row.mute})
            c->setVisible(show);
        if (!show)
            continue;
        auto id = [&](const char *role) {
            if (n->legacyMixer && i < 2)
                return juce::String("mix_") + (i == 0 ? "a_" : "b_") + role;
            return PedalProcessor::mixerParamID(n->slot, i, role);
        };
        row.gainAtt = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(
            processor.parameters, id("gain"), row.gain);
        row.panAtt = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(
            processor.parameters, id("pan"), row.pan);
        row.phaseAtt = std::make_unique<juce::AudioProcessorValueTreeState::ButtonAttachment>(
            processor.parameters, id("phase"), row.phase);
        row.muteAtt = std::make_unique<juce::AudioProcessorValueTreeState::ButtonAttachment>(
            processor.parameters, id("mute"), row.mute);
    }
    resized();
}
void RoutingCanvas::previewDrop(juce::Point<int> local, bool tool) {
    const auto p = world(surface.getLocalPoint(this, local).toFloat());
    dropEdge = tool ? -1 : hitEdge(p, true);
    dropNode.clear();
    if (const auto *n = hitNode(p); !tool && n && n->kind == Kind::Pedal)
        dropNode = n->id;
    const bool blank = std::none_of(graph.nodes.begin(), graph.nodes.end(), [&](const auto &n) {
        return bounds(n).expanded(12.f / zoom).contains(p);
    });
    getProperties().set("dropValid", surface.getBounds().contains(local) &&
                                         (tool ? blank : (dropEdge >= 0 || !dropNode.empty() || blank)));
    getProperties().set("dropReplace", juce::String(dropNode));
    surface.repaint();
}
void RoutingCanvas::clearDrop() {
    dropEdge = -1;
    dropNode.clear();
    getProperties().set("dropValid", false);
    getProperties().set("dropReplace", juce::String());
    surface.repaint();
}
bool RoutingCanvas::insertPedal(Graph &g, const std::string &id, int index, bool existing) {
    if (index < 0 || index >= int(g.edges.size()))
        return false;
    const auto edge = g.edges[index];
    const auto *node = g.find(id);
    if (!node || node->kind != Kind::Pedal || edge.from == id || edge.to == id)
        return false;
    if (existing) {
        std::vector<Edge> in, out;
        for (const auto &e : g.edges) {
            if (e.to == id)
                in.push_back(e);
            if (e.from == id)
                out.push_back(e);
        }
        if (in.size() > 1 || out.size() > 1) {
            message.setText("This pedal feeds multiple cables; reconnect its ports explicitly.",
                            juce::dontSendNotification);
            return false;
        }
        std::erase_if(g.edges, [&](const auto &e) { return e.from == id || e.to == id; });
        if (in.size() == 1 && out.size() == 1)
            g.edges.push_back({in[0].from, out[0].to, in[0].out, out[0].in});
    }
    std::erase(g.edges, edge);
    std::string source = edge.from;
    int sourcePort = edge.out;
    const auto *from = g.find(source);
    if (from && !mono(*from) && !g.find(id)->stereo) {
        const auto sumID = juce::Uuid().toString().toStdString();
        auto position = vacantPosition(g, {from->x + 175, from->y + 180});
        g.nodes.push_back({sumID, Kind::MonoSum, -1, position.x, position.y});
        g.edges.push_back({source, sumID, sourcePort, 0});
        source = sumID;
        sourcePort = 0;
    }
    g.edges.push_back({source, id, sourcePort, 0});
    g.edges.push_back({id, edge.to, 0, edge.in});
    return true;
}
bool RoutingCanvas::dropLibrary(const pedal::PackInfo &pack, bool lite, juce::Point<int> local) {
    PedalProcessor::Edit edit(processor, "Add from Library");
    refresh();
    if (!surface.getBounds().contains(local))
        return false;
    const auto p = world(surface.getLocalPoint(this, local).toFloat());
    if (const auto *n = hitNode(p); n && n->kind == Kind::Pedal) {
        processor.replacePedalNodePack(juce::String(n->id),
                                       juce::File(juce::String(pack.folder.wstring().c_str())), lite, false,
                                       juce::String(pack.id));
        clearDrop();
        return true;
    }
    const int edge = hitEdge(p, true);
    if (edge < 0 && std::any_of(
                        graph.nodes.begin(), graph.nodes.end(),
                        [&](const auto &n) { return bounds(n).expanded(12.f / zoom).contains(p); })) {
        clearDrop();
        return false;
    }
    auto candidate = graph;
    // Validate a placeholder before starting a model load or consuming a host slot.
    int slot = -1;
    for (int i = 0; i < pedal::routing::pedalSlots; ++i)
        if (std::none_of(graph.nodes.begin(), graph.nodes.end(),
                         [&](const auto &n) { return n.kind == Kind::Pedal && n.slot == i; })) {
            slot = i;
            break;
        }
    if (slot < 0) {
        message.setText("All " + juce::String(pedal::routing::pedalSlots) + " pedal slots are occupied.",
                        juce::dontSendNotification);
        return false;
    }
    const auto placeholder = juce::Uuid().toString().toStdString();
    auto placement = vacantPosition(candidate, {p.x - 75, edge >= 0 ? p.y + 150 : p.y - 30});
    candidate.nodes.push_back({placeholder, Kind::Pedal, slot, placement.x, placement.y});
    candidate.nodes.back().stereo=pack.isStereo();
    if (edge >= 0 && !insertPedal(candidate, placeholder, edge, false))
        return false;
    try {
        compile(candidate);
    } catch (const std::exception &e) {
        message.setText(e.what(), juce::dontSendNotification);
        return false;
    }
    const auto id = processor.addPedalNode(juce::File(juce::String(pack.folder.wstring().c_str())), lite,
                                           false, -1, juce::String(pack.id));
    if (id.isEmpty())
        return false;
    // Allocation may prefer a previously unused stable slot.
    int actual = slot;
    for (const auto &n : processor.chainSnapshot())
        if (n.instanceID == id)
            actual = n.slotIndex;
    for (auto &n : candidate.nodes)
        if (n.id == placeholder) {
            n.id = id.toStdString();
            n.slot = actual;
        }
    for (auto &e : candidate.edges) {
        if (e.from == placeholder)
            e.from = id.toStdString();
        if (e.to == placeholder)
            e.to = id.toStdString();
    }
    selected = id.toStdString();
    selectedNodes = {selected};
    bool ok = submit(candidate);
    clearDrop();
    return ok;
}
