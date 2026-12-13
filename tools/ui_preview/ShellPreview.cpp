// Linux-only visual preview of the shell. Uses the real UITheme painters and PedalLook
// on real JUCE widgets; pedals on the board are pack thumbnails (the hardware renderer needs the processor).
#include "UITheme.h"
#include "PedalHardwareRenderer.h"

namespace ui = pedal::ui;
using namespace pedal::ui::colour;

static juce::File packRoot;
static juce::Image thumb(const char *folder) {
    return juce::ImageFileFormat::loadFrom(packRoot.getChildFile(folder).getChildFile("thumbnail.png"));
}

struct Card : juce::Component {
    juce::Image image;
    juce::Colour accent;
    juce::String brand, title, meta;
    bool hover = false, locked = false;
    juce::TextButton add{"+ Add"};
    Card() {
        add.getProperties().set("ui", "ghost");
        addAndMakeVisible(add);
    }
    void resized() override {
        add.setBounds(77, getHeight() - 31, std::min(116, getWidth() - 86), 22);
    }
    void paint(juce::Graphics &g) override {
        ui::drawLibraryCard(g, getLocalBounds().toFloat(), image, accent, brand, title, meta, hover, locked);
    }
};

struct Shell : juce::Component {
    bool canvas = false;
    PedalLook look;
    juce::Slider inKnob, outKnob;
    juce::TextButton undo{"Undo"}, redo{"Redo"}, presets{"Presets..."}, settings{"Settings"},
        zOut{"-"}, zReset{"100%"}, zIn{"+"}, zFit{"Fit"}, routing{"Routing"},
        clear{"Clear board"};
    juce::ToggleButton lite{"Default: Lite"};
    juce::Label status;
    juce::TextEditor search;
    juce::ComboBox grouping, filter;
    juce::OwnedArray<juce::TextButton> folders;
    juce::OwnedArray<Card> cards;
    juce::Viewport libView;
    juce::Component libContent;
    juce::Rectangle<int> sidebar, stage, routingBar, statusBounds;
    juce::Image wood = pedal::hardware::makeWoodTexture();
    // canvas widgets
    juce::TextButton cSplit{"+ Splitter"}, cMix{"+ Mixer"}, cSum{"+ Mono Sum"}, cDisc{"Disconnect"},
        cDel{"Delete tool"}, cFit{"Fit"}, cEdit{"Edit..."};
    juce::OwnedArray<juce::Slider> quick;
    juce::TextButton quickOn{"On"};
    bool showMenu = false;

    explicit Shell(bool c) : canvas(c) {
        setLookAndFeel(&look);
        for (auto *s : {&inKnob, &outKnob}) {
            addAndMakeVisible(s);
            s->setSliderStyle(juce::Slider::RotaryHorizontalVerticalDrag);
            s->setTextBoxStyle(juce::Slider::TextBoxRight, false, 58, 20);
            s->setRange(-24, 24, .01);
            s->setTextValueSuffix(" dB");
        }
        inKnob.setValue(0.0);
        outKnob.setValue(-3.5);
        settings.getProperties().set("ui", "ghost");
        addAndMakeVisible(settings);
        for (auto *b : {&undo, &redo, &presets, &zOut, &zReset, &zIn, &zFit}) {
            b->getProperties().set("ui", "flat");
            addAndMakeVisible(b);
        }
        redo.setEnabled(false);
        routing.getProperties().set("ui", "ghost");
        routing.setButtonText(canvas ? "Pedalboard" : "Routing");
        clear.setButtonText(canvas ? "Clear canvas" : "Clear board");
        addAndMakeVisible(routing);
        addAndMakeVisible(clear);
        lite.setToggleState(true, juce::dontSendNotification);
        addAndMakeVisible(lite);
        status.setText(canvas ? "BigSky IR Hybrid / Lite (IR Hybrid)"
                              : "EHX Big Muff Pi / Lite (Parametric) [3 pedals]",
                       juce::dontSendNotification);
        status.setFont(ui::text(12.5f));
        status.setColour(juce::Label::textColourId, inkSoft);
        addAndMakeVisible(status);
        search.setFont(ui::text(13.f));
        search.setIndents(28, 0);
        search.setJustification(juce::Justification::centredLeft);
        search.setTextToShowWhenEmpty("Search pedals and tools...", muted);
        addAndMakeVisible(search);
        grouping.addItem("By manufacturer", 1);
        grouping.setSelectedId(1);
        filter.addItem("All types", 1);
        filter.setSelectedId(1);
        addAndMakeVisible(grouping);
        addAndMakeVisible(filter);

        struct Entry {
            const char *folder, *brand, *title, *meta;
            juce::uint32 accent;
        };
        const std::vector<std::pair<juce::String, std::vector<Entry>>> groups{
            {"Earthquaker Devices", {{"Earthquaker Hizumitas", "EarthQuaker Devices", "Hizumitas", "Fuzz", 0xff6a5a8c}}},
            {"Electro-Harmonix", {{"EHX Big Muff Pi", "Electro-Harmonix", "Big Muff Pi", "Fuzz", 0xffd9d4c7}}},
            {"MXR", {{"MXR Timmy", "MXR", "Timmy Overdrive", "Overdrive", 0xff8fa6b8}}},
            {"Nobels", {{"Nobels ODR-1 Natural Overdrive", "Nobels", "ODR-1 BC", "Overdrive", 0xff3f8a5a}}},
            {"Pedal Lab", {{"", "Pedal Lab", "Splitter", "Tool / canvas", 0xff8a96a8}}},
        };
        for (auto &[name, entries] : groups) {
            auto *f = folders.add(new juce::TextButton(name));
            f->getProperties().set("ui", "folder");
            f->getProperties().set("title", name);
            f->getProperties().set("count", juce::String(int(entries.size())));
            f->getProperties().set("open", name != "Electro-Harmonix" || true);
            f->getProperties().set("locked", name == "Pedal Lab" && !canvas);
            libContent.addAndMakeVisible(f);
            for (auto &e : entries) {
                auto *c = cards.add(new Card());
                c->image = e.folder[0] ? thumb(e.folder) : juce::Image();
                c->accent = juce::Colour(e.accent);
                c->brand = e.brand;
                c->title = e.title;
                c->meta = e.meta;
                c->locked = name == "Pedal Lab" && !canvas;
                c->getProperties().set("folder", name);
                c->add.setButtonText(c->locked ? "Locked" : "+ Add");
                c->add.setEnabled(!c->locked);
                libContent.addAndMakeVisible(c);
            }
        }
        addAndMakeVisible(libView);
        libView.setViewedComponent(&libContent, false);
        libView.setScrollBarsShown(true, false);
        if (cards.size() > 1)
            cards[1]->hover = true;

        for (auto *b : {&cSplit, &cMix, &cSum, &cDisc, &cDel, &cFit, &cEdit}) {
            addChildComponent(b);
            b->setVisible(canvas);
        }
        for (auto *b : {&cSplit, &cMix, &cSum})
            b->getProperties().set("ui", "ghost");
        cDisc.setEnabled(false);
        cDel.setEnabled(false);
        if (canvas) {
            const double values[]{.62, .35, .72, .5, .3};
            for (double v : values) {
                auto *s = quick.add(new juce::Slider(juce::Slider::RotaryHorizontalVerticalDrag, juce::Slider::NoTextBox));
                s->setRange(0, 1);
                s->setValue(v);
                addAndMakeVisible(s);
            }
            quickOn.setClickingTogglesState(true);
            quickOn.setToggleState(true, juce::dontSendNotification);
            addAndMakeVisible(quickOn);
            showMenu = true;
        }
        setSize(1240, 820);
    }
    ~Shell() override {
        setLookAndFeel(nullptr);
    }

    void resized() override {
        const int w = getWidth();
        inKnob.setBounds(198, 10, 120, 38);
        outKnob.setBounds(366, 10, 120, 38);
        undo.setBounds(512, 14, 52, 30);
        redo.setBounds(566, 14, 52, 30);
        presets.setBounds(620, 14, 84, 30);
        settings.setBounds(w - 110, 14, 92, 30);
        lite.setBounds(16, 64, 128, 30);
        zOut.setBounds(158, 67, 28, 24);
        zReset.setBounds(188, 67, 56, 24);
        zIn.setBounds(246, 67, 28, 24);
        zFit.setBounds(276, 67, 52, 24);
        routing.setBounds(344, 64, 104, 30);
        clear.setBounds(456, 64, 104, 30);
        statusBounds = {572, 64, w - 588, 30};
        status.setBounds(statusBounds.withTrimmedLeft(24).withTrimmedRight(6));
        routingBar = {16, getHeight() - 134, w - 32, 118};
        const int top = 106, h = routingBar.getY() - top - 10;
        sidebar = {16, top, 222, h};
        search.setBounds(26, top + 32, 202, 28);
        grouping.setBounds(26, top + 66, 202, 26);
        filter.setBounds(26, top + 96, 202, 26);
        libView.setBounds(22, top + 132, 214, h - 136);
        int y = 0;
        for (auto *f : folders) {
            f->setBounds(0, y, 204, 26);
            y += 30;
            for (auto *c : cards)
                if (c->getProperties()["folder"].toString() == f->getName()) {
                    c->setBounds(0, y, 204, 100);
                    y += 106;
                }
            y += 4;
        }
        libContent.setSize(204, y);
        stage = {248, top, w - 264, h};
        auto tb = stage.reduced(8).removeFromTop(30);
        for (auto *b : {&cSplit, &cMix, &cSum, &cDisc, &cDel, &cFit, &cEdit})
            b->setBounds(tb.removeFromLeft(b == &cSum ? 108 : b == &cFit ? 44 : 94).reduced(2));
        // quick controls inside the pedal node (world -> screen at zoom .8)
        const auto node = nodeRect(pedalNode());
        for (int i = 0; i < quick.size(); ++i) {
            const int col = i % 4, row = i / 4;
            const float cw = (node.getWidth() - 16.f * .8f) / 4.f;
            quick[i]->setBounds(juce::roundToInt(node.getX() + 6.4f + col * cw), juce::roundToInt(node.getY() + 48.f + row * 57.6f),
                                juce::roundToInt(cw), 42);
        }
        quickOn.setBounds(juce::roundToInt(node.getX() + 6.4f + 1 * (node.getWidth() - 12.8f) / 4.f + 2),
                          juce::roundToInt(node.getY() + 48.f + 57.6f + 10.f), juce::roundToInt((node.getWidth() - 12.8f) / 4.f - 4), 24);
    }

    // canvas geometry (world coords, zoom .8, pan 20,20 relative to surface)
    float zoom = .8f;
    juce::Point<float> pan{40.f, 40.f};
    juce::Rectangle<float> surface() const {
        return stage.toFloat().withTrimmedTop(72.f);
    }
    juce::Rectangle<float> pedalNode() const {
        return {520.f, 40.f, 210.f, 64.f + 2.f * 72.f};
    }
    juce::Rectangle<float> nodeRect(juce::Rectangle<float> world) const {
        const auto s = surface();
        return {s.getX() + pan.x + world.getX() * zoom, s.getY() + pan.y + world.getY() * zoom, world.getWidth() * zoom,
                world.getHeight() * zoom};
    }

    void paint(juce::Graphics &g) override {
        ui::fillWindow(g, getLocalBounds());
        g.setColour(header);
        g.fillRect(0, 0, getWidth(), 56);
        g.setColour(juce::Colours::black.withAlpha(.55f));
        g.drawHorizontalLine(56, 0.f, float(getWidth()));
        g.setColour(juce::Colours::white.withAlpha(.035f));
        g.drawHorizontalLine(57, 0.f, float(getWidth()));
        ui::drawLogo(g, {18.f, 9.f, 150.f, 40.f}, "0.71");
        ui::drawCapsule(g, {176.f, 9.f, 320.f, 40.f});
        ui::drawCaps(g, "In", {184, 19, 16, 20}, muted, 9.f);
        ui::drawDivider(g, 334.f, 17.f, 41.f);
        ui::drawCaps(g, "Out", {340, 19, 26, 20}, muted, 9.f);
        auto group = [&](std::initializer_list<juce::Component *> items) {
            juce::Rectangle<int> area;
            for (auto *item : items)
                area = area.isEmpty() ? item->getBounds() : area.getUnion(item->getBounds());
            ui::drawCapsule(g, area.expanded(4, 3).toFloat());
            auto it = items.begin();
            for (size_t i = 0; i + 1 < items.size(); ++i, ++it)
                ui::drawDivider(g, (*it)->getRight() + 1.f, area.getY() + 6.f, area.getBottom() - 6.f);
        };
        group({&undo, &redo, &presets});
        group({&zOut, &zReset, &zIn, &zFit});
        ui::drawInsetField(g, statusBounds.toFloat());
        ui::drawStatusDot(g, {statusBounds.getX() + 13.f, statusBounds.toFloat().getCentreY()}, signal);

        ui::drawPanel(g, sidebar.toFloat(), 12.f, librarySurface, libraryEdge);
        ui::drawCaps(g, "Pedal Library", {sidebar.getX() + 12, sidebar.getY() + 8, 140, 18}, signal, 9.5f);
        g.setColour(muted);
        g.setFont(ui::numeric(11.f));
        g.drawText("15 items", sidebar.getRight() - 72, sidebar.getY() + 8, 60, 18, juce::Justification::centredRight);
        g.setColour(libraryDivider);
        g.drawHorizontalLine(sidebar.getY() + 28, sidebar.getX() + 10.f, sidebar.getRight() - 10.f);
        g.drawHorizontalLine(sidebar.getY() + 128, sidebar.getX() + 10.f, sidebar.getRight() - 10.f);

        ui::drawStageShadow(g, stage.toFloat());
        if (!canvas) {
            pedal::hardware::drawWoodenStage(g, stage.toFloat(), wood);
            paintBoard(g);
        } else
            paintCanvas(g);

        ui::drawPanel(g, routingBar.toFloat(), 12.f);
        g.setColour(line);
        g.drawHorizontalLine(routingBar.getBottom() - 36, routingBar.getX() + 14.f, routingBar.getRight() - 14.f);
        if (canvas) {
            auto note = routingBar.reduced(18).withHeight(42);
            ui::drawCaps(g, "Free routing", note.removeFromTop(16), brandBlue, 9.f);
            g.setColour(inkSoft);
            g.setFont(ui::text(13.f));
            g.drawText("3 nodes / 2 cables. Open Routing to edit connections.", note, juce::Justification::centredLeft);
        } else
            paintRoute(g);
        const int meterY = routingBar.getBottom() - 30;
        ui::drawMeter(g, {routingBar.getX() + 18, meterY, 200, 20}, "In", std::pow(10.f, -14.f / 20.f));
        ui::drawMeter(g, {routingBar.getX() + 246, meterY, 200, 20}, "Out", std::pow(10.f, -9.5f / 20.f));
        ui::drawStat(g, {routingBar.getRight() - 136, meterY, 120, 20}, "Slots", canvas ? "1 / 16" : "3 / 16");
        ui::drawDivider(g, routingBar.getRight() - 146.f, meterY + 3.f, meterY + 17.f);
        ui::drawStat(g, {routingBar.getRight() - 290, meterY, 134, 20}, "RT Load", "17.1%");
    }

    void paintBoard(juce::Graphics &g) {
        juce::Graphics::ScopedSaveState s(g);
        g.reduceClipRegion(stage);
        const char *folders_[]{"Earthquaker Hizumitas", "EHX Big Muff Pi", "Nobels ODR-1 Natural Overdrive"};
        int x = stage.getX() + 30;
        const int ph = 400;
        for (int i = 0; i < 3; ++i) {
            auto img = thumb(folders_[i]);
            const int pw = img.getWidth() * ph / img.getHeight();
            juce::Rectangle<int> r(x, stage.getCentreY() - ph / 2 - 10, pw, ph);
            juce::Path p;
            p.addRoundedRectangle(r.toFloat().reduced(4), 14.f);
            juce::DropShadow(juce::Colours::black.withAlpha(.6f), 22, {0, 12}).drawForPath(g, p);
            g.drawImage(img, r.toFloat());
            if (i == 1) {
                g.setColour(signal);
                g.drawRoundedRectangle(r.toFloat().reduced(2), 12.f, 2.f);
            }
            x += pw + 28;
        }
        ui::drawAddSlot(g, juce::Rectangle<int>(x, stage.getCentreY() - 135, 170, 250).toFloat(), false, true, 3, 16);
    }

    void paintRoute(juce::Graphics &g) {
        struct P {
            juce::String t, d;
            ui::PillKind k;
            juce::Colour c;
            ui::PillState s;
        };
        std::vector<P> pills{{"INPUT", "MONO", ui::PillKind::Endpoint, brandBlue, {}},
                             {"Hizumitas", "S1 / SER", ui::PillKind::Pedal, juce::Colour(0xff6a5a8c), {}},
                             {"Big Muff Pi", "S2 / SER", ui::PillKind::Pedal, juce::Colour(0xffd9d4c7), {true, false, false}},
                             {"ODR-1 BC", "S3 / SER BYP", ui::PillKind::Pedal, juce::Colour(0xff3f8a5a), {false, false, true}},
                             {"OUTPUT", "L / R", ui::PillKind::Endpoint, brandBlue, {}}};
        const int step = (routingBar.getWidth() - 24) / int(pills.size());
        const int width = std::min(126, step - 24), y = routingBar.getY() + 26;
        int x = routingBar.getX() + 12;
        for (auto &p : pills) {
            juce::Rectangle<int> r(x, y, width, 30);
            ui::drawRoutePill(g, r.toFloat(), p.t, p.d, p.k, p.c, p.s);
            if (p.t != "OUTPUT")
                ui::drawWire(g, {float(r.getRight()), y + 15.f}, {float(x + step), y + 15.f});
            x += step;
        }
    }

    void paintCanvas(juce::Graphics &g) {
        const auto st = stage.toFloat();
        g.setColour(panel);
        g.fillRect(st);
        g.setColour(line);
        g.drawHorizontalLine(stage.getY() + 71, st.getX(), st.getRight());
        g.setColour(muted);
        g.setFont(ui::text(12.f));
        g.drawText("Drag an output to an input. Ctrl+wheel: zoom; wheel or Alt+drag: pan. Unconnected inputs are silent.",
                   juce::Rectangle<int>(stage.getX() + 10, stage.getY() + 40, stage.getWidth() - 20, 30),
                   juce::Justification::centredLeft);
        const auto sf = surface();
        g.setColour(inset);
        g.fillRect(sf);
        ui::drawCanvasGrid(g, sf, sf.getPosition() + pan, 32.f * zoom);
        juce::Graphics::ScopedSaveState s(g);
        g.reduceClipRegion(sf.toNearestInt());
        g.addTransform(juce::AffineTransform::scale(zoom).translated(sf.getPosition() + pan));
        const juce::Rectangle<float> in{0.f, 40.f, 180.f, 62.f}, out{1010.f, 40.f, 180.f, 134.f}, ped = pedalNode();
        auto port = [](juce::Rectangle<float> b, bool o, int i) {
            return juce::Point<float>(o ? b.getRight() : b.getX(), b.getY() + 42.f + i * 24.f);
        };
        auto cable = [&](juce::Point<float> a, juce::Point<float> b, bool hi) {
            juce::Path p;
            const float bend = std::max(35.f, std::abs(b.x - a.x) * .45f);
            p.startNewSubPath(a);
            p.cubicTo(a.x + bend, a.y, b.x - bend, b.y, b.x, b.y);
            if (hi) {
                g.setColour(signal.withAlpha(.16f));
                g.strokePath(p, juce::PathStrokeType(7.f / zoom, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
            }
            g.setColour(hi ? signal : signal.withAlpha(.45f));
            g.strokePath(p, juce::PathStrokeType((hi ? 2.6f : 1.8f) / zoom, juce::PathStrokeType::curved,
                                                 juce::PathStrokeType::rounded));
        };
        cable(port(in, true, 0), port(ped, false, 0), true);
        cable(port(ped, true, 0), port(out, false, 0), true);
        ui::drawCanvasNode(g, in, "Input", ui::PillKind::Endpoint, {}, zoom);
        ui::drawCanvasNode(g, out, "Output", ui::PillKind::Endpoint, {}, zoom);
        ui::drawCanvasNode(g, ped, "BigSky IR Hybrid", ui::PillKind::Pedal, {.selected = true}, zoom);
        ui::drawPort(g, port(in, true, 0), true, "OUT 1");
        ui::drawPort(g, port(ped, false, 0), false, "IN 1");
        ui::drawPort(g, port(ped, true, 0), true, "OUT 1");
        for (int i = 0; i < 4; ++i)
            ui::drawPort(g, port(out, false, i), false, "IN " + juce::String(i + 1));
        const char *labels[]{"DECAY", "PRE-DELAY", "MIX", "TONE", "MOD", "ACTIVE"};
        const float cw = (ped.getWidth() - 16.f) / 4.f;
        for (int i = 0; i < 6; ++i)
            ui::drawCaps(g, labels[i],
                         juce::Rectangle<float>(ped.getX() + 8.f + (i % 4) * cw, ped.getY() + 60.f + (i / 4) * 72.f + 52.f, cw, 18.f)
                             .toNearestInt(),
                         muted, 8.5f, juce::Justification::centred);
    }

    void paintOverChildren(juce::Graphics &g) override {
        ui::drawStageFrame(g, stage.toFloat(), getLocalBounds());
        ui::drawSearchGlyph(g, {search.getX() + 14.f, search.getBounds().toFloat().getCentreY() - .5f}, muted);
        if (showMenu) {
            juce::Graphics::ScopedSaveState s(g);
            g.setOrigin({700, 330});
            ui::drawMenuPanel(g, {4, 4, 160, 128});
            const char *labels[]{"Bypass", "Delete", "Quality", "Initialize"};
            for (int row = 0; row < 4; ++row) {
                const auto r = juce::Rectangle<int>(5, 5 + row * 32, 158, 30);
                ui::drawMenuRow(g, r, labels[row], row == 2, false, row == 2, row == 1);
                if (row < 2) {
                    g.setColour(line);
                    g.drawHorizontalLine(r.getBottom() + 1, r.getX() + 10.f, r.getRight() - 10.f);
                }
            }
            ui::drawMenuPanel(g, {168, 68, 156, 64});
            ui::drawMenuRow(g, {169, 69, 154, 30}, "Lite", true, true, false);
            ui::drawMenuRow(g, {169, 101, 154, 30}, "Full", false, false, false);
        } else {
            ui::drawDragBadge(g, {760.f, 250.f, 190.f, 38.f}, "Release to insert", signal);
        }
    }
};

int main(int argc, char **argv) {
    juce::ScopedJuceInitialiser_GUI init;
    packRoot = juce::File(juce::String(argv[1]));
    const juce::File outDir{juce::String(argv[2])};
    for (bool canvas : {false, true}) {
        Shell shell(canvas);
        auto image = shell.createComponentSnapshot(shell.getLocalBounds(), true, 1.f);
        juce::PNGImageFormat png;
        auto file = outDir.getChildFile(canvas ? "shell-canvas.png" : "shell-board.png");
        file.deleteFile();
        juce::FileOutputStream out(file);
        png.writeImageToStream(image, out);
    }
    return argc > 99;
}
