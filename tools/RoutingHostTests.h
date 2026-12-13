#include "RoutingCanvas.h"
static void routingHostTests(const juce::File &root, const juce::File &previews) {
    std::cout << std::unitbuf;
    using namespace pedal::routing;
    juce::MidiBuffer midi;
    juce::String error;
    auto freeGraph = [] {
        Graph g;
        g.enabled = true;
        g.nodes = {{"input", Kind::Input, -1, 20, 140},
                   {"s", Kind::Splitter, -1, 230, 140},
                   {"m0", Kind::Mixer, 0, 460, 30},
                   {"m1", Kind::Mixer, 1, 690, 180},
                   {"output", Kind::Output, -1, 920, 140}};
        g.edges = {{"input", "s"},     {"s", "m0", 0, 0}, {"s", "m0", 1, 1},
                   {"m0", "m1", 0, 0}, {"s", "m1", 2, 1}, {"m1", "output"}};
        return g;
    };
    auto renderDC = [&](PedalProcessor &p, double rate, float left, float right, float expectedL,
                        float expectedR) {
        juce::AudioBuffer<float> b(2, 513);
        int offset = 0;
        for (int block = 0; offset < int(rate * .12); ++block) {
            const int n = block % 3 == 0 ? 1 : block % 3 == 1 ? 127 : 513;
            b.setSize(2, n, false, false, true);
            for (int i = 0; i < n; ++i) {
                b.setSample(0, i, left);
                b.setSample(1, i, right);
            }
            p.processBlock(b, midi);
            if (offset > rate * .08)
                for (int i = 0; i < n; ++i) {
                    check(std::abs(b.getSample(0, i) - expectedL) < 3.e-6f,
                          "Free routing left / stereo balance mismatch");
                    check(std::abs(b.getSample(1, i) - expectedR) < 3.e-6f,
                          "Free routing right / stereo balance mismatch");
                }
            offset += n;
        }
    };
    for (double rate : {32000., 44100., 48000., 88200., 96000., 192000.}) {
        PedalProcessor p;
        p.setPlayConfigDetails(2, 2, rate, 513);
        p.prepareToPlay(rate, 513);
        p.setNonRealtime(true);
        // Engage the old engine before switching, to catch resampler phase discontinuities.
        renderDC(p, rate, .03f, .07f, .03f, .03f);
        p.openRouting();
        check(p.commitRouting(freeGraph(), error), error.toRawUTF8());
        renderDC(p, rate, .03f, .07f, .09f, .21f);
        check(p.getBusCount(false) == 1, "Plugin must expose only the main output");
        auto invalidLayout = p.getBusesLayout();
        invalidLayout.outputBuses.add(juce::AudioChannelSet::stereo());
        check(!p.checkBusesLayoutSupported(invalidLayout), "Extra host output accepted");
        auto multi = freeGraph();
        multi.edges.push_back({"input", "output", 0, 1});
        multi.edges.push_back({"m0", "output", 0, 2});
        multi.edges.push_back({"s", "output", 3, 3});
        check(p.commitRouting(multi, error), error.toRawUTF8());
        renderDC(p, rate, .03f, .07f, .21f, .49f);
        juce::MemoryBlock multiState;
        p.getStateInformation(multiState);
        PedalProcessor multiRestored;
        multiRestored.setStateInformation(multiState.getData(), int(multiState.getSize()));
        check(multiRestored.routingSnapshot().edges == multi.edges, "Four-input state lost cables");
        p.setBoardMode(true);
        renderDC(p, rate, .03f, .07f, .03f, .07f);
        juce::MemoryBlock boardState;
        p.getStateInformation(boardState);
        PedalProcessor boardRestored;
        boardRestored.setStateInformation(boardState.getData(), int(boardState.getSize()));
        check(boardRestored.routingSnapshot().boardMode &&
                  boardRestored.routingSnapshot().edges == multi.edges,
              "Board state lost full canvas topology");
        p.openRouting();
        renderDC(p, rate, .03f, .07f, .21f, .49f);
        // Legacy v2 output buses become inputs of the single primary output.
        auto legacyXml =
            juce::AudioProcessor::getXmlFromBinary(multiState.getData(), int(multiState.getSize()));
        auto legacyTree = juce::ValueTree::fromXml(*legacyXml);
        auto legacyRoute = legacyTree.getChildWithName("RoutingGraph");
        legacyRoute.setProperty("version", 2, nullptr);
        for (int bus = 1; bus < 4; ++bus) {
            auto node = legacyRoute.getChildWithProperty("id", "output").createCopy();
            node.setProperty("id", "aux-" + juce::String(bus), nullptr);
            node.setProperty("outputBus", bus, nullptr);
            legacyRoute.appendChild(node, nullptr);
        }
        for (auto child : legacyRoute) {
            if (child.hasType("Edge") && child["to"].toString() == "output" && int(child["in"]) > 0) {
                child.setProperty("to", "aux-" + child["in"].toString(), nullptr);
                child.setProperty("in", 0, nullptr);
            }
        }
        juce::MemoryBlock legacyData;
        auto legacyStateXml = legacyTree.createXml();
        juce::AudioProcessor::copyXmlToBinary(*legacyStateXml, legacyData);
        p.setStateInformation(legacyData.getData(), int(legacyData.getSize()));
        check(p.routingSnapshot().edges == multi.edges &&
                  p.routingSnapshot().nodes.size() == multi.nodes.size(),
              "Legacy output migration lost branches");
        renderDC(p, rate, .03f, .07f, .21f, .49f);
        check(p.commitRouting(freeGraph(), error), error.toRawUTF8());
        setParameter(p, PedalProcessor::mixerParamID(0, 1, "mute").toRawUTF8(), 1);
        renderDC(p, rate, .03f, .07f, .06f, .14f);
        setParameter(p, PedalProcessor::mixerParamID(1, 1, "phase").toRawUTF8(), 1);
        renderDC(p, rate, .03f, .07f, 0, 0);
        juce::MemoryBlock saved;
        p.getStateInformation(saved);
        PedalProcessor restored;
        restored.setPlayConfigDetails(2, 2, rate, 513);
        restored.prepareToPlay(rate, 513);
        restored.setNonRealtime(true);
        restored.setStateInformation(saved.getData(), int(saved.getSize()));
        check(restored.routingSnapshot().edges == p.routingSnapshot().edges,
              "Routing save/restore changed cables");
        renderDC(restored, rate, .03f, .07f, 0, 0);
        auto oldXml = juce::AudioProcessor::getXmlFromBinary(saved.getData(), int(saved.getSize()));
        auto oldTree = juce::ValueTree::fromXml(*oldXml);
        auto oldRouting = oldTree.getChildWithName("RoutingGraph");
        oldRouting.setProperty("version", 1, nullptr);
        oldRouting.removeProperty("boardMode", nullptr);
        for (auto child : oldRouting)
            child.removeProperty("outputBus", nullptr);
        juce::MemoryBlock oldRoutingState;
        auto oldRoutingXml = oldTree.createXml();
        juce::AudioProcessor::copyXmlToBinary(*oldRoutingXml, oldRoutingState);
        restored.setStateInformation(oldRoutingState.getData(), int(oldRoutingState.getSize()));
        check(!restored.routingSnapshot().boardMode &&
                  restored.routingSnapshot().find("output")->outputBus == 0,
              "Version-one routing did not migrate to main output");
        renderDC(restored, rate, .03f, .07f, 0, 0);
        auto broken = freeGraph();
        broken.edges.push_back({"m1", "s"});
        check(!p.commitRouting(broken, error), "Cycle edit accepted by processor");
        check(p.routingSnapshot().edges == freeGraph().edges, "Rejected edit damaged active graph");
        auto xml = juce::AudioProcessor::getXmlFromBinary(saved.getData(), int(saved.getSize()));
        auto tree = juce::ValueTree::fromXml(*xml);
        auto routing = tree.getChildWithName("RoutingGraph");
        juce::ValueTree edge("Edge");
        edge.setProperty("from", "m1", nullptr);
        edge.setProperty("to", "s", nullptr);
        edge.setProperty("in", 0, nullptr);
        edge.setProperty("out", 0, nullptr);
        routing.appendChild(edge, nullptr);
        tree.getChildWithProperty("id", "input").setProperty("value", 24.f, nullptr);
        juce::MemoryBlock malformed;
        auto badxml = tree.createXml();
        juce::AudioProcessor::copyXmlToBinary(*badxml, malformed);
        p.setStateInformation(malformed.getData(), int(malformed.getSize()));
        check(p.parameters.getRawParameterValue("input")->load() == 0,
              "Rejected state changed host parameters");
        check(p.routingSnapshot().edges == freeGraph().edges, "Rejected state changed active routing");
        auto disconnected = p.routingSnapshot();
        disconnected.edges.clear();
        check(p.commitRouting(disconnected, error), error.toRawUTF8());
        renderDC(p, rate, .03f, .07f, 0, 0);
        auto erased = p.routingSnapshot();
        std::erase_if(erased.nodes, [](const auto &n) { return n.id == "m0"; });
        check(p.commitRouting(erased, error), error.toRawUTF8());
        erased.nodes.push_back({"new-mixer", Kind::Mixer, 0, 0, 0});
        check(!p.commitRouting(erased, error), "Deleted mixer silently rebound old automation");
        std::cout << "PASS: free routing at " << rate
                  << " Hz; stereo, odd buffers, independent mixers, cancellation, state rejection, silence "
                     "and stable mixer identity\n";
    }
    PedalProcessor old;
    old.setLibrary(root);
    old.prepareToPlay(48000, 128);
    old.setNonRealtime(true);
    auto packs = old.library();
    std::erase_if(packs,[](const auto &pack){return !pack.hasParametric && !pack.hasNativeModule();});
    check(!packs.empty(), "No model for routing integration test");
    auto preferred = std::find_if(packs.begin(), packs.end(), [](const auto &pack) {
        return pack.hasParametric || pack.id == "eqd-arrows" || pack.id == "ibanez-ts808-circuit";
    });
    const auto &routingPack = preferred != packs.end() ? *preferred : packs.front();
    const auto folder = juce::File(juce::String(routingPack.folder.wstring().c_str()));
    std::vector<juce::String> ids;
    for (int i = 0; i < 4; ++i)
        ids.push_back(old.addPedalNode(folder, true, false, -1, juce::String(routingPack.id),
                                       i == 1   ? pedal::BranchAssignment::ParallelA
                                       : i == 2 ? pedal::BranchAssignment::ParallelB
                                                : pedal::BranchAssignment::Serial));
    old.setSplitEnabled(true);
    setParameter(old, "mix_a_pan", -1);
    setParameter(old, "mix_b_mute", 1);
    setParameter(old, "mix_dry_blend", 20);
    for (const auto &n : old.chainSnapshot())
        setParameter(old, PedalProcessor::paramIDForSlot(n.slotIndex, "enabled").toRawUTF8(), 0);
    juce::AudioBuffer<float> b(2, 128);
    b.clear();
    old.processBlock(b, midi); // offline wait loads all models
    juce::MemoryBlock state;
    old.getStateInformation(state);
    PedalProcessor migrated;
    migrated.prepareToPlay(48000, 128);
    migrated.setNonRealtime(true);
    migrated.setStateInformation(state.getData(), int(state.getSize()));
    migrated.processBlock(b, midi);
    migrated.openRouting();
    auto graph = migrated.routingSnapshot();
    check(graph.legacySwitch, "Opening routing discarded old split automation");
    check(migrated.commitRouting(graph, error), error.toRawUTF8());
    const float expected = .0625f * (std::sqrt(.5f) + .2f);
    if (routingPack.hasParametric)
        renderDC(old, 48000, .0625f, .0625f, expected, expected);
    renderDC(migrated, 48000, .0625f, .0625f, expected, expected);
    if (routingPack.hasParametric)
    for (double hostRate : {44100., 48000., 96000.}) {
        PedalProcessor reference, free;
        for (auto *p : {&reference, &free}) {
            p->setPlayConfigDetails(1, 2, hostRate, 513);
            p->prepareToPlay(hostRate, 513);
            p->setNonRealtime(true);
            p->setStateInformation(state.getData(), int(state.getSize()));
            for (const auto &n : p->chainSnapshot())
                setParameter(*p, PedalProcessor::paramIDForSlot(n.slotIndex, "enabled").toRawUTF8(), 1);
            b.clear();
            p->processBlock(b, midi);
        }
        free.openRouting();
        check(free.commitRouting(free.routingSnapshot(), error), error.toRawUTF8());
        juce::AudioBuffer<float> a(2, 513), c(2, 513);
        int sample = 0;
        while (sample < int(hostRate * .4)) {
            const int size = sample % 2 ? 127 : 513;
            a.setSize(2, size, false, false, true);
            c.setSize(2, size, false, false, true);
            for (int i = 0; i < size; ++i) {
                const auto v = signal(sample + i, hostRate);
                a.setSample(0, i, v);
                c.setSample(0, i, v);
            }
            reference.processBlock(a, midi);
            free.processBlock(c, midi);
            if (sample > hostRate * .25)
                for (int channel = 0; channel < 2; ++channel)
                    for (int i = 0; i < size; ++i)
                        check(std::abs(a.getSample(channel, i) - c.getSample(channel, i)) < 1.e-4f,
                              "Migrated real model output differs from legacy engine reference");
            sample += size;
        }
    }
    const auto snapshots = migrated.chainSnapshot();
    for (int i = 0; i < 4; ++i)
        check(snapshots[i].instanceID == ids[i] && snapshots[i].slotIndex == i,
              "Migration changed pedal identity");
    setParameter(migrated, "split_enabled", 0);
    if (routingPack.hasParametric) {
        const float expected = .0625f * (std::sqrt(.5f) + .2f);
        renderDC(migrated, 48000, .0625f, .0625f, expected, expected);
    }
    for (const auto &n : snapshots)
        setParameter(migrated, PedalProcessor::paramIDForSlot(n.slotIndex, "enabled").toRawUTF8(), 1);
    double energy = 0, difference = 0;
    int time = 0;
    for (int block = 0; block < 250; ++block) {
        for (int i = 0; i < 128; ++i)
            b.setSample(0, i, signal(time + i, 48000));
        migrated.processBlock(b, midi);
        if (block > 150)
            for (int i = 0; i < 128; ++i) {
                energy += b.getSample(0, i) * b.getSample(0, i);
                difference += std::abs(b.getSample(0, i) - signal(time + i, 48000));
            }
        time += 128;
    }
    check(energy > 1.e-5 && difference > 1, "Free graph failed to execute loaded NAM pedals");
    migrated.getStateInformation(state);
    PedalProcessor restored;
    restored.prepareToPlay(48000, 128);
    restored.setNonRealtime(true);
    restored.setStateInformation(state.getData(), int(state.getSize()));
    restored.processBlock(b, midi);
    check(restored.routingSnapshot().edges == migrated.routingSnapshot().edges,
          "Model graph state restore changed topology");
    std::cout << "PASS: legacy A/B + pre/post migration, legacy mixer automation, four real NAM models, "
                 "stable instance and host slots, model graph save/restore\n";

    PedalProcessor ui;
    ui.setLibrary(root);
    ui.prepareToPlay(48000, 128);
    ui.setNonRealtime(true);
    PedalEditor editor(ui);
    editor.setVisible(true);
    auto *button = dynamic_cast<juce::TextButton *>(findComponent(editor, "routing-toggle"));
    check(button, "Routing entry missing");
    button->onClick();
    auto *panel = dynamic_cast<RoutingCanvas *>(findComponent(editor, "free-routing"));
    auto *canvas = findComponent(editor, "routing-canvas");
    check(panel && canvas && panel->isVisible(), "Routing canvas did not open");
    Graph simple;
    simple.nodes = {{"input", Kind::Input, -1, 30, 80}, {"output", Kind::Output, -1, 650, 80}};
    simple.edges = {{"input", "output"}};
    check(ui.commitRouting(simple, error), error.toRawUTF8());
    panel->fit();
    auto screenshot = [&](const char *name) {
        auto image = editor.createComponentSnapshot(editor.getLocalBounds());
        previews.createDirectory();
        auto stream = previews.getChildFile(name).createOutputStream();
        check(stream != nullptr, "Cannot save routing preview");
        stream->setPosition(0);
        stream->truncate();
        juce::PNGImageFormat png;
        check(png.writeImageToStream(image, *stream), "Routing preview failed");
    };
    screenshot("routing-empty.png");
    auto point = [&](juce::String key) {
        auto words = juce::StringArray::fromTokens(canvas->getProperties()[key].toString(), ",", "");
        return juce::Point<float>(words[0].getFloatValue(), words[1].getFloatValue()).roundToInt();
    };
    auto event = [&](juce::Point<int> p, int mods, bool drag = false) {
        return juce::MouseEvent(juce::Desktop::getInstance().getMainMouseSource(), p.toFloat(),
                                juce::ModifierKeys(mods), 1, 0, 0, 0, 0, canvas, canvas,
                                juce::Time::getCurrentTime(), p.toFloat(), juce::Time::getCurrentTime(), 1,
                                drag);
    };
    const auto gap = point("gap-0");
    panel->previewDrop(panel->getLocalPoint(canvas, gap));
    check(bool(panel->getProperties()["dropValid"]), "Cable middle has no insertion target");
    panel->previewDrop(panel->getLocalPoint(canvas, point("port-input-out0")));
    check(!bool(panel->getProperties()["dropValid"]), "Node body incorrectly treated as cable gap");
    check(panel->dropLibrary(packs.front(), true, panel->getLocalPoint(canvas, gap)),
          "Library drop did not insert mono conversion + pedal");
    b.clear();
    ui.processBlock(b, midi);
    panel->fit();
    screenshot("routing-pedal.png");
    check(ui.chainSnapshot().size() == 1, "Library drop failed to create one pedal");
    const auto first = ui.chainSnapshot().front();
    auto node =
        juce::Rectangle<float>::fromString(canvas->getProperties()["node-" + first.instanceID].toString());
    panel->previewDrop(panel->getLocalPoint(canvas, node.getCentre().roundToInt()));
    check(panel->getProperties()["dropReplace"].toString() == first.instanceID,
          "Pedal replacement target not highlighted");
    check(panel->dropLibrary(packs.back(), true, panel->getLocalPoint(canvas, node.getCentre().roundToInt())),
          "Library replacement failed");
    check(ui.chainSnapshot().front().instanceID == first.instanceID &&
              ui.chainSnapshot().front().slotIndex == first.slotIndex,
          "Replacement changed model identity");
    panel->clearDrop();
    b.clear();
    ui.processBlock(b, midi);
    // Exercise the actual editor library drag lifecycle, rather than only dropLibrary().
    panel->refresh();
    screenshot("routing-controls.png");
    auto *libraryCard = findComponent(editor, "library-" + juce::String(packs.front().id));
    check(libraryCard, "Library drag source missing");
    auto editorEvent = [&](juce::Component *source, juce::Point<int> pos, int mods, bool dragged) {
        return juce::MouseEvent(juce::Desktop::getInstance().getMainMouseSource(), pos.toFloat(),
                                juce::ModifierKeys(mods), 1, 0, 0, 0, 0, &editor, source,
                                juce::Time::getCurrentTime(), pos.toFloat(), juce::Time::getCurrentTime(), 1,
                                dragged);
    };
    auto blank = canvas->getLocalBounds().getBottomRight() - juce::Point<int>(16, 16);
    const auto source = editor.getLocalPoint(libraryCard, juce::Point<int>(40, 30));
    const auto targetBlank = editor.getLocalPoint(canvas, blank);
    editor.mouseDown(editorEvent(libraryCard, source, juce::ModifierKeys::leftButtonModifier, false));
    editor.mouseDrag(editorEvent(libraryCard, targetBlank, juce::ModifierKeys::leftButtonModifier, true));
    check(bool(panel->getProperties()["dropValid"]), "Real library drag did not highlight canvas blank");
    editor.mouseUp(editorEvent(libraryCard, targetBlank, 0, true));
    check(ui.chainSnapshot().size() == 2, "Editor library source -> canvas release failed");
    const auto added = ui.chainSnapshot().back().instanceID;
    const auto droppedGraph = ui.routingSnapshot();
    check(std::none_of(
              droppedGraph.edges.begin(), droppedGraph.edges.end(),
              [&](const auto &e) { return e.from == added.toStdString() || e.to == added.toStdString(); }),
          "Blank drop unexpectedly rewired audio");
    ui.removePedalNode(added);
    panel->fit();
    screenshot("routing-controls.png");
    // Clicking either mouse button in blank space dismisses both menu and submenu.
    node = juce::Rectangle<float>::fromString(canvas->getProperties()["node-" + first.instanceID].toString());
    auto header = node.getTopLeft().roundToInt() + juce::Point<int>(20, 12);
    for (int dismiss : {juce::ModifierKeys::leftButtonModifier, juce::ModifierKeys::rightButtonModifier}) {
        canvas->mouseDown(event(header, juce::ModifierKeys::rightButtonModifier));
        auto *menu = findComponent(editor, "pedal-options-menu");
        if (!menu) {
            for (int i = 0; i < editor.getNumChildComponents(); ++i)
                if (dynamic_cast<PedalOptionsMenu *>(editor.getChildComponent(i)))
                    menu = editor.getChildComponent(i);
        }
        check(menu && menu->isVisible(), "Canvas right click failed to open pedal menu");
        menu->mouseDown(event(header, juce::ModifierKeys::leftButtonModifier)
                            .getEventRelativeTo(menu)
                            .withNewPosition(juce::Point<int>(80, 84)));
        blank = canvas->getLocalBounds().getBottomRight() - juce::Point<int>(12, 12);
        canvas->mouseDown(event(blank, dismiss));
        editor.mouseDown(event(blank, dismiss));
        check(!menu->isVisible(), "Canvas blank click left context menu stuck open");
    }
    canvas->mouseDown(event(header, juce::ModifierKeys::leftButtonModifier));
    screenshot("routing-pedal-inspector.png");
    auto *preview = findComponent(editor, "routing-pedal-preview");
    check(preview && preview->isVisible(), "Selected pedal did not reuse full hardware component");
    auto *quick = dynamic_cast<juce::Slider *>(findComponent(editor, "quick-" + first.instanceID + "-gain"));
    auto *physical = dynamic_cast<juce::Slider *>(findComponent(*preview, "hardware-gain"));
    check(quick && physical, "Quick / physical knob missing");
    quick->setValue(31, juce::sendNotificationSync);
    check(std::abs(physical->getValue() - 31) < .01, "Quick knob did not synchronize hardware knob");
    setParameter(ui, PedalProcessor::paramIDForSlot(first.slotIndex, "gain").toRawUTF8(), 61);
    juce::Timer::callPendingTimersSynchronously();
// APVTS delivery may be asynchronous on the message thread; dispatch pending callbacks.
#if JUCE_WINDOWS
    MSG pendingMessage{};
    while (PeekMessage(&pendingMessage, nullptr, 0, 0, PM_REMOVE)) {
        TranslateMessage(&pendingMessage);
        DispatchMessage(&pendingMessage);
    }
#endif
    check(std::abs(quick->getValue() - 61) < .01 && std::abs(physical->getValue() - 61) < .01,
          "Host automation did not update both canvas controls");
    button->onClick();
    check(ui.routingSnapshot().boardMode, "Pedalboard view did not enable first-path audio");
    button->onClick();
    check(!ui.routingSnapshot().boardMode, "Routing view did not restore full graph audio");
    panel->fit();
    screenshot("routing-returned-to-canvas.png");
    // Reconnect the output input to the main input port in one release.
    auto from = point("port-input-out0"), to = point("port-output-in0");
    canvas->mouseDown(event(from, juce::ModifierKeys::leftButtonModifier));
    canvas->mouseDrag(event(to, juce::ModifierKeys::leftButtonModifier, true));
    canvas->mouseUp(event(to, 0, true));
    const auto wired = ui.routingSnapshot();
    check(std::any_of(wired.edges.begin(), wired.edges.end(),
                      [](const auto &e) { return e.from == "input" && e.to == "output"; }),
          "Port drag failed to reconnect occupied input");
    for (int port = 1; port < 4; ++port) {
        panel->fit();
        auto start = point("port-input-out0");
        const auto key = "port-output-in" + juce::String(port);
        check(canvas->getProperties().contains(key), "Output input is not visible");
        auto end = point(key);
        canvas->mouseDown(event(start, juce::ModifierKeys::leftButtonModifier));
        canvas->mouseDrag(event(end, juce::ModifierKeys::leftButtonModifier, true));
        canvas->mouseUp(event(end, 0, true));
        const auto connected = ui.routingSnapshot();
        check(
            std::any_of(connected.edges.begin(), connected.edges.end(),
                        [&](const auto &e) { return e.from == "input" && e.to == "output" && e.in == port; }),
            "Output input drag did not commit");
    }
    ui.routingAction({"output"}, 2);
    check(ui.routingSnapshot().find("output"), "Primary Output was deleted");
    const auto beforeInitialize = ui.routingSnapshot();
    ui.routingAction({"output"}, 5);
    const auto initializedOutput = ui.routingSnapshot();
    check(initializedOutput.find("output") &&
              std::none_of(initializedOutput.edges.begin(), initializedOutput.edges.end(),
                           [](const auto &e) { return e.to == "output"; }),
          "Output initialize did not remove all input cables");
    check(ui.commitRouting(beforeInitialize, error), error.toRawUTF8());
    auto *add = dynamic_cast<juce::TextButton *>(findComponent(editor, "routing-add-splitter"));
    add->onClick();
    auto *addMixer = dynamic_cast<juce::TextButton *>(findComponent(editor, "routing-add-mixer"));
    addMixer->onClick();
    check(!findComponent(editor, "routing-add-output") && !findComponent(editor, "routing-output-bus"),
          "Obsolete multiple-output controls remain");
    check(inputs(Kind::Output) == 4, "Output must provide four input ports");
    panel->fit();
    screenshot("routing-single-output.png");
    panel->fit();
    screenshot("routing-tools.png");
    // A live nested patch, retaining the same loaded pedal and its host slot.
    const auto currentUI = ui.routingSnapshot();
    std::string existingMixer;
    for (const auto &n : currentUI.nodes)
        if (n.kind == Kind::Mixer && n.slot == 0)
            existingMixer = n.id;
    auto nested = freeGraph();
    for (auto &n : nested.nodes)
        if (n.id == "m0")
            n.id = existingMixer;
    for (auto &e : nested.edges) {
        if (e.from == "m0")
            e.from = existingMixer;
        if (e.to == "m0")
            e.to = existingMixer;
    }
    nested.nodes.push_back({"mono", Kind::MonoSum, -1, 260, 20});
    nested.nodes.push_back({first.instanceID.toStdString(), Kind::Pedal, first.slotIndex, 460, 20});
    for (auto &n : nested.nodes) {
        if (n.id == "s") {
            n.x = 30;
            n.y = 150;
        }
        if (n.id == "input") {
            n.x = 30;
            n.y = 0;
        }
        if (n.id == existingMixer) {
            n.x = 670;
            n.y = 20;
        }
        if (n.id == "m1") {
            n.x = 880;
            n.y = 220;
        }
        if (n.id == "output") {
            n.x = 1090;
            n.y = 220;
        }
    }
    std::erase_if(nested.edges, [&](const auto &e) { return e.to == existingMixer && e.in == 0; });
    nested.edges.push_back({"s", "mono", 0, 0});
    nested.edges.push_back({"mono", first.instanceID.toStdString()});
    nested.edges.push_back({first.instanceID.toStdString(), existingMixer, 0, 0});
    const bool nestedAccepted = ui.commitRouting(nested, error);
    check(nestedAccepted, error.toRawUTF8());
    panel->fit();
    screenshot("routing-nested.png");
    // Move a pedal into another branch. The graph must remain unchanged during the drag.
    node = juce::Rectangle<float>::fromString(canvas->getProperties()["node-" + first.instanceID].toString());
    const auto sourcePoint = node.getCentre().roundToInt();
    const auto target = point("gap-3");
    const auto before = ui.routingSnapshot();
    canvas->mouseDown(event(sourcePoint, juce::ModifierKeys::leftButtonModifier));
    canvas->mouseDrag(event(target, juce::ModifierKeys::leftButtonModifier, true));
    check(ui.routingSnapshot().edges == before.edges, "Pedal drag rewired before release");
    canvas->mouseUp(event(target, 0, true));
    check(ui.routingSnapshot().edges != before.edges, "Pedal release did not insert across branches");
    check(ui.chainSnapshot().front().instanceID == first.instanceID &&
              ui.chainSnapshot().front().slotIndex == first.slotIndex,
          "Branch move changed automation identity");
    panel->fit();
    screenshot("routing-branch-move.png");
    const auto layoutBefore = ui.routingSnapshot();
    auto changed = layoutBefore;
    changed.edges.clear();
    check(!ui.commitRouting(changed, error, false), "Layout-only API silently changed audio wiring");
    editor.setSize(1020, 740);
    panel->fit();
    screenshot("routing-minimum.png");

    // 0.61: browser metadata, search, grouping and real tool drag lifecycle.
    auto *search = dynamic_cast<juce::TextEditor *>(findComponent(editor, "library-search"));
    auto *grouping = dynamic_cast<juce::ComboBox *>(findComponent(editor, "library-grouping"));
    auto *filter = dynamic_cast<juce::ComboBox *>(findComponent(editor, "library-filter"));
    check(search && grouping && filter, "Browser controls missing");
    search->setText("tIdElIgHt", false);
    search->onTextChange();
    check(findComponent(editor, "library-wtdusk-tidelight-delay") && !findComponent(editor, "library-proco-rat2-circuit"),
          "Case-insensitive manufacturer search failed");
    search->setText("", false);
    search->onTextChange();
    filter->showPopup();
    check(filter->isPopupActive(), "Library filter popup did not open");
    screenshot("library-filter-menu.png");
    filter->hidePopup();
    grouping->setSelectedId(2, juce::dontSendNotification);
    grouping->onChange();
    check(findComponent(editor, "library-folder-Tools") && findComponent(editor, "library-folder-Overdrive"),
          "Type folders missing");
    for (int i = 0; i < filter->getNumItems(); ++i)
        if (filter->getItemText(i) == "Tools")
            filter->setSelectedItemIndex(i, juce::dontSendNotification);
    filter->onChange();
    check(!findComponent(editor, "library-wtdusk-tidelight-delay") && findComponent(editor, "library-tool-3"),
          "Category filter failed");
    screenshot("library-tools.png");
    auto pumpBrowser = [] {
#if JUCE_WINDOWS
        const auto until = juce::Time::getMillisecondCounter() + 80;
        while (juce::Time::getMillisecondCounter() < until) {
            MSG message{};
            while (PeekMessage(&message, nullptr, 0, 0, PM_REMOVE)) {
                TranslateMessage(&message);
                DispatchMessage(&message);
            }
            juce::Thread::sleep(2);
        }
#endif
    };
    auto *browserFolder = dynamic_cast<juce::Button *>(findComponent(editor, "library-folder-Tools"));
    check(browserFolder, "Tools folder missing");
    browserFolder->onClick();
    pumpBrowser();
    check(!findComponent(editor, "library-tool-3"), "Folder collapse failed");
    browserFolder = dynamic_cast<juce::Button *>(findComponent(editor, "library-folder-Tools"));
    browserFolder->onClick();
    pumpBrowser();
    check(findComponent(editor, "library-tool-3"), "Folder expand failed");
    filter->setSelectedId(1, juce::dontSendNotification);
    filter->onChange();
    ui.clearWorkspace(true);
    panel->fit();
    screenshot("routing-cleared.png");
    auto *toolCard = findComponent(editor, "library-tool-3");
    check(toolCard && toolCard->isEnabled(), "Canvas tool is locked");
    auto toolSource = editor.getLocalPoint(toolCard, juce::Point<int>(40, 30));
    auto toolTarget = editor.getLocalPoint(canvas, canvas->getLocalBounds().getCentre());
    const auto toolsBefore = ui.routingSnapshot().nodes.size();
    editor.mouseDown(editorEvent(toolCard, toolSource, juce::ModifierKeys::leftButtonModifier, false));
    editor.mouseDrag(editorEvent(toolCard, toolTarget, juce::ModifierKeys::leftButtonModifier, true));
    check(bool(panel->getProperties()["dropValid"]), "Tool blank target did not highlight");
    editor.mouseUp(editorEvent(toolCard, toolTarget, 0, true));
    check(ui.routingSnapshot().nodes.size() == toolsBefore + 1 && ui.chainSnapshot().empty(),
          "Tool drag consumed a pedal slot or failed");
    const auto toolGraph = ui.routingSnapshot();
    const auto toolNode = std::find_if(toolGraph.nodes.begin(), toolGraph.nodes.end(),
                                       [](const auto &n) { return n.kind == Kind::Splitter; });
    check(toolNode != toolGraph.nodes.end(), "Dragged splitter missing");
    const auto toolID = toolNode->id;
    const auto packFile = juce::File(juce::String(packs.front().folder.wstring().c_str()));
    const auto a = ui.addPedalNode(packFile, true, false, -1, juce::String(packs.front().id));
    check(ui.editBoardPedal(a, 0), "Empty free board could not add first pedal");
    const auto c = ui.addPedalNode(packFile, true, false, -1, juce::String(packs.front().id));
    check(ui.editBoardPedal(c, 1), "Free board could not append second pedal");
    auto stable = ui.chainSnapshot();
    button->onClick();
    check(ui.routingSnapshot().boardMode, "Canvas -> board failed");
    toolCard = findComponent(editor, "library-tool-3");
    check(toolCard && !toolCard->isEnabled() && bool(toolCard->getProperties()["locked"]),
          "Board Tools are not locked");
    for (int i = 0; i < filter->getNumItems(); ++i)
        if (filter->getItemText(i) == "Tools")
            filter->setSelectedItemIndex(i, juce::dontSendNotification);
    filter->onChange();
    screenshot("library-tools-locked.png");
    filter->setSelectedId(1, juce::dontSendNotification);
    filter->onChange();
    auto frame = editor.createComponentSnapshot(editor.getLocalBounds());
    auto routeBounds = [&](const juce::String &id) {
        return juce::Rectangle<int>::fromString(editor.getProperties()["routing-" + id].toString());
    };
    auto outputBounds = juce::Rectangle<int>::fromString(editor.getProperties()["routing-output"].toString());
    auto end =
        juce::Point<int>((routeBounds(c).getRight() + outputBounds.getX()) / 2, routeBounds(c).getCentreY());
    const auto begin = routeBounds(a).getCentre();
    const auto initialEdges = ui.routingSnapshot().edges;
    editor.mouseDown(editorEvent(&editor, begin, juce::ModifierKeys::leftButtonModifier, false));
    editor.mouseDrag(editorEvent(&editor, end, juce::ModifierKeys::leftButtonModifier, true));
    check(bool(editor.getProperties()["dropValid"]), "Returned board reorder target is disabled");
    check(ui.routingSnapshot().edges == initialEdges, "Board reorder committed before release");
    editor.mouseUp(editorEvent(&editor, end, 0, true));
    auto path = firstPath(ui.routingSnapshot());
    std::vector<std::string> order;
    for (const auto &e : path)
        if (e.to == a.toStdString() || e.to == c.toStdString())
            order.push_back(e.to);
    check(order == std::vector<std::string>{c.toStdString(), a.toStdString()},
          "Board reorder did not update actual route");
    auto *pedalSource = findComponent(editor, "library-" + juce::String(packs.front().id));
    frame = editor.createComponentSnapshot(editor.getLocalBounds());
    outputBounds = juce::Rectangle<int>::fromString(editor.getProperties()["routing-output"].toString());
    end = {(routeBounds(a).getRight() + outputBounds.getX()) / 2, routeBounds(a).getCentreY()};
    auto pedalStart = editor.getLocalPoint(pedalSource, juce::Point<int>(40, 30));
    editor.mouseDown(editorEvent(pedalSource, pedalStart, juce::ModifierKeys::leftButtonModifier, false));
    editor.mouseDrag(editorEvent(pedalSource, end, juce::ModifierKeys::leftButtonModifier, true));
    check(bool(editor.getProperties()["dropValid"]), "Returned board Add target is disabled");
    editor.mouseUp(editorEvent(pedalSource, end, 0, true));
    check(ui.chainSnapshot().size() == 3, "Returned board library Add failed");
    auto after = ui.chainSnapshot();
    for (const auto &old : stable) {
        auto now = std::find_if(after.begin(), after.end(),
                                [&](const auto &n) { return n.instanceID == old.instanceID; });
        check(now != after.end() && now->slotIndex == old.slotIndex, "Board edit changed automation slot");
    }
    screenshot("board-returned-drag.png");
    button->onClick();
    panel->fit();
    for (const auto &n : ui.chainSnapshot())
        if (auto *p = ui.parameters.getParameter(PedalProcessor::paramIDForSlot(n.slotIndex, "gain")))
            p->setValueNotifyingHost(.98f);
    screenshot("routing-before-marquee.png");
    canvas->mouseDown(event({4, 4}, juce::ModifierKeys::leftButtonModifier));
    auto boxEnd = canvas->getLocalBounds().getBottomRight() - juce::Point<int>(4, 4);
    canvas->mouseDrag(event(boxEnd, juce::ModifierKeys::leftButtonModifier, true));
    screenshot("routing-marquee.png");
    canvas->mouseUp(event(boxEnd, 0, true));
    auto selection = panel->selection();
    check(selection.size() >= 5 &&
              std::find(selection.begin(), selection.end(), a.toStdString()) != selection.end(),
          "Marquee failed to select pedals and tools");
    frame = editor.createComponentSnapshot(editor.getLocalBounds());
    auto selectedBox = juce::Rectangle<float>::fromString(canvas->getProperties()["node-" + a].toString());
    auto selectedHeader = selectedBox.getTopLeft().roundToInt() + juce::Point<int>(20, 12);
    // 0.62: marquee movement is a single layout edit, including mixed tools/endpoints.
    auto checkLayout = [&](const Graph &beforeMove, juce::Point<float> delta) {
        const auto afterMove = ui.routingSnapshot();
        check(afterMove.edges == beforeMove.edges && afterMove.boardMode == beforeMove.boardMode,
              "Group movement changed the audio route");
        for (const auto &old : beforeMove.nodes) {
            const auto *now = afterMove.find(old.id);
            const bool chosen = std::find(selection.begin(), selection.end(), old.id) != selection.end();
            const auto expected = juce::Point<float>(old.x, old.y) + (chosen ? delta : juce::Point<float>());
            check(now && std::abs(now->x - expected.x) < .02f && std::abs(now->y - expected.y) < .02f &&
                      now->slot == old.slot && now->kind == old.kind && now->bypass == old.bypass &&
                      now->outputBus == old.outputBus,
                  "Group movement lost spacing, changed identity or moved an unselected node");
        }
    };
    auto moveHeader = [&] {
        frame = editor.createComponentSnapshot(editor.getLocalBounds());
        selectedBox = juce::Rectangle<float>::fromString(canvas->getProperties()["node-" + a].toString());
        selectedHeader = selectedBox.getTopLeft().roundToInt() + juce::Point<int>(12, 6);
    };
    for (const float zoomStep : {0.f, .45f, -.9f}) {
        juce::MouseWheelDetails wheel;
        wheel.deltaY = zoomStep;
        canvas->mouseWheelMove(event({80, 80}, juce::ModifierKeys::ctrlModifier), wheel);
        moveHeader();
        const auto beforeMove = ui.routingSnapshot();
        const auto targetHeader = selectedHeader + juce::Point<int>(30, 24);
        const float scale = selectedBox.getWidth() / 210.f;
        canvas->mouseDown(event(selectedHeader, juce::ModifierKeys::leftButtonModifier));
        check(panel->selection().size() == selection.size(), "Left drag discarded marquee selection");
        canvas->mouseDrag(event(targetHeader, juce::ModifierKeys::leftButtonModifier, true));
        checkLayout(beforeMove, {});
        screenshot("routing-group-drag.png");
        canvas->mouseUp(event(targetHeader, 0, true));
        checkLayout(beforeMove, {30.f / scale, 24.f / scale});
    }
    frame = editor.createComponentSnapshot(editor.getLocalBounds());
    auto toolHeader =
        juce::Rectangle<float>::fromString(canvas->getProperties()["node-" + juce::String(toolID)].toString())
            .getTopLeft()
            .roundToInt() +
        juce::Point<int>(12, 6);
    canvas->mouseDown(
        event(toolHeader, juce::ModifierKeys::leftButtonModifier | juce::ModifierKeys::ctrlModifier));
    canvas->mouseDrag(event(toolHeader + juce::Point<int>(20, 20),
                            juce::ModifierKeys::leftButtonModifier | juce::ModifierKeys::ctrlModifier, true));
    canvas->mouseUp(event(toolHeader + juce::Point<int>(20, 20), 0, true));
    check(panel->selection().size() + 1 == selection.size(), "Ctrl deselect started a group drag");
    selection = panel->selection();
    moveHeader();
    const auto beforeSubset = ui.routingSnapshot();
    canvas->mouseDown(event(selectedHeader, juce::ModifierKeys::leftButtonModifier));
    canvas->mouseDrag(
        event(selectedHeader + juce::Point<int>(20, 20), juce::ModifierKeys::leftButtonModifier, true));
    canvas->mouseUp(event(selectedHeader + juce::Point<int>(20, 20), 0, true));
    checkLayout(beforeSubset,
                {20.f / (selectedBox.getWidth() / 210.f), 20.f / (selectedBox.getWidth() / 210.f)});
    frame = editor.createComponentSnapshot(editor.getLocalBounds());
    toolHeader =
        juce::Rectangle<float>::fromString(canvas->getProperties()["node-" + juce::String(toolID)].toString())
            .getTopLeft()
            .roundToInt() +
        juce::Point<int>(12, 6);
    canvas->mouseDown(
        event(toolHeader, juce::ModifierKeys::leftButtonModifier | juce::ModifierKeys::shiftModifier));
    canvas->mouseUp(event(toolHeader, 0));
    selection = panel->selection();
    moveHeader();
    const auto beforeCancel = ui.routingSnapshot();
    canvas->mouseDown(event(selectedHeader, juce::ModifierKeys::leftButtonModifier));
    canvas->mouseDrag(
        event(selectedHeader + juce::Point<int>(50, 50), juce::ModifierKeys::leftButtonModifier, true));
    canvas->keyPressed(juce::KeyPress(juce::KeyPress::escapeKey));
    canvas->mouseUp(event(selectedHeader + juce::Point<int>(50, 50), 0, true));
    checkLayout(beforeCancel, {});
    // Re-select and hit the shared top/left boundary; each node keeps its spacing.
    panel->fit();
    canvas->mouseDown(event({4, 4}, juce::ModifierKeys::leftButtonModifier));
    canvas->mouseDrag(event(boxEnd, juce::ModifierKeys::leftButtonModifier, true));
    canvas->mouseUp(event(boxEnd, 0, true));
    selection = panel->selection();
    moveHeader();
    const auto beforeBoundary = ui.routingSnapshot();
    float left = 9800.f, top = 9800.f;
    for (const auto &id : selection) {
        left = std::min(left, beforeBoundary.find(id)->x);
        top = std::min(top, beforeBoundary.find(id)->y);
    }
    canvas->mouseDown(event(selectedHeader, juce::ModifierKeys::leftButtonModifier));
    canvas->mouseDrag(event({-20000, -20000}, juce::ModifierKeys::leftButtonModifier, true));
    canvas->mouseUp(event({-20000, -20000}, 0, true));
    checkLayout(beforeBoundary, {-left, -top});
    juce::MemoryBlock movedState;
    ui.getStateInformation(movedState);
    const auto beforeRestore = ui.routingSnapshot();
    ui.setStateInformation(movedState.getData(), int(movedState.getSize()));
    juce::AudioBuffer<float> restoredBlock(2, 128);
    restoredBlock.clear();
    ui.processBlock(restoredBlock, midi); // Offline restore waits for the model metadata too.
    checkLayout(beforeRestore, {});
    panel->fit();
    moveHeader();
    const auto beforeSwitch = ui.routingSnapshot();
    canvas->mouseDown(event(selectedHeader, juce::ModifierKeys::leftButtonModifier));
    canvas->mouseDrag(
        event(selectedHeader + juce::Point<int>(40, 30), juce::ModifierKeys::leftButtonModifier, true));
    button->onClick();
    button->onClick();
    canvas->mouseUp(event(selectedHeader + juce::Point<int>(40, 30), 0, true));
    checkLayout(beforeSwitch, {});
    moveHeader();
    std::cout
        << "PASS: mixed marquee group movement at multiple zooms, shared boundary, stable wiring/slots, "
           "release-only layout, Escape, view-switch cancellation and saved positions\n";
    canvas->mouseDown(event(selectedHeader, juce::ModifierKeys::rightButtonModifier));
    check(panel->selection().size() == selection.size(), "Right-click discarded marquee selection");
    auto *multiMenu = dynamic_cast<PedalOptionsMenu *>(findComponent(editor, "pedal-options"));
    check(multiMenu && multiMenu->isVisible(), "Multiselection menu missing");
    multiMenu->onAction(5);
    const auto batchReset = ui.routingSnapshot();
    check(std::all_of(batchReset.edges.begin(), batchReset.edges.end(),
                      [&](const auto &e) {
                          return batchReset.find(e.from)->kind == Kind::Pedal &&
                                 batchReset.find(e.to)->kind == Kind::Pedal;
                      }),
          "Batch tool initialize retained incident cables");
    check(!batchReset.edges.empty(), "Pedal initialize incorrectly deleted pedal cables");
    for (const auto &n : ui.chainSnapshot()) {
        const auto control = std::find_if(n.info.controls.begin(), n.info.controls.end(),
                                          [](const auto &c) { return c.id == "gain"; });
        check(control != n.info.controls.end(), "Restored pack gain metadata not loaded");
        const auto expected =
            (control->defaultValue - control->minValue) / (control->maxValue - control->minValue) * 99.f;
        check(std::abs(ui.readSlotParameters(n.slotIndex).gain - expected) < .01f,
              "Batch pedal initialize ignored pack defaults");
    }
    // Every tool has the small menu; initialize disconnects both incoming and outgoing edges.
    auto initialized = ui.routingSnapshot();
    initialized.edges = {{"input", toolID}, {toolID, "output", 0, 0}};
    check(ui.commitRouting(initialized, error), error.toRawUTF8());
    panel->fit();
    frame = editor.createComponentSnapshot(editor.getLocalBounds());
    auto toolBox = juce::Rectangle<float>::fromString(
        canvas->getProperties()["node-" + juce::String(toolID)].toString());
    canvas->mouseDown(event(toolBox.getTopLeft().roundToInt() + juce::Point<int>(20, 12),
                            juce::ModifierKeys::rightButtonModifier));
    multiMenu->onAction(1);
    check(ui.routingSnapshot().find(toolID)->bypass, "Tool Bypass did not persist");
    juce::MemoryBlock toolState;
    ui.getStateInformation(toolState);
    ui.setStateInformation(toolState.getData(), int(toolState.getSize()));
    check(ui.routingSnapshot().find(toolID)->bypass, "Tool bypass lost on state restore");
    ui.routingAction({toolID}, 5);
    check(ui.routingSnapshot().edges.empty() && !ui.routingSnapshot().find(toolID)->bypass,
          "Tool initialize failed");
    // Board clear only affects its current path, leaving disconnected hidden pedals intact.
    check(ui.editBoardPedal(a, 0), "Cannot rebuild primary board path");
    auto withHidden = ui.routingSnapshot();
    // Make branch priority explicit. Two OUT 1 edges directly from Input
    // otherwise tie on random UUIDs, so the hidden branch can become first.
    const auto primaryPath = firstPath(withHidden);
    check(!primaryPath.empty() && primaryPath.front().from == "input", "Primary fixture path missing");
    const auto firstEdge = primaryPath.front();
    std::erase(withHidden.edges, firstEdge);
    withHidden.edges.push_back({toolID, firstEdge.to, 0, firstEdge.in});
    withHidden.nodes.push_back({"hidden-sum", Kind::MonoSum, -1, 430, 800});
    withHidden.edges.push_back({"input", toolID});
    withHidden.edges.push_back({toolID, "hidden-sum", 1, 0});
    withHidden.edges.push_back({"hidden-sum", c.toStdString()});
    withHidden.edges.push_back({c.toStdString(), "output", 0, 1});
    check(ui.commitRouting(withHidden, error), error.toRawUTF8());
    const auto chosenPath = firstPath(ui.routingSnapshot());
    check(std::any_of(chosenPath.begin(), chosenPath.end(), [&](const auto& e) { return e.to == a.toStdString(); }) &&
          std::none_of(chosenPath.begin(), chosenPath.end(), [&](const auto& e) { return e.to == c.toStdString(); }),
          "Clear fixture must select OUT 1 and preserve OUT 2");
    const std::vector<Edge> hiddenCables{{"input", toolID},
                                         {toolID, "hidden-sum", 1, 0},
                                         {"hidden-sum", c.toStdString()},
                                         {c.toStdString(), "output", 0, 1}};
    button->onClick();
    auto *clear = dynamic_cast<juce::Button *>(findComponent(editor, "clear-workspace"));
    check(clear, "Clear button missing");
    clear->onClick();
    check(ui.chainSnapshot().size() == 2 && ui.routingSnapshot().find(toolID),
          "Board clear removed hidden canvas contents");
    const auto clearedBoard = ui.routingSnapshot();
    for (const auto &edge : hiddenCables)
        check(std::find(clearedBoard.edges.begin(), clearedBoard.edges.end(), edge) !=
                  clearedBoard.edges.end(),
              "Board clear damaged another branch");
    button->onClick();
    clear->onClick();
    check(ui.chainSnapshot().empty() && ui.routingSnapshot().nodes.size() == 2 &&
              ui.routingSnapshot().edges.empty(),
          "Canvas clear retained modules/cables");
    screenshot("routing-clear-final.png");
    std::cout
        << "PASS: browser search/type filters/folders, Tools lock and drag, returned-board Add/reorder, "
           "stable slots, marquee batch defaults, tool menus/bypass/state and independent clears"
        << std::endl;
    std::cout << "PASS: routing UI entry, narrow gap hit, node replacement highlight, library "
                 "insertion/replacement, port reconnect, tools, mixer editor and minimum-window preview\n";
}
