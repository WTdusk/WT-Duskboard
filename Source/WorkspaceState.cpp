#include "PluginProcessor.h"
#include <set>

void PedalProcessor::beginEdit(const juce::String &name) {
    if (restoringEdit)
        return;
    if (editDepth++ == 0) {
        {
            std::lock_guard lock(stateMutex);
            for (const auto &node : nodes) {
                if (!node.activeUnit)
                    continue;
                std::erase_if(historyModels, [&](const auto &old) {
                    return old.instanceID == node.instanceID &&
                           old.activeInfo.folder == node.activeInfo.folder &&
                           old.activeLite == node.activeLite &&
                           old.activeUserFile == node.activeUserFile;
                });
                historyModels.push_back(node);
            }
            if (historyModels.size() > 24)
                historyModels.erase(historyModels.begin(), historyModels.end() - 24);
        }
        pendingEdit = {};
        pendingEdit.name = name;
        getStateInformation(pendingEdit.before);
    }
}
void PedalProcessor::endEdit() {
    if (restoringEdit || editDepth == 0 || --editDepth != 0)
        return;
    getStateInformation(pendingEdit.after);
    if (pendingEdit.before != pendingEdit.after) {
        undoEdits.push_back(std::move(pendingEdit));
        if (undoEdits.size() > 64)
            undoEdits.erase(undoEdits.begin());
        redoEdits.clear();
        updateHostDisplay();
    }
    pendingEdit = {};
}
juce::String PedalProcessor::undoName() const {
    std::lock_guard lock(historyMutex);
    return canUndo() ? undoEdits.back().name : juce::String();
}
juce::String PedalProcessor::redoName() const {
    std::lock_guard lock(historyMutex);
    return canRedo() ? redoEdits.back().name : juce::String();
}
void PedalProcessor::notifyRestoredParameters(const std::vector<float> &before) {
    const auto &params = getParameters();
    for (int i = 0; i < params.size(); ++i)
        if (params[i]->getValue() != before[size_t(i)]) {
            params[i]->beginChangeGesture();
            params[i]->setValueNotifyingHost(params[i]->getValue());
            params[i]->endChangeGesture();
        }
    updateHostDisplay();
}
bool PedalProcessor::replayEdit(bool forward) {
    std::lock_guard lock(historyMutex);
    if (editDepth != 0)
        return false;
    auto &source = forward ? redoEdits : undoEdits;
    auto &destination = forward ? undoEdits : redoEdits;
    if (source.empty())
        return false;
    const juce::ScopedValueSetter<bool> guard(restoringEdit, true);
    const auto &record = source.back();
    const auto &targetData = forward ? record.after : record.before;
    auto targetXml = getXmlFromBinary(targetData.getData(), int(targetData.getSize()));
    auto originalXml = getXmlFromBinary(record.before.getData(), int(record.before.getSize()));
    auto editedXml = getXmlFromBinary(record.after.getData(), int(record.after.getSize()));
    auto target = juce::ValueTree::fromXml(*targetXml);
    const auto original = juce::ValueTree::fromXml(*originalXml);
    const auto edited = juce::ValueTree::fromXml(*editedXml);
    const auto live = parameters.copyState();
    std::set<int> changedSlots;
    auto identities = [](juce::ValueTree state) {
        std::map<int, juce::String> result;
        for (auto node : state.getChildWithName("ChainGraph"))
            result[int(node["slotIndex"])] = node["instanceID"].toString() + ":" + node["packID"].toString();
        return result;
    };
    const auto a = identities(original), b = identities(edited);
    for (int slot = 0; slot < numSlots; ++slot) {
        const auto ai = a.find(slot), bi = b.find(slot);
        if ((ai == a.end()) != (bi == b.end()) || (ai != a.end() && ai->second != bi->second))
            changedSlots.insert(slot);
    }
    for (auto child : target) {
        if (!child.hasType("PARAM"))
            continue;
        const auto id = child["id"].toString();
        bool affected = false;
        for (int slot : changedSlots)
            for (const auto *role : pedal::slotControlRoles)
                affected = affected || id == paramIDForSlot(slot, role);
        auto old = original.getChildWithProperty("id", id), next = edited.getChildWithProperty("id", id);
        auto current = live.getChildWithProperty("id", id);
        if (!affected && old.isValid() && next.isValid() && current.isValid() &&
            old["value"] == next["value"])
            child.setProperty("value", current["value"], nullptr);
    }
    juce::MemoryBlock state;
    auto merged = target.createXml();
    copyXmlToBinary(*merged, state);
    std::vector<float> before;
    for (auto *p : getParameters())
        before.push_back(p->getValue());
    if (!restoreState(state.getData(), int(state.getSize())))
        return false;
    destination.push_back(std::move(source.back()));
    source.pop_back();
    notifyRestoredParameters(before);
    return true;
}
bool PedalProcessor::undo() {
    return replayEdit(false);
}
bool PedalProcessor::redo() {
    return replayEdit(true);
}

bool PedalProcessor::savePreset(const juce::File &file, juce::String &error) {
    error.clear();
    juce::MemoryBlock data;
    getStateInformation(data);
    auto state = getXmlFromBinary(data.getData(), int(data.getSize()));
    if (!state) {
        error = "Cannot capture board state";
        return false;
    }
    juce::XmlElement preset("PedalLabPreset");
    preset.setAttribute("version", 1);
    preset.addChildElement(state.release());
    if (!file.getParentDirectory().createDirectory().wasOk() || !file.replaceWithText(preset.toString())) {
        error = "Cannot save preset. Check the destination folder.";
        return false;
    }
    return true;
}
bool PedalProcessor::loadPreset(const juce::File &file, juce::String &error) {
    error.clear();
    if (!file.existsAsFile() || file.getSize() > 4 * 1024 * 1024) {
        error = "Preset is missing or too large";
        return false;
    }
    auto xml = juce::XmlDocument::parse(file);
    if (!xml || !xml->hasTagName("PedalLabPreset") || xml->getIntAttribute("version") != 1 ||
        xml->getNumChildElements() != 1 ||
        !xml->getFirstChildElement()->hasTagName(parameters.state.getType())) {
        error = "Invalid or unsupported WT Duskboard preset";
        return false;
    }
    const auto state = juce::ValueTree::fromXml(*xml->getFirstChildElement());
    // Resolve every model before replacing the running board. Missing packs preserve it intact.
    const auto chain = state.getChildWithName("ChainGraph");
    if (!chain.isValid()) {
        error = "Preset is missing its pedal chain";
        return false;
    }
    try {
        const auto root = std::filesystem::path(libraryPath().toWideCharPointer());
        for (auto node : chain) {
            auto id = node["packID"].toString();
            auto folder = node["captureFolder"].toString();
            const auto resolved =
                pedal::resolvePack(root, id.toStdString(), std::filesystem::path(folder.toWideCharPointer()));
            const auto info = pedal::inspectPack(resolved);
            if (!info.hasRuntimeEngine())
                throw std::runtime_error("Pack needs a supported runtime engine: " + id.toStdString());
            const bool lite = bool(node.getProperty("lite", true));
            if (!info.hasRuntimeAssets(lite))
                throw std::runtime_error("Missing model: " + id.toStdString());
            if (info.hasNativeModule()) {
                if (!info.nativeIsInLibrary(root))
                    throw std::runtime_error("Native DSP Packs must be in the selected Library");
                pedal::NativePedal checkedModule(info, pedal::quantum);
            }
        }
    } catch (const std::exception &e) {
        error = "Preset not loaded; current board retained. Packs unavailable: " + juce::String(e.what());
        return false;
    }
    Edit edit(*this, "Load preset");
    std::vector<float> before;
    for (auto *p : getParameters())
        before.push_back(p->getValue());
    juce::MemoryBlock data;
    copyXmlToBinary(*xml->getFirstChildElement(), data);
    const juce::ScopedValueSetter<bool> guard(restoringEdit, true);
    if (!restoreState(data.getData(), int(data.getSize()))) {
        error = status();
        return false;
    }
    notifyRestoredParameters(before);
    return true;
}
