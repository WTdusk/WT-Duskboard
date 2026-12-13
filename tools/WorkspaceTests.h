#pragma once
static void workspaceTests(const juce::File &root, const juce::File &previews) {
    using namespace pedal::routing;
    PedalProcessor p;
    p.setLibrary(root);
    p.setPlayConfigDetails(2, 2, 48000, 128);
    p.prepareToPlay(48000, 128);
    p.setNonRealtime(true);
    juce::AudioBuffer<float> audio(2, 128);
    juce::MidiBuffer midi;
    auto settle = [&] {
        audio.clear();
        p.processBlock(audio, midi);
    };
    const auto packs = baselineNamPacks(p.library());
    auto folder = [&](int i) { return juce::File(juce::String(packs[size_t(i)].folder.wstring().c_str())); };
    juce::String first;
    {
        PedalProcessor::Edit compound(p, "Add connected pedal");
        first = p.addPedalNode(folder(0), true, false, -1, packs[0].id);
        check(p.editBoardPedal(first, 0), "Initial board insertion failed");
    }
    settle();
    check(p.chainSnapshot().size() == 1 && p.undoName() == "Add connected pedal", "Compound edit was split");
    const auto firstSlot = p.chainSnapshot().front().slotIndex;
    check(p.undo() && p.chainSnapshot().empty(), "Add undo failed");
    check(p.redo() && p.chainSnapshot().front().instanceID == first &&
              p.chainSnapshot().front().slotIndex == firstSlot,
          "Add redo changed identity");
    settle();
    setParameter(p, PedalProcessor::paramIDForSlot(firstSlot, "gain").toRawUTF8(), 73);
    p.openRouting();
    auto g = p.routingSnapshot();
    g.legacySwitch = false;
    juce::String freeError;
    check(p.commitRouting(g, freeError), freeError.toRawUTF8());
    auto original = g;
    for (auto &node : g.nodes) {
        node.x += 60;
        node.y += 30;
    }
    juce::String error;
    check(p.commitRouting(g, error, false), error.toRawUTF8());
    setParameter(p, "master_out", -3);
    check(p.undo(), "Move undo unavailable");
    check(p.routingSnapshot().edges == original.edges &&
              p.routingSnapshot().find(first.toStdString())->x == original.find(first.toStdString())->x,
          "Move undo changed wiring or failed position");
    check(p.parameters.getRawParameterValue("master_out")->load() == -3,
          "Undo overwrote unrelated automation");
    check(p.redo(), "Move redo failed");
    auto invalid = p.routingSnapshot();
    invalid.edges.push_back({"output", "input"});
    const auto historyName = p.undoName();
    check(!p.commitRouting(invalid, error) && p.undoName() == historyName,
          "Rejected graph created an undo step");
    p.routingAction({first.toStdString()}, 5);
    check(p.readSlotParameters(firstSlot).gain != 73, "Initialize fixture did not change gain");
    check(p.undo() && std::abs(p.readSlotParameters(firstSlot).gain - 73) < .01,
          "Initialize undo lost parameters");
    p.routingAction({first.toStdString()}, 2);
    check(p.chainSnapshot().empty(), "Delete failed");
    check(p.undo() && p.chainSnapshot().front().instanceID == first &&
              p.chainSnapshot().front().slotIndex == firstSlot &&
              std::abs(p.readSlotParameters(firstSlot).gain - 73) < .01,
          "Delete undo lost instance, slot or parameters");
    settle();
    const auto restoredGraph = p.routingSnapshot();
    p.clearWorkspace(true);
    check(p.chainSnapshot().empty() && p.routingSnapshot().edges.empty(), "Canvas clear failed");
    check(p.undo() && p.routingSnapshot().edges == restoredGraph.edges, "Clear undo lost graph");
    settle();
    check(p.canRedo(), "Clear redo missing");
    p.routingAction({first.toStdString()}, 1);
    check(!p.canRedo(), "New edit failed to discard redo branch");
    if (packs[0].supportsQualitySelection()) {
        p.setPedalNodeQuality(first, false);
        settle();
        check(!p.chainSnapshot().front().lite, "Quality change failed");
        check(p.undo(), "Quality undo failed");
        settle();
        check(p.chainSnapshot().front().lite, "Quality undo not restored");
    }
    p.replacePedalNodePack(first, folder(1), true, false, packs[1].id);
    settle();
    check(p.undo(), "Replacement undo failed");
    settle();
    check(p.chainSnapshot().front().info.id == packs[0].id &&
              p.chainSnapshot().front().slotIndex == firstSlot,
          "Replacement undo changed model identity or slot");
    p.setBoardMode(true);
    const auto second = p.addPedalNode(folder(1), true, false, -1, packs[1].id);
    check(p.editBoardPedal(second, 1), "Second insertion failed");
    settle();
    check(p.editBoardPedal(second, 0), "Board reorder failed");
    check(p.undo(), "Reorder undo failed");
    check(firstPath(p.routingSnapshot()).front().to != second.toStdString(), "Reorder undo kept new order");
    p.openRouting();
    previews.createDirectory();
    const auto preset = previews.getChildFile(juce::String::fromUTF8("我的 board.pedalboard"));
    check(p.savePreset(preset, error), error.toRawUTF8());
    const auto savedGraph = p.routingSnapshot();
    p.clearWorkspace(true);
    check(p.loadPreset(preset, error), error.toRawUTF8());
    settle();
    check(p.routingSnapshot().edges == savedGraph.edges && p.chainSnapshot().size() == 2,
          "Preset did not restore full topology");
    check(p.undo() && p.chainSnapshot().empty(), "Preset load cannot be undone as one step");
    check(p.redo(), "Preset redo failed");
    settle();
    PedalProcessor otherProject;
    otherProject.setPlayConfigDetails(2,2,48000,128); otherProject.prepareToPlay(48000,128); otherProject.setNonRealtime(true);
    const auto globalPath = p.libraryPath();
    check(otherProject.loadPreset(preset, error), error.toRawUTF8());
    check(otherProject.routingSnapshot().edges == savedGraph.edges && otherProject.chainSnapshot().size() == 2 &&
          otherProject.libraryPath() == globalPath, "Cross-instance preset lost topology or changed global library");
    for (int i = 0; i < 40; ++i) {
        audio.clear(); otherProject.processBlock(audio,midi);
        const auto snap = otherProject.chainSnapshot();
        if (std::none_of(snap.begin(), snap.end(), [](const auto &n){ return n.loading; })) break;
        juce::Thread::sleep(5);
    }
    for (const auto &node : otherProject.chainSnapshot())
        check(!node.loading && !node.failed,
              ("Cross-instance preset failed model restore: id=" + node.info.id + " loading=" +
               std::to_string(node.loading) + " failed=" + std::to_string(node.failed) + " err=" + node.error.toStdString()).c_str());
    auto brokenXml = juce::XmlDocument::parse(preset);
    auto brokenTree = juce::ValueTree::fromXml(*brokenXml->getFirstChildElement());
    auto missing = brokenTree.getChildWithName("ChainGraph").getChild(0);
    missing.setProperty("packID", "missing-unique-pack", nullptr);
    missing.setProperty("captureFolder", previews.getChildFile("no pack").getFullPathName(), nullptr);
    auto writeTree = [&](juce::ValueTree tree) {
        juce::XmlElement wrapper("PedalLabPreset");
        wrapper.setAttribute("version", 1);
        wrapper.addChildElement(tree.createXml().release());
        check(previews.getChildFile("invalid.pedalboard").replaceWithText(wrapper.toString()),
              "Cannot write fixture");
    };
    writeTree(brokenTree);
    const auto validEdges = p.routingSnapshot().edges;
    check(!p.loadPreset(previews.getChildFile("invalid.pedalboard"), error) && error.isNotEmpty() &&
              p.routingSnapshot().edges == validEdges && p.chainSnapshot().size() == 2,
          "Missing pack damaged running board");
    auto invalidTree = juce::ValueTree::fromXml(*brokenXml->getFirstChildElement());
    auto chain = invalidTree.getChildWithName("ChainGraph");
    chain.getChild(1).setProperty("slotIndex", chain.getChild(0)["slotIndex"], nullptr);
    writeTree(invalidTree);
    check(!p.loadPreset(previews.getChildFile("invalid.pedalboard"), error) &&
              p.routingSnapshot().edges == validEdges,
          "Malformed preset changed running board");
    auto relocated = juce::ValueTree::fromXml(*brokenXml->getFirstChildElement());
    for (auto child : relocated.getChildWithName("ChainGraph"))
        child.setProperty("captureFolder", previews.getChildFile("old computer path").getFullPathName(), nullptr);
    writeTree(relocated);
    check(p.loadPreset(previews.getChildFile("invalid.pedalboard"), error), "Preset did not resolve moved packs by stable ID");
    settle();
    auto invalidParameter = juce::ValueTree::fromXml(*brokenXml->getFirstChildElement());
    invalidParameter.getChildWithProperty("id", "input").setProperty("value", "not-a-number", nullptr);
    writeTree(invalidParameter);
    check(!p.loadPreset(previews.getChildFile("invalid.pedalboard"), error) && p.routingSnapshot().edges == validEdges,
          "Invalid parameter changed board");
    check(!p.savePreset(previews.getChildFile("invalid.pedalboard").getChildFile("blocked"), error),
          "Preset write failure hidden");
    juce::MemoryBlock state;
    p.getStateInformation(state);
    p.setStateInformation(state.getData(), int(state.getSize()));
    check(!p.canUndo() && !p.canRedo(), "Host session restore retained unrelated edit history");
    for (int i = 0; i < 70; ++i) {
        auto move = p.routingSnapshot();
        move.nodes.front().x += 1;
        check(p.commitRouting(move, error, false), error.toRawUTF8());
    }
    int undoCount = 0;
    while (p.undo())
        ++undoCount;
    check(undoCount == 64, "History must be bounded to 64 transactions");
    PedalEditor editor(p);
    auto *undo = dynamic_cast<juce::TextButton *>(findComponent(editor, "workspace-undo"));
    auto *redo = dynamic_cast<juce::TextButton *>(findComponent(editor, "workspace-redo"));
    check(undo && redo && findComponent(editor, "workspace-presets"), "Workspace controls missing");
    redo->onClick();
    check(p.canUndo(), "Redo UI did not restore edit");
    check(editor.keyPressed(juce::KeyPress('Z', juce::ModifierKeys::ctrlModifier, 0)),
          "Undo shortcut not handled");
    editor.setSize(1020, 740);
    auto image = editor.createComponentSnapshot(editor.getLocalBounds());
    auto stream = previews.getChildFile("workspace-minimum.png").createOutputStream();
    check(stream != nullptr, "Cannot write workspace preview");
    stream->setPosition(0);
    stream->truncate();
    check(juce::PNGImageFormat().writeImageToStream(image, *stream),
          "Workspace preview failed");
    auto *settings = dynamic_cast<juce::TextButton *>(findComponent(editor, "settings-open"));
    check(settings && settings->isVisible() && settings->onClick, "Settings entry missing");
    settings->onClick();
    auto *dialog = findComponent(editor, "settings-dialog");
    auto *pathField = dynamic_cast<juce::TextEditor *>(findComponent(editor, "settings-library-path"));
    check(dialog && dialog->isVisible() && pathField && pathField->isVisible() &&
              juce::File(pathField->getText()) == juce::File(p.libraryPath()),
          "Settings did not show the current Library");
    for (auto id : {"settings-choose-folder", "settings-refresh-library", "settings-open-library"})
        check(findComponent(*dialog, id) && findComponent(*dialog, id)->isVisible(),
              "Library action missing from Settings");
    check(!findComponent(*dialog, "settings-audio")->isVisible(), "Hosted editor exposed standalone audio settings");
    auto settingsImage = editor.createComponentSnapshot(editor.getLocalBounds());
    auto settingsStream = previews.getChildFile("workspace-settings.png").createOutputStream();
    check(settingsStream && settingsStream->setPosition(0) && settingsStream->truncate().wasOk() &&
              juce::PNGImageFormat().writeImageToStream(settingsImage, *settingsStream),
          "Settings preview failed");
    check(editor.keyPressed(juce::KeyPress(juce::KeyPress::escapeKey)) && !dialog->isVisible(),
          "Escape did not dismiss Settings");

    juce::AudioDeviceManager devices;
    juce::Value mutedInput(true);
    bool requestedSave = false;
    PedalProcessor standaloneProcessor;
    PedalEditor standaloneEditor(standaloneProcessor);
    standaloneEditor.setSize(1020, 740);
    SettingsPanel::Standalone services;
    services.devices = &devices;
    services.inputs = 1;
    services.outputs = 2;
    services.muteInput = &mutedInput;
    services.saveState = [&requestedSave] { requestedSave = true; };
    standaloneEditor.attachStandalone(std::move(services));
    auto click = [&](const char *id) {
        auto *button = dynamic_cast<juce::TextButton *>(findComponent(standaloneEditor, id));
        check(button && button->isVisible() && button->onClick, id);
        button->onClick();
    };
    click("settings-open");
    click("settings-audio");
    auto *audioPage = findComponent(standaloneEditor, "settings-audio-page");
    auto *mute = dynamic_cast<juce::ToggleButton *>(findComponent(standaloneEditor, "settings-mute-input"));
    check(audioPage && audioPage->isVisible() && mute && mute->getToggleState(), "Audio Settings did not bind input mute");
    auto audioPreview = previews.getChildFile("workspace-audio-settings.png").createOutputStream();
    check(audioPreview && audioPreview->setPosition(0) && audioPreview->truncate().wasOk() &&
              juce::PNGImageFormat().writeImageToStream(
                  standaloneEditor.createComponentSnapshot(standaloneEditor.getLocalBounds()), *audioPreview),
          "Standalone Audio Settings preview failed");
    mute->setToggleState(false, juce::sendNotificationSync);
    check(!bool(mutedInput.getValue()), "Audio Settings did not update input mute");
    click("settings-session");
    auto sessionPreview = previews.getChildFile("workspace-session-settings.png").createOutputStream();
    check(sessionPreview && sessionPreview->setPosition(0) && sessionPreview->truncate().wasOk() &&
              juce::PNGImageFormat().writeImageToStream(
                  standaloneEditor.createComponentSnapshot(standaloneEditor.getLocalBounds()), *sessionPreview),
          "Standalone Session Settings preview failed");
    click("settings-save-state");
    check(requestedSave && !audioPage->isVisible(), "Session Settings did not route to standalone state action");
    click("settings-done");
    check(!findComponent(standaloneEditor, "settings-dialog")->isVisible(), "Done did not dismiss Settings");
    std::cout << "PASS workspace: compound add, layout, rejected edits, unrelated automation, "
                 "initialize/delete/clear/quality/replace/reorder undo, stable identity, preset roundtrip, "
                 "missing packs, malformed input, bounded history, host restore and UI"
              << std::endl;
}
