#include "PluginEditor.h"
#include "PedalHardwareRenderer.h"
#include "RoutingCanvas.h"
#include <algorithm>
#include <cmath>

PedalEditor::PedalEditor(PedalProcessor &p) : AudioProcessorEditor(p), processor(p) {
    setLookAndFeel(&look);
    boardWoodTexture = pedal::hardware::makeWoodTexture();
    addMouseListener(this, true);
    setComponentID("pedal-editor");
    setSize(1240, 820);
    setResizable(true, true);
    setResizeLimits(1020, 740, 1920, 1200);

    for (auto *s : {&inputTrimKnob, &masterOutKnob}) {
        addAndMakeVisible(s);
        s->setSliderStyle(juce::Slider::RotaryHorizontalVerticalDrag);
        s->setTextBoxStyle(juce::Slider::TextBoxRight, false, 58, 20);
        s->setTextValueSuffix(" dB");
        s->setDoubleClickReturnValue(true, 0.0);
    }
    inputTrimAtt = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(
        processor.parameters, "input", inputTrimKnob);
    masterOutAtt = std::make_unique<juce::AudioProcessorValueTreeState::SliderAttachment>(
        processor.parameters, "master_out", masterOutKnob);

    for (auto *c : std::initializer_list<juce::Component *>{
             &settingsButton, &statusLabel, &defaultLiteToggle, &boardViewport}) {
        addAndMakeVisible(c);
    }

    for (auto *button : {&undoButton, &redoButton, &presetsButton})
        addAndMakeVisible(button);
    undoButton.setComponentID("workspace-undo");
    redoButton.setComponentID("workspace-redo");
    presetsButton.setComponentID("workspace-presets");
    undoButton.onClick = [this] {
        if (processor.undo())
            syncWorkspaceView();
    };
    redoButton.onClick = [this] {
        if (processor.redo())
            syncWorkspaceView();
    };
    presetsButton.onClick = [this] {
        const auto presetDirectory = juce::File::getSpecialLocation(juce::File::userDocumentsDirectory)
                                         .getChildFile("Pedal Lab")
                                         .getChildFile("Presets");
        juce::PopupMenu menu;
        menu.addItem(1, "Load board preset...");
        menu.addItem(2, "Save board preset...");
        menu.addItem(3, "Open Presets Folder");
        juce::PopupMenu saved;
        juce::Array<juce::File> presetFiles;
        if (presetDirectory.isDirectory())
            presetDirectory.findChildFiles(presetFiles, juce::File::findFiles, false, "*.pedalboard");
        std::sort(presetFiles.begin(), presetFiles.end(), [](const juce::File &a, const juce::File &b) {
            return a.getLastModificationTime() > b.getLastModificationTime();
        });
        const int maxQuickPresets = std::min(20, presetFiles.size());
        for (int i = 0; i < maxQuickPresets; ++i)
            saved.addItem(1000 + i, presetFiles[i].getFileNameWithoutExtension());
        if (maxQuickPresets > 0)
            menu.addSubMenu("Quick Load", saved);
        else
            menu.addItem(4, "Quick Load (no saved presets)", false);
        menu.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(&presetsButton),
                           [safe = juce::Component::SafePointer<PedalEditor>(this), presetFiles, presetDirectory](
                               int result) {
                               if (safe && result > 0)
                                   if (result == 1 || result == 2)
                                       safe->choosePreset(result == 2);
                                   else if (result == 3)
                                       presetDirectory.createDirectory(), presetDirectory.startAsProcess();
                                   else if (result >= 1000 && result < 1000 + presetFiles.size()) {
                                       juce::String error;
                                       const auto file = presetFiles[result - 1000];
                                       if (safe->processor.loadPreset(file, error)) {
                                           safe->syncWorkspaceView();
                                           safe->workspaceNotice = "Board preset loaded: " + file.getFileName();
                                       } else {
                                           safe->workspaceNotice = error;
                                       }
                                       safe->timerCallback();
                                   }
                           });
    };

    boardViewport.setComponentID("pedalboard-viewport");
    boardContent.setComponentID("pedalboard-content");
    boardScene.setComponentID("pedalboard-scene");
    boardContent.addAndMakeVisible(boardScene);
    boardViewport.onZoomWheel = [this](const juce::MouseEvent &event, const juce::MouseWheelDetails &wheel) {
        if (std::abs(wheel.deltaY) < 1.e-6f || drag.pending)
            return;
        setBoardZoom(boardZoom * std::exp(wheel.deltaY * .8f), event.getEventRelativeTo(this).getPosition());
    };
    for (auto *button : {&zoomOutButton, &zoomResetButton, &zoomInButton, &zoomFitButton})
        addAndMakeVisible(button);
    zoomOutButton.onClick = [this] {
        setBoardZoom(boardZoom / 1.15f, boardViewport.getBounds().getCentre());
    };
    zoomInButton.onClick = [this] { setBoardZoom(boardZoom * 1.15f, boardViewport.getBounds().getCentre()); };
    zoomResetButton.onClick = [this] { setBoardZoom(1.f, boardViewport.getBounds().getCentre()); };
    zoomFitButton.onClick = [this] { fitBoard(); };
    zoomOutButton.setTooltip("Zoom out; Ctrl+wheel to zoom; plain wheel to edit knobs or scroll blank space");
    zoomResetButton.setTooltip("Reset board zoom to 100%");
    zoomFitButton.setTooltip("Fit the complete pedalboard");
    zoomResetButton.setComponentID("board-zoom-reset");
    zoomFitButton.setComponentID("board-zoom-fit");
    boardViewport.setViewedComponent(&boardContent, false);
    boardViewport.setScrollBarsShown(true, true);
    boardViewport.setScrollOnDragMode(juce::Viewport::ScrollOnDragMode::never);

    defaultLiteToggle.setToggleState(processor.liteQuality(), juce::dontSendNotification);
    defaultLiteToggle.setColour(juce::ToggleButton::textColourId, pedal::ui::colour::ink);
    for (auto *button : {&undoButton, &redoButton, &presetsButton,
                         &zoomOutButton, &zoomResetButton, &zoomInButton, &zoomFitButton})
        button->getProperties().set("ui", "flat");
    routingButton.getProperties().set("ui", "ghost");
    statusLabel.setFont(pedal::ui::text(12.5f));
    statusLabel.setColour(juce::Label::textColourId, pedal::ui::colour::inkSoft);
    statusLabel.setMinimumHorizontalScale(.85f);

    settingsButton.setComponentID("settings-open");
    settingsButton.getProperties().set("ui", "ghost");
    settingsButton.onClick = [this] { showSettings(); };

    addSlotCard = std::make_unique<EmptyAddSlotCard>();
    boardScene.addAndMakeVisible(*addSlotCard);
    addSlotCard->onClicked = [this](juce::Component *target) { showQuickAddPopup(target); };
    parallelMixerCard = std::make_unique<ParallelMixerCard>(processor);
    boardScene.addChildComponent(*parallelMixerCard);
    addAndMakeVisible(libraryViewport);
    libraryViewport.setViewedComponent(&libraryContent, false);
    libraryViewport.setScrollBarsShown(true, false);
    libraryViewport.setScrollOnDragMode(juce::Viewport::ScrollOnDragMode::never);
    addChildComponent(optionsMenu);
    optionsMenu.onAction = [this](int action) {
        const auto id = menuInstanceID;
        optionsMenu.setVisible(false);
        if (routingCanvas && routingCanvas->isVisible()) {
            auto ids = routingCanvas->selection();
            if (std::find(ids.begin(), ids.end(), id.toStdString()) != ids.end())
                routingCanvas->applySelectionAction(action);
            else
                processor.routingAction({id.toStdString()}, action);
        } else
            processor.routingAction({id.toStdString()}, action);
        repaint();
    };
    routingCanvas = std::make_unique<RoutingCanvas>(processor);
    addChildComponent(*routingCanvas);
    addAndMakeVisible(clearButton);
    clearButton.setComponentID("clear-workspace");
    clearButton.onClick = [this] {
        processor.clearWorkspace(routingCanvas->isVisible());
        optionsMenu.setVisible(false);
        routingCanvas->refresh();
        lastChainSignature.clear();
        rebuildBoardIfNeeded();
        repaint();
    };
    addAndMakeVisible(routingButton);
    routingButton.setComponentID("routing-toggle");
    routingButton.onClick = [this] {
        bool show = !routingCanvas->isVisible();
        if (show) {
            processor.openRouting();
            routingCanvas->refresh();
        } else
            processor.setBoardMode(true);
        drag = {};
        optionsMenu.setVisible(false);
        routingCanvas->setVisible(show);
        clearButton.setButtonText(show ? "Clear canvas" : "Clear board");
        rebuildLibraryCards();
        boardViewport.setVisible(!show);
        routingButton.setButtonText(show ? "Pedalboard" : "Routing");
        lastChainSignature.clear();
        rebuildBoardIfNeeded();
        resized();
        if (show)
            routingCanvas->fit();
        repaint();
    };
    routingCanvas->onPedalActions = [this](juce::String id, juce::Point<int> p) {
        openActions(id, getLocalPoint(routingCanvas.get(), p));
        optionsMenu.toFront(false);
    };
    routingCanvas->onDismissActions = [this] { optionsMenu.setVisible(false); };
    if (processor.routingSnapshot().enabled && !processor.routingSnapshot().boardMode) {
        routingCanvas->setVisible(true);
        boardViewport.setVisible(false);
        routingButton.setButtonText("Pedalboard");
    }
    clearButton.setButtonText(routingCanvas->isVisible() ? "Clear canvas" : "Clear board");
    for (auto *c : std::initializer_list<juce::Component *>{&librarySearch, &libraryGrouping, &libraryFilter})
        addAndMakeVisible(c);
    librarySearch.setComponentID("library-search");
    for (auto *filter : std::initializer_list<juce::Component *>{&librarySearch, &libraryGrouping, &libraryFilter})
        filter->getProperties().set("ui", "library-filter");
    librarySearch.setFont(pedal::ui::text(13.f));
    librarySearch.setIndents(28, 0);
    librarySearch.setJustification(juce::Justification::centredLeft);
    librarySearch.setTextToShowWhenEmpty("Search pedals and tools...", pedal::ui::colour::muted);
    libraryGrouping.setComponentID("library-grouping");
    libraryGrouping.addItem("By manufacturer", 1);
    libraryGrouping.addItem("By effect type", 2);
    libraryGrouping.setSelectedId(1, juce::dontSendNotification);
    libraryFilter.setComponentID("library-filter");
    librarySearch.onTextChange = [this] {
        rebuildLibraryCards();
        repaint(librarySearch.getBounds().expanded(2));
    };
    libraryGrouping.onChange = [this] { rebuildLibraryCards(); };
    libraryFilter.onChange = [this] { rebuildLibraryCards(); };
    refreshLibrary();
    rebuildBoardIfNeeded();
    timerCallback();
    // setSize runs before the canvas and board children are constructed. Lay
    // them out again so reopening a saved canvas is visible before any resize.
    resized();
    if (routingCanvas->isVisible())
        routingCanvas->fit();
    startTimerHz(20);
}

PedalEditor::~PedalEditor() {
    removeMouseListener(this);
    settingsPanel.reset();
    setLookAndFeel(nullptr);
}

void PedalEditor::attachStandalone(SettingsPanel::Standalone services) {
    standalone = std::move(services);
    minimiseWindow.reset(look.createDocumentWindowButton(juce::DocumentWindow::minimiseButton));
    closeWindow.reset(look.createDocumentWindowButton(juce::DocumentWindow::closeButton));
    minimiseWindow->onClick = standalone.minimise;
    closeWindow->onClick = standalone.close;
    addAndMakeVisible(*minimiseWindow);
    addAndMakeVisible(*closeWindow);
    resized();
}

void PedalEditor::showSettings() {
    if (!settingsPanel) {
        settingsPanel = std::make_unique<SettingsPanel>(standalone);
        settingsPanel->onDismiss = [this] { dismissSettings(); };
        settingsPanel->chooseFolder.onClick = [this] { chooseLibraryFolder(); };
        settingsPanel->refresh.onClick = [this] { refreshLibrary(); };
        settingsPanel->openFolder.onClick = [this] { juce::File(processor.libraryPath()).startAsProcess(); };
        addChildComponent(*settingsPanel);
    }
    drag = {};
    optionsMenu.setVisible(false);
    settingsPanel->setLibraryFolder(juce::File(processor.libraryPath()), libraryError);
    settingsPanel->setBounds(getLocalBounds());
    settingsPanel->setVisible(true);
    settingsPanel->toFront(false);
    if (isShowing())
        settingsPanel->grabKeyboardFocus();
}

void PedalEditor::dismissSettings() {
    settingsPanel->setVisible(false);
    if (isShowing())
        settingsButton.grabKeyboardFocus();
}

void PedalEditor::chooseLibraryFolder() {
    chooser = std::make_unique<juce::FileChooser>("Choose the Pedal Pack folder", juce::File(processor.libraryPath()));
    chooser->launchAsync(
        juce::FileBrowserComponent::openMode | juce::FileBrowserComponent::canSelectDirectories,
        [safe = juce::Component::SafePointer<PedalEditor>(this)](const juce::FileChooser &fc) {
            if (safe && fc.getResult().isDirectory()) {
                safe->processor.setLibrary(fc.getResult());
                safe->refreshLibrary();
            }
        });
}

void PedalEditor::refreshLibrary() {
    lastLibraryPath = processor.libraryPath();
    try {
        std::vector<std::string> errors;
        libraryEntries = processor.library(&errors);
        for (auto kind :
             {pedal::routing::Kind::Splitter, pedal::routing::Kind::Mixer, pedal::routing::Kind::MonoSum}) {
            pedal::PackInfo tool;
            tool.id = "tool-" + std::to_string(int(kind));
            tool.name = pedal::routing::name(kind);
            tool.manufacturer = "Pedal Lab Factory";
            tool.effectTypes = {"Tools"};
            tool.builtinTool = int(kind);
            libraryEntries.push_back(tool);
        }
        const auto filter = libraryFilter.getText();
        libraryFilter.clear(juce::dontSendNotification);
        libraryFilter.addItem("All types", 1);
        std::set<std::string> categories;
        for (const auto &entry : libraryEntries)
            for (const auto &type : entry.effectTypes)
                categories.insert(type);
        int category = 2;
        for (const auto &type : categories)
            libraryFilter.addItem(type, category++);
        libraryFilter.setSelectedId(1, juce::dontSendNotification);
        for (int i = 0; i < libraryFilter.getNumItems(); ++i)
            if (libraryFilter.getItemText(i) == filter)
                libraryFilter.setSelectedItemIndex(i, juce::dontSendNotification);
        libraryError.clear();
        for (const auto &e : errors)
            libraryError += juce::String::fromUTF8(e.c_str()) + "; ";

        rebuildLibraryCards();
        lastChainSignature.clear();
    } catch (const std::exception &e) {
        libraryError = e.what();
    }
    if (settingsPanel)
        settingsPanel->setLibraryFolder(juce::File(processor.libraryPath()), libraryError);
}

void PedalEditor::rebuildBoardIfNeeded() {
    if (drag.pending)
        return;
    const auto snaps = displaySnapshots();
    juce::String sig = processor.isSplitEnabled() ? "PAR|" : "SER|";
    for (const auto &sn : snaps) {
        sig += sn.instanceID + ":" + juce::String(sn.slotIndex) + ":" +
               juce::String(static_cast<int>(sn.branch)) + ":" + juce::String::fromUTF8(sn.info.id.c_str()) +
               ":" + (sn.lite ? "L" : "F") + ":" + (sn.rawMode ? "R" : "P") +
               ":" + (sn.failed ? "E" : "K") + ":" + (sn.loading ? "B" : "I") + ":" + sn.userFile + ":" + sn.error + "|";
    }
    if (sig == lastChainSignature && pedalBoxes.size() == snaps.size())
        return;
    lastChainSignature = sig;

    if (!snaps.empty()) {
        const bool foundSel = std::any_of(snaps.begin(), snaps.end(),
                                          [&](const auto &s) { return s.instanceID == selectedInstanceID; });
        if (!foundSel)
            selectedInstanceID = snaps.front().instanceID;
    } else {
        selectedInstanceID.clear();
    }

    pedalBoxes.clear();
    const int total = static_cast<int>(snaps.size());
    for (int i = 0; i < total; ++i) {
        auto box = std::make_unique<PedalStompboxComponent>(processor, snaps[i], libraryEntries, i, total);
        box->setSelected(snaps[i].instanceID == selectedInstanceID);
        box->onSelect = [this](const juce::String &id) {
            selectedInstanceID = id;
            for (auto &pb : pedalBoxes)
                pb->setSelected(pb->instanceID() == selectedInstanceID);
            repaint();
        };
        box->onReorderStep = [this](const juce::String &id, int delta) {
            const auto cur = processor.chainSnapshot();
            for (int k = 0; k < static_cast<int>(cur.size()); ++k) {
                if (cur[k].instanceID == id) {
                    processor.movePedalNode(id, k + delta);
                    break;
                }
            }
        };
        box->onDragReorderFinish = [this](const juce::String &id, int screenX) {
            int targetIdx = 0;
            for (int k = 0; k < static_cast<int>(pedalBoxes.size()); ++k) {
                const auto pbScreen = pedalBoxes[k]->getScreenBounds();
                if (screenX > pbScreen.getCentreX())
                    targetIdx = k + 1;
            }
            const int clamped =
                std::clamp(targetIdx, 0, std::max(0, static_cast<int>(pedalBoxes.size()) - 1));
            processor.movePedalNode(id, clamped);
        };
        box->onDuplicate = [this](const juce::String &id) {
            const auto dup = processor.duplicatePedalNode(id);
            if (dup.isNotEmpty())
                selectedInstanceID = dup;
        };
        box->onRemove = [this](const juce::String &id) { processor.removePedalNode(id); };
        box->onReplaceModel = [this](const juce::String &id, const pedal::PackInfo &pack) {
            processor.replacePedalNodePack(id, juce::File(juce::String(pack.folder.wstring().c_str())),
                                           defaultLiteToggle.getToggleState(), false,
                                           juce::String::fromUTF8(pack.id.c_str()));
        };
        boardScene.addAndMakeVisible(*box);
        pedalBoxes.push_back(std::move(box));
    }

    layoutBoardContent();
    refreshOptionsMenu();
    repaint();
}

void PedalEditor::layoutBoardContent() {
    if (!parallelMixerCard || !addSlotCard)
        return;
    const int viewH = std::max(540, boardViewport.getHeight() - 14);
    const bool split = processor.isSplitEnabled() && !processor.routingSnapshot().boardMode;
    parallelMixerCard->setVisible(split);
    int x = 24;
    const auto snaps = displaySnapshots();
    for (const auto &sn : snaps)
        for (auto &pb : pedalBoxes)
            if (pb->instanceID() == sn.instanceID) {
                const float rawRatio = pb->aspectRatio();
                const int maxPh = std::min(460, viewH - 24);
                int pw = 240, ph = maxPh;
                if (rawRatio <= 1.5f) {
                    const float ratio = std::clamp(rawRatio, .45f, 1.5f);
                    pw = std::clamp(static_cast<int>(ph * ratio) + 40, 240, 440);
                } else {
                    const float clamped = std::clamp(rawRatio, 1.5f, 12.f);
                    pw = std::clamp(static_cast<int>(260.f * std::min(clamped, 3.6f)) + 40, 440, 960);
                    ph = std::clamp(static_cast<int>((pw - 40) / clamped) + 64, 150, maxPh);
                }
                pb->setBounds(x, (viewH - ph) / 2, pw, ph);
                x += pw + 20;
            }
    if (split) {
        parallelMixerCard->setBounds(x, (viewH - 510) / 2, 230, 510);
        x += 250;
    }
    addSlotCard->setSlotSummary(static_cast<int>(processor.chainSnapshot().size()), PedalProcessor::numSlots);
    addSlotCard->setBounds(x, (viewH - 250) / 2, 170, 250);
    x += 190;
    boardNaturalWidth = x + 24;
    const int sceneW =
        std::max(static_cast<int>(std::ceil(boardViewport.getWidth() / boardZoom)), boardNaturalWidth);
    boardScene.setBounds(0, 0, sceneW, viewH);
    const int pixelH =
        std::max(boardViewport.getHeight() - 14, static_cast<int>(std::ceil(viewH * boardZoom)));
    const float offsetY = std::max(0.f, (pixelH - viewH * boardZoom) * .5f);
    boardScene.setTransform(juce::AffineTransform::scale(boardZoom).translated(0, offsetY));
    boardContent.setSize(static_cast<int>(std::ceil(sceneW * boardZoom)), pixelH);
    getProperties().set("boardZoom", boardZoom);
    zoomResetButton.setButtonText(juce::String(static_cast<int>(std::lround(boardZoom * 100.f))) + "%");
}

void PedalEditor::setBoardZoom(float zoom, juce::Point<int> anchor) {
    if (drag.pending)
        return;
    zoom = std::clamp(zoom, .20f, 2.f);
    if (std::abs(zoom - boardZoom) < 1.e-5f)
        return;
    const auto logical = boardScene.getLocalPoint(this, anchor.toFloat());
    const auto local = boardViewport.getLocalPoint(this, anchor.toFloat());
    boardZoom = zoom;
    optionsMenu.setVisible(false);
    layoutBoardContent();
    const auto transformed = boardContent.getLocalPoint(&boardScene, logical);
    boardViewport.setViewPosition(std::max(0, static_cast<int>(std::lround(transformed.x - local.x))),
                                  std::max(0, static_cast<int>(std::lround(transformed.y - local.y))));
    repaint();
}
void PedalEditor::fitBoard() {
    if (drag.pending || boardNaturalWidth <= 0)
        return;
    const float zoom = std::min((boardViewport.getWidth() - 20.f) / boardNaturalWidth,
                                (boardViewport.getHeight() - 24.f) / 540.f);
    setBoardZoom(std::min(1.f, zoom), boardViewport.getBounds().getCentre());
    boardViewport.setViewPosition(0, 0);
}

void PedalEditor::openActions(const juce::String &id, juce::Point<int> position) {
    selectedInstanceID = id;
    menuInstanceID = id;
    for (auto &box : pedalBoxes)
        box->setSelected(box->instanceID() == id);
    optionsMenu.setBounds(std::clamp(position.x, 4, std::max(4, getWidth() - 336)),
                          std::clamp(position.y, 4, std::max(4, getHeight() - 142)), 332, 140);
    refreshOptionsMenu();
    optionsMenu.setVisible(true);
    optionsMenu.toFront(false);
    if (optionsMenu.getPeer() != nullptr)
        optionsMenu.grabKeyboardFocus();
    repaint();
}
void PedalEditor::refreshOptionsMenu() {
    if (menuInstanceID.isEmpty())
        return;
    const auto nodes = processor.chainSnapshot();
    const auto it = std::find_if(nodes.begin(), nodes.end(),
                                 [&](const auto &n) { return n.instanceID == menuInstanceID; });
    if (it == nodes.end()) {
        const auto graph = processor.routingSnapshot();
        if (const auto *n = graph.find(menuInstanceID.toStdString())) {
            optionsMenu.setState(n->bypass, false, false);
            return;
        }
        optionsMenu.setVisible(false);
        return;
    }
    optionsMenu.setState(!processor.readSlotParameters(it->slotIndex).enabled, !it->lite,
                         !it->loading && it->info.supportsQualitySelection());
}

void PedalEditor::resized() {
    const int w = getWidth();
    // Header: gain, edit history, settings and standalone window controls.
    inputTrimKnob.setBounds(198, 10, 120, 38);
    masterOutKnob.setBounds(366, 10, 120, 38);
    undoButton.setBounds(512, 14, 52, 30);
    redoButton.setBounds(566, 14, 52, 30);
    presetsButton.setBounds(620, 14, 84, 30);
    settingsButton.setBounds(w - (closeWindow ? 169 : 110), 14, 92, 30);
    if (closeWindow && minimiseWindow) {
        minimiseWindow->setBounds(w - 72, 14, 30, 30);
        closeWindow->setBounds(w - 38, 14, 30, 30);
    }
    // Toolbar: quality, zoom group, view switch, clear, status field.
    defaultLiteToggle.setBounds(16, 64, 128, 30);
    zoomOutButton.setBounds(158, 67, 28, 24);
    zoomResetButton.setBounds(188, 67, 56, 24);
    zoomInButton.setBounds(246, 67, 28, 24);
    zoomFitButton.setBounds(276, 67, 52, 24);
    routingButton.setBounds(344, 64, 104, 30);
    clearButton.setBounds(456, 64, 104, 30);
    statusBounds = {572, 64, std::max(40, w - 588), 30};
    statusLabel.setBounds(statusBounds.withTrimmedLeft(24).withTrimmedRight(6));
    routingBarBounds = {16, getHeight() - 134, w - 32, 118};
    getProperties().set("routingArea", routingBarBounds.toString());
    const int top = 106, h = routingBarBounds.getY() - top - 10;
    sidebarBounds = {16, top, 222, h};
    librarySearch.setBounds(26, top + 32, 202, 28);
    libraryGrouping.setBounds(26, top + 66, 202, 26);
    libraryFilter.setBounds(26, top + 96, 202, 26);
    libraryViewport.setBounds(22, top + 132, 214, std::max(40, h - 136));
    layoutLibrary();
    boardViewport.setBounds(248, top, w - 264, h);
    if (routingCanvas)
        routingCanvas->setBounds(boardViewport.getBounds());
    optionsMenu.setVisible(false);
    layoutBoardContent();
    if (settingsPanel)
        settingsPanel->setBounds(getLocalBounds());
}

void PedalEditor::paint(juce::Graphics &g) {
    namespace ui = pedal::ui;
    using namespace pedal::ui::colour;
    ui::fillWindow(g, getLocalBounds());

    ui::drawHeader(g, getLocalBounds().withHeight(58));
    ui::drawLogo(g, {18.f, 9.f, 150.f, 40.f}, JucePlugin_VersionString);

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
    group({&undoButton, &redoButton, &presetsButton});
    group({&zoomOutButton, &zoomResetButton, &zoomInButton, &zoomFitButton});

    ui::drawInsetField(g, statusBounds.toFloat());
    ui::drawStatusDot(g, {statusBounds.getX() + 13.f, statusBounds.toFloat().getCentreY()},
                      libraryError.isNotEmpty() ? danger : processor.catchingUp ? brandBlue : signal);

    // Library drawer.
    ui::drawPanel(g, sidebarBounds.toFloat(), 12.f, librarySurface, libraryEdge);
    ui::drawCaps(g, "Pedal Library", {sidebarBounds.getX() + 12, sidebarBounds.getY() + 8, 140, 18}, signal, 9.5f);
    g.setColour(inkSoft);
    g.setFont(ui::numeric(11.f));
    g.drawText(juce::String(static_cast<int>(libraryEntries.size())) + " items",
               sidebarBounds.getRight() - 72, sidebarBounds.getY() + 8, 60, 18, juce::Justification::centredRight);
    g.setColour(libraryDivider);
    g.drawHorizontalLine(sidebarBounds.getY() + 28, sidebarBounds.getX() + 10.f, sidebarBounds.getRight() - 10.f);
    g.drawHorizontalLine(sidebarBounds.getY() + 128, sidebarBounds.getX() + 10.f, sidebarBounds.getRight() - 10.f);

    // Stage: the wooden board (pedalboard view) or the dark routing bench (canvas view).
    const auto stage = boardViewport.getBounds().toFloat();
    ui::drawStageShadow(g, stage);
    if (boardViewport.isVisible())
        pedal::hardware::drawWoodenStage(g, stage, boardWoodTexture);
    else {
        g.setColour(inset);
        g.fillRoundedRectangle(stage, 12.f);
    }

    // Signal path bar with live meters.
    ui::drawPanel(g, routingBarBounds.toFloat(), 12.f);
    g.setColour(line);
    g.drawHorizontalLine(routingBarBounds.getBottom() - 36, routingBarBounds.getX() + 14.f,
                         routingBarBounds.getRight() - 14.f);

    const auto snaps = displaySnapshots();
    const auto route = processor.routingSnapshot();
    if (route.enabled && !route.boardMode &&
        (!route.legacySwitch || (routingCanvas && routingCanvas->isVisible()))) {
        routingNodeHitBoxes.clear();
        routingUtilities.clear();
        routingInputBox = {};
        routingOutputBox = {};
        routingMixerHitBox = {};
        auto note = routingBarBounds.reduced(18).withHeight(42);
        ui::drawCaps(g, route.legacySwitch ? "Routing view" : "Free routing", note.removeFromTop(16), brandBlue, 9.f);
        g.setColour(inkSoft);
        g.setFont(ui::text(13.f));
        g.drawText(route.legacySwitch
                       ? "Existing serial / A-B automation remains active until you edit a connection."
                       : juce::String(int(route.nodes.size())) + " nodes / " + juce::String(int(route.edges.size())) +
                             " cables. Open Routing to edit connections.",
                   note, juce::Justification::centredLeft);
    } else
        drawRoutingGraph(g, snaps);

    const int meterY = routingBarBounds.getBottom() - 30;
    ui::drawMeter(g, {routingBarBounds.getX() + 18, meterY, 200, 20}, "In", processor.inputPeak.load());
    ui::drawMeter(g, {routingBarBounds.getX() + 246, meterY, 200, 20}, "Out", processor.outputPeak.load());
    ui::drawStat(g, {routingBarBounds.getRight() - 136, meterY, 120, 20}, "Slots",
                 juce::String(static_cast<int>(snaps.size())) + " / " + juce::String(PedalProcessor::numSlots));
    ui::drawDivider(g, routingBarBounds.getRight() - 146.f, meterY + 3.f, meterY + 17.f);
    ui::drawStat(g, {routingBarBounds.getRight() - 290, meterY, 134, 20}, "RT Load",
                 juce::String(processor.blockLoad.load() * 100.f, 1) + "%");
}

void PedalEditor::timerCallback() {
    undoButton.setEnabled(processor.canUndo() && !drag.pending);
    redoButton.setEnabled(processor.canRedo() && !drag.pending);
    undoButton.setTooltip("Undo " + processor.undoName() + " (Ctrl+Z)");
    redoButton.setTooltip("Redo " + processor.redoName() + " (Ctrl+Shift+Z / Ctrl+Y)");
    if (++libraryPollTicks >= 20 && !drag.active) {
        libraryPollTicks = 0;
        if (lastLibraryPath != processor.libraryPath())
            refreshLibrary();
    }
    rebuildBoardIfNeeded();
    const auto route = processor.routingSnapshot();
    if ((route.enabled && !route.boardMode) != routingCanvas->isVisible())
        syncWorkspaceView();
    refreshOptionsMenu();
    parallelMixerCard->refreshLiveState();
    for (auto &pb : pedalBoxes)
        pb->refreshLiveState();
    if (drag.active)
        updateDrag(drag.point);

    auto text = workspaceNotice.isNotEmpty() ? workspaceNotice : processor.status();
    if (libraryError.isNotEmpty())
        text += " / Library: " + libraryError;
    if (processor.loadPercent > 0.f && processor.loadPercent < 1.f)
        text += " (" + juce::String(processor.loadPercent.load() * 100.f, 0) + "%)";
    if (processor.catchingUp)
        text += " / Catching up";
    if (standalone.muteInput && bool(standalone.muteInput->getValue()))
        text = "Audio input muted  |  " + text;
    statusLabel.setText(text, juce::dontSendNotification);
    statusLabel.setTooltip(text);
    repaint(routingBarBounds);
}

void PedalEditor::LibraryContent::paint(juce::Graphics &g) {
    using namespace pedal::ui::colour;
    for (const auto &group : groups)
        if (g.clipRegionIntersects(group))
            pedal::ui::drawPanel(g, group.toFloat(), 10.f, libraryGroup, libraryDivider);
}

void PedalEditor::layoutLibrary() {
    const int width = std::max(120, libraryViewport.getWidth() - libraryViewport.getScrollBarThickness() - 2);
    libraryContent.groups.clear();
    int y = 0;
    for (auto &folder : libraryFolders) {
        const int top = y;
        folder->setBounds(5, y + 5, width - 10, 26);
        y += 36;
        const auto key = folder->getProperties()["folder"].toString();
        for (auto &card : libraryCards)
            if (card->getProperties()["folder"].toString() == key) {
                card->setBounds(5, y, width - 10, card->preferredHeight());
                y += card->getHeight() + 6;
            }
        libraryContent.groups.emplace_back(0, top, width, y - top);
        y += 9;
    }
    libraryContent.setSize(width, std::max(y, 30));
    libraryContent.repaint();
}
void PedalEditor::addLibraryEntry(const pedal::PackInfo &pack) {
    PedalProcessor::Edit edit(processor, "Add from Library");
    if (pack.builtinTool >= 0) {
        if (routingCanvas->isVisible())
            routingCanvas->createTool(pedal::routing::Kind(pack.builtinTool));
        return;
    }
    if (routingCanvas->isVisible()) {
        routingCanvas->dropLibrary(pack, defaultLiteToggle.getToggleState(),
                                   routingCanvas->getLocalBounds().getCentre());
        return;
    }
    const auto id =
        processor.addPedalNode(juce::File(juce::String(pack.folder.wstring().c_str())),
                               defaultLiteToggle.getToggleState(), false, -1, juce::String(pack.id));
    if (id.isNotEmpty()) {
        processor.editBoardPedal(id, -1);
        selectedInstanceID = id;
    }
}
void PedalEditor::rebuildLibraryCards() {
    if (drag.pending)
        return;
    libraryCards.clear();
    libraryFolders.clear();
    const auto query = librarySearch.getText().trim();
    const auto filter =
        libraryFilter.getSelectedId() > 1 ? libraryFilter.getText().toStdString() : std::string();
    std::map<std::string, std::vector<const pedal::PackInfo *>> groups;
    for (const auto &pack : libraryEntries) {
        juce::String text = juce::String(pack.name) + " " + pack.id + " " + pack.manufacturer;
        for (const auto &t : pack.effectTypes)
            text += " " + juce::String(t);
        if (!text.containsIgnoreCase(query))
            continue;
        if (!filter.empty() &&
            std::find(pack.effectTypes.begin(), pack.effectTypes.end(), filter) == pack.effectTypes.end())
            continue;
        if (libraryGrouping.getSelectedId() == 2) {
            for (const auto &type : pack.effectTypes)
                if (filter.empty() || type == filter)
                    groups[type].push_back(&pack);
        } else
            groups[pack.manufacturer].push_back(&pack);
    }
    for (auto &[key, packs] : groups) {
        std::sort(packs.begin(), packs.end(), [](auto *a, auto *b) {
            return a->name == b->name ? a->id < b->id : a->name < b->name;
        });
        const auto folderKey = std::to_string(libraryGrouping.getSelectedId()) + ":" + key;
        const bool closed = closedFolders.contains(folderKey);
        auto folder = std::make_unique<juce::TextButton>(juce::String(closed ? "+ " : "- ") + key + " (" +
                                                         juce::String(int(packs.size())) + ")");
        const bool lockedFolder =
            !routingCanvas->isVisible() &&
            std::all_of(packs.begin(), packs.end(), [](auto *p) { return p->builtinTool >= 0; });
        if (lockedFolder)
            folder->setButtonText("[Locked] " + juce::String(key) + " (" + juce::String(int(packs.size())) +
                                  ")");
        folder->getProperties().set("ui", "folder");
        folder->getProperties().set("title", juce::String(key));
        folder->getProperties().set("count", juce::String(int(packs.size())));
        folder->getProperties().set("open", !closed);
        folder->getProperties().set("locked", lockedFolder);
        folder->setTooltip(lockedFolder ? "Tools are available on the routing canvas" : closed ? "Expand" : "Collapse");
        folder->setComponentID("library-folder-" + juce::String(key));
        folder->getProperties().set("folder", juce::String(folderKey));
        folder->onClick = [this, folderKey] {
            juce::MessageManager::callAsync(
                [safe = juce::Component::SafePointer<PedalEditor>(this), folderKey] {
                    if (!safe)
                        return;
                    if (safe->closedFolders.contains(folderKey))
                        safe->closedFolders.erase(folderKey);
                    else
                        safe->closedFolders.insert(folderKey);
                    safe->rebuildLibraryCards();
                });
        };
        libraryContent.addAndMakeVisible(*folder);
        libraryFolders.push_back(std::move(folder));
        if (closed)
            continue;
        for (const auto *entry : packs) {
            const auto &pack = *entry;
            auto &thumb = cachedThumbs[pack.id];
            if (!thumb.isValid() && !pack.image.empty())
                thumb =
                    juce::ImageFileFormat::loadFrom(juce::File(juce::String(pack.image.wstring().c_str())));
            const auto theme = PedalStompboxComponent::themeForPack(pack);
            auto card = std::make_unique<LibraryPedalCard>(
                pack, thumb, theme.bodyTop, juce::String(pack.manufacturer),
                pack.builtinTool >= 0 ? juce::String(pack.name) : theme.modelHeadline);
            card->setComponentID("library-" + juce::String(pack.id));
            card->getProperties().set("packID", juce::String(pack.id));
            card->getProperties().set("folder", juce::String(folderKey));
            const bool locked = pack.builtinTool >= 0 && !routingCanvas->isVisible();
            card->setLocked(locked);
            card->onAddClicked = [this, pack] { addLibraryEntry(pack); };
            libraryContent.addAndMakeVisible(*card);
            libraryCards.push_back(std::move(card));
        }
    }
    layoutLibrary();
}

void PedalEditor::showQuickAddPopup(juce::Component *target) {
    juce::PopupMenu menu;
    for (size_t i = 0; i < libraryEntries.size(); ++i) {
        const auto &entry = libraryEntries[i];
        auto title = juce::String::fromUTF8(entry.name.c_str());
        if (entry.builtinTool < 0)
            title += " (" + juce::String(entry.buildTypeLabel()) + ")";
        menu.addItem(static_cast<int>(i) + 1, title, entry.builtinTool < 0);
    }
    const auto entries = libraryEntries;
    menu.showMenuAsync(juce::PopupMenu::Options().withTargetComponent(target),
                       [safe = juce::Component::SafePointer<PedalEditor>(this), entries](int result) {
                           if (!safe || result <= 0 || result > static_cast<int>(entries.size()))
                               return;
                           const auto &pack = entries[static_cast<size_t>(result - 1)];
                           safe->addLibraryEntry(pack);
                       });
}

void PedalEditor::drawRoutingGraph(juce::Graphics &g,
                                   const std::vector<PedalProcessor::NodeSnapshot> &snaps) {
    routingNodeHitBoxes.clear();
    routingUtilities.clear();
    routingMixerHitBox = {};
    const bool split = processor.isSplitEnabled() && !processor.routingSnapshot().boardMode;
    int first = -1, last = -1;
    if (split)
        for (int i = 0; i < static_cast<int>(snaps.size()); ++i)
            if (snaps[i].branch != pedal::BranchAssignment::Serial) {
                if (first < 0)
                    first = i;
                last = i;
            }
    // Compress the graph to the window while preserving clickable targets for dense boards.
    const int columns = static_cast<int>(snaps.size()) + 2 + (split ? 2 : 0);
    const int step = (routingBarBounds.getWidth() - 24) / std::max(1, columns);
    const int width = std::min(126, step - 24), top = routingBarBounds.getY() + 9;
    int x = routingBarBounds.getX() + 12;
    auto pill = [&](juce::String title, juce::String detail, int y, juce::Colour colour, juce::String id = {},
                    pedal::ui::PillKind kind = pedal::ui::PillKind::Utility, bool bypassed = false) {
        juce::Rectangle<int> r(x, y, width, 30);
        pedal::ui::PillState state;
        state.target = id.isNotEmpty() && id == drag.replaceID;
        state.selected = !state.target && id.isNotEmpty() && id == selectedInstanceID;
        state.bypassed = bypassed;
        pedal::ui::drawRoutePill(g, r.toFloat(), title, detail, kind, colour, state);
        if (id.isNotEmpty()) {
            routingNodeHitBoxes.emplace_back(id, r);
            getProperties().set("routing-" + id, r.toString());
        } else
            routingUtilities.push_back(r);
        if (!(kind == pedal::ui::PillKind::Endpoint && title == "OUTPUT"))
            pedal::ui::drawWire(g, {static_cast<float>(r.getRight()), y + 15.f},
                                {static_cast<float>(x + step), y + 15.f});
        x += step;
        return r;
    };
    using pedal::ui::PillKind;
    namespace col = pedal::ui::colour;
    routingInputBox = pill("INPUT", "MONO", top + 17, col::brandBlue, {}, PillKind::Endpoint);
    getProperties().set("routing-input", routingInputBox.toString());
    bool drawnSplit = false;
    for (int i = 0; i < static_cast<int>(snaps.size()); ++i) {
        if (split && i == first) {
            pill("SPLIT", "A / B", top + 17, col::signal);
            drawnSplit = true;
        }
        const auto &sn = snaps[i];
        const bool inRegion = split && first >= 0 && i >= first && i <= last;
        const bool b = inRegion && sn.branch == pedal::BranchAssignment::ParallelB;
        const auto theme = PedalStompboxComponent::themeForPack(sn.info);
        const bool on = processor.readSlotParameters(sn.slotIndex).enabled;
        pill(theme.modelHeadline,
             "S" + juce::String(sn.slotIndex + 1) + (inRegion ? (b ? " / B" : " / A") : " / SER") +
                 (on ? "" : " BYP"),
             top + (inRegion ? (b ? 35 : 0) : 17), theme.bodyTop, sn.instanceID, PillKind::Pedal, !on);
        if (split && i == last)
            routingMixerHitBox = pill("MIXER", "A + B + DRY", top + 17, col::signal);
    }
    if (split && !drawnSplit) {
        pill("SPLIT", "CLEAN A / B", top + 17, col::signal);
        routingMixerHitBox = pill("MIXER", "A + B + DRY", top + 17, col::signal);
    }
    routingOutputBox = pill("OUTPUT", "L / R", top + 17, col::brandBlue, {}, PillKind::Endpoint);
    getProperties().set("routing-output", routingOutputBox.toString());
}

std::vector<PedalProcessor::NodeSnapshot> PedalEditor::displaySnapshots() const {
    auto snaps = processor.chainSnapshot();
    const auto route = processor.routingSnapshot();
    if (!route.enabled || !route.boardMode)
        return snaps;
    std::vector<PedalProcessor::NodeSnapshot> ordered;
    for (const auto &e : pedal::routing::firstPath(route))
        for (const auto &sn : snaps)
            if (sn.instanceID.toStdString() == e.to)
                ordered.push_back(sn);
    return ordered;
}
void PedalEditor::mouseDown(const juce::MouseEvent &event) {
    if (settingsPanel && (settingsPanel->isVisible() || event.originalComponent == settingsPanel.get() ||
                          settingsPanel->isParentOf(event.originalComponent)))
        return;
    if (event.originalComponent == &optionsMenu || optionsMenu.isParentOf(event.originalComponent))
        return;
    if (routingCanvas && routingCanvas->isVisible() &&
        (event.originalComponent == routingCanvas.get() ||
         routingCanvas->isParentOf(event.originalComponent))) {
        // Surface dismisses before opening a new pedal menu; child controls only dismiss.
        if (event.originalComponent->getComponentID() != "routing-canvas") {
            optionsMenu.setVisible(false);
            if (event.mods.isPopupMenu())
                for (auto *c = event.originalComponent; c && c != routingCanvas.get();
                     c = c->getParentComponent())
                    if (c->getProperties().contains("instanceID")) {
                        openActions(c->getProperties()["instanceID"].toString(),
                                    event.getEventRelativeTo(this).getPosition());
                        optionsMenu.toFront(false);
                        break;
                    }
        }
        return;
    }
    const auto e = event.getEventRelativeTo(this);
    const auto position = e.getPosition();
    juce::String pedalID, packID;
    for (auto *component = event.originalComponent; component && component != this;
         component = component->getParentComponent()) {
        if (component->getProperties().contains("instanceID"))
            pedalID = component->getProperties()["instanceID"].toString();
        if (component->getProperties().contains("packID"))
            packID = component->getProperties()["packID"].toString();
    }
    for (const auto &[id, r] : routingNodeHitBoxes)
        if (r.contains(position))
            pedalID = id;
    if (event.mods.isPopupMenu()) {
        if (pedalID.isNotEmpty())
            openActions(pedalID, position);
        else
            optionsMenu.setVisible(false);
        return;
    }
    if (optionsMenu.isVisible()) {
        if (event.originalComponent == &optionsMenu)
            return;
        optionsMenu.setVisible(false);
    }
    if (!event.mods.isLeftButtonDown())
        return;
    if (pedalID.isNotEmpty()) {
        selectedInstanceID = pedalID;
        for (auto &pb : pedalBoxes)
            pb->setSelected(pb->instanceID() == pedalID);
        refreshOptionsMenu();
        repaint();
    }
    bool hardware = false;
    for (auto *component = event.originalComponent; component && component != this;
         component = component->getParentComponent())
        if (dynamic_cast<juce::Slider *>(component) || dynamic_cast<juce::Button *>(component) ||
            dynamic_cast<juce::ComboBox *>(component))
            hardware = true;
    if (hardware)
        return;
    if (packID.isNotEmpty() || pedalID.isNotEmpty()) {
        drag = {};
        drag.pending = true;
        drag.start = position;
        drag.point = position;
        drag.fromLibrary = packID.isNotEmpty();
        drag.instanceID = pedalID;
        for (size_t i = 0; i < libraryEntries.size(); ++i)
            if (libraryEntries[i].id == packID.toStdString())
                drag.packIndex = static_cast<int>(i);
        if (drag.fromLibrary && drag.packIndex >= 0 && libraryEntries[drag.packIndex].builtinTool >= 0 &&
            !routingCanvas->isVisible()) {
            drag = {};
            return;
        }
        for (const auto &node : processor.chainSnapshot()) {
            if (node.instanceID == pedalID)
                drag.branch = node.branch;
        }
        return;
    }
    if (routingMixerHitBox.contains(position))
        boardViewport.setViewPosition(static_cast<int>(parallelMixerCard->getX() * boardZoom), 0);
}
void PedalEditor::mouseDrag(const juce::MouseEvent &event) {
    if (!drag.pending)
        return;
    auto point = event.getEventRelativeTo(this).getPosition();
    if (!drag.active && point.getDistanceFrom(drag.start) < 6)
        return;
    if (!drag.active) {
        drag.routeAnchors = routingNodeHitBoxes;
        drag.routeInput = routingInputBox;
        drag.routeOutput = routingOutputBox;
        drag.routeUtilities = routingUtilities;
        for (const auto &box : pedalBoxes)
            drag.boardAnchors.emplace_back(box->instanceID(), box->getBounds());
    }
    drag.active = true;
    updateDrag(point);
}
void PedalEditor::updateDrag(juce::Point<int> point) {
    drag.point = point;
    if (routingCanvas && routingCanvas->isVisible()) {
        drag.overTarget = false;
        drag.replaceID.clear();
        drag.dropZones.clear();
        drag.onRoute = false;
        if (drag.fromLibrary && routingCanvas->getBounds().contains(point)) {
            routingCanvas->previewDrop(routingCanvas->getLocalPoint(this, point),
                                       drag.packIndex >= 0 &&
                                           libraryEntries[drag.packIndex].builtinTool >= 0);
            drag.overTarget = bool(routingCanvas->getProperties()["dropValid"]);
            drag.replaceID = routingCanvas->getProperties()["dropReplace"].toString();
        } else
            routingCanvas->clearDrop();
        repaint();
        return;
    }
    drag.replaceID.clear();
    drag.dropZones.clear();
    const bool onRoute = routingBarBounds.contains(point),
               onBoard = boardViewport.getBounds().contains(point);
    drag.onRoute = onRoute;
    drag.overTarget = false;
    drag.insertIndex = -1;
    if (onBoard) {
        const int relativeX = point.x - boardViewport.getX();
        if (relativeX < 24)
            boardViewport.setViewPosition(std::max(0, boardViewport.getViewPositionX() - 16),
                                          boardViewport.getViewPositionY());
        else if (relativeX > boardViewport.getWidth() - 24)
            boardViewport.setViewPosition(boardViewport.getViewPositionX() + 16,
                                          boardViewport.getViewPositionY());
    }
    auto anchors = drag.routeAnchors;
    if (onBoard) {
        anchors = drag.boardAnchors;
        for (auto &[id, r] : anchors)
            r = getLocalArea(&boardScene, r);
    }
    std::vector<juce::Rectangle<int>> remaining;
    for (const auto &[id, r] : anchors) {
        if (id != drag.instanceID)
            remaining.push_back(r);
        if (drag.fromLibrary && (onRoute || onBoard) && r.contains(point))
            drag.replaceID = id;
    }
    if (drag.replaceID.isNotEmpty()) {
        drag.overTarget = true;
        selectedInstanceID = drag.replaceID;
    }
    std::vector<std::pair<int, juce::Rectangle<int>>> zones;
    if (onRoute || onBoard) {
        const auto allowed = onRoute ? routingBarBounds.withHeight(78).reduced(8, 5)
                                     : boardViewport.getBounds().reduced(12, 12);
        if (remaining.empty()) {
            auto zone = allowed;
            if (onRoute)
                zone = juce::Rectangle<int>(
                           drag.routeInput.getRight() + 8, drag.routeInput.getCentreY() - 12,
                           std::max(0, drag.routeOutput.getX() - drag.routeInput.getRight() - 16), 24)
                           .getIntersection(allowed);
            zones.emplace_back(0, zone);
        } else
            for (int index = 0; index <= static_cast<int>(remaining.size()); ++index) {
                int left = 0, right = 0, top = 0, bottom = 0;
                const auto prev = index > 0 ? remaining[static_cast<size_t>(index - 1)] : remaining.front();
                const auto next = index < static_cast<int>(remaining.size())
                                      ? remaining[static_cast<size_t>(index)]
                                      : remaining.back();
                left =
                    index == 0 ? (onRoute ? drag.routeInput.getRight() : next.getX() - 32) : prev.getRight();
                right = index == static_cast<int>(remaining.size())
                            ? (onRoute ? drag.routeOutput.getX() : prev.getRight() + 32)
                            : next.getX();
                if (onRoute) {
                    const int y = index == 0 ? next.getCentreY()
                                  : index == static_cast<int>(remaining.size())
                                      ? prev.getCentreY()
                                      : (prev.getCentreY() + next.getCentreY()) / 2;
                    top = y - 14;
                    bottom = y + 14;
                } else {
                    top = std::max(prev.getY(), next.getY()) + 18;
                    bottom = std::min(prev.getBottom(), next.getBottom()) - 18;
                }
                // Only actual wire segments are candidates. Input/output/split/mixer
                // faces, pedal bodies and the meter area are never broad hit regions.
                std::vector<std::pair<int, int>> segments{
                    {left + (onRoute ? 2 : 0), right - (onRoute ? 2 : 0)}};
                if (onRoute)
                    for (const auto &utility : drag.routeUtilities) {
                        std::vector<std::pair<int, int>> cut;
                        for (const auto &[l, r] : segments) {
                            if (utility.getRight() + 2 <= l || utility.getX() - 2 >= r)
                                cut.emplace_back(l, r);
                            else {
                                if (utility.getX() - 2 > l)
                                    cut.emplace_back(l, utility.getX() - 2);
                                if (utility.getRight() + 2 < r)
                                    cut.emplace_back(utility.getRight() + 2, r);
                            }
                        }
                        segments = std::move(cut);
                    }
                if (segments.empty())
                    continue;
                const auto best =
                    *std::max_element(segments.begin(), segments.end(), [](const auto &a, const auto &b) {
                        return a.second - a.first < b.second - b.first;
                    });
                const int width = onRoute ? std::min(20, best.second - best.first)
                                          : std::clamp(best.second - best.first, 10, 24);
                if (best.second <= best.first || width < 4 || bottom <= top)
                    continue;
                const int centre = (best.first + best.second) / 2;
                zones.emplace_back(index, juce::Rectangle<int>(centre - width / 2, top, width, bottom - top)
                                              .getIntersection(allowed));
            }
    }
    int hit = -1;
    for (const auto &[index, zone] : zones) {
        drag.dropZones.push_back(zone);
        if (zone.contains(point)) {
            hit = index;
            drag.markerX = zone.getCentreX();
        }
    }
    if (drag.replaceID.isEmpty()) {
        drag.overTarget = hit >= 0;
        drag.insertIndex = hit;
    }
    if (drag.fromLibrary && onRoute && drag.overTarget && drag.replaceID.isEmpty() &&
        processor.isSplitEnabled())
        drag.branch = point.y < routingBarBounds.getY() + 43 ? pedal::BranchAssignment::ParallelA
                                                             : pedal::BranchAssignment::ParallelB;
    const auto route = processor.routingSnapshot();
    if (route.enabled && !route.boardMode && !route.legacySwitch && drag.replaceID.isEmpty()) {
        drag.overTarget = false;
        drag.dropZones.clear(); // The canvas edits the actual graph edges.
    }
    getProperties().set("dropValid", drag.overTarget);
    getProperties().set("dropIndex", drag.insertIndex);
    for (auto &box : pedalBoxes) {
        box->setDropHighlight(box->instanceID() == drag.replaceID);
        box->setSelected(box->instanceID() == selectedInstanceID);
    }
    repaint();
}
void PedalEditor::mouseUp(const juce::MouseEvent &event) {
    if (!drag.pending)
        return;
    if (drag.active)
        updateDrag(event.getEventRelativeTo(this).getPosition());
    finishDrag();
}
void PedalEditor::finishDrag() {
    PedalProcessor::Edit edit(processor, "Drag pedal");
    const auto finished = drag;
    drag = {};
    for (auto &pb : pedalBoxes)
        pb->setDropHighlight(false);
    if (routingCanvas && routingCanvas->isVisible()) {
        if (finished.active && finished.fromLibrary && finished.packIndex >= 0 &&
            finished.packIndex < int(libraryEntries.size()) &&
            routingCanvas->getBounds().contains(finished.point)) {
            const auto &pack = libraryEntries[finished.packIndex];
            auto local = routingCanvas->getLocalPoint(this, finished.point);
            if (pack.builtinTool >= 0)
                routingCanvas->dropTool(pedal::routing::Kind(pack.builtinTool), local);
            else
                routingCanvas->dropLibrary(pack, defaultLiteToggle.getToggleState(), local);
        }
        routingCanvas->clearDrop();
        repaint();
        return;
    }
    if (finished.active && finished.overTarget) {
        if (finished.fromLibrary && finished.packIndex >= 0 &&
            finished.packIndex < static_cast<int>(libraryEntries.size())) {
            const auto &pack = libraryEntries[static_cast<size_t>(finished.packIndex)];
            const juce::File folder(juce::String(pack.folder.wstring().c_str()));
            if (finished.replaceID.isNotEmpty())
                processor.replacePedalNodePack(finished.replaceID, folder, defaultLiteToggle.getToggleState(),
                                               false, juce::String::fromUTF8(pack.id.c_str()));
            else {
                const auto id = processor.addPedalNode(
                    folder, defaultLiteToggle.getToggleState(), false, finished.insertIndex,
                    juce::String::fromUTF8(pack.id.c_str()), finished.branch);
                if (id.isNotEmpty()) {
                    if (!processor.editBoardPedal(id, finished.insertIndex))
                        processor.removePedalNode(id);
                    else
                        selectedInstanceID = id;
                }
            }
        } else if (!finished.fromLibrary) {
            const auto route = processor.routingSnapshot();
            if (route.enabled && !route.legacySwitch)
                processor.editBoardPedal(finished.instanceID, finished.insertIndex);
            else {
                processor.movePedalNode(finished.instanceID, finished.insertIndex);
                processor.setPedalNodeBranch(finished.instanceID, finished.branch);
            }
        }
    }
    // Destroying a source component during its own mouse callback is unsafe.
    // The normal timer rebuilds once the capture has been released.
    layoutBoardContent();
    repaint();
}
void PedalEditor::paintOverChildren(juce::Graphics &g) {
    if (settingsPanel && settingsPanel->isVisible())
        return;
    namespace ui = pedal::ui;
    using namespace pedal::ui::colour;
    {
        // Unified rounded frame for both stage views; never drawn across the in-editor menu.
        juce::Graphics::ScopedSaveState state(g);
        if (optionsMenu.isVisible())
            g.excludeClipRegion(optionsMenu.getBounds());
        ui::drawStageFrame(g, boardViewport.getBounds().toFloat(), getLocalBounds());
        ui::drawSearchGlyph(g, {librarySearch.getX() + 14.f, librarySearch.getBounds().toFloat().getCentreY() - .5f},
                            librarySearch.hasKeyboardFocus(true) ? signal : inkSoft);
    }
    if (!drag.active)
        return;
    if (drag.onRoute && drag.replaceID.isEmpty())
        for (const auto &zone : drag.dropZones) {
            g.setColour(signal.withAlpha(.45f));
            g.drawRoundedRectangle(zone.toFloat(), 3.f, 1.f);
        }
    if (drag.overTarget && drag.replaceID.isEmpty() && !(routingCanvas && routingCanvas->isVisible())) {
        const auto area = drag.onRoute ? routingBarBounds : boardViewport.getBounds();
        int marker = drag.markerX;
        const int x = std::clamp(marker, area.getX() + 5, area.getRight() - 5);
        const int y = drag.onRoute ? area.getY() + 6 : area.getY() + 18;
        const int bottom = drag.onRoute ? area.getY() + 75 : area.getBottom() - 18;
        g.setColour(target.withAlpha(.25f));
        g.fillRect(x - 2, y, 5, bottom - y);
        g.setColour(target);
        g.drawVerticalLine(x, static_cast<float>(y), static_cast<float>(bottom));
        g.fillEllipse(x - 3.f, y - 3.f, 6.f, 6.f);
        g.fillEllipse(x - 3.f, bottom - 3.f, 6.f, 6.f);
    }
    const auto pos = drag.point.toFloat();
    ui::drawDragBadge(g, {pos.x + 14, pos.y + 15, 190, 38},
                      !drag.overTarget              ? "Release here to cancel"
                      : drag.replaceID.isNotEmpty() ? "Release to replace"
                      : drag.fromLibrary            ? "Release to insert"
                                                    : "Release to move",
                      !drag.overTarget ? muted : drag.replaceID.isNotEmpty() ? target : signal);
}

void PedalEditor::syncWorkspaceView() {
    drag = {};
    optionsMenu.setVisible(false);
    workspaceNotice.clear();
    const auto route = processor.routingSnapshot();
    const bool canvas = route.enabled && !route.boardMode;
    routingCanvas->setVisible(false);
    routingCanvas->refresh();
    routingCanvas->setVisible(canvas);
    boardViewport.setVisible(!canvas);
    routingButton.setButtonText(canvas ? "Pedalboard" : "Routing");
    clearButton.setButtonText(canvas ? "Clear canvas" : "Clear board");
    lastChainSignature.clear();
    rebuildBoardIfNeeded();
    rebuildLibraryCards();
    resized();
    if (canvas)
        routingCanvas->fit();
    repaint();
}
bool PedalEditor::keyPressed(const juce::KeyPress &key) {
    if (settingsPanel && settingsPanel->isVisible()) {
        if (key == juce::KeyPress::escapeKey) {
            dismissSettings();
            return true;
        }
        return false;
    }
    if (drag.pending)
        return false;
    auto *focused = juce::Component::getCurrentlyFocusedComponent();
    if (dynamic_cast<juce::TextEditor *>(focused))
        return false;
    if (routingCanvas && routingCanvas->isVisible() && routingCanvas->keyPressed(key))
        return true;
    if (!key.getModifiers().isCommandDown())
        return false;
    const auto code = key.getKeyCode();
    if (code == 'Z' || code == 'Y') {
        if ((code == 'Y' || key.getModifiers().isShiftDown()) ? processor.redo() : processor.undo())
            syncWorkspaceView();
        return true;
    }
    return false;
}
void PedalEditor::choosePreset(bool save) {
    const auto directory = juce::File::getSpecialLocation(juce::File::userDocumentsDirectory)
                               .getChildFile("Pedal Lab")
                               .getChildFile("Presets");
    chooser =
        std::make_unique<juce::FileChooser>(save ? "Save board preset" : "Load board preset",
                                            directory.getChildFile("My board.pedalboard"), "*.pedalboard");
    const auto flags =
        juce::FileBrowserComponent::canSelectFiles |
        (save ? juce::FileBrowserComponent::saveMode | juce::FileBrowserComponent::warnAboutOverwriting
              : juce::FileBrowserComponent::openMode);
    chooser->launchAsync(
        flags, [safe = juce::Component::SafePointer<PedalEditor>(this), save](const juce::FileChooser &fc) {
            if (!safe || fc.getResult() == juce::File())
                return;
            juce::String error;
            const auto file = save ? fc.getResult().withFileExtension("pedalboard") : fc.getResult();
            const bool ok =
                save ? safe->processor.savePreset(file, error) : safe->processor.loadPreset(file, error);
            if (ok && !save)
                safe->syncWorkspaceView();
            safe->workspaceNotice =
                ok ? (save ? "Board preset saved: " : "Board preset loaded: ") + file.getFileName() : error;
            safe->timerCallback();
        });
}
