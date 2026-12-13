#include "RoutingCanvas.h"
using namespace pedal::routing;

namespace {
class CanvasText : public juce::Component {
  public:
    juce::TextEditor input;
    juce::TextButton apply{"Apply"}, cancel{"Cancel"};
    std::function<bool(juce::String)> save;
    CanvasText(juce::String value, int limit) {
        setSize(330, 92);
        addAndMakeVisible(input);
        addAndMakeVisible(apply);
        addAndMakeVisible(cancel);
        input.setComponentID("canvas-text");
        input.setInputRestrictions(limit);
        input.setText(value);
        input.selectAll();
        input.setBounds(10, 10, 310, 28);
        apply.setBounds(150, 50, 80, 28);
        cancel.setBounds(240, 50, 80, 28);
        apply.onClick = [this] {
            if (save && save(input.getText()))
                close();
        };
        cancel.onClick = [this] { close(); };
        input.onReturnKey = [this] { apply.onClick(); };
        input.onEscapeKey = [this] { close(); };
    }
    void close() {
        if (auto *box = findParentComponentOfClass<juce::CallOutBox>())
            box->dismiss();
    }
};
}

bool RoutingCanvas::keyPressed(const juce::KeyPress &key) {
    if (dynamic_cast<juce::TextEditor *>(juce::Component::getCurrentlyFocusedComponent()))
        return false;
    if (!dragNode.empty() || !wireFrom.empty() || selecting || panning)
        return false;
    if (key.getModifiers().isCommandDown()) {
        switch (key.getKeyCode()) {
        case 'C': editCommand(1); return true;
        case 'V': editCommand(2); return true;
        case 'D': editCommand(3); return true;
        default: break;
        }
    }
    if (key == juce::KeyPress::F2Key) {
        showTextEditor();
        return true;
    }
    return false;
}

void RoutingCanvas::showEditMenu() {
    juce::PopupMenu menu, align;
    const bool any = !selectedNodes.empty();
    menu.addItem(1, "Copy    Ctrl+C", any);
    menu.addItem(2, "Paste    Ctrl+V");
    menu.addItem(3, "Duplicate    Ctrl+D", any);
    menu.addSeparator();
    menu.addItem(4, "Name / cable note...    F2", selectedNodes.size() == 1 || selectedEdge >= 0);
    for (int i = 0; i < 6; ++i)
        align.addItem(10 + i, juce::StringArray{"Left", "Horizontal center", "Right", "Top", "Vertical center", "Bottom"}[i]);
    menu.addSubMenu("Align selection", align, selectedNodes.size() > 1);
    menu.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(&editButton),
        [safe = juce::Component::SafePointer<RoutingCanvas>(this)](int action) {
            if (safe && action)
                safe->editCommand(action);
        });
}

void RoutingCanvas::editCommand(int action) {
    if (!dragNode.empty() || !wireFrom.empty() || selecting || panning)
        return;
    refresh();
    juce::String error;
    if (action == 1) {
        if (processor.copyRoutingSelection(selection(), error))
            message.setText("Copied selection with internal cables.", juce::dontSendNotification);
    } else if (action == 2 || action == 3) {
        auto position = world(surface.getLocalBounds().getCentre().toFloat());
        const auto previousClipboard = action == 3 ? juce::SystemClipboard::getTextFromClipboard() : juce::String();
        if (action == 3) {
            position = {10000, 10000};
            for (const auto &n : graph.nodes)
                if (selectedNodes.contains(n.id) && n.kind != Kind::Input && n.kind != Kind::Output)
                    position = {std::min(position.x, n.x), std::min(position.y, n.y)};
            position += juce::Point<float>(40, 40);
            if (!processor.copyRoutingSelection(selection(), error)) {
                message.setText(error, juce::dontSendNotification);
                return;
            }
        }
        const auto created = processor.pasteRoutingSelection(position.x, position.y, error);
        if (action == 3)
            juce::SystemClipboard::copyTextToClipboard(previousClipboard);
        if (!created.empty()) {
            selectedNodes = std::set<std::string>(created.begin(), created.end());
            selected = created.front();
            selectedEdge = -1;
            refresh();
            message.setText("Pasted independent modules; external cables stay disconnected.", juce::dontSendNotification);
        }
    } else if (action == 4) {
        showTextEditor();
    } else if (action >= 10 && action <= 15 && selectedNodes.size() > 1) {
        auto g = graph;
        juce::Rectangle<float> group;
        for (const auto &n : g.nodes)
            if (selectedNodes.contains(n.id))
                group = group.getUnion(bounds(n));
        for (auto &n : g.nodes)
            if (selectedNodes.contains(n.id)) {
                const auto b = bounds(n);
                switch (action) {
                case 10: n.x = group.getX(); break;
                case 11: n.x = group.getCentreX() - b.getWidth() / 2; break;
                case 12: n.x = group.getRight() - b.getWidth(); break;
                case 13: n.y = group.getY(); break;
                case 14: n.y = group.getCentreY() - b.getHeight() / 2; break;
                case 15: n.y = group.getBottom() - b.getHeight(); break;
                }
            }
        // Shift all selected nodes together if differently sized boxes meet a boundary.
        float minX = 10000, minY = 10000, maxX = 0, maxY = 0;
        for (const auto &n : g.nodes)
            if (selectedNodes.contains(n.id)) {
                minX = std::min(minX, n.x); minY = std::min(minY, n.y);
                maxX = std::max(maxX, n.x); maxY = std::max(maxY, n.y);
            }
        const float dx = minX < 0 ? -minX : maxX > 10000 ? 10000 - maxX : 0;
        const float dy = minY < 0 ? -minY : maxY > 10000 ? 10000 - maxY : 0;
        for (auto &n : g.nodes)
            if (selectedNodes.contains(n.id)) { n.x += dx; n.y += dy; }
        submit(std::move(g), false);
    }
    if (error.isNotEmpty())
        message.setText(error, juce::dontSendNotification);
}

bool RoutingCanvas::setSelectedText(juce::String text) {
    refresh();
    auto g = graph;
    if (selectedEdge >= 0 && selectedEdge < int(g.edges.size()))
        g.edges[size_t(selectedEdge)].note = text.toStdString();
    else if (selectedNodes.size() == 1) {
        for (auto &n : g.nodes)
            if (selectedNodes.contains(n.id)) n.label = text.toStdString();
    } else
        return false;
    return submit(std::move(g), false);
}

void RoutingCanvas::showTextEditor() {
    refresh();
    std::string id;
    std::optional<Edge> edge;
    juce::String value;
    if (selectedEdge >= 0 && selectedEdge < int(graph.edges.size())) {
        edge = graph.edges[size_t(selectedEdge)];
        value = juce::String::fromUTF8(edge->note.c_str());
    } else if (selectedNodes.size() == 1 && graph.find(*selectedNodes.begin())) {
        id = *selectedNodes.begin();
        value = juce::String::fromUTF8(graph.find(id)->label.c_str());
    } else {
        message.setText("Select one module or cable to edit its text.", juce::dontSendNotification);
        return;
    }
    auto content = std::make_unique<CanvasText>(value, edge ? 128 : 96);
    content->save = [safe = juce::Component::SafePointer<RoutingCanvas>(this), id, edge](juce::String v) {
        if (!safe) return true;
        auto g = safe->processor.routingSnapshot();
        bool found = false;
        if (edge) {
            for (auto &e : g.edges)
                if (e.from == edge->from && e.to == edge->to && e.out == edge->out && e.in == edge->in) {
                    e.note = v.toStdString(); found = true; break;
                }
        } else {
            for (auto &n : g.nodes)
                if (n.id == id) { n.label = v.toStdString(); found = true; break; }
        }
        return !found || safe->submit(std::move(g), false);
    };
    auto *input = &content->input;
    juce::CallOutBox::launchAsynchronously(std::move(content), editButton.getBounds(), this);
    input->grabKeyboardFocus();
}
