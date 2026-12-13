#include "PluginProcessor.h"
#include <set>
#include <cstdlib>

namespace {
using pedal::slotControlRoles;
constexpr std::array<const char *, 4> mixRoles{"gain", "pan", "phase", "mute"};
}

bool PedalProcessor::copyRoutingSelection(const std::vector<std::string> &ids, juce::String &error) {
    using namespace pedal::routing;
    error.clear();
    const auto graph = routingSnapshot();
    const auto snapshots = chainSnapshot();
    juce::ValueTree fragment("PedalLabCanvas");
    fragment.setProperty("version", 1, nullptr);
    std::set<std::string> copied;
    float x = 10000, y = 10000;
    for (const auto &n : graph.nodes) {
        if (std::find(ids.begin(), ids.end(), n.id) == ids.end() ||
            n.kind == Kind::Input || n.kind == Kind::Output)
            continue;
        juce::ValueTree t("Node");
        t.setProperty("id", juce::String(n.id), nullptr);
        t.setProperty("kind", int(n.kind), nullptr);
        t.setProperty("x", n.x, nullptr);
        t.setProperty("y", n.y, nullptr);
        t.setProperty("bypass", n.bypass, nullptr);
        t.setProperty("label", juce::String::fromUTF8(n.label.c_str()), nullptr);
        if (n.kind == Kind::Pedal) {
            const auto found = std::find_if(snapshots.begin(), snapshots.end(),
                [&](const auto &sn) { return sn.instanceID.toStdString() == n.id; });
            if (found == snapshots.end() || found->loading || found->failed) {
                error = "Wait for the selected pedals to finish loading before copying.";
                return false;
            }
            t.setProperty("packID", juce::String(found->info.id), nullptr);
            t.setProperty("folder", juce::String(found->info.folder.wstring().c_str()), nullptr);
            t.setProperty("lite", found->lite, nullptr);
            for (const auto *role : slotControlRoles)
                t.setProperty(role, parameters.getParameter(paramIDForSlot(n.slot, role))->getValue(), nullptr);
        } else if (n.kind == Kind::Mixer) {
            for (int port = 0; port < 4; ++port)
                for (const auto *role : mixRoles) {
                    auto *destination = parameters.getParameter(mixerParamID(n.slot, port, role));
                    float value = destination->getValue();
                    if (n.legacyMixer && port < 2) {
                        auto *source = parameters.getParameter(juce::String("mix_") + (port ? "b_" : "a_") + role);
                        value = destination->convertTo0to1(source->convertFrom0to1(source->getValue()));
                    } else if (n.legacyMixer && port == 2) {
                        const float blend = parameters.getRawParameterValue("mix_dry_blend")->load() * .01f;
                        const float plain = juce::String(role) == "gain" ? (blend > 0 ? 20.f * std::log10(blend) : 0.f)
                                           : juce::String(role) == "mute" ? float(blend == 0) : 0.f;
                        value = destination->convertTo0to1(plain);
                    }
                    t.setProperty("i" + juce::String(port) + "_" + role, value, nullptr);
                }
        }
        x = std::min(x, n.x);
        y = std::min(y, n.y);
        copied.insert(n.id);
        fragment.appendChild(t, nullptr);
    }
    if (copied.empty()) {
        error = "Select a pedal or tool to copy. Input and Output stay unique.";
        return false;
    }
    for (auto t : fragment) {
        t.setProperty("x", float(t["x"]) - x, nullptr);
        t.setProperty("y", float(t["y"]) - y, nullptr);
    }
    for (const auto &e : graph.edges)
        if (copied.contains(e.from) && copied.contains(e.to)) {
            juce::ValueTree t("Edge");
            t.setProperty("from", juce::String(e.from), nullptr);
            t.setProperty("to", juce::String(e.to), nullptr);
            t.setProperty("out", e.out, nullptr);
            t.setProperty("in", e.in, nullptr);
            t.setProperty("note", juce::String::fromUTF8(e.note.c_str()), nullptr);
            fragment.appendChild(t, nullptr);
        }
    juce::SystemClipboard::copyTextToClipboard(fragment.createXml()->toString());
    return true;
}

std::vector<std::string> PedalProcessor::pasteRoutingSelection(float x, float y, juce::String &error) {
    using namespace pedal::routing;
    error.clear();
    Edit edit(*this, "Paste canvas selection");
    try {
        const auto text = juce::SystemClipboard::getTextFromClipboard();
        if (text.getNumBytesAsUTF8() > 1024 * 1024)
            throw std::runtime_error("Canvas clipboard is too large");
        const auto xml = juce::XmlDocument::parse(text);
        if (!xml || !xml->hasTagName("PedalLabCanvas"))
            throw std::runtime_error("Clipboard does not contain WT Duskboard canvas modules");
        const auto fragment = juce::ValueTree::fromXml(*xml);
        if (int(fragment.getProperty("version", -1)) != 1 || fragment.getNumChildren() > maxNodes * 5)
            throw std::runtime_error("Unsupported canvas clipboard");
        std::map<std::string, pedal::PackInfo> packs;
        for (const auto t : fragment)
            if (t.hasType("Node") && int(t["kind"]) == int(Kind::Pedal)) {
                const auto library = std::filesystem::path(libraryPath().toWideCharPointer());
                const auto folder = pedal::resolvePack(library,
                    t["packID"].toString().toStdString(), std::filesystem::path(t["folder"].toString().toWideCharPointer()));
                const auto info = pedal::inspectPack(folder);
                if (!info.hasRuntimeAssets(bool(t.getProperty("lite", true))))
                    throw std::runtime_error("A copied pedal pack or model is unavailable");
                if (info.hasNativeModule()) {
                    if (!info.nativeIsInLibrary(library))
                        throw std::runtime_error("Native DSP Packs must be in the selected Library");
                    pedal::NativePedal checkedModule(info, pedal::quantum);
                }
                packs.emplace(t["id"].toString().toStdString(), info);
            }
        std::unique_lock lock(stateMutex);
        auto graph = !routingState.enabled || routingState.legacySwitch ? legacyRoutingLocked() : routingState;
        if (!graph.enabled || graph.boardMode)
            throw std::runtime_error("Open Routing to paste canvas modules");
        std::set<int> usedPedals, usedMixers;
        for (const auto &n : nodes)
            usedPedals.insert(n.slotIndex);
        for (int m = 0; m < 8; ++m)
            if (mixerEverUsed[m])
                usedMixers.insert(m);
        std::map<std::string, std::string> ids;
        std::vector<ManagedNode> added;
        std::vector<std::pair<juce::RangedAudioParameter *, float>> values;
        std::vector<std::string> created;
        auto parameter = [&](const juce::ValueTree &t, juce::String property, juce::String id) {
            const auto raw = t.getProperty(property).toString().toStdString();
            char *end = nullptr;
            const double v = std::strtod(raw.c_str(), &end);
            if (raw.empty() || end != raw.c_str() + raw.size() || !std::isfinite(v) || v < 0 || v > 1)
                throw std::runtime_error("Invalid copied parameter");
            auto *p = parameters.getParameter(id);
            if (!p)
                throw std::runtime_error("Unknown copied parameter");
            values.emplace_back(p, float(v));
        };
        auto allocate = [&](std::set<int> &used, bool pedals) {
            for (int fresh = 1; fresh >= 0; --fresh)
                for (int s = 0; s < (pedals ? pedal::maxChainSlots : pedal::routing::mixerSlots); ++s)
                    if (!used.contains(s) && (!pedals || !fresh || !slotEverAutomated[s])) {
                        used.insert(s);
                        return s;
                    }
            throw std::runtime_error(pedals ? "Paste cancelled: pedal slot limit reached" : "Paste cancelled: no unused Mixer automation slots");
        };
        float maxX = 0, maxY = 0;
        for (const auto t : fragment)
            if (t.hasType("Node")) {
                Node n;
                const auto old = t["id"].toString().toStdString();
                if (old.empty() || ids.contains(old))
                    throw std::runtime_error("Duplicate or missing copied identity");
                n.id = juce::Uuid().toString().toStdString();
                ids.emplace(old, n.id);
                n.kind = Kind(int(t.getProperty("kind", -1)));
                if (n.kind < Kind::Pedal || n.kind > Kind::MonoSum)
                    throw std::runtime_error("Input and Output cannot be pasted");
                n.x = float(t.getProperty("x", -1));
                n.y = float(t.getProperty("y", -1));
                if (!std::isfinite(n.x) || !std::isfinite(n.y) || n.x < 0 || n.y < 0 || n.x > 9800 || n.y > 9800)
                    throw std::runtime_error("Invalid copied position");
                maxX = std::max(maxX, n.x);
                maxY = std::max(maxY, n.y);
                n.bypass = bool(t.getProperty("bypass", false));
                n.label = t["label"].toString().toStdString();
                if (n.kind == Kind::Pedal) {
                    n.slot = allocate(usedPedals, true);
                    ManagedNode model;
                    model.instanceID = n.id;
                    model.slotIndex = n.slot;
                    model.activeInfo = packs.at(old);
                    n.stereo=model.activeInfo.isStereo();
                    model.requestedFolder = juce::String(model.activeInfo.folder.wstring().c_str());
                    model.requestedPackID = model.activeInfo.id;
                    model.requestedLite = bool(t.getProperty("lite", true));
                    model.loading = true;
                    added.push_back(std::move(model));
                    for (const auto *role : slotControlRoles)
                        parameter(t, role, paramIDForSlot(n.slot, role));
                } else if (n.kind == Kind::Mixer) {
                    n.slot = allocate(usedMixers, false);
                    for (int port = 0; port < 4; ++port)
                        for (const auto *role : mixRoles)
                            parameter(t, "i" + juce::String(port) + "_" + role, mixerParamID(n.slot, port, role));
                }
                created.push_back(n.id);
                graph.nodes.push_back(std::move(n));
            } else if (!t.hasType("Edge"))
                throw std::runtime_error("Unknown clipboard entry");
        if (created.empty() || !std::isfinite(x) || !std::isfinite(y))
            throw std::runtime_error("No modules to paste");
        const float dx = std::clamp(x, 0.f, 9800.f - maxX), dy = std::clamp(y, 0.f, 9800.f - maxY);
        for (auto &n : graph.nodes)
            if (std::find(created.begin(), created.end(), n.id) != created.end()) {
                n.x += dx;
                n.y += dy;
            }
        for (const auto t : fragment)
            if (t.hasType("Edge")) {
                const auto a = ids.find(t["from"].toString().toStdString()), b = ids.find(t["to"].toString().toStdString());
                if (a == ids.end() || b == ids.end())
                    throw std::runtime_error("Copied cable leaves the selection");
                graph.edges.push_back({a->second, b->second, int(t.getProperty("out", -1)), int(t.getProperty("in", -1)), t["note"].toString().toStdString()});
            }
        graph.legacySwitch = false;
        compile(graph); // Validate everything before consuming slots, changing parameters or loading models.
        const auto generation = ++requestVersion;
        nodes.reserve(nodes.size() + added.size());
        for (auto &n : added) {
            n.nodeRequestVersion = 0;
            slotEverAutomated[n.slotIndex] = true;
            nodes.push_back(std::move(n));
        }
        for (int m : usedMixers)
            mixerEverUsed[m] = true;
        routingState = std::move(graph);
        // APVTS listeners/host notifications must run outside stateMutex. New DSP
        // requests cannot publish until parameters have been installed below.
        lock.unlock();
        for (auto [p, v] : values) {
            p->beginChangeGesture();
            p->setValueNotifyingHost(v);
            p->endChangeGesture();
        }
        lock.lock();
        for (auto &n : nodes)
            if (std::find(created.begin(), created.end(), n.instanceID.toStdString()) != created.end())
                n.nodeRequestVersion = generation;
        publishActiveGraphLocked(generation);
        message = "Pasted " + juce::String(int(created.size())) + " modules; external cables left disconnected";
        return created;
    } catch (const std::exception &e) {
        error = juce::String(e.what());
        return {};
    }
}
