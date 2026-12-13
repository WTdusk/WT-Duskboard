#include "PluginProcessor.h"
#include "PluginEditor.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <set>
namespace {
juce::File globalLibraryConfig() {
    const auto testDirectory = juce::SystemStats::getEnvironmentVariable("PEDAL_LAB_SETTINGS_DIR", {});
    const auto directory = testDirectory.isNotEmpty()
                               ? juce::File(testDirectory)
                               : juce::File::getSpecialLocation(juce::File::userApplicationDataDirectory)
                                     .getChildFile("Pedal Lab");
    return directory.getChildFile("library-path.txt");
}
juce::String readGlobalLibraryPath() {
    const auto file = globalLibraryConfig();
    return file.existsAsFile() ? file.loadFileAsString().trim() : juce::String();
}
bool writeGlobalLibraryPath(const juce::String &path, bool onlyIfEmpty = false) {
    // Explicit selections win over legacy project migration, including across host processes.
    juce::InterProcessLock lock("PedalLabLibraryPreferences");
    const juce::InterProcessLock::ScopedLockType guard(lock);
    if (onlyIfEmpty && readGlobalLibraryPath().isNotEmpty())
        return true;
    auto file = globalLibraryConfig();
    return file.getParentDirectory().createDirectory().wasOk() && file.replaceWithText(path);
}
} // namespace

juce::String PedalProcessor::paramIDForSlot(int slotIndex, const char *role) {
    const juce::String r(role);
    if (slotIndex == 0) {
        if (r == "enabled" || r == "gain" || r == "tone" || r == "level" || r == "mode" || r == "capture")
            return r;
        return "s1_" + r;
    }
    return "s" + juce::String(slotIndex + 1) + "_" + r;
}

juce::AudioProcessorValueTreeState::ParameterLayout PedalProcessor::layout() {
    juce::AudioProcessorValueTreeState::ParameterLayout result;

    // Preserve exact 0.1.x / 0.2.0 parameter IDs & ranges for Slot 0 and Global Input Trim!
    result.add(std::make_unique<juce::AudioParameterFloat>(
        juce::ParameterID{"gain", 1}, "Gain", juce::NormalisableRange<float>(0.f, 99.f, 0.01f), 50.f,
        juce::AudioParameterFloatAttributes()
            .withStringFromValueFunction([](float v, int) { return juce::String(v / 9.9f, 1); })
            .withValueFromStringFunction([](const juce::String &t) {
                const float fv = t.getFloatValue();
                return fv <= 10.f ? fv * 9.9f : fv;
            })));
    result.add(std::make_unique<juce::AudioParameterFloat>(
        juce::ParameterID{"tone", 1}, "Tone", juce::NormalisableRange<float>(0.f, 99.f, 0.01f), 50.f,
        juce::AudioParameterFloatAttributes()
            .withStringFromValueFunction([](float v, int) { return juce::String(v / 9.9f, 1); })
            .withValueFromStringFunction([](const juce::String &t) {
                const float fv = t.getFloatValue();
                return fv <= 10.f ? fv * 9.9f : fv;
            })));
    result.add(std::make_unique<juce::AudioParameterFloat>(juce::ParameterID{"level", 1}, "Level", -36.f,
                                                           12.f, 0.f));
    result.add(std::make_unique<juce::AudioParameterFloat>(juce::ParameterID{"input", 1}, "Input trim", -24.f,
                                                           24.f, 0.f));
    result.add(std::make_unique<juce::AudioParameterChoice>(
        juce::ParameterID{"mode", 1}, "Mode", juce::StringArray{"Mode 1", "Mode 2", "Mode 3", "Mode 4"}, 0));
    result.add(
        std::make_unique<juce::AudioParameterBool>(juce::ParameterID{"enabled", 1}, "Pedal enabled", true));

    auto dial10Attr = juce::AudioParameterFloatAttributes()
                          .withStringFromValueFunction([](float v, int) { return juce::String(v * 0.1f, 1); })
                          .withValueFromStringFunction([](const juce::String &t) {
                              const float fv = t.getFloatValue();
                              return fv <= 10.f ? fv * 10.f : fv;
                          });
    auto dial99Attr = juce::AudioParameterFloatAttributes()
                          .withStringFromValueFunction([](float v, int) { return juce::String(v / 9.9f, 1); })
                          .withValueFromStringFunction([](const juce::String &t) {
                              const float fv = t.getFloatValue();
                              return fv <= 10.f ? fv * 9.9f : fv;
                          });

    // Extended controls for Slot 0
    result.add(std::make_unique<juce::AudioParameterFloat>(juce::ParameterID{"s1_aux1", 1}, "Slot 1 Aux 1",
                                                           juce::NormalisableRange<float>(0.f, 100.f, 0.01f),
                                                           50.f, dial10Attr));
    result.add(std::make_unique<juce::AudioParameterFloat>(juce::ParameterID{"s1_aux2", 1}, "Slot 1 Aux 2",
                                                           juce::NormalisableRange<float>(0.f, 100.f, 0.01f),
                                                           50.f, dial10Attr));
    result.add(
        std::make_unique<juce::AudioParameterBool>(juce::ParameterID{"s1_sw1", 1}, "Slot 1 Switch 1", false));
    result.add(
        std::make_unique<juce::AudioParameterBool>(juce::ParameterID{"s1_sw2", 1}, "Slot 1 Switch 2", false));

    // Global master output trim (separate from per-slot Level so legacy "level" stays Slot 0's level!)
    result.add(std::make_unique<juce::AudioParameterFloat>(juce::ParameterID{"master_out", 1}, "Output trim",
                                                           -24.f, 24.f, 0.f));

    // Parallel Splitter / Mixer parameters (v0.4.0)
    result.add(std::make_unique<juce::AudioParameterBool>(juce::ParameterID{"split_enabled", 1},
                                                          "Parallel Split Enabled", false));
    result.add(std::make_unique<juce::AudioParameterFloat>(juce::ParameterID{"mix_a_gain", 1},
                                                           "Branch A Gain", -36.f, 12.f, 0.f));
    result.add(std::make_unique<juce::AudioParameterFloat>(juce::ParameterID{"mix_b_gain", 1},
                                                           "Branch B Gain", -36.f, 12.f, 0.f));
    result.add(std::make_unique<juce::AudioParameterFloat>(juce::ParameterID{"mix_a_pan", 1}, "Branch A Pan",
                                                           juce::NormalisableRange<float>(-1.f, 1.f, 0.01f),
                                                           0.f));
    result.add(std::make_unique<juce::AudioParameterFloat>(juce::ParameterID{"mix_b_pan", 1}, "Branch B Pan",
                                                           juce::NormalisableRange<float>(-1.f, 1.f, 0.01f),
                                                           0.f));
    result.add(std::make_unique<juce::AudioParameterBool>(juce::ParameterID{"mix_a_phase", 1},
                                                          "Branch A Phase Invert", false));
    result.add(std::make_unique<juce::AudioParameterBool>(juce::ParameterID{"mix_b_phase", 1},
                                                          "Branch B Phase Invert", false));
    result.add(std::make_unique<juce::AudioParameterBool>(juce::ParameterID{"mix_a_mute", 1}, "Branch A Mute",
                                                          false));
    result.add(std::make_unique<juce::AudioParameterBool>(juce::ParameterID{"mix_b_mute", 1}, "Branch B Mute",
                                                          false));
    result.add(std::make_unique<juce::AudioParameterFloat>(
        juce::ParameterID{"mix_dry_blend", 1}, "Parallel Dry Blend",
        juce::NormalisableRange<float>(0.f, 100.f, 0.1f), 0.f));

    // Stable parameters for Slots 1..7 ("Slot 2" .. "Slot 8")
    for (int s = 1; s < numSlots; ++s) {
        const juce::String pfx = "s" + juce::String(s + 1) + "_";
        const juce::String lbl = "Slot " + juce::String(s + 1) + " ";
        result.add(std::make_unique<juce::AudioParameterBool>(juce::ParameterID{pfx + "enabled", 1},
                                                              lbl + "Enabled", true));
        result.add(std::make_unique<juce::AudioParameterFloat>(
            juce::ParameterID{pfx + "gain", 1}, lbl + "Gain",
            juce::NormalisableRange<float>(0.f, 99.f, 0.01f), 50.f, dial99Attr));
        result.add(std::make_unique<juce::AudioParameterFloat>(
            juce::ParameterID{pfx + "tone", 1}, lbl + "Tone",
            juce::NormalisableRange<float>(0.f, 99.f, 0.01f), 50.f, dial99Attr));
        result.add(std::make_unique<juce::AudioParameterFloat>(juce::ParameterID{pfx + "level", 1},
                                                               lbl + "Level", -36.f, 12.f, 0.f));
        result.add(std::make_unique<juce::AudioParameterFloat>(
            juce::ParameterID{pfx + "aux1", 1}, lbl + "Aux 1",
            juce::NormalisableRange<float>(0.f, 100.f, 0.01f), 50.f, dial10Attr));
        result.add(std::make_unique<juce::AudioParameterFloat>(
            juce::ParameterID{pfx + "aux2", 1}, lbl + "Aux 2",
            juce::NormalisableRange<float>(0.f, 100.f, 0.01f), 50.f, dial10Attr));
        result.add(std::make_unique<juce::AudioParameterChoice>(
            juce::ParameterID{pfx + "mode", 1}, lbl + "Mode",
            juce::StringArray{"Mode 1", "Mode 2", "Mode 3", "Mode 4"}, 0));
        result.add(std::make_unique<juce::AudioParameterBool>(juce::ParameterID{pfx + "sw1", 1},
                                                              lbl + "Switch 1", false));
        result.add(std::make_unique<juce::AudioParameterBool>(juce::ParameterID{pfx + "sw2", 1},
                                                              lbl + "Switch 2", false));

    }
    // Append new parameters after all existing IDs to preserve host ordering.
    for (int m = 0; m < 8; ++m)
        for (int i = 0; i < 4; ++i) {
            auto label = "Mixer " + juce::String(m + 1) + " Input " + juce::String(i + 1) + " ";
            result.add(std::make_unique<juce::AudioParameterFloat>(
                juce::ParameterID{mixerParamID(m, i, "gain"), 1}, label + "Gain", -72.f, 24.f, 0.f));
            result.add(std::make_unique<juce::AudioParameterFloat>(
                juce::ParameterID{mixerParamID(m, i, "pan"), 1}, label + "Pan", -1.f, 1.f, 0.f));
            result.add(std::make_unique<juce::AudioParameterBool>(
                juce::ParameterID{mixerParamID(m, i, "phase"), 1}, label + "Phase", false));
            result.add(std::make_unique<juce::AudioParameterBool>(
                juce::ParameterID{mixerParamID(m, i, "mute"), 1}, label + "Mute", false));
        }
    // Append IR parameters after every existing parameter. Never expand the
    // legacy four-choice mode or insert new IDs among the old host indices.
    for(int s=0;s<numSlots;++s) {
        const auto label="Slot "+juce::String(s+1)+" ";
        result.add(std::make_unique<juce::AudioParameterChoice>(juce::ParameterID{paramIDForSlot(s,"ir_type"),1},label+"Reverb Type",
            juce::StringArray{"Bloom","Cloud","Chorale","Shimmer","Magneto","Nonlinear","Reflections","Room","Hall","Plate","Spring","Swell"},8));
        result.add(std::make_unique<juce::AudioParameterFloat>(juce::ParameterID{paramIDForSlot(s,"mix"),1},label+"Reverb Mix",juce::NormalisableRange<float>(0.f,100.f,.01f),30.f));
    }
    // Append generic slots so established automation identities and indices stay stable.
    // First 8 generic roles keep exact 0.79-0.81 host indices; param9..param32 append after.
    constexpr size_t legacyGenericCount = 8;
    for (int s = 0; s < numSlots; ++s)
        for (size_t i = 0; i < legacyGenericCount; ++i)
            result.add(std::make_unique<juce::AudioParameterFloat>(
                juce::ParameterID{paramIDForSlot(s, pedal::genericControlRoles[i]), 1},
                "Slot " + juce::String(s + 1) + " Parameter " + juce::String(int(i + 1)),
                juce::NormalisableRange<float>(0.f, 100.f, 0.01f), 0.f));
    for (int s = 0; s < numSlots; ++s)
        for (size_t i = legacyGenericCount; i < pedal::genericControlRoles.size(); ++i)
            result.add(std::make_unique<juce::AudioParameterFloat>(
                juce::ParameterID{paramIDForSlot(s, pedal::genericControlRoles[i]), 1},
                "Slot " + juce::String(s + 1) + " Parameter " + juce::String(int(i + 1)),
                juce::NormalisableRange<float>(0.f, 100.f, 0.01f), 0.f));
    return result;
}

PedalProcessor::PedalProcessor()
    : AudioProcessor(BusesProperties()
                         .withInput("Input", juce::AudioChannelSet::mono(), true)
                         .withOutput("Output", juce::AudioChannelSet::stereo(), true)),
      parameters(*this, nullptr, "PedalState", layout()) {
    for (int m = 0; m < 8; ++m)
        for (int i = 0; i < 4; ++i)
            mixerParams[m][i] = {parameters.getRawParameterValue(mixerParamID(m, i, "gain")),
                                 parameters.getRawParameterValue(mixerParamID(m, i, "pan")),
                                 parameters.getRawParameterValue(mixerParamID(m, i, "phase")),
                                 parameters.getRawParameterValue(mixerParamID(m, i, "mute"))};
    globalInputTrim = parameters.getRawParameterValue("input");
    globalMasterOut = parameters.getRawParameterValue("master_out");
    parallelParams.splitEnabled = parameters.getRawParameterValue("split_enabled");
    parallelParams.gainA = parameters.getRawParameterValue("mix_a_gain");
    parallelParams.gainB = parameters.getRawParameterValue("mix_b_gain");
    parallelParams.panA = parameters.getRawParameterValue("mix_a_pan");
    parallelParams.panB = parameters.getRawParameterValue("mix_b_pan");
    parallelParams.phaseA = parameters.getRawParameterValue("mix_a_phase");
    parallelParams.phaseB = parameters.getRawParameterValue("mix_b_phase");
    parallelParams.muteA = parameters.getRawParameterValue("mix_a_mute");
    parallelParams.muteB = parameters.getRawParameterValue("mix_b_mute");
    parallelParams.dryBlend = parameters.getRawParameterValue("mix_dry_blend");
    for (int s = 0; s < numSlots; ++s) {
        auto &sp = slotParams[s];
        sp.enabled = parameters.getRawParameterValue(paramIDForSlot(s, "enabled"));
        sp.gain = parameters.getRawParameterValue(paramIDForSlot(s, "gain"));
        sp.tone = parameters.getRawParameterValue(paramIDForSlot(s, "tone"));
        sp.level = parameters.getRawParameterValue(paramIDForSlot(s, "level"));
        sp.aux1 = parameters.getRawParameterValue(paramIDForSlot(s, "aux1"));
        sp.aux2 = parameters.getRawParameterValue(paramIDForSlot(s, "aux2"));
        sp.mode = parameters.getRawParameterValue(paramIDForSlot(s, "mode"));
        sp.sw1 = parameters.getRawParameterValue(paramIDForSlot(s, "sw1"));
        sp.sw2 = parameters.getRawParameterValue(paramIDForSlot(s, "sw2"));
        sp.irType=parameters.getRawParameterValue(paramIDForSlot(s,"ir_type"));
        sp.mix=parameters.getRawParameterValue(paramIDForSlot(s,"mix"));
        for (size_t i = 0; i < sp.generic.size(); ++i)
            sp.generic[i] = parameters.getRawParameterValue(paramIDForSlot(s, pedal::genericControlRoles[i]));
    }

    const auto global = readGlobalLibraryPath();
    if (global.isNotEmpty())
        libraryRoot = juce::File(global).getFullPathName();
    for (auto start :
         {juce::File::getSpecialLocation(juce::File::currentApplicationFile).getParentDirectory(),
          juce::File::getCurrentWorkingDirectory()}) {
        if (libraryRoot.isNotEmpty())
            break;
        for (int depth = 0; depth < 9; ++depth) {
            if (start.getChildFile("Pedal Pack").isDirectory()) {
                libraryRoot = start.getChildFile("Pedal Pack").getFullPathName();
                break;
            }
            start = start.getParentDirectory();
        }
        if (libraryRoot.isNotEmpty())
            break;
    }
    loader = std::thread([this] { runLoader(); });
    startTimer(20);
}

PedalProcessor::~PedalProcessor() {
    stopTimer();
    stopLoader();
    delete pendingGraph.exchange(nullptr);
    delete retiredGraph.exchange(nullptr);
}

void PedalProcessor::stopLoader() {
    stopping = true;
    if (loader.joinable())
        loader.join();
    stopping = false;
}

pedal::SlotParameterValues PedalProcessor::readSlotParameters(int s) const {
    pedal::SlotParameterValues v{};
    if (s < 0 || s >= numSlots)
        return v;
    const auto &sp = slotParams[s];
    v.enabled = sp.enabled->load() > 0.5f;
    v.gain = sp.gain->load();
    v.tone = sp.tone->load();
    v.levelDb = sp.level->load();
    v.aux1 = sp.aux1->load();
    v.aux2 = sp.aux2->load();
    v.mode = static_cast<int>(std::round(sp.mode->load()));
    v.sw1 = sp.sw1->load() > 0.5f ? 1 : 0;
    v.sw2 = sp.sw2->load() > 0.5f ? 1 : 0;
    v.capture = 0; // Source snapshots are not a host parameter.
    v.irType=int(std::round(sp.irType->load())); v.mix=sp.mix->load();
    for (size_t i = 0; i < v.generic.size(); ++i)
        v.generic[i] = sp.generic[i]->load() * 0.01f;
    return v;
}

int PedalProcessor::allocateSlotLocked(int preferredSlot) {
    auto isUsed = [&](int s) {
        return std::any_of(nodes.begin(), nodes.end(), [&](const auto &n) { return n.slotIndex == s; });
    };
    if (preferredSlot >= 0 && preferredSlot < numSlots && !isUsed(preferredSlot))
        return preferredSlot;
    // Prefer fresh slots that were not previously used/automated before reusing freed slots
    for (int s = 0; s < numSlots; ++s)
        if (!isUsed(s) && !slotEverAutomated[s])
            return s;
    for (int s = 0; s < numSlots; ++s)
        if (!isUsed(s))
            return s;
    return -1;
}

void PedalProcessor::resetSlotParametersToDefault(int slotIndex, const pedal::PackInfo *pack) {
    if (slotIndex < 0 || slotIndex >= numSlots)
        return;
    auto setNorm = [&](const char *role, float plainVal) {
        if (auto *p = parameters.getParameter(paramIDForSlot(slotIndex, role))) {
            p->beginChangeGesture();
            p->setValueNotifyingHost(p->convertTo0to1(plainVal));
            p->endChangeGesture();
        }
    };
    setNorm("enabled", 1.f);
    setNorm("gain", 50.f);
    setNorm("tone", 50.f);
    setNorm("level", 0.f);
    setNorm("aux1", 50.f);
    setNorm("aux2", 50.f);
    setNorm("mode", 0.f);
    setNorm("sw1", 0.f);
    setNorm("sw2", 0.f);
    setNorm("capture", 0.f);
    setNorm("ir_type",8.f); setNorm("mix",30.f);
    for (const auto* role : pedal::genericControlRoles)
        setNorm(role, 0.f);

    if (pack && pack->hasRuntimeEngine()) {
        for (const auto &ctrl : pack->controls) {
            const float span = std::max(1.e-6f, ctrl.maxValue - ctrl.minValue);
            const float norm = std::clamp((ctrl.defaultValue - ctrl.minValue) / span, 0.f, 1.f);
            if (ctrl.id == "gain")
                setNorm("gain", norm * 99.f);
            else if (ctrl.id == "tone")
                setNorm("tone", norm * 99.f);
            else if (ctrl.id == "aux1")
                setNorm("aux1", norm * 100.f);
            else if (ctrl.id == "aux2")
                setNorm("aux2", norm * 100.f);
            else if (ctrl.id == "mode")
                setNorm("mode", ctrl.defaultValue);
            else if (ctrl.id == "sw1")
                setNorm("sw1", ctrl.defaultValue);
            else if (ctrl.id == "sw2")
                setNorm("sw2", ctrl.defaultValue);
            else if (ctrl.id == "level")
                setNorm("level", ctrl.defaultValue);
            else if(ctrl.id=="ir_type") setNorm("ir_type",ctrl.defaultValue);
            else if (ctrl.id == "mix" || pedal::genericControlIndex(ctrl.id) >= 0)
                setNorm(ctrl.id.c_str(), norm * 100.f);
        }
    }
}

void PedalProcessor::publishActiveGraphLocked(unsigned generation) {
    auto next = std::make_unique<RuntimeGraph>();
    double graphTail=0;
    next->generation = generation;
    for (const auto &node : nodes)
        if (node.activeUnit)
            next->orderedNodes.push_back({node.activeUnit, node.branch});

    int firstPar = -1, lastPar = -1;
    for (int i = 0; i < static_cast<int>(next->orderedNodes.size()); ++i) {
        if (next->orderedNodes[i].branch != pedal::BranchAssignment::Serial) {
            if (firstPar < 0)
                firstPar = i;
            lastPar = i;
        }
    }
    if (firstPar >= 0) {
        next->hasParallelRegion = true;
        for (int i = 0; i < static_cast<int>(next->orderedNodes.size()); ++i) {
            const auto &rn = next->orderedNodes[i];
            if (i < firstPar)
                next->preSplit.push_back(rn);
            else if (i > lastPar)
                next->postMerge.push_back(rn);
            else if (rn.branch == pedal::BranchAssignment::ParallelB)
                next->branchB.push_back(rn);
            else
                next->branchA.push_back(rn); // ParallelA or Serial inside parallel window routes to A
        }
    } else {
        next->preSplit = next->orderedNodes;
    }

    syncRoutingPedalsLocked();
    const bool containsStereo=std::any_of(nodes.begin(),nodes.end(),[](const auto &n){return n.activeInfo.isStereo();});
    next->freeRouting = containsStereo || (routingState.enabled && (!routingState.legacySwitch || routingState.boardMode));
    if (next->freeRouting) {
        const auto full = !routingState.enabled || routingState.legacySwitch ? legacyRoutingLocked() : routingState;
        const auto active = routingState.boardMode ? pedal::routing::boardProjection(full) : full;
        for (const auto &node : nodes)
            next->bySlot[node.slotIndex] = node.activeUnit;
        std::vector<int> delays(active.nodes.size());
        for (size_t i = 0; i < active.nodes.size(); ++i) {
            const auto &node = active.nodes[i];
            if (node.kind == pedal::routing::Kind::Pedal && next->bySlot[node.slot])
                delays[i] = next->bySlot[node.slot]->latency48k();
        }
        next->routing = std::make_unique<pedal::routing::Executor>(pedal::routing::compile(active, delays));
        const auto &plan=next->routing->getPlan();
        next->latency48k = plan.latency;
        std::vector<double> tails(plan.ops.size());
        std::vector<bool> reachable(plan.ops.size());
        for(size_t i=0;i<plan.ops.size();++i) {
            const auto &op=plan.ops[i];
            reachable[i]=op.node.kind==pedal::routing::Kind::Input;
            for(int source:op.sources) if(source>=0 && reachable[source]) {
                reachable[i]=true;tails[i]=std::max(tails[i],tails[source]);
            }
            if(reachable[i] && op.node.kind==pedal::routing::Kind::Pedal && next->bySlot[op.node.slot])
                tails[i]+=next->bySlot[op.node.slot]->tailSeconds();
        }
        if(plan.output>=0 && reachable[plan.output]) graphTail=tails[plan.output];
        for (const auto &node : routingState.nodes)
            if (node.legacyMixer)
                next->legacyMixerSlot = node.slot;
    }
    delete pendingGraph.exchange(next.release());
    tailSeconds.store(graphTail);
    publishedVersion = generation;
}

void PedalProcessor::loadPack(const juce::File &folder, bool lite, const juce::String &id,
                              const juce::String &captureFile, bool rawMode) {
    Edit edit(*this, "Load pedal");
    std::lock_guard lock(stateMutex);
    if (nodes.empty()) {
        ManagedNode node;
        node.instanceID = juce::Uuid().toString();
        node.slotIndex = 0;
        slotEverAutomated[0] = true;
        nodes.push_back(std::move(node));
    }
    auto &first = nodes.front();
    first.requestedFolder = folder.getFullPathName();
    first.requestedLite = lite;
    first.requestedRawMode = false;
    first.requestedPackID = id;
    first.requestedCapture = captureFile;
    first.loading = true;
    first.failed = false;
    first.error.clear();
    const unsigned v = ++requestVersion;
    first.nodeRequestVersion = v;
    message = "Loading continuous pedal model...";
    loadPercent = 0;
}

juce::String PedalProcessor::addPedalNode(const juce::File &folder, bool lite, bool rawMode,
                                          int insertPosition, const juce::String &packID,
                                          pedal::BranchAssignment branch) {
    Edit edit(*this, "Add pedal");
    juce::String createdID;
    int assignedSlot = -1;
    pedal::PackInfo previewInfo;
    try {
        if (folder.isDirectory())
            previewInfo =
                pedal::inspectPack(std::filesystem::path(folder.getFullPathName().toWideCharPointer()));
    } catch (...) {
    }
    {
        std::lock_guard lock(stateMutex);
        if (static_cast<int>(nodes.size()) >= numSlots) {
            message = "Maximum of " + juce::String(numSlots) + " pedal slots reached";
            return {};
        }
        assignedSlot = allocateSlotLocked();
        if (assignedSlot < 0)
            return {};
        slotEverAutomated[assignedSlot] = true;

        ManagedNode node;
        node.instanceID = juce::Uuid().toString();
        createdID = node.instanceID;
        node.slotIndex = assignedSlot;
        node.branch = branch;
        node.requestedFolder = folder.getFullPathName();
        node.requestedPackID = packID;
        node.requestedLite = lite;
        node.requestedRawMode = false;
        if (!previewInfo.id.empty())
            node.activeInfo =
                previewInfo; // Show immediate pedal identity & enclosure while worker loads DSP!
        node.loading = true;
        const unsigned v = ++requestVersion;
        node.nodeRequestVersion = v;

        if (insertPosition >= 0 && insertPosition <= static_cast<int>(nodes.size()))
            nodes.insert(nodes.begin() + insertPosition, std::move(node));
        else
            nodes.push_back(std::move(node));

        message = "Loading pedal...";
        loadPercent = 0;
    }
    resetSlotParametersToDefault(assignedSlot, previewInfo.id.empty() ? nullptr : &previewInfo);
    return createdID;
}

juce::String PedalProcessor::duplicatePedalNode(const juce::String &instanceID) {
    Edit edit(*this, "Duplicate pedal");
    juce::File folder;
    juce::String packID, userFile;
    bool lite = true, rawMode = false;
    int srcSlot = -1, insertPos = -1;
    pedal::BranchAssignment srcBranch = pedal::BranchAssignment::Serial;
    {
        std::lock_guard lock(stateMutex);
        for (size_t i = 0; i < nodes.size(); ++i) {
            if (nodes[i].instanceID == instanceID) {
                srcSlot = nodes[i].slotIndex;
                srcBranch = nodes[i].branch;
                insertPos = static_cast<int>(i) + 1;
                const auto pathStr = nodes[i].activeInfo.folder.empty()
                                         ? nodes[i].requestedFolder
                                         : juce::String(nodes[i].activeInfo.folder.wstring().c_str());
                folder = juce::File(pathStr);
                packID = nodes[i].activeInfo.id.empty()
                             ? nodes[i].requestedPackID
                             : juce::String::fromUTF8(nodes[i].activeInfo.id.c_str());
                lite = nodes[i].requestedLite;
                rawMode = nodes[i].requestedRawMode;
                userFile = nodes[i].activeUnit ? nodes[i].activeUserFile : nodes[i].requestedUserFile;
                break;
            }
        }
    }
    if (srcSlot < 0)
        return {};
    const auto srcVals = readSlotParameters(srcSlot);
    const auto newID = addPedalNode(folder, lite, rawMode, insertPos, packID, srcBranch);
    if (newID.isEmpty())
        return {};
    if (userFile.isNotEmpty())
        setPedalNodeUserFile(newID, juce::File(userFile));
    int dstSlot = -1;
    {
        std::lock_guard lock(stateMutex);
        for (const auto &n : nodes)
            if (n.instanceID == newID)
                dstSlot = n.slotIndex;
    }
    if (dstSlot >= 0) {
        auto copyParam = [&](const char *role, float plain) {
            if (auto *p = parameters.getParameter(paramIDForSlot(dstSlot, role)))
                p->setValueNotifyingHost(p->convertTo0to1(plain));
        };
        copyParam("enabled", srcVals.enabled ? 1.f : 0.f);
        copyParam("gain", srcVals.gain);
        copyParam("tone", srcVals.tone);
        copyParam("level", srcVals.levelDb);
        copyParam("aux1", srcVals.aux1);
        copyParam("aux2", srcVals.aux2);
        copyParam("mode", static_cast<float>(srcVals.mode));
        copyParam("sw1", srcVals.sw1 ? 1.f : 0.f);
        copyParam("sw2", srcVals.sw2 ? 1.f : 0.f);
        copyParam("capture", static_cast<float>(srcVals.capture));
        copyParam("ir_type",float(srcVals.irType)); copyParam("mix",srcVals.mix);
        for (size_t i = 0; i < srcVals.generic.size(); ++i)
            copyParam(pedal::genericControlRoles[i], srcVals.generic[i] * 100.f);
    }
    return newID;
}

void PedalProcessor::removePedalNode(const juce::String &instanceID) {
    Edit edit(*this, "Delete pedal");
    std::lock_guard lock(stateMutex);
    auto it =
        std::find_if(nodes.begin(), nodes.end(), [&](const auto &n) { return n.instanceID == instanceID; });
    if (it == nodes.end())
        return;
    nodes.erase(it);
    const unsigned v = ++requestVersion;
    publishActiveGraphLocked(v);
    message = nodes.empty() ? "Empty board (dry signal)"
                            : (juce::String(static_cast<int>(nodes.size())) + " pedal(s) in chain");
}

void PedalProcessor::movePedalNode(const juce::String &instanceID, int newOrderIndex) {
    Edit edit(*this, "Reorder pedals");
    std::lock_guard lock(stateMutex);
    auto it =
        std::find_if(nodes.begin(), nodes.end(), [&](const auto &n) { return n.instanceID == instanceID; });
    if (it == nodes.end())
        return;
    const int oldIdx = static_cast<int>(it - nodes.begin());
    const int target = std::clamp(newOrderIndex, 0, static_cast<int>(nodes.size()) - 1);
    if (oldIdx == target)
        return;
    ManagedNode moved = std::move(*it);
    nodes.erase(it);
    nodes.insert(nodes.begin() + target, std::move(moved));
    // Reordering ONLY updates the signal graph connections; slotIndex & automation IDs never change!
    const unsigned v = ++requestVersion;
    publishActiveGraphLocked(v);
}

void PedalProcessor::setPedalNodeBranch(const juce::String &instanceID, pedal::BranchAssignment branch) {
    Edit edit(*this, "Change branch");
    bool enableSplitParam = false;
    {
        std::lock_guard lock(stateMutex);
        auto it = std::find_if(nodes.begin(), nodes.end(),
                               [&](const auto &n) { return n.instanceID == instanceID; });
        if (it == nodes.end() || it->branch == branch)
            return;
        it->branch = branch;
        if (branch != pedal::BranchAssignment::Serial)
            enableSplitParam = true;
        const unsigned v = ++requestVersion;
        publishActiveGraphLocked(v);
    }
    if (enableSplitParam && !isSplitEnabled())
        setSplitEnabled(true);
}

void PedalProcessor::setSplitEnabled(bool enabled) {
    Edit edit(*this, "Parallel routing");
    if (auto *p = parameters.getParameter("split_enabled")) {
        p->beginChangeGesture();
        p->setValueNotifyingHost(enabled ? 1.f : 0.f);
        p->endChangeGesture();
    }
    if (enabled) {
        // If user turns on Parallel Split and all current pedals are still Serial, default first two into A &
        // B for immediate usability!
        std::lock_guard lock(stateMutex);
        const bool anyPar = std::any_of(nodes.begin(), nodes.end(), [](const auto &n) {
            return n.branch != pedal::BranchAssignment::Serial;
        });
        if (!anyPar && !nodes.empty()) {
            nodes[0].branch = pedal::BranchAssignment::ParallelA;
            if (nodes.size() >= 2)
                nodes[1].branch = pedal::BranchAssignment::ParallelB;
            const unsigned v = ++requestVersion;
            publishActiveGraphLocked(v);
        }
    }
}

bool PedalProcessor::isSplitEnabled() const {
    return parallelParams.splitEnabled && parallelParams.splitEnabled->load() > 0.5f;
}

pedal::ParallelMixerParams PedalProcessor::readParallelMixerParameters() const {
    pedal::ParallelMixerParams m{};
    m.splitEnabled = isSplitEnabled();
    m.gainADb = parallelParams.gainA ? parallelParams.gainA->load() : 0.f;
    m.gainBDb = parallelParams.gainB ? parallelParams.gainB->load() : 0.f;
    m.panA = parallelParams.panA ? parallelParams.panA->load() : 0.f;
    m.panB = parallelParams.panB ? parallelParams.panB->load() : 0.f;
    m.phaseInvertA = parallelParams.phaseA && parallelParams.phaseA->load() > 0.5f;
    m.phaseInvertB = parallelParams.phaseB && parallelParams.phaseB->load() > 0.5f;
    m.muteA = parallelParams.muteA && parallelParams.muteA->load() > 0.5f;
    m.muteB = parallelParams.muteB && parallelParams.muteB->load() > 0.5f;
    m.dryBlend = parallelParams.dryBlend ? parallelParams.dryBlend->load() : 0.f;
    return m;
}

void PedalProcessor::replacePedalNodePack(const juce::String &instanceID, const juce::File &folder, bool lite,
                                          bool rawMode, const juce::String &packID,
                                          const juce::String &captureFile) {
    Edit edit(*this, "Replace pedal");
    int slot = -1;
    bool changedType = false;
    pedal::PackInfo previewInfo;
    try {
        if (folder.isDirectory())
            previewInfo =
                pedal::inspectPack(std::filesystem::path(folder.getFullPathName().toWideCharPointer()));
    } catch (...) {
    }
    {
        std::lock_guard lock(stateMutex);
        auto it = std::find_if(nodes.begin(), nodes.end(),
                               [&](const auto &n) { return n.instanceID == instanceID; });
        if (it == nodes.end())
            return;
        if(!previewInfo.id.empty() && routingState.enabled && !routingState.legacySwitch) {
            auto candidate=routingState;
            for(auto &node:candidate.nodes)
                if(node.id==instanceID.toStdString()) node.stereo=previewInfo.isStereo();
            try { pedal::routing::compile(candidate); }
            catch(const std::exception &e) {
                message=juce::String("Cannot replace pedal: ")+e.what();
                return;
            }
        }
        slot = it->slotIndex;
        changedType = !previewInfo.id.empty() && previewInfo.id != it->activeInfo.id;
        it->requestedFolder = folder.getFullPathName();
        it->requestedLite = lite;
        it->requestedRawMode = false;
        it->requestedPackID = packID;
        it->requestedCapture = captureFile;
        if (changedType) {
            it->requestedUserFile.clear();
            it->activeUserFile.clear();
        }
        it->loading = true;
        it->failed = false;
        it->error.clear();
        const unsigned v = ++requestVersion;
        it->nodeRequestVersion = v;
        message = "Loading pedal...";
        loadPercent = 0;
    }
    if (changedType && slot >= 0 && captureFile.isEmpty())
        resetSlotParametersToDefault(slot, &previewInfo);
}

void PedalProcessor::setPedalNodeQuality(const juce::String &instanceID, bool lite) {
    Edit edit(*this, "Change quality");
    juce::File folder;
    juce::String packID;
    bool rawMode = false;
    {
        std::lock_guard lock(stateMutex);
        for (auto &n : nodes)
            if (n.instanceID == instanceID) {
                if (n.loading || !n.activeInfo.supportsQualitySelection())
                    return;
                const auto p = n.activeInfo.folder.empty()
                                   ? n.requestedFolder
                                   : juce::String(n.activeInfo.folder.wstring().c_str());
                folder = juce::File(p);
                packID = juce::String::fromUTF8(n.activeInfo.id.c_str());
                rawMode = n.requestedRawMode;
                break;
            }
    }
    if (folder.getFullPathName().isNotEmpty())
        replacePedalNodePack(instanceID, folder, lite, rawMode, packID);
}

void PedalProcessor::setPedalNodeUserFile(const juce::String &instanceID, const juce::File &file) {
    const auto path = file.getFullPathName();
    Edit edit(*this, path.isEmpty() ? "Clear loaded file" : "Load external file");
    std::lock_guard lock(stateMutex);
    auto it = std::find_if(nodes.begin(), nodes.end(),
                           [&](const auto &n) { return n.instanceID == instanceID; });
    if (it == nodes.end() || !it->activeInfo.hasLoader())
        return;
    it->requestedUserFile = path;
    it->loading = true;
    it->failed = false;
    it->error.clear();
    it->nodeRequestVersion = ++requestVersion;
    message = path.isEmpty() ? "Clearing loaded file..." : ("Loading " + file.getFileName() + "...");
    loadPercent = 0;
}

std::vector<PedalProcessor::NodeSnapshot> PedalProcessor::chainSnapshot() const {
    std::lock_guard lock(stateMutex);
    std::vector<NodeSnapshot> out;
    out.reserve(nodes.size());
    for (const auto &n : nodes) {
        NodeSnapshot snap;
        snap.instanceID = n.instanceID;
        snap.slotIndex = n.slotIndex;
        snap.branch = n.branch;
        snap.info = n.activeInfo;
        snap.lite = n.activeUnit ? n.activeLite : n.requestedLite;
        snap.rawMode = n.activeUnit ? n.activeRawMode : n.requestedRawMode;
        snap.loading = n.loading;
        snap.failed = n.failed;
        snap.error = n.error;
        snap.activeIRType = n.activeUnit && n.activeUnit->isIRActive() ? n.activeUnit->irType() : -1;
        snap.userFile = n.loading ? n.requestedUserFile : (n.activeUnit ? n.activeUserFile : n.requestedUserFile);
        out.push_back(std::move(snap));
    }
    return out;
}

void PedalProcessor::runLoader() {
    while (!stopping) {
        delete retiredGraph.exchange(nullptr);

        juce::String targetInstance, pathString, root, id, captureFile, userFile;
        bool lite = true, rawMode = false;
        int slotIndex = 0,initialIRType=8;
        unsigned nodeReqVer = 0;
        bool foundWork = false;
        {
            std::lock_guard lock(stateMutex);
            root = libraryRoot;
            for(auto &n:nodes) if(n.activeInfo.hasIR) {
                const int wanted=readSlotParameters(n.slotIndex).irType;
                if(wanted!=n.requestedIRType) {
                    n.requestedIRType=wanted; n.loading=true; n.failed=false; n.error.clear();
                    n.nodeRequestVersion=++requestVersion;
                    message="Loading reverb type...";
                }
            }
            for (auto &n : nodes) {
                if (n.loading && n.nodeCompletedVersion < n.nodeRequestVersion) {
                    targetInstance = n.instanceID;
                    pathString = n.requestedFolder;
                    id = n.requestedPackID;
                    captureFile = n.requestedCapture;
                    userFile = n.requestedUserFile;
                    lite = n.requestedLite;
                    rawMode = n.requestedRawMode;
                    slotIndex = n.slotIndex;
                    nodeReqVer = n.nodeRequestVersion;
                    initialIRType=readSlotParameters(slotIndex).irType;
                    n.requestedIRType=initialIRType;
                    foundWork = true;
                    break;
                }
            }
        }
        if (!foundWork) {
            std::this_thread::sleep_for(std::chrono::milliseconds(8));
            continue;
        }

        try {
            root = libraryPath();
            auto unit = std::make_shared<pedal::PedalUnit>();
            const auto path =
                pedal::resolvePack(std::filesystem::path(root.toWideCharPointer()), id.toStdString(),
                                   std::filesystem::path(pathString.toWideCharPointer()));
            const auto info = pedal::inspectPack(path);
            if (!info.hasRuntimeEngine())
                throw std::runtime_error("This pack needs a supported runtime engine");
            if (info.hasNativeModule() && !info.nativeIsInLibrary(std::filesystem::path(root.toWideCharPointer())))
                throw std::runtime_error("Native DSP Packs must be in the selected Library");
            const bool preferParametric = true;
            const size_t totalItems = info.hasIR ? (initialIRType == 4 || initialIRType == 5 ? 27 : 9) : 1;

            unit->load(path, lite, preferParametric, [this, targetInstance, nodeReqVer, totalItems, slotIndex, initialIRType, hasIR=info.hasIR](int n) {
                loadPercent = static_cast<float>(n) / static_cast<float>(totalItems);
                if (stopping.load())
                    return false;
                if(hasIR && readSlotParameters(slotIndex).irType!=initialIRType)
                    return false;
                std::lock_guard lock(stateMutex);
                for (const auto &nd : nodes)
                    if (nd.instanceID == targetInstance)
                        return nd.nodeRequestVersion == nodeReqVer;
                return false;
            }, initialIRType, std::filesystem::path(userFile.toWideCharPointer()));
            if (stopping)
                break;

            std::lock_guard lock(stateMutex);
            auto it = std::find_if(nodes.begin(), nodes.end(),
                                   [&](const auto &nd) { return nd.instanceID == targetInstance; });
            if (it == nodes.end() || it->nodeRequestVersion != nodeReqVer)
                continue;
            if(info.hasIR && readSlotParameters(slotIndex).irType!=initialIRType)
                continue;

            const auto &loadedPack = unit->info();
            // Validate a replacement's channel capability before committing it.
            // A mono pedal cannot silently consume an existing stereo cable.
            if(routingState.enabled && !routingState.legacySwitch) {
                auto candidate=routingState;
                for(auto &node:candidate.nodes)
                    if(node.id==targetInstance.toStdString()) node.stereo=loadedPack.isStereo();
                pedal::routing::compile(candidate);
            }
            if (captureFile.isNotEmpty() && !loadedPack.continuous) {
                bool found = false;
                for (size_t i = 0; i < loadedPack.captures.size(); ++i) {
                    if (juce::String(loadedPack.captures[i].filename().wstring().c_str()) == captureFile) {
                        if (auto *capP = parameters.getParameter(paramIDForSlot(slotIndex, "capture")))
                            capP->setValueNotifyingHost(static_cast<float>(i) / 511.f);
                        if (unit->isParametricActive() && i < loadedPack.anchorPresets.size()) {
                            const auto &vals = loadedPack.anchorPresets[i].normalizedValues;
                            int ci = 0;
                            for (const auto &ctrl : loadedPack.controls) {
                                if (ctrl.kind == pedal::ControlKind::PostLevelDb)
                                    continue;
                                if (ci >= static_cast<int>(vals.size()))
                                    break;
                                const float norm = std::clamp(vals[ci++], 0.f, 1.f);
                                auto setP = [&](const char *r, float plain) {
                                    if (auto *p = parameters.getParameter(paramIDForSlot(slotIndex, r)))
                                        p->setValueNotifyingHost(p->convertTo0to1(plain));
                                };
                                if (ctrl.id == "gain")
                                    setP("gain", norm * 99.f);
                                else if (ctrl.id == "tone")
                                    setP("tone", norm * 99.f);
                                else if (ctrl.id == "aux1")
                                    setP("aux1", norm * 100.f);
                                else if (ctrl.id == "aux2")
                                    setP("aux2", norm * 100.f);
                                else if (ctrl.id == "mode")
                                    setP("mode", std::round(norm * std::max(1.f, ctrl.maxValue)));
                                else if (ctrl.id == "sw1")
                                    setP("sw1", std::round(norm * std::max(1.f, ctrl.maxValue)));
                                else if (ctrl.id == "sw2")
                                    setP("sw2", std::round(norm * std::max(1.f, ctrl.maxValue)));
                            }
                        }
                        found = true;
                        break;
                    }
                }
                if (!found && !loadedPack.captures.empty())
                    throw std::runtime_error("Legacy source setting is missing from this pack");
            }

            unit->instanceID = targetInstance.toStdString();
            unit->slotIndex = slotIndex;
            unit->generation = nodeReqVer;

            it->activeUnit = unit;
            it->activeInfo = loadedPack;
            it->activeLite = lite;
            it->activeRawMode = !unit->isParametricActive() && !loadedPack.isStereo() && !loadedPack.hasLoader();
            it->activeUserFile = userFile;
            it->requestedFolder = juce::String(path.wstring().c_str());
            it->requestedPackID = juce::String::fromUTF8(loadedPack.id.c_str());
            it->loading = false;
            it->failed = false;
            it->error.clear();
            it->nodeCompletedVersion = nodeReqVer;
            loadPercent = 1.f;

            if (loadedPack.hasLoader()) {
                const auto fileLabel = userFile.isEmpty() ? juce::String("Empty") : juce::File(userFile).getFileName();
                message = juce::String::fromUTF8(loadedPack.name.c_str()) + " (" + fileLabel + ")";
            } else {
                const juce::String modeTag =
                    loadedPack.hasNativeModule() ? "Native DSP" : unit->isIRActive()?"IR Hybrid":unit->isParametricActive() ? "Parametric" : (loadedPack.continuous ? "2D Grid" : "Captures");
                message = juce::String::fromUTF8(loadedPack.name.c_str()) + (lite ? " / Lite (" : " / Full (") +
                          modeTag + ")" +
                          (nodes.size() > 1 ? (" [" + juce::String(static_cast<int>(nodes.size())) + " pedals]")
                                            : juce::String());
            }

            // Check if all nodes have caught up to publish up to requestVersion
            bool anyLoading = false;
            for (const auto &nd : nodes)
                if (nd.loading && nd.nodeCompletedVersion < nd.nodeRequestVersion)
                    anyLoading = true;
            publishActiveGraphLocked(anyLoading ? nodeReqVer : requestVersion.load());
        } catch (const std::exception &e) {
            std::lock_guard lock(stateMutex);
            auto it = std::find_if(nodes.begin(), nodes.end(),
                                   [&](const auto &nd) { return nd.instanceID == targetInstance; });
            if (it != nodes.end() && it->nodeRequestVersion == nodeReqVer) {
                // A changed Type is a superseded load, including the first
                // load before activeInfo exists. Keep the node and queue the
                // latest selection instead of deleting it or reporting failure.
                const int wantedType=readSlotParameters(slotIndex).irType;
                if(std::string(e.what())=="Loading cancelled" && wantedType!=initialIRType && !stopping.load()) {
                    it->requestedIRType=wantedType;
                    it->nodeRequestVersion=++requestVersion;
                    it->loading=true;it->failed=false;it->error.clear();
                    message="Loading reverb type...";
                    continue;
                }
                const bool hadPrevious = (it->activeUnit != nullptr);
                failedVersion = requestVersion.load();
                loadPercent = 0.f;
                message = juce::String("Load failed: ") + e.what() +
                          (hadPrevious ? " / previous pedal retained" : "");
                if (!hadPrevious && it->activeInfo.id.empty() && nodes.size() > 1) {
                    nodes.erase(it);
                } else {
                    it->loading = false;
                    it->failed = true;
                    it->error = e.what();
                    it->nodeCompletedVersion = nodeReqVer;
                }
            }
        }
    }
    delete retiredGraph.exchange(nullptr);
}

juce::String PedalProcessor::status() const {
    std::lock_guard lock(stateMutex);
    if (hostSampleRate.load() > 0 && !sampleRateOK.load())
        return "Unsupported sample rate (32-192 kHz required) / passing dry input / " + message;
    if (sampleRateOK.load() && std::abs(hostSampleRate.load() - 48000) >= 0.01)
        return message + " / " + juce::String(hostSampleRate.load() / 1000.0, 1) + " kHz <-> NAM 48 kHz";
    return message;
}

juce::String PedalProcessor::packPath() const {
    std::lock_guard lock(stateMutex);
    if (nodes.empty())
        return {};
    const auto &n = nodes.front();
    if (!n.activeInfo.folder.empty())
        return juce::String(n.activeInfo.folder.wstring().c_str());
    return n.requestedFolder;
}

juce::String PedalProcessor::libraryPath() const {
    const auto shared = readGlobalLibraryPath();
    if (shared.isNotEmpty())
        return shared;
    std::lock_guard lock(stateMutex);
    return libraryRoot;
}

void PedalProcessor::setLibrary(const juce::File &root) {
    juce::File resolved = root;
    // Smart auto-correction if user clicked inside a pack subfolder or 'parametric/' subfolder!
    for (int up = 0; up < 3 && resolved.exists(); ++up) {
        if (resolved.getFileName().equalsIgnoreCase("parametric")) {
            resolved = resolved.getParentDirectory();
            continue;
        }
        if (resolved.getChildFile("pack.json").existsAsFile()) {
            auto parent = resolved.getParentDirectory();
            if (parent.isDirectory()) {
                resolved = parent;
                break;
            }
        }
        break;
    }
    const bool saved = writeGlobalLibraryPath(resolved.getFullPathName());
    std::lock_guard lock(stateMutex);
    if (!saved) {
        message = "Library global settings could not be saved. Check folder permissions.";
        return;
    }
    libraryRoot = resolved.getFullPathName();
    bool retried = false;
    for (auto &n : nodes) {
        if (n.failed) {
            n.loading = true;
            n.failed = false;
            n.nodeRequestVersion = ++requestVersion;
            retried = true;
        }
    }
    if (retried) {
        message = "Retrying pack in the selected library...";
        loadPercent = 0;
    }
}

std::vector<pedal::PackInfo> PedalProcessor::library(std::vector<std::string> *errors) const {
    auto root = libraryPath();
    if (root.isEmpty())
        return {};
    if (!juce::File(root).isDirectory()) {
        if (errors)
            errors->push_back("Library folder is unavailable. Choose its new location: " +
                              root.toStdString());
        return {};
    }
    return pedal::discoverPacks(std::filesystem::path(root.toWideCharPointer()), errors);
}

pedal::PackInfo PedalProcessor::loadedInfo() const {
    std::lock_guard lock(stateMutex);
    for (const auto &n : nodes)
        if (!n.activeInfo.id.empty())
            return n.activeInfo;
    return {};
}

bool PedalProcessor::liteQuality() const {
    std::lock_guard lock(stateMutex);
    return nodes.empty() ? true : nodes.front().requestedLite;
}

void PedalProcessor::prepareToPlay(double sr, int) {
    rate = sr;
    hostSampleRate = sr;
    sampleRateOK = std::isfinite(sr) && sr >= 32000 && sr <= 192000;
    rateAdapter.prepare(sampleRateOK.load() ? sr : 48000);
    if (currentGraph && currentGraph->routing)
        currentGraph->routing->reset();
    for (auto *s : {&inputGain, &masterGain, &chainFade})
        s->reset(sr, 0.015);
    for (auto *s : {&smoothMixAL, &smoothMixAR, &smoothMixBL, &smoothMixBR, &smoothParallelDry})
        s->reset(48000.0, 0.010);
    inputGain.setCurrentAndTargetValue(juce::Decibels::decibelsToGain(globalInputTrim->load()));
    masterGain.setCurrentAndTargetValue(juce::Decibels::decibelsToGain(globalMasterOut->load()));
    chainFade.setCurrentAndTargetValue(1.f);
    smoothMixAL.setCurrentAndTargetValue(1.f);
    smoothMixAR.setCurrentAndTargetValue(1.f);
    smoothMixBL.setCurrentAndTargetValue(1.f);
    smoothMixBR.setCurrentAndTargetValue(1.f);
    smoothParallelDry.setCurrentAndTargetValue(0.f);
    updateGraphLatency();
    timerCallback();
}

void PedalProcessor::updateGraphLatency() {
    const auto delay48k = currentGraph ? currentGraph->latency48k : 0;
    desiredLatency.store(sampleRateOK.load()
                             ? rateAdapter.latencySamples() + juce::roundToInt(delay48k * rate / 48000.0)
                             : 0);
}

void PedalProcessor::timerCallback() {
    // JUCE notifies listeners under a lock. Keep the notification off the audio thread.
    setLatencySamples(desiredLatency.load());
}

bool PedalProcessor::isBusesLayoutSupported(const BusesLayout &b) const {
    if (b.inputBuses.size() != 1 || b.outputBuses.size() != pedal::routing::outputBuses)
        return false;
    for (int i = 1; i < b.outputBuses.size(); ++i)
        if (!b.outputBuses[i].isDisabled() && b.outputBuses[i] != juce::AudioChannelSet::stereo())
            return false;
    return (b.getMainInputChannelSet() == juce::AudioChannelSet::mono() ||
            b.getMainInputChannelSet() == juce::AudioChannelSet::stereo()) &&
           (b.getMainOutputChannelSet() == juce::AudioChannelSet::mono() ||
            b.getMainOutputChannelSet() == juce::AudioChannelSet::stereo());
}

PedalHostContext PedalProcessor::readHostTransport() const {
    PedalHostContext ctx{};
    ctx.size = sizeof(PedalHostContext);
    ctx.bpm = 120.0;
    ctx.time_sig_num = 4;
    ctx.time_sig_den = 4;
    if (auto *ph = getPlayHead()) {
        if (const auto pos = ph->getPosition()) {
            if (const auto bpm = pos->getBpm(); bpm && *bpm > 0.0 && std::isfinite(*bpm))
                ctx.bpm = *bpm;
            if (const auto ts = pos->getTimeSignature()) {
                ctx.time_sig_num = std::max(1, ts->numerator);
                ctx.time_sig_den = std::max(1, ts->denominator);
            }
            ctx.is_playing = pos->getIsPlaying() ? 1u : 0u;
            ctx.is_recording = pos->getIsRecording() ? 1u : 0u;
            if (const auto ppq = pos->getPpqPosition(); ppq && std::isfinite(*ppq))
                ctx.ppq_position = *ppq;
            if (const auto bar = pos->getPpqPositionOfLastBarStart(); bar && std::isfinite(*bar))
                ctx.bar_start_ppq = *bar;
        }
    }
    return ctx;
}

void PedalProcessor::writeSlotDisplayState(int slotIndex, const PedalDisplayState &in) {
    if (slotIndex < 0 || slotIndex >= numSlots)
        return;
    auto &cache = displayCaches[size_t(slotIndex)];
    cache.seq.fetch_add(1, std::memory_order_release);
    cache.state = in;
    cache.seq.fetch_add(1, std::memory_order_release);
}

bool PedalProcessor::readSlotDisplayState(int slotIndex, PedalDisplayState &out) const {
    if (slotIndex < 0 || slotIndex >= numSlots)
        return false;
    const auto &cache = displayCaches[size_t(slotIndex)];
    for (int attempt = 0; attempt < 4; ++attempt) {
        const uint32_t s1 = cache.seq.load(std::memory_order_acquire);
        if (s1 & 1u)
            continue;
        const PedalDisplayState copy = cache.state;
        const uint32_t s2 = cache.seq.load(std::memory_order_acquire);
        if (s1 == s2) {
            out = copy;
            return out.mode != PEDAL_DISPLAY_NONE;
        }
    }
    return false;
}

void PedalProcessor::adoptPendingGraph() {
    if (retiredGraph.load())
        return;
    if (auto *next = pendingGraph.exchange(nullptr)) {
        retiredGraph.store(currentGraph.release());
        currentGraph.reset(next);
        activeGeneration = next->generation;
        ready = next->freeRouting || !next->orderedNodes.empty();
        chainFade.setCurrentAndTargetValue(0.f);
        chainFade.setTargetValue(1.f);
        updateGraphLatency();
    }
}

void PedalProcessor::processBlock(juce::AudioBuffer<float> &buffer, juce::MidiBuffer &) {
    juce::ScopedNoDenormals noDenormals;

    // Offline render waits for pending pack loads to complete
    if (isNonRealtime() && requestVersion.load() > 0) {
        const auto until = std::chrono::steady_clock::now() + std::chrono::seconds(30);
        const unsigned expected = requestVersion.load();
        while (((publishedVersion.load() < expected && failedVersion.load() < expected) ||
                (pendingGraph.load() && retiredGraph.load())) &&
               std::chrono::steady_clock::now() < until)
            std::this_thread::sleep_for(std::chrono::milliseconds(2));
    }

    adoptPendingGraph();

    if (currentGraph && currentGraph->freeRouting && sampleRateOK.load()) {
        processFreeRouting(buffer);
        return;
    }
    const auto start = juce::Time::getHighResolutionTicks();
    const int count = buffer.getNumSamples();
    for (int bus = 1; bus < getBusCount(false); ++bus) {
        auto extra = getBusBuffer(buffer, false, bus);
        extra.clear();
    }
    if (count == 0)
        return;

    const bool validRate = sampleRateOK.load();
    const bool hasUnits = validRate && currentGraph != nullptr && !currentGraph->orderedNodes.empty();
    const auto parMix = readParallelMixerParameters();
    // Even an empty board has two clean branches when the splitter is enabled.
    const bool parallelActive = validRate && parMix.splitEnabled;

    inputGain.setTargetValue(juce::Decibels::decibelsToGain(globalInputTrim->load()));
    masterGain.setTargetValue(juce::Decibels::decibelsToGain(globalMasterOut->load()));
    std::array<pedal::SlotParameterValues, numSlots> slotSnapshot{};
    bool anyActivePedal = false;
    if (hasUnits) {
        for (const auto &rn : currentGraph->orderedNodes) {
            slotSnapshot[rn.unit->slotIndex] = readSlotParameters(rn.unit->slotIndex);
            if (slotSnapshot[rn.unit->slotIndex].enabled)
                anyActivePedal = true;
        }
    }
    // Keep the 48 kHz chain bus engaged whenever Parallel Split/Mixer is active (e.g. panning/phase/level
    // shaping)
    if (parallelActive)
        anyActivePedal = true;
    chainFade.setTargetValue(anyActivePedal ? 1.f : 0.f);

    // Compute smooth target mixer coefficients (equal-power pan law normalized to 1.0 at center pan = 0.0)
    const auto computePanLR = [](float gainDb, float pan, bool phaseInv, bool muted, float &outL,
                                 float &outR) {
        if (muted || gainDb <= -72.f) {
            outL = 0.f;
            outR = 0.f;
            return;
        }
        const float lin =
            juce::Decibels::decibelsToGain(std::clamp(gainDb, -72.f, 24.f)) * (phaseInv ? -1.f : 1.f);
        const float p = std::clamp(pan, -1.f, 1.f);
        const float angle = (p + 1.f) * (juce::MathConstants<float>::pi * 0.25f);
        constexpr float root2 = 1.41421356f; // sin(pi/4)*sqrt(2) = 1.0 at center pan!
        outL = lin * std::cos(angle) * root2;
        outR = lin * std::sin(angle) * root2;
    };
    float targetAL = 1.f, targetAR = 1.f, targetBL = 1.f, targetBR = 1.f;
    computePanLR(parMix.gainADb, parMix.panA, parMix.phaseInvertA, parMix.muteA, targetAL, targetAR);
    computePanLR(parMix.gainBDb, parMix.panB, parMix.phaseInvertB, parMix.muteB, targetBL, targetBR);
    smoothMixAL.setTargetValue(targetAL);
    smoothMixAR.setTargetValue(targetAR);
    smoothMixBL.setTargetValue(targetBL);
    smoothMixBR.setTargetValue(targetBR);
    smoothParallelDry.setTargetValue(std::clamp(parMix.dryBlend * 0.01f, 0.f, 1.f));

    const auto hostContext = readHostTransport();
    std::array<float, pedal::quantum> in{}, outL{}, outR{}, ping{}, pong{}, bufA{}, bufB{}, preOut{};
    float inMax = 0, outMax = 0;

    auto runSeriesList = [&](const std::vector<RuntimeNode> &list, const float *srcIn, float *dstOut,
                             int nSamples) {
        if (list.empty()) {
            std::copy_n(srcIn, nSamples, dstOut);
            return;
        }
        const float *src = srcIn;
        for (size_t i = 0; i < list.size(); ++i) {
            float *dst = (i + 1 == list.size()) ? dstOut : ((i % 2 == 0) ? ping.data() : pong.data());
            list[i].unit->process48k(src, dst, nSamples, slotSnapshot[list[i].unit->slotIndex], &hostContext);
            src = dst;
        }
    };

    for (int offset = 0; offset < count; offset += pedal::quantum) {
        const int n = std::min(pedal::quantum, count - offset);
        for (int s = 0; s < n; ++s) {
            in[s] = buffer.getSample(0, offset + s) * inputGain.getNextValue();
            inMax = std::max(inMax, std::abs(in[s]));
        }
        if (!validRate) {
            // Unsupported sample rate: exact dry passthrough without adapter latency
            for (int s = 0; s < n; ++s) {
                const float sample = std::isfinite(in[s]) ? std::clamp(in[s], -4.f, 4.f) : 0.f;
                outMax = std::max(outMax, std::abs(sample));
                for (int c = 0; c < buffer.getNumChannels(); ++c)
                    buffer.setSample(c, offset + s, sample);
            }
            continue;
        }

        rateAdapter.processMonoToStereo(
            in.data(), outL.data(), outR.data(), n,
            [&](const float *modelIn, float *modelOutL, float *modelOutR, int modelCount) {
                if ((!hasUnits && !parallelActive) || modelCount <= 0) {
                    if (modelCount > 0) {
                        std::copy_n(modelIn, modelCount, modelOutL);
                        std::copy_n(modelIn, modelCount, modelOutR);
                    }
                    return;
                }

                if (!parallelActive) {
                    // Pure serial mode: run all nodes in exact chain order!
                    runSeriesList(currentGraph->orderedNodes, modelIn, modelOutL, modelCount);
                    std::copy_n(modelOutL, modelCount, modelOutR);
                    return;
                }

                // Parallel Split / Merge execution:
                // 1) Pre-Split serial chain
                const bool hasRegion = hasUnits && currentGraph->hasParallelRegion;
                if (hasRegion) {
                    runSeriesList(currentGraph->preSplit, modelIn, preOut.data(), modelCount);
                    runSeriesList(currentGraph->branchA, preOut.data(), bufA.data(), modelCount);
                    runSeriesList(currentGraph->branchB, preOut.data(), bufB.data(), modelCount);
                } else {
                    // With only Serial nodes, place the clean split after the serial chain.
                    if (hasUnits)
                        runSeriesList(currentGraph->orderedNodes, modelIn, preOut.data(), modelCount);
                    else
                        std::copy_n(modelIn, modelCount, preOut.data());
                    std::copy_n(preOut.data(), modelCount, bufA.data());
                    std::copy_n(preOut.data(), modelCount, bufB.data());
                }

                // 3) Parallel Mixer: sample-smoothed Gain, Pan, Phase Invert, Mute, and Aligned Dry Blend
                if (!hasRegion || currentGraph->postMerge.empty()) {
                    for (int s = 0; s < modelCount; ++s) {
                        const float gAL = smoothMixAL.getNextValue();
                        const float gAR = smoothMixAR.getNextValue();
                        const float gBL = smoothMixBL.getNextValue();
                        const float gBR = smoothMixBR.getNextValue();
                        const float dryMix = smoothParallelDry.getNextValue();
                        const float d = preOut[s] * dryMix;
                        modelOutL[s] = bufA[s] * gAL + bufB[s] * gBL + d;
                        modelOutR[s] = bufA[s] * gAR + bufB[s] * gBR + d;
                    }
                } else {
                    // Sum parallel mixer to mono bus feeding Post-Merge mono NAM pedals, then stereo out
                    for (int s = 0; s < modelCount; ++s) {
                        const float gAL = smoothMixAL.getNextValue();
                        const float gAR = smoothMixAR.getNextValue();
                        const float gBL = smoothMixBL.getNextValue();
                        const float gBR = smoothMixBR.getNextValue();
                        const float dryMix = smoothParallelDry.getNextValue();
                        const float mixL = bufA[s] * gAL + bufB[s] * gBL;
                        const float mixR = bufA[s] * gAR + bufB[s] * gBR;
                        preOut[s] = 0.5f * (mixL + mixR) + preOut[s] * dryMix;
                    }
                    runSeriesList(currentGraph->postMerge, preOut.data(), modelOutL, modelCount);
                    std::copy_n(modelOutL, modelCount, modelOutR);
                }
            });

        // Determine if all units are currently bypassed so bypass settles to exact delayed dry!
        const bool allBypassed = !anyActivePedal;

        const int outCh = buffer.getNumChannels();
        for (int s = 0; s < n; ++s) {
            const float fade = chainFade.getNextValue();
            const float mGain = masterGain.getNextValue();
            const float dry = rateAdapter.delayDry(in[s]);
            const float gainFactor = allBypassed ? 1.f : mGain;
            float wetL = outL[s] * gainFactor;
            float wetR = outR[s] * gainFactor;
            float sL = (hasUnits || parallelActive) ? (dry + fade * (wetL - dry)) : dry;
            float sR = (hasUnits || parallelActive) ? (dry + fade * (wetR - dry)) : dry;
            sL = std::isfinite(sL) ? std::clamp(sL, -4.f, 4.f) : 0.f;
            sR = std::isfinite(sR) ? std::clamp(sR, -4.f, 4.f) : 0.f;
            if (outCh == 1) {
                const float mono = 0.5f * (sL + sR);
                outMax = std::max(outMax, std::abs(mono));
                buffer.setSample(0, offset + s, mono);
            } else {
                outMax = std::max({outMax, std::abs(sL), std::abs(sR)});
                buffer.setSample(0, offset + s, sL);
                buffer.setSample(1, offset + s, sR);
                for (int c = 2; c < outCh; ++c)
                    buffer.setSample(c, offset + s, 0.5f * (sL + sR));
            }
        }
    }

    bool anyCatchup = false;
    if (hasUnits) {
        for (const auto &rn : currentGraph->orderedNodes) {
            anyCatchup = anyCatchup || rn.unit->isCatchingUp();
            if (rn.unit->hasNativeDisplay()) {
                PedalDisplayState ds{};
                if (rn.unit->readNativeDisplay(ds))
                    writeSlotDisplayState(rn.unit->slotIndex, ds);
            }
        }
    }
    catchingUp = anyCatchup;
    inputPeak = inMax;
    outputPeak = outMax;
    const double elapsed =
        juce::Time::highResolutionTicksToSeconds(juce::Time::getHighResolutionTicks() - start);
    blockLoad = static_cast<float>(elapsed / (count / rate));
}

void PedalProcessor::getStateInformation(juce::MemoryBlock &block) {
    auto state = parameters.copyState();
    {
        std::lock_guard lock(stateMutex);
        state.setProperty("schemaVersion", 6, nullptr);
        state.removeProperty("libraryRoot",
                             nullptr); // Machine setting, never overwrite it from a new project.

        // Preserve legacy root properties for Slot 0 / First pedal backward inspection
        if (!nodes.empty()) {
            const auto &first = nodes.front();
            const bool retainActive = first.failed && first.activeUnit != nullptr;
            const auto &info = first.activeInfo;
            const auto savedFolder =
                retainActive ? juce::String(info.folder.wstring().c_str()) : first.requestedFolder;
            const auto savedPackID =
                retainActive ? juce::String::fromUTF8(info.id.c_str()) : first.requestedPackID;
            const bool savedLite = retainActive ? first.activeLite : first.requestedLite;
            state.setProperty("captureFolder", savedFolder, nullptr);
            state.setProperty("packID", savedPackID, nullptr);
            state.setProperty("lite", savedLite, nullptr);

            state.setProperty("captureFile", juce::String(), nullptr);
        }

        // Remove any previous ChainGraph child before writing fresh node graph
        if (auto oldChain = state.getChildWithName("ChainGraph"); oldChain.isValid())
            state.removeChild(oldChain, nullptr);

        juce::ValueTree chainTree("ChainGraph");
        chainTree.setProperty("version", 2, nullptr);
        for (size_t i = 0; i < nodes.size(); ++i) {
            const auto &nd = nodes[i];
            const bool retainActive = nd.failed && nd.activeUnit != nullptr;
            const auto &info = nd.activeInfo;
            const auto savedFolder =
                retainActive ? juce::String(info.folder.wstring().c_str()) : nd.requestedFolder;
            if (savedFolder.isEmpty() && nd.requestedPackID.isEmpty())
                continue;

            juce::ValueTree nodeTree("PedalNode");
            nodeTree.setProperty("instanceID", nd.instanceID, nullptr);
            nodeTree.setProperty("slotIndex", nd.slotIndex, nullptr);
            nodeTree.setProperty("branch", static_cast<int>(nd.branch), nullptr);
            nodeTree.setProperty("order", static_cast<int>(i), nullptr);
            nodeTree.setProperty("packID",
                                 retainActive ? juce::String::fromUTF8(info.id.c_str()) : nd.requestedPackID,
                                 nullptr);
            nodeTree.setProperty("captureFolder", savedFolder, nullptr);
            nodeTree.setProperty("lite", retainActive ? nd.activeLite : nd.requestedLite, nullptr);
            nodeTree.setProperty("rawMode", retainActive ? nd.activeRawMode : nd.requestedRawMode, nullptr);

            nodeTree.setProperty("captureFile", juce::String(), nullptr);
            const auto savedUserFile = retainActive ? nd.activeUserFile : nd.requestedUserFile;
            if (savedUserFile.isNotEmpty())
                nodeTree.setProperty("userFile", savedUserFile, nullptr);
            chainTree.appendChild(nodeTree, nullptr);
        }
        state.appendChild(chainTree, nullptr);
        if (auto old = state.getChildWithName("RoutingGraph"); old.isValid())
            state.removeChild(old, nullptr);
        if (routingState.enabled) {
            auto graph = routingState.legacySwitch ? legacyRoutingLocked() : routingState;
            juce::ValueTree tree("RoutingGraph");
            tree.setProperty("version", 4, nullptr);
            tree.setProperty("legacySwitch", graph.legacySwitch, nullptr);
            tree.setProperty("boardMode", graph.boardMode, nullptr);
            int mask = 0;
            for (int m = 0; m < 8; ++m)
                if (mixerEverUsed[m])
                    mask |= 1 << m;
            tree.setProperty("usedMixerSlots", mask, nullptr);
            for (const auto &n : graph.nodes) {
                juce::ValueTree t("Node");
                t.setProperty("id", juce::String(n.id), nullptr);
                t.setProperty("kind", int(n.kind), nullptr);
                t.setProperty("slot", n.slot, nullptr);
                t.setProperty("x", n.x, nullptr);
                t.setProperty("y", n.y, nullptr);
                t.setProperty("legacyMixer", n.legacyMixer, nullptr);
                t.setProperty("outputBus", n.outputBus, nullptr);
                t.setProperty("bypass", n.bypass, nullptr);
                t.setProperty("label", juce::String::fromUTF8(n.label.c_str()), nullptr);
                t.setProperty("stereo",n.stereo,nullptr);
                tree.appendChild(t, nullptr);
            }
            for (const auto &e : graph.edges) {
                juce::ValueTree t("Edge");
                t.setProperty("from", juce::String(e.from), nullptr);
                t.setProperty("to", juce::String(e.to), nullptr);
                t.setProperty("out", e.out, nullptr);
                t.setProperty("in", e.in, nullptr);
                t.setProperty("note", juce::String::fromUTF8(e.note.c_str()), nullptr);
                tree.appendChild(t, nullptr);
            }
            state.appendChild(tree, nullptr);
        }
    }
    if (auto xml = state.createXml())
        copyXmlToBinary(*xml, block);
}

void PedalProcessor::setStateInformation(const void *data, int size) {
    std::lock_guard lock(historyMutex);
    const juce::ScopedValueSetter<bool> guard(restoringEdit, true);
    if (restoreState(data, size)) {
        undoEdits.clear();
        redoEdits.clear();
        historyModels.clear();
    }
}

bool PedalProcessor::restoreState(const void *data, int size) {
    auto xml = getXmlFromBinary(data, size);
    if (!xml || !xml->hasTagName(parameters.state.getType()))
        return false;

    auto state = juce::ValueTree::fromXml(*xml);
    const auto chainTree = state.getChildWithName("ChainGraph");

    try {
        const int schema = int(state.getProperty("schemaVersion", 1));
        if (schema < 1 || schema > 6)
            throw std::runtime_error("Unsupported project version");
        if (chainTree.isValid()) {
            if (int(chainTree.getProperty("version", 1)) < 1 ||
                int(chainTree.getProperty("version", 1)) > 2 || chainTree.getNumChildren() > numSlots)
                throw std::runtime_error("Invalid pedal chain version or capacity");
            std::set<juce::String> ids;
            std::set<int> slots;
            for (const auto child : chainTree) {
                const auto id = child["instanceID"].toString();
                const int slot = int(child["slotIndex"]), branch = int(child.getProperty("branch", 0));
                if (!child.hasType("PedalNode") || id.isEmpty() || id.length() > 128 ||
                    !child.hasProperty("slotIndex") || slot < 0 || slot >= numSlots || branch < 0 ||
                    branch > 2 || !ids.insert(id).second || !slots.insert(slot).second)
                    throw std::runtime_error("Invalid pedal identity or automation binding");
            }
        }
        std::set<juce::String> parameterIDs;
        for (auto child : state) {
            if (!child.hasType("PARAM"))
                continue;
            const auto id = child["id"].toString();
            const auto text = child["value"].toString();
            const auto numeric = text.toStdString();
            char *end = nullptr;
            const double value = std::strtod(numeric.c_str(), &end);
            if (!parameterIDs.insert(id).second || numeric.empty() || end != numeric.c_str() + numeric.size() || !std::isfinite(value) || text.containsIgnoreCase("nan") ||
                text.containsIgnoreCase("inf"))
                throw std::runtime_error("Invalid parameter value");
        }
    } catch (const std::exception &e) {
        std::lock_guard lock(stateMutex);
        message = "Project rejected: " + juce::String(e.what());
        return false;
    }

    pedal::routing::Graph restoredRouting;
    std::array<bool, 8> restoredMixerUsage{};
    const auto routingTree = state.getChildWithName("RoutingGraph");
    if (routingTree.isValid()) {
        try {
            if (int(routingTree.getProperty("version")) < 1 || int(routingTree.getProperty("version")) > 4)
                throw std::runtime_error("Unknown routing state version");
            restoredRouting.enabled = true;
            restoredRouting.legacySwitch = bool(routingTree.getProperty("legacySwitch", false));
            restoredRouting.boardMode = bool(routingTree.getProperty("boardMode", false));
            const int mask = int(routingTree.getProperty("usedMixerSlots", 0));
            for (int m = 0; m < 8; ++m)
                restoredMixerUsage[m] = (mask & (1 << m)) != 0;
            for (const auto t : routingTree) {
                if (t.hasType("Node")) {
                    pedal::routing::Node n;
                    n.id = t.getProperty("id").toString().toStdString();
                    n.kind = static_cast<pedal::routing::Kind>(int(t.getProperty("kind", -1)));
                    n.slot = int(t.getProperty("slot", -1));
                    n.x = float(t.getProperty("x", 0));
                    n.y = float(t.getProperty("y", 0));
                    n.legacyMixer = bool(t.getProperty("legacyMixer", false));
                    n.outputBus = int(t.getProperty("outputBus", 0));
                    n.bypass = bool(t.getProperty("bypass", false));
                    n.label = t.getProperty("label").toString().toStdString();
                    n.stereo=bool(t.getProperty("stereo",false));
                    restoredRouting.nodes.push_back(n);
                } else if (t.hasType("Edge"))
                    restoredRouting.edges.push_back({t.getProperty("from").toString().toStdString(),
                                                     t.getProperty("to").toString().toStdString(),
                                                     int(t.getProperty("out", -1)),
                                                     int(t.getProperty("in", -1)),
                                                     t.getProperty("note").toString().toStdString()});
                else
                    throw std::runtime_error("Unknown routing state entry");
            }
            if (int(routingTree.getProperty("version")) <= 2) {
                std::array<bool, 4> buses{};
                std::map<std::string, int> terminals;
                std::string primary;
                for (const auto &n : restoredRouting.nodes)
                    if (n.kind == pedal::routing::Kind::Output) {
                        if (n.outputBus < 0 || n.outputBus >= 4 || buses[n.outputBus])
                            throw std::runtime_error("Invalid legacy output bus");
                        buses[n.outputBus] = true;
                        terminals.emplace(n.id, n.outputBus);
                        if (n.outputBus == 0)
                            primary = n.id;
                    }
                if (primary.empty())
                    throw std::runtime_error("Missing main Output");
                for (auto &e : restoredRouting.edges)
                    if (const auto terminal = terminals.find(e.to); terminal != terminals.end()) {
                        if (e.in != 0)
                            throw std::runtime_error("Invalid legacy output input");
                        e.to = primary;
                        e.in = terminal->second;
                    }
                std::erase_if(restoredRouting.nodes, [&](const auto &n) {
                    return n.kind == pedal::routing::Kind::Output && n.id != primary;
                });
            }
            pedal::routing::compile(restoredRouting);
            int count = 0;
            for (const auto t : chainTree)
                if (t.hasType("PedalNode")) {
                    ++count;
                    const auto *n =
                        restoredRouting.find(t.getProperty("instanceID").toString().toStdString());
                    if (!n || n->kind != pedal::routing::Kind::Pedal ||
                        n->slot != int(t.getProperty("slotIndex", -1)))
                        throw std::runtime_error("Routing pedal identity does not match model slot");
                }
            int refs = 0;
            for (const auto &n : restoredRouting.nodes) {
                refs += n.kind == pedal::routing::Kind::Pedal;
                if (n.kind == pedal::routing::Kind::Mixer)
                    restoredMixerUsage[n.slot] = true;
            }
            if (count != refs || !chainTree.isValid())
                throw std::runtime_error("Missing routing pedal model state");
        } catch (const std::exception &e) {
            std::lock_guard lock(stateMutex);
            message = "Project routing rejected: " + juce::String(e.what());
            return false;
        }
    }
    // Strip non-parameter child before APVTS replaceState, or keep it cleanly
    auto apvtsState = state.createCopy();
    if (auto c = apvtsState.getChildWithName("ChainGraph"); c.isValid())
        apvtsState.removeChild(c, nullptr);
    if (auto c = apvtsState.getChildWithName("RoutingGraph"); c.isValid())
        apvtsState.removeChild(c, nullptr);
    for (int i = apvtsState.getNumChildren(); --i >= 0;) {
        const auto id = apvtsState.getChild(i).getProperty("id").toString();
        if (id == "capture" || id.endsWith("_capture"))
            apvtsState.removeChild(i, nullptr);
    }
    // JUCE otherwise fills missing parameter children with the current values.
    // Loading an older project into a used instance must not retain its new mixer
    // controls (or other parameters introduced after that project's version).
    for (auto *parameter : getParameters()) {
        if (auto *ranged = dynamic_cast<juce::RangedAudioParameter *>(parameter)) {
            if (!apvtsState.getChildWithProperty("id", ranged->paramID).isValid()) {
                juce::ValueTree child("PARAM");
                child.setProperty("id", ranged->paramID, nullptr);
                child.setProperty("value", ranged->convertFrom0to1(ranged->getDefaultValue()), nullptr);
                apvtsState.appendChild(child, nullptr);
            }
        }
    }
    apvtsState.removeProperty("libraryRoot", nullptr);
    parameters.replaceState(apvtsState);

    const auto savedRoot = state.getProperty("libraryRoot").toString();
    if (savedRoot.isNotEmpty() && juce::File(savedRoot).isDirectory() && readGlobalLibraryPath().isEmpty()) {
        writeGlobalLibraryPath(savedRoot, true);
        std::lock_guard lock(stateMutex);
        libraryRoot = savedRoot;
    }

    if (chainTree.isValid()) {
        std::lock_guard lock(stateMutex);
        routingState = std::move(restoredRouting);
        for (int slot = 0; slot < 8; ++slot)
            restoredMixerUsage[slot] = restoredMixerUsage[slot] || (restoringEdit && mixerEverUsed[slot]);
        mixerEverUsed = restoredMixerUsage;
        auto previousNodes = std::move(nodes);
        if (restoringEdit)
            previousNodes.insert(previousNodes.end(), historyModels.begin(), historyModels.end());
        nodes.clear();
        for (int i = 0; i < chainTree.getNumChildren(); ++i) {
            const auto child = chainTree.getChild(i);
            if (!child.hasType("PedalNode"))
                continue;
            const int reqSlot = static_cast<int>(child.getProperty("slotIndex", static_cast<int>(i)));
            const int assigned = allocateSlotLocked(reqSlot);
            if (assigned < 0)
                continue;
            slotEverAutomated[assigned] = true;

            ManagedNode nd;
            nd.instanceID = child.getProperty("instanceID", juce::Uuid().toString()).toString();
            nd.slotIndex = assigned;
            const int brVal = std::clamp(static_cast<int>(child.getProperty("branch", 0)), 0, 2);
            nd.branch = static_cast<pedal::BranchAssignment>(brVal);
            nd.requestedPackID = child.getProperty("packID").toString();
            nd.requestedFolder = child.getProperty("captureFolder").toString();
            nd.requestedCapture = static_cast<bool>(child.getProperty("rawMode", false))
                                      ? child.getProperty("captureFile").toString()
                                      : juce::String();
            nd.requestedLite = static_cast<bool>(child.getProperty("lite", true));
            nd.requestedRawMode = false;
            nd.requestedUserFile = child.getProperty("userFile").toString();
            nd.loading = true;
            nd.nodeRequestVersion = ++requestVersion;
            const auto previous =
                std::find_if(previousNodes.begin(), previousNodes.end(), [&](const auto &old) {
                    return old.instanceID == nd.instanceID && old.slotIndex == nd.slotIndex &&
                           old.activeUnit && old.activeLite == nd.requestedLite &&
                           old.activeUserFile == nd.requestedUserFile &&
                           ((nd.requestedPackID.isNotEmpty() &&
                             juce::String(old.activeInfo.id) == nd.requestedPackID) ||
                            (nd.requestedPackID.isEmpty() && old.requestedFolder == nd.requestedFolder));
                });
            if (previous != previousNodes.end()) {
                nd.activeUnit = previous->activeUnit;
                nd.activeInfo = previous->activeInfo;
                nd.activeLite = previous->activeLite;
                nd.activeUserFile = previous->activeUserFile;
                nd.loading = false;
                nd.nodeCompletedVersion = nd.nodeRequestVersion;
            }
            nodes.push_back(std::move(nd));
        }
        if (std::none_of(nodes.begin(), nodes.end(), [](const auto &n) { return n.loading; }))
            publishActiveGraphLocked(++requestVersion);
        if (nodes.empty()) {
            const unsigned v = ++requestVersion;
            publishActiveGraphLocked(v);
            message = "Empty board (dry signal)";
        } else {
            message = "Restoring pedalboard...";
            loadPercent = 0;
        }
        return true;
    }

    // Legacy source-capture sessions migrate to continuous models in 0.5.0.
    const auto legacyPath = state.getProperty("captureFolder").toString();
    const auto legacyID = state.getProperty("packID").toString();
    if (legacyPath.isNotEmpty() || legacyID.isNotEmpty()) {
        std::lock_guard lock(stateMutex);
        nodes.clear();
        routingState = {};
        mixerEverUsed.fill(false);
        ManagedNode nd;
        nd.instanceID = juce::Uuid().toString();
        nd.slotIndex = 0;
        slotEverAutomated[0] = true;
        nd.requestedFolder = legacyPath;
        nd.requestedPackID = legacyID;
        nd.requestedCapture = state.getProperty("captureFile").toString();
        nd.requestedLite = static_cast<bool>(state.getProperty("lite", true));
        nd.requestedRawMode = false; // 0.5.0 migrates source-capture sessions to continuous models.
        nd.loading = true;
        nd.nodeRequestVersion = ++requestVersion;
        nodes.push_back(std::move(nd));
        message = "Restoring legacy session...";
        loadPercent = 0;
    } else {
        std::lock_guard lock(stateMutex);
        nodes.clear();
        routingState = {};
        mixerEverUsed.fill(false);
        publishActiveGraphLocked(++requestVersion);
        message = "Empty board (dry signal)";
    }
    return true;
}

juce::AudioProcessorEditor *PedalProcessor::createEditor() {
    return new PedalEditor(*this);
}

juce::AudioProcessor *JUCE_CALLTYPE createPluginFilter() {
    return new PedalProcessor();
}
