#include "PedalHardwareRenderer.h"
#include "PluginEditor.h"
#include "PluginProcessor.h"
#include <chrono>
#include <iostream>
#include <numbers>
#include <thread>
#if JUCE_WINDOWS
#include <windows.h>
#endif

static thread_local bool trackAudioAllocations = false;
static thread_local int trackedAudioAllocations = 0;
void *operator new(std::size_t size) {
    if (trackAudioAllocations)
        ++trackedAudioAllocations;
    if (void *p = std::malloc(size ? size : 1))
        return p;
    throw std::bad_alloc();
}
void *operator new[](std::size_t size) {
    return ::operator new(size);
}
void operator delete(void *p) noexcept {
    std::free(p);
}
void operator delete[](void *p) noexcept {
    std::free(p);
}
void operator delete(void *p, std::size_t) noexcept {
    std::free(p);
}
void operator delete[](void *p, std::size_t) noexcept {
    std::free(p);
}

static float signal(int sample, double rate) {
    return static_cast<float>(0.05 * std::sin(2 * std::numbers::pi * 731 * sample / rate));
}

static void check(bool ok, const char *why) {
    if (!ok)
        throw std::runtime_error(why);
}

static void savePreview(PedalProcessor &plugin, const juce::File &file, int width = 0, int height = 0) {
    std::unique_ptr<juce::AudioProcessorEditor> editor(plugin.createEditor());
    if (width > 0 && height > 0)
        editor->setSize(width, height);
    const auto preview = editor->createComponentSnapshot(editor->getLocalBounds());
    file.getParentDirectory().createDirectory();
    auto stream = file.createOutputStream();
    check(stream != nullptr, "Cannot write preview");
    stream->setPosition(0);
    stream->truncate();
    juce::PNGImageFormat png;
    check(png.writeImageToStream(preview, *stream), "PNG encoding failed");
}
static void setParameter(PedalProcessor &p, const char *id, float value) {
    auto *parameter = p.parameters.getParameter(id);
    check(parameter != nullptr, "Missing mixer parameter");
    parameter->setValueNotifyingHost(parameter->convertTo0to1(value));
}
static void nativeLatencyTest(const juce::File &pack) {
    using namespace pedal::routing;
    constexpr int delay = 28;
    PedalProcessor p;
    p.setPlayConfigDetails(1, 2, 48000, 128);
    p.prepareToPlay(48000, 128);
    p.setNonRealtime(true);
    p.setLibrary(pack.getParentDirectory());
    p.loadPack(pack, true);
    juce::AudioBuffer<float> block(2, 128);
    juce::MidiBuffer midi;
    auto silence = [&] {
        block.clear();
        p.processBlock(block, midi);
        juce::Timer::callPendingTimersSynchronously();
    };
    for (int i = 0; i < 80 && p.getLatencySamples() != delay; ++i) {
        silence();
        juce::Thread::sleep(2);
    }
    if (!p.ready || p.getLatencySamples() != delay)
        throw std::runtime_error("Native latency not reported at 48 kHz: " + p.status().toStdString()
                                 + " / latency=" + std::to_string(p.getLatencySamples()));

    auto graph = p.routingSnapshot();
    const auto idOf = [&](Kind kind) {
        for (const auto &node : graph.nodes)
            if (node.kind == kind)
                return node.id;
        throw std::runtime_error("Missing latency test node");
    };
    const auto input = idOf(Kind::Input), output = idOf(Kind::Output), pedalNode = idOf(Kind::Pedal);
    const auto enabled = PedalProcessor::paramIDForSlot(graph.find(pedalNode)->slot, "enabled");
    setParameter(p, enabled.toRawUTF8(), 0.f);
    graph.nodes.push_back({"latency-split", Kind::Splitter});
    graph.edges = {{input, "latency-split"}, {"latency-split", pedalNode, 0, 0},
                   {"latency-split", output, 1, 1}, {pedalNode, output, 0, 0}};
    juce::String error;
    check(p.commitRouting(graph, error), "Could not build native delay test graph");
    for (int i = 0; i < 12; ++i)
        silence();
    block.setSample(0, 12, .125f);
    p.processBlock(block, midi);
    for (int i = 0; i < block.getNumSamples(); ++i)
        check(std::abs(block.getSample(0, i) - (i == 12 + delay ? .25f : 0.f)) < 1e-6f,
              "Bypassed native branch does not align with dry branch");

    p.prepareToPlay(96000, 128);
    pedal::RateAdapter adapter;
    adapter.prepare(96000);
    check(p.getLatencySamples() == adapter.latencySamples() + 2 * delay,
          "Reported native latency does not scale to host sample rate");
    p.prepareToPlay(48000, 128);
    p.removePedalNode(juce::String(pedalNode));
    for (int i = 0; i < 80 && p.getLatencySamples() != 0; ++i) {
        silence();
        juce::Thread::sleep(2);
    }
    check(p.getLatencySamples() == 0, "Removing native pedal did not clear reported latency");
    std::cout << "PASS native latency: aligned parallel impulse, host sample rates, removal\n";
}
static void parallelTests() {
    juce::MidiBuffer midi;
    for (double rate : {32000., 44100., 48000., 88200., 96000., 192000.}) {
        PedalProcessor p;
        p.setPlayConfigDetails(1, 2, rate, 128);
        p.prepareToPlay(rate, 128);
        p.setSplitEnabled(true);
        juce::AudioBuffer<float> b(2, 128);
        auto render = [&](float expectedL, float expectedR) {
            for (int offset = 0; offset < static_cast<int>(rate / 8);) {
                const int n = std::min(1 + (offset * 17) % 128, static_cast<int>(rate / 8) - offset);
                b.setSize(2, n, false, false, true);
                for (int i = 0; i < n; ++i)
                    b.setSample(0, i, 0.0625f);
                p.processBlock(b, midi);
                if (offset > rate / 16)
                    for (int i = 0; i < n; ++i) {
                        check(std::abs(b.getSample(0, i) - expectedL) < 2.e-6f,
                              "Parallel left gain/pan/phase mismatch");
                        check(std::abs(b.getSample(1, i) - expectedR) < 2.e-6f,
                              "Parallel right gain/pan/phase mismatch");
                    }
                offset += n;
            }
        };
        render(0.125f, 0.125f); // Two clean unity-gain branches sum, +6 dB.
        setParameter(p, "mix_b_phase", 1);
        render(0, 0);
        setParameter(p, "mix_b_mute", 1);
        render(0.0625f, 0.0625f);
        setParameter(p, "mix_a_pan", -1);
        render(0.0625f * std::sqrt(2.f), 0);
        setParameter(p, "mix_a_pan", 1);
        render(0, 0.0625f * std::sqrt(2.f));
        setParameter(p, "mix_a_mute", 1);
        setParameter(p, "mix_dry_blend", 100);
        render(0.0625f, 0.0625f);
        p.setSplitEnabled(false);
        render(0.0625f, 0.0625f);
        std::cout << "PASS parallel " << rate
                  << " Hz: sum, cancellation, mute, L/R pan, dry, serial, variable blocks\n";
    }
    // Loading pre-mixer state into a used instance must reset all added controls.
    PedalProcessor p;
    auto old = p.parameters.copyState();
    for (int i = old.getNumChildren(); --i >= 0;) {
        auto id = old.getChild(i).getProperty("id").toString();
        if (id.startsWith("mix_") || id == "split_enabled")
            old.removeChild(i, nullptr);
    }
    p.setSplitEnabled(true);
    setParameter(p, "mix_a_mute", 1);
    setParameter(p, "mix_b_pan", 1);
    juce::MemoryBlock state;
    auto xml = old.createXml();
    juce::AudioProcessor::copyXmlToBinary(*xml, state);
    p.setStateInformation(state.getData(), static_cast<int>(state.getSize()));
    const auto mix = p.readParallelMixerParameters();
    check(!mix.splitEnabled && !mix.muteA && mix.panB == 0, "Old project retained newer mixer controls");
    std::cout << "PASS legacy state resets new mixer parameters in used instance\n";
}

static void modelRoutingTests(const juce::File &root) {
    auto packs =
        pedal::discoverPacks(std::filesystem::path(root.getFullPathName().toWideCharPointer()));
    std::erase_if(packs,[](const auto &p){return !p.hasParametric && !p.hasNativeModule();});
    check(!packs.empty(), "No packs for routing test");
    const auto &pack = packs.front();
    juce::MidiBuffer midi;
    // Compare actual routed models against independently executed units, including
    // unequal branch lengths and serial pedals before/after the parallel region.
    for (bool postMerge : {false, true}) {
        PedalProcessor p;
        p.setLibrary(root);
        p.prepareToPlay(48000, 128);
        p.setNonRealtime(true);
        std::array<pedal::PedalUnit, 5> reference;
        for (int i = 0; i < 5; ++i) {
            const auto branch = i == 0 || i == 4 ? pedal::BranchAssignment::Serial
                                : i == 3         ? pedal::BranchAssignment::ParallelB
                                                 : pedal::BranchAssignment::ParallelA;
            if (i == 4 && !postMerge)
                break;
            p.addPedalNode(juce::File(juce::String(pack.folder.wstring().c_str())), true, false, -1,
                           juce::String::fromUTF8(pack.id.c_str()), branch);
            reference[i].load(pack.folder, true, true);
        }
        p.setSplitEnabled(true);
        setParameter(p, "mix_a_pan", -1);
        setParameter(p, "mix_b_pan", 1);
        setParameter(p, "mix_b_gain", -6);
        setParameter(p, "mix_dry_blend", 25);
        juce::AudioBuffer<float> b(2, 128);
        std::array<float, 128> in{}, pre{}, a1{}, a2{}, branchB{}, sum{}, out{};
        for (int block = 0; block < 120; ++block) {
            for (int i = 0; i < 128; ++i) {
                in[i] = signal(block * 128 + i, 48000);
                b.setSample(0, i, in[i]);
            }
            p.processBlock(b, midi);
            reference[0].process48k(in.data(), pre.data(), 128, p.readSlotParameters(0));
            reference[1].process48k(pre.data(), a1.data(), 128, p.readSlotParameters(1));
            reference[2].process48k(a1.data(), a2.data(), 128, p.readSlotParameters(2));
            reference[3].process48k(pre.data(), branchB.data(), 128, p.readSlotParameters(3));
            const float gainB = juce::Decibels::decibelsToGain(-6.f) * std::sqrt(2.f);
            for (int i = 0; i < 128; ++i)
                sum[i] = 0.5f * (a2[i] * std::sqrt(2.f) + branchB[i] * gainB) + 0.25f * pre[i];
            if (postMerge)
                reference[4].process48k(sum.data(), out.data(), 128, p.readSlotParameters(4));
            if (block > 30)
                for (int i = 0; i < 128; ++i) {
                    const float expectedL = postMerge ? out[i] : a2[i] * std::sqrt(2.f) + 0.25f * pre[i];
                    const float expectedR = postMerge ? out[i] : branchB[i] * gainB + 0.25f * pre[i];
                    check(std::abs(b.getSample(0, i) - expectedL) < 2.e-5f &&
                              std::abs(b.getSample(1, i) - expectedR) < 2.e-5f,
                          "Real-model split/branch/merge output differs from independent reference");
                }
        }
    }
    std::cout << "PASS real models: pre-split, unequal A/B branches, hard pan, dry blend, post-merge mono "
                 "reference\n";
}

static int libraryTests(const juce::File &root, const juce::File &previewRoot) {
    modelRoutingTests(root);
    PedalProcessor plugin;
    check(juce::File(plugin.libraryPath()) == root, "Automatic library discovery failed");
    plugin.setLibrary(root);
    plugin.prepareToPlay(48000, 128);
    plugin.setNonRealtime(true);
    auto packs = plugin.library();
    // Capture-only authoring folders are not part of the host runtime library.
    std::erase_if(packs, [](const auto &pack) { return !pack.hasRuntimeEngine(); });
    check(std::count_if(packs.begin(), packs.end(), [](const auto &p) { return p.hasParametric; }) >= 5 &&
          std::any_of(packs.begin(), packs.end(), [](const auto &p) { return p.hasIR; }) &&
          std::any_of(packs.begin(), packs.end(), [](const auto &p) { return p.hasNativeModule(); }),
          "Library is missing a supported engine family");
    juce::AudioBuffer<float> block(2, 128);
    juce::MidiBuffer midi;
    auto waitForPack = [&](PedalProcessor &processor, const std::string &id) {
        const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(120);
        do {
            block.clear();
            processor.processBlock(block, midi);
            if (processor.loadedInfo().id == id)
                return;
            const auto nodes = processor.chainSnapshot();
            if (nodes.empty() || nodes.front().failed || !nodes.front().loading)
                break;
        } while (std::chrono::steady_clock::now() < deadline);
        throw std::runtime_error("Could not load " + id + ": " + processor.status().toStdString());
    };
    for (const auto &info : packs) {
        const juce::File folder{juce::String(info.folder.wstring().c_str())};
        plugin.loadPack(folder, true);
        waitForPack(plugin, info.id);
        setParameter(plugin, "gain", 37.f);
        setParameter(plugin, "tone", 61.f);
        setParameter(plugin, "level", -4.5f);
        for (int n = 0; n < 160; ++n) {
            for (int i = 0; i < 128; ++i)
                block.setSample(0, i, signal(n * 128 + i, 48000));
            plugin.processBlock(block, midi);
            for (int i = 0; i < 128; ++i)
                check(std::isfinite(block.getSample(0, i)), "Invalid preset audio");
        }
        juce::MemoryBlock state;
        plugin.getStateInformation(state);
        PedalProcessor restored;
        restored.setLibrary(root);
        restored.setStateInformation(state.getData(), static_cast<int>(state.getSize()));
        restored.prepareToPlay(44100, 128);
        restored.setNonRealtime(true);
        waitForPack(restored, info.id);
        check(restored.readSlotParameters(0).gain == 37.f && restored.readSlotParameters(0).tone == 61.f &&
                  restored.readSlotParameters(0).levelDb == -4.5f,
              "Continuous controls lost after restore");
        check(restored.libraryPath() == root.getFullPathName(), "Root restore failed");
        auto xml = juce::AudioProcessor::getXmlFromBinary(state.getData(), static_cast<int>(state.getSize()));
        auto moved = juce::ValueTree::fromXml(*xml);
        moved.setProperty("captureFolder", root.getChildFile("missing pack").getFullPathName(), nullptr);
        if (auto cg = moved.getChildWithName("ChainGraph"); cg.isValid() && cg.getNumChildren() > 0)
            cg.getChild(0).setProperty("captureFolder", root.getChildFile("missing pack").getFullPathName(),
                                       nullptr);
        auto changedXml = moved.createXml();
        juce::MemoryBlock changed;
        juce::AudioProcessor::copyXmlToBinary(*changedXml, changed);
        PedalProcessor recovered;
        recovered.setLibrary(root);
        recovered.setStateInformation(changed.getData(), static_cast<int>(changed.getSize()));
        recovered.prepareToPlay(48000, 128);
        recovered.setNonRealtime(true);
        waitForPack(recovered, info.id);
        check(recovered.readSlotParameters(0).gain == 37.f && recovered.readSlotParameters(0).tone == 61.f,
              "Moved pack lost continuous controls");
        savePreview(plugin, previewRoot.getChildFile(juce::String::fromUTF8(info.id.c_str()) + ".png"));
        const auto generation = plugin.activeGeneration.load();
        plugin.loadPack(root.getChildFile("does not exist"), true);
        block.clear();
        plugin.processBlock(block, midi);
        check(plugin.activeGeneration == generation && plugin.loadedInfo().id == info.id,
              "Failed load replaced active pedal");
        check(plugin.status().contains("Load failed"), "Load failure hidden");
        juce::MemoryBlock retainedState;
        plugin.getStateInformation(retainedState);
        PedalProcessor retained;
        retained.setStateInformation(retainedState.getData(), static_cast<int>(retainedState.getSize()));
        retained.prepareToPlay(48000, 128);
        retained.setNonRealtime(true);
        block.clear();
        retained.processBlock(block, midi);
        check(retained.loadedInfo().id == info.id, "Saving after a failed load lost the active pedal");
        std::cout << "PASS host library: " << info.id << " continuous model"
                  << " restore, moved path, continuous parameter identity, failed-load retention, preview"
                  << std::endl;
    }
    // A pre-0.2.0 session has no pack ID and points at the former root-level pack folder.
    auto bd = std::find_if(packs.begin(), packs.end(), [](const auto &p) { return p.id == "boss-bd2w"; });
    if (bd == packs.end())
        bd = packs.begin();
    auto legacy = plugin.parameters.copyState();
    legacy.setProperty(
        "captureFolder",
        juce::String((std::filesystem::path(root.getParentDirectory().getFullPathName().toWideCharPointer()) /
                      bd->folder.filename())
                         .wstring()
                         .c_str()),
        nullptr);
    legacy.removeProperty("packID", nullptr);
    legacy.removeProperty("captureFile", nullptr);
    legacy.removeProperty("libraryRoot", nullptr);
    auto xml = legacy.createXml();
    juce::MemoryBlock state;
    juce::AudioProcessor::copyXmlToBinary(*xml, state);
    PedalProcessor old;
    old.setLibrary(root);
    old.setStateInformation(state.getData(), static_cast<int>(state.getSize()));
    old.prepareToPlay(48000, 128);
    old.setNonRealtime(true);
    block.clear();
    old.processBlock(block, midi);
    check(old.loadedInfo().id == bd->id, "Legacy 0.1.x moved BD folder recovery failed");
    // Rapid requests cancel the older background work.
    plugin.loadPack(juce::File(juce::String(packs.front().folder.wstring().c_str())), false);
    plugin.loadPack(juce::File(juce::String(packs.back().folder.wstring().c_str())), true);
    block.clear();
    plugin.processBlock(block, midi);
    check(plugin.loadedInfo().id == packs.back().id, "Stale request won");
    std::cout << "PASS legacy 0.1.x recovery and rapid-request cancellation" << std::endl;

    // =========================================================================
    // Multi-pedal chain, independent same-model duplication, automation identity across reorder,
    // slot non-rebinding on delete, and multi-pedal preview!
    // =========================================================================
    PedalProcessor multi;
    multi.setLibrary(root);
    multi.prepareToPlay(48000, 128);
    multi.setNonRealtime(true);

    const juce::File p0Folder(juce::String(packs[0].folder.wstring().c_str()));
    const juce::File p1Folder(juce::String(packs[1].folder.wstring().c_str()));
    const auto idA =
        multi.addPedalNode(p0Folder, true, false, -1, juce::String::fromUTF8(packs[0].id.c_str()));
    const auto idB = multi.duplicatePedalNode(idA); // Same model, independent instance & slot!
    const auto idC =
        multi.addPedalNode(p1Folder, true, false, -1, juce::String::fromUTF8(packs[1].id.c_str()));
    block.clear();
    multi.processBlock(block, midi);

    auto snaps = multi.chainSnapshot();
    check(snaps.size() == 3, "Expected 3 pedals in multi-pedal chain");
    check(snaps[0].instanceID == idA && snaps[1].instanceID == idB && snaps[2].instanceID == idC,
          "Chain initial order mismatch");
    check(snaps[0].slotIndex == 0 && snaps[1].slotIndex == 1 && snaps[2].slotIndex == 2,
          "Independent slots not assigned");

    // Independent parameters on two instances of the SAME model:
    multi.parameters.getParameter(PedalProcessor::paramIDForSlot(0, "gain"))->setValueNotifyingHost(0.15f);
    multi.parameters.getParameter(PedalProcessor::paramIDForSlot(1, "gain"))->setValueNotifyingHost(0.88f);
    check(std::abs(multi.readSlotParameters(0).gain - 0.15f * 99.f) < 1.e-3f &&
              std::abs(multi.readSlotParameters(1).gain - 0.88f * 99.f) < 1.e-3f,
          "Duplicate instances interfered with each other");

    // Reorder idB to front of chain -> slotIndex & automation binding MUST NOT change!
    multi.movePedalNode(idB, 0);
    block.clear();
    multi.processBlock(block, midi);
    snaps = multi.chainSnapshot();
    check(snaps[0].instanceID == idB && snaps[0].slotIndex == 1, "Reordering mutated instance slot identity");
    check(snaps[1].instanceID == idA && snaps[1].slotIndex == 0,
          "Reordering mutated original first slot identity");
    // Host automation on s2_gain still controls idB (now at position 0)!
    multi.parameters.getParameter(PedalProcessor::paramIDForSlot(1, "gain"))->setValueNotifyingHost(0.42f);
    check(std::abs(multi.readSlotParameters(snaps[0].slotIndex).gain - 0.42f * 99.f) < 1.e-3f,
          "Automation lost original instance after reorder");

    // Deleting a node and adding a new pedal must NOT silently reuse a previously automated slot while fresh
    // slots exist!
    multi.removePedalNode(idA); // frees slot 0 (which was automated)
    const juce::File p3Folder(juce::String(packs[3].folder.wstring().c_str()));
    const auto idD =
        multi.addPedalNode(p3Folder, true, false, -1, juce::String::fromUTF8(packs[3].id.c_str()));
    block.clear();
    multi.processBlock(block, midi);
    snaps = multi.chainSnapshot();
    check(snaps.size() == 3 && snaps[2].instanceID == idD && snaps[2].slotIndex == 3,
          "Deleted automated slot was prematurely reused instead of fresh slot");

    // Save & restore full multi-pedal board state (order, slots, parameters, audio)
    for (int n = 0; n < 80; ++n) {
        for (int s = 0; s < 128; ++s)
            block.setSample(0, s, signal(n * 128 + s, 48000));
        multi.processBlock(block, midi);
    }
    multi.setSplitEnabled(true);
    setParameter(multi, "mix_a_pan", -0.65f);
    setParameter(multi, "mix_b_gain", -9.f);
    setParameter(multi, "mix_b_phase", 1);
    setParameter(multi, "mix_dry_blend", 12.f);
    block.clear();
    multi.processBlock(block, midi);
    savePreview(multi, previewRoot.getChildFile("multi-pedal-board.png"));

    juce::MemoryBlock boardState;
    multi.getStateInformation(boardState);
    PedalProcessor multiRestored;
    multiRestored.setLibrary(root);
    multiRestored.setStateInformation(boardState.getData(), static_cast<int>(boardState.getSize()));
    multiRestored.prepareToPlay(48000, 128);
    multiRestored.setNonRealtime(true);
    block.clear();
    multiRestored.processBlock(block, midi);
    const auto rSnaps = multiRestored.chainSnapshot();
    check(rSnaps.size() == 3 && rSnaps[0].instanceID == idB && rSnaps[0].slotIndex == 1 &&
              rSnaps[2].instanceID == idD && rSnaps[2].slotIndex == 3,
          "Multi-pedal state restoration failed");
    const auto originalSnaps = multi.chainSnapshot();
    for (size_t i = 0; i < rSnaps.size(); ++i)
        check(rSnaps[i].branch == originalSnaps[i].branch, "Branch identity lost after restore");
    const auto restoredMix = multiRestored.readParallelMixerParameters();
    check(restoredMix.splitEnabled && std::abs(restoredMix.panA + 0.65f) < 1.e-5f &&
              restoredMix.gainBDb == -9.f && restoredMix.phaseInvertB && restoredMix.dryBlend == 12.f,
          "Parallel mixer state restoration failed");
    savePreview(multi, previewRoot.getChildFile("parallel-minimum.png"), 1020, 740);
    savePreview(multi, previewRoot.getChildFile("parallel-large.png"), 1920, 1200);
    std::cout << "PASS multi-pedal chain: add, duplicate independence, reorder automation identity, "
                 "safe slot allocation, state restore, and skeuomorphic board preview"
              << std::endl;
    return 0;
}
static juce::Component *findComponent(juce::Component &root, const juce::String &id) {
    if (root.getComponentID() == id)
        return &root;
    for (auto *child : root.getChildren())
        if (auto *found = findComponent(*child, id))
            return found;
    return nullptr;
}
static void interactionTests(const juce::File &root, const juce::File &previews) {
    PedalProcessor processor;
    processor.setLibrary(root);
    processor.prepareToPlay(48000, 128);
    processor.setNonRealtime(true);
    for (auto *parameter : processor.getParameters())
        check(!parameter->getName(100).containsIgnoreCase("capture"),
              "Source capture remains in host parameter list");
    PedalEditor editor(processor);
    editor.setVisible(true); // Offscreen hit testing uses the same visible tree as a host.
    const auto lib = processor.library();
    const auto hasPack = [&](const char *id) {
        return std::any_of(lib.begin(), lib.end(),
                           [id](const auto &p) { return p.id == id; });
    };
    const bool hasSampledFixtures = hasPack("animals-push-pull") && hasPack("boss-bd2w") &&
                                    hasPack("jhs-wanderer") && hasPack("proco-rat2") && hasPack("wampler-tcd");
    const char *animals = hasSampledFixtures ? "animals-push-pull" : "pedallab-noise-gate-dsp";
    const char *boss = hasSampledFixtures ? "boss-bd2w" : "nobels-odr1-circuit";
    const char *jhs = hasSampledFixtures ? "jhs-wanderer" : "eqd-dunes-circuit";
    const char *rat = hasSampledFixtures ? "proco-rat2" : "proco-rat2-circuit";
    const char *tcd = hasSampledFixtures ? "wampler-tcd" : "wtdusk-crestfall-compressor";
    juce::AudioBuffer<float> block(2, 128);
    juce::MidiBuffer midi;
    const auto tick = [&] {
        block.clear();
        processor.processBlock(block, midi);
        const auto until = std::chrono::steady_clock::now() + std::chrono::milliseconds(120);
        while (std::chrono::steady_clock::now() < until) {
#if JUCE_WINDOWS
            MSG message{};
            while (PeekMessage(&message, nullptr, 0, 0, PM_REMOVE)) {
                TranslateMessage(&message);
                DispatchMessage(&message);
            }
#endif
            juce::Timer::callPendingTimersSynchronously();
            juce::Thread::sleep(2);
        }
        juce::Timer::callPendingTimersSynchronously();
    };
    auto event = [&](juce::Component *source, juce::Point<int> position, int modifiers,
                     bool dragged = false) {
        return juce::MouseEvent(juce::Desktop::getInstance().getMainMouseSource(), position.toFloat(),
                                juce::ModifierKeys(modifiers), 1, 0, 0, 0, 0, &editor, source,
                                juce::Time::getCurrentTime(), position.toFloat(),
                                juce::Time::getCurrentTime(), 1, dragged);
    };
    auto snapshot = [&](const char *name, juce::Component *component = nullptr) {
        auto &subject = component != nullptr ? *component : static_cast<juce::Component &>(editor);
        const auto image = subject.createComponentSnapshot(subject.getLocalBounds());
        previews.createDirectory();
        auto file = previews.getChildFile(name);
        auto stream = file.createOutputStream();
        check(stream != nullptr, "Cannot save interaction preview");
        stream->setPosition(0);
        stream->truncate();
        juce::PNGImageFormat png;
        check(png.writeImageToStream(image, *stream), "Interaction preview encoding failed");
    };
    for (const auto &[id, type, file] : {std::array{boss, hasSampledFixtures ? "Sampled" : "DSP Model", "library-sampled.png"},
                                         std::array{"strymon-bigsky-ir", "IR", "library-ir.png"},
                                         std::array{"wtdusk-tidelight-delay", "DSP Model", "library-dsp-model.png"}}) {
        if (!hasPack(id))
            continue;
        auto *card = findComponent(editor, "library-" + juce::String(id));
        check(card != nullptr && card->getDescription() == type, "Incorrect Library build type");
        snapshot(file, card);
    }
    auto *tool = findComponent(editor, "library-tool-" + juce::String(int(pedal::routing::Kind::Splitter)));
    check(tool != nullptr && tool->getDescription().isEmpty(), "Library tool has a pedal build type");
    auto route = [&](const juce::String &id) {
        return juce::Rectangle<int>::fromString(editor.getProperties()["routing-" + id].toString());
    };
    const auto area = juce::Rectangle<int>::fromString(editor.getProperties()["routingArea"].toString());
    auto endpoint = [&](const char *name) {
        return juce::Rectangle<int>::fromString(editor.getProperties()[name].toString());
    };
    auto endDrop = [&] {
        editor.createComponentSnapshot(editor.getLocalBounds());
        const auto current = processor.chainSnapshot();
        const auto output = endpoint("routing-output"), input = endpoint("routing-input");
        if (current.empty())
            return juce::Point<int>((input.getRight() + output.getX()) / 2, input.getCentreY());
        const auto last = route(current.back().instanceID);
        return juce::Point<int>((last.getRight() + output.getX()) / 2, last.getCentreY());
    };
    auto startLibrary = [&](const char *id) {
        auto *card = findComponent(editor, "library-" + juce::String::fromUTF8(id));
        check(card != nullptr, "Library card missing");
        const auto point = editor.getLocalArea(card, card->getLocalBounds()).getCentre();
        editor.mouseDown(event(card, point, juce::ModifierKeys::leftButtonModifier));
    };
    for (const auto &[id, file] : {std::array{"strymon-bigsky-ir", "options-ir.png"},
                                  std::array{"wtdusk-tidelight-delay", "options-dsp-model.png"}}) {
        if (!hasPack(id))
            continue;
        startLibrary(id);
        const auto drop = endDrop();
        editor.mouseDrag(event(&editor, drop, juce::ModifierKeys::leftButtonModifier, true));
        editor.mouseUp(event(&editor, drop, 0, true));
        tick();
        const auto added = processor.chainSnapshot();
        check(added.size() == 1 && added.front().info.id == id, "Quality test pedal was not added");
        const auto node = added.front();
        for (int attempt = 0; processor.chainSnapshot().front().loading && attempt < 30; ++attempt)
            tick();
        check(!processor.chainSnapshot().front().loading && !processor.chainSnapshot().front().failed,
              "Quality test pedal did not finish loading");
        editor.createComponentSnapshot(editor.getLocalBounds());
        editor.mouseDown(event(&editor, route(node.instanceID).getCentre(), juce::ModifierKeys::rightButtonModifier));
        auto *options = findComponent(editor, "pedal-options");
        check(options && options->isVisible() && options->hitTest(80, 84) && !options->hitTest(80, 116),
              "IR or DSP Model menu should have three rows");
        const auto initializeRow = editor.getLocalPoint(options, juce::Point<int>(80, 84));
        options->mouseMove(event(options, initializeRow, 0).getEventRelativeTo(options));
        check(!options->hitTest(220, 115), "IR or DSP Model opened the Quality submenu");
        snapshot(file);
        options->mouseDown(event(options, initializeRow, juce::ModifierKeys::leftButtonModifier)
                               .getEventRelativeTo(options));
        check(!options->isVisible(), "Initialize did not close the three-row menu");
        processor.routingAction({node.instanceID.toStdString()}, node.lite ? 4 : 3);
        const auto afterQuality = processor.chainSnapshot().front();
        check(!afterQuality.loading && afterQuality.lite == node.lite,
              "Routing Quality action changed an IR or DSP Model pedal");
        processor.removePedalNode(node.instanceID);
        tick();
    }
    startLibrary(animals);
    editor.mouseDrag(event(&editor, endDrop(), juce::ModifierKeys::leftButtonModifier, true));
    editor.mouseUp(event(&editor, endDrop(), 0, true));
    tick();
    snapshot("drag-created.png");
    auto nodes = processor.chainSnapshot();
    check(nodes.size() == 1, "Library-to-route drag did not create a pedal");
    const auto firstID = nodes[0].instanceID;
    check(findComponent(editor, "pedal-" + firstID) != nullptr, "Created model never appeared on pedalboard");
    const int firstSlot = nodes[0].slotIndex;
    startLibrary(boss);
    auto target = route(firstID).getCentre();
    editor.mouseDrag(event(&editor, target, juce::ModifierKeys::leftButtonModifier, true));
    check(processor.chainSnapshot()[0].info.id == animals, "Hover replaced model before release");
    snapshot("drag-replace-highlight.png");
    editor.mouseUp(event(&editor, target, 0, true));
    tick();
    snapshot("drag-replaced.png");
    nodes = processor.chainSnapshot();
    check(nodes.size() == 1 && nodes[0].instanceID == firstID && nodes[0].slotIndex == firstSlot &&
              nodes[0].info.id == boss,
          "Drag replacement lost instance or automation slot");
    if (hasSampledFixtures) {
        auto *bossPedal = findComponent(editor, "pedal-" + firstID);
        auto *slide = dynamic_cast<PedalParameterComboBox *>(findComponent(*bossPedal, "hardware-mode"));
        check(slide && slide->getProperties()["physicalSwitchStyle"].toString() == "slide",
              "BOSS physical S/C slide control missing");
        auto slidePoint = editor.getLocalPoint(slide, slide->getLocalBounds().getCentre());
        const int initialMode = processor.readSlotParameters(firstSlot).mode;
        slide->mouseDown(
            event(slide, slidePoint, juce::ModifierKeys::leftButtonModifier).getEventRelativeTo(slide));
        tick();
        check(processor.readSlotParameters(firstSlot).mode != initialMode,
              "Physical slide click did not switch modes");
        juce::MouseWheelDetails slideWheel{0, .25f, false, false, false};
        slide->mouseWheelMove(event(slide, slidePoint, 0).getEventRelativeTo(slide), slideWheel);
        tick();
        check(processor.readSlotParameters(firstSlot).mode == initialMode,
              "Physical slide ordinary wheel stopped editing");
    }
    for (auto id : {jhs, rat, tcd}) {
        startLibrary(id);
        editor.mouseDrag(event(&editor, endDrop(), juce::ModifierKeys::leftButtonModifier, true));
        editor.mouseUp(event(&editor, endDrop(), 0, true));
        tick();
        editor.createComponentSnapshot(editor.getLocalBounds());
    }
    check(processor.chainSnapshot().size() == 4, "Expected four pedals for insertion regression");
    const auto initial = processor.chainSnapshot();
    const auto idB = initial[1].instanceID, idC = initial[2].instanceID, idD = initial[3].instanceID;
    const auto middle =
        juce::Point<int>((route(idC).getRight() + route(idD).getX()) / 2, route(idC).getCentreY());
    const auto initialX = route(firstID).getX();
    for (auto invalid : std::vector<juce::Point<int>>{route(idB).getCentre(),
                                                      {area.getRight() - 5, middle.y},
                                                      {area.getX() + 5, middle.y},
                                                      {middle.x + 14, middle.y},
                                                      {middle.x, middle.y + 22},
                                                      {middle.x, area.getBottom() - 8}}) {
        editor.mouseDown(event(&editor, route(firstID).getCentre(), juce::ModifierKeys::leftButtonModifier));
        editor.mouseDrag(event(&editor, invalid, juce::ModifierKeys::leftButtonModifier, true));
        tick();
        check(!static_cast<bool>(editor.getProperties()["dropValid"]),
              "Node body, loose wire or outer frame accepted insertion");
        snapshot("invalid-drop-no-marker.png");
        editor.mouseUp(event(&editor, invalid, 0, true));
        tick();
        const auto unchanged = processor.chainSnapshot();
        for (size_t i = 0; i < initial.size(); ++i)
            check(unchanged[i].instanceID == initial[i].instanceID, "Invalid drop reordered nodes");
    }
    // A valid hover is not latched when the pointer later leaves the small gap.
    editor.mouseDown(event(&editor, route(firstID).getCentre(), juce::ModifierKeys::leftButtonModifier));
    editor.mouseDrag(event(&editor, middle, juce::ModifierKeys::leftButtonModifier, true));
    tick();
    editor.mouseDrag(event(&editor, middle, juce::ModifierKeys::leftButtonModifier, true));
    snapshot("gap-hover-before-cancel.png");
    const auto invalidBody = route(idD).getCentre();
    editor.mouseDrag(event(&editor, invalidBody, juce::ModifierKeys::leftButtonModifier, true));
    check(!static_cast<bool>(editor.getProperties()["dropValid"]), "Leaving gap kept stale insertion active");
    editor.mouseUp(event(&editor, invalidBody, 0, true));
    tick();
    snapshot("gap-hover-cancelled.png");
    check(processor.chainSnapshot().front().instanceID == firstID && route(firstID).getX() == initialX,
          "Leaving gap did not cancel preview");
    target = route(firstID).getCentre();
    editor.mouseDown(event(&editor, target, juce::ModifierKeys::leftButtonModifier));
    editor.mouseDrag(event(&editor, route(idB).getCentre(), juce::ModifierKeys::leftButtonModifier, true));
    editor.mouseDrag(event(&editor, route(idC).getCentre(), juce::ModifierKeys::leftButtonModifier, true));
    check(!static_cast<bool>(editor.getProperties()["dropValid"]),
          "Crossing pedal faces triggered adjacent insertion");
    editor.mouseDrag(event(&editor, middle, juce::ModifierKeys::leftButtonModifier, true));
    tick();
    editor.mouseDrag(event(&editor, middle, juce::ModifierKeys::leftButtonModifier, true));
    check(processor.chainSnapshot()[0].instanceID == firstID, "Hover committed topology before release");
    snapshot("insert-A-between-C-D.png");
    check(route(firstID).getX() == initialX, "Hover moved the routing node before release");
    const auto previewX = route(firstID).getX();
    for (int i = 0; i < 30; ++i) {
        editor.mouseDrag(event(&editor, middle, juce::ModifierKeys::leftButtonModifier, true));
        editor.createComponentSnapshot(editor.getLocalBounds());
        check(route(firstID).getX() == previewX, "Dragging changed node positions before release");
    }
    editor.mouseUp(event(&editor, middle, 0, true));
    tick();
    snapshot("insert-committed.png");
    nodes = processor.chainSnapshot();
    check(nodes[0].instanceID == idB && nodes[1].instanceID == idC && nodes[2].instanceID == firstID &&
              nodes[3].instanceID == idD,
          "A B C D -> B C A D insertion failed; neighbours were swapped");
    check(nodes[2].slotIndex == firstSlot, "Insertion changed automation slot");
    // Reverse direction: D moves across several nodes; every other identity stays ordered.
    target = route(idD).getCentre();
    const auto front =
        juce::Point<int>((endpoint("routing-input").getRight() + route(idB).getX()) / 2, target.y);
    editor.mouseDown(event(&editor, target, juce::ModifierKeys::leftButtonModifier));
    editor.mouseDrag(event(&editor, front, juce::ModifierKeys::leftButtonModifier, true));
    snapshot("insert-D-at-front.png");
    editor.mouseUp(event(&editor, front, 0, true));
    tick();
    snapshot("reordered-four.png");
    nodes = processor.chainSnapshot();
    check(nodes[0].instanceID == idD && nodes[1].instanceID == idB && nodes[2].instanceID == idC &&
              nodes[3].instanceID == firstID,
          "Right-to-left insertion changed neighbour order");
    // Every physical knob is hit at its displayed centre, and top faces have no shear.
    for (const auto &node : nodes) {
        auto *pedal = findComponent(editor, "pedal-" + node.instanceID);
        check(pedal != nullptr, "Pedal disappeared");
        check(static_cast<bool>(pedal->getProperties()["planView"]), "Pedal is not using plan camera");
        auto *face = findComponent(*pedal, "hardware-face");
        check(face != nullptr, "Hardware surface missing");
        const auto transform = face->getTransform();
        check(std::abs(transform.mat01) < 1.e-6f && std::abs(transform.mat10) < 1.e-6f &&
                  std::abs(transform.mat00 - transform.mat11) < 1.e-6f,
              "Top face is skewed or stretched");
    }
    auto *viewport = dynamic_cast<PedalBoardViewport *>(findComponent(editor, "pedalboard-viewport"));
    auto *scene = findComponent(editor, "pedalboard-scene");
    check(viewport && scene, "Zoom canvas missing");
    auto *firstPedal = findComponent(editor, "pedal-" + nodes.front().instanceID);
    auto *gain = dynamic_cast<juce::Slider *>(findComponent(*firstPedal, "hardware-gain"));
    auto *mode = dynamic_cast<juce::ComboBox *>(findComponent(*firstPedal, "hardware-mode"));
    check(gain && mode, "Wheel controls missing");
    auto zoom = [&] { return static_cast<float>(editor.getProperties()["boardZoom"]); };
    juce::MouseWheelDetails wheel{0, .25f, false, false, false};
    auto controlPoint = editor.getLocalPoint(gain, gain->getLocalBounds().getCentre());
    const int zoomSlot = nodes.front().slotIndex;
    const auto gainBefore = processor.readSlotParameters(zoomSlot).gain;
    gain->mouseWheelMove(event(gain, controlPoint, 0).getEventRelativeTo(gain), wheel);
    check(processor.readSlotParameters(zoomSlot).gain != gainBefore && zoom() == 1.f,
          "Plain wheel no longer edits knobs");
    const auto gainAfter = processor.readSlotParameters(zoomSlot).gain;
    juce::Thread::sleep(2);
    gain->mouseWheelMove(event(gain, controlPoint, juce::ModifierKeys::ctrlModifier).getEventRelativeTo(gain),
                         wheel);
    check(zoom() > 1.f && processor.readSlotParameters(zoomSlot).gain == gainAfter,
          "Ctrl+wheel changed tone instead of zooming");
    auto viewportPoint = editor.getLocalArea(viewport, viewport->getLocalBounds()).getCentre();
    auto wheelBoard = [&](float delta, int modifiers) {
        juce::MouseWheelDetails motion{0, delta, false, false, false};
        viewport->mouseWheelMove(event(viewport, viewportPoint, modifiers).getEventRelativeTo(viewport),
                                 motion);
    };
    const float beforePan = zoom();
    wheelBoard(-.4f, 0);
    check(zoom() == beforePan, "Plain background wheel unexpectedly zoomed");
    wheelBoard(10, juce::ModifierKeys::ctrlModifier);
    check(zoom() == 2.f, "Maximum zoom is not bounded");
    viewport->setViewPosition(400, 160);
    const auto logical = scene->getLocalPoint(&editor, viewportPoint.toFloat());
    wheelBoard(-.1f, juce::ModifierKeys::ctrlModifier);
    const auto anchored = scene->getLocalPoint(&editor, viewportPoint.toFloat());
    check(logical.getDistanceFrom(anchored) < 2.f, "Ctrl+wheel lost pointer anchor in scrollable canvas");
    wheelBoard(-10, juce::ModifierKeys::ctrlModifier);
    check(std::abs(zoom() - .2f) < 1.e-5f, "Minimum zoom is not bounded");
    auto *reset = dynamic_cast<juce::Button *>(findComponent(editor, "board-zoom-reset"));
    auto *fit = dynamic_cast<juce::Button *>(findComponent(editor, "board-zoom-fit"));
    check(reset && fit, "Zoom controls missing");
    reset->onClick();
    check(zoom() == 1.f, "100% reset failed");
    fit->onClick();
    check(zoom() < 1.f, "Fit did not show multiple pedals");
    snapshot("zoom-fit-four.png");
    controlPoint = editor.getLocalPoint(gain, gain->getLocalBounds().getCentre());
    check(editor.getComponentAt(controlPoint) == gain, "Scaled knob cannot be hit at its visible centre");
    auto modePoint = editor.getLocalPoint(mode, mode->getLocalBounds().getCentre());
    const int modeBefore = processor.readSlotParameters(zoomSlot).mode;
    juce::MouseWheelDetails modeWheel{0, -.5f, false, false, false};
    mode->mouseWheelMove(event(mode, modePoint, 0).getEventRelativeTo(mode), modeWheel);
    tick();
    check(processor.readSlotParameters(zoomSlot).mode != modeBefore, "Ordinary switch wheel was disabled");
    const int modeAfter = processor.readSlotParameters(zoomSlot).mode;
    mode->mouseWheelMove(event(mode, modePoint, juce::ModifierKeys::ctrlModifier).getEventRelativeTo(mode),
                         modeWheel);
    tick();
    check(processor.readSlotParameters(zoomSlot).mode == modeAfter, "Ctrl+wheel changed switch selection");
    fit->onClick();
    check(mode->getProperties()["physicalSwitchStyle"].toString() == "toggle",
          "TCD mode is still a dropdown");
    check(findComponent(*firstPedal, "hardware-sw1") == nullptr &&
              findComponent(*firstPedal, "hardware-sw2") == nullptr,
          "Internal switches appeared on the TCD front panel");
    const int beforeToggle = processor.readSlotParameters(zoomSlot).mode;
    modePoint = editor.getLocalPoint(mode, mode->getLocalBounds().getCentre());
    mode->mouseDown(event(mode, modePoint, juce::ModifierKeys::leftButtonModifier).getEventRelativeTo(mode));
    tick();
    check(processor.readSlotParameters(zoomSlot).mode != beforeToggle,
          "TCD metal toggle click did not edit the model");
    const auto count = nodes.size();
    startLibrary(animals);
    editor.mouseDrag(event(&editor, {-30, -30}, juce::ModifierKeys::leftButtonModifier, true));
    editor.mouseUp(event(&editor, {-30, -30}, 0, true));
    tick();
    check(processor.chainSnapshot().size() == count, "Dropping outside created a pedal");
    snapshot("before-context.png");
    target = route(firstID).getCentre();
    editor.mouseDown(event(&editor, target, juce::ModifierKeys::rightButtonModifier));
    auto *menu = dynamic_cast<PedalOptionsMenu *>(findComponent(editor, "pedal-options"));
    check(menu && menu->isVisible() && !menu->isOnDesktop() && menu->getWidth() <= 340 &&
              menu->getHeight() <= 140,
          "Context menu is not compact/in-window");
    check(findComponent(editor, "pedal-actions") == nullptr, "Old sidebar still exists");
    snapshot("compact-options.png");
    auto clickMenu = [&](juce::Point<int> local) {
        auto p = editor.getLocalPoint(menu, local);
        menu->mouseDown(event(menu, p, juce::ModifierKeys::leftButtonModifier).getEventRelativeTo(menu));
    };
    auto reopen = [&] {
        editor.createComponentSnapshot(editor.getLocalBounds());
        editor.mouseDown(event(&editor, route(firstID).getCentre(), juce::ModifierKeys::rightButtonModifier));
    };
    const bool enabled = processor.readSlotParameters(firstSlot).enabled;
    clickMenu({70, 20});
    check(processor.readSlotParameters(firstSlot).enabled != enabled && !menu->isVisible(),
          "Bypass menu did not toggle/close");
    reopen();
    clickMenu({70, 20});
    check(processor.readSlotParameters(firstSlot).enabled == enabled, "Bypass restore failed");
    if (hasSampledFixtures) {
        reopen();
        auto hover = editor.getLocalPoint(menu, juce::Point<int>(80, 84));
        menu->mouseMove(event(menu, hover, 0).getEventRelativeTo(menu));
        check(menu->hitTest(220, 115), "Quality submenu did not open");
        snapshot("quality-submenu.png");
        clickMenu({220, 116});
        tick();
        check(!processor.chainSnapshot().back().lite, "Full submenu selection failed");
        reopen();
        clickMenu({80, 84});
        clickMenu({220, 84});
        tick();
        check(processor.chainSnapshot().back().lite, "Lite submenu selection failed");
    }
    reopen();
    menu->keyPressed(juce::KeyPress(juce::KeyPress::escapeKey));
    check(!menu->isVisible(), "Escape did not dismiss context menu");
    // RAT has three genuine knobs; software output trim must stay off its enclosure.
    auto *ratPedal = findComponent(editor, "pedal-" + idC);
    check(ratPedal != nullptr && findComponent(*ratPedal, "hardware-level") == nullptr,
          "Software trim leaked onto RAT enclosure");
    check(findComponent(*ratPedal, "hardware-aux1") != nullptr, "Real RAT volume knob missing");
    check(findComponent(editor, "hardware-capture") == nullptr, "Source capture selector remains in UI");
    reopen();
    clickMenu({80, 50});
    tick();
    const auto afterDelete = processor.chainSnapshot();
    check(afterDelete.size() == 3 && std::none_of(afterDelete.begin(), afterDelete.end(),
                                                  [&](const auto &n) { return n.instanceID == firstID; }),
          "Delete menu removed wrong instance");
    // Dense graphs previously lost every gap: 7px wires became 3px targets,
    // which were then rejected. Exercise the minimum window and every pedal slot.
    editor.setSize(1020, 740);
    for (int n = 3; n < PedalProcessor::numSlots; ++n) {
        startLibrary(animals);
        const auto drop = endDrop();
        editor.mouseDrag(event(&editor, drop, juce::ModifierKeys::leftButtonModifier, true));
        check(static_cast<bool>(editor.getProperties()["dropValid"]), "Crowded end gap disappeared");
        editor.mouseUp(event(&editor, drop, 0, true));
        tick();
    }
    check(processor.chainSnapshot().size() == PedalProcessor::numSlots,
          "Dense graph setup could not fill every pedal slot");
    for (bool parallel : {false, true}) {
        processor.setSplitEnabled(parallel);
        tick();
        snapshot(parallel ? "dense-parallel-before.png" : "dense-serial-before.png");
        const auto before = processor.chainSnapshot();
        const auto left = route(before[5].instanceID), right = route(before[6].instanceID);
        const juce::Point<int> gap((left.getRight() + right.getX()) / 2, left.getCentreY());
        std::vector<juce::Rectangle<int>> oldBoxes;
        for (const auto &node : before)
            oldBoxes.push_back(route(node.instanceID));
        editor.mouseDown(
            event(&editor, oldBoxes.front().getCentre(), juce::ModifierKeys::leftButtonModifier));
        editor.mouseDrag(event(&editor, gap, juce::ModifierKeys::leftButtonModifier, true));
        tick();
        snapshot(parallel ? "dense-parallel-target.png" : "dense-serial-target.png");
        check(static_cast<bool>(editor.getProperties()["dropValid"]), "Dense insertion gap disappeared");
        for (size_t i = 0; i < before.size(); ++i) {
            check(route(before[i].instanceID) == oldBoxes[i], "Hover changed dense graph positions");
            check(processor.chainSnapshot()[i].instanceID == before[i].instanceID,
                  "Hover committed dense graph topology");
        }
        editor.mouseUp(event(&editor, gap, 0, true));
        tick();
        const auto after = processor.chainSnapshot();
        check(after[5].instanceID == before[0].instanceID && after[5].slotIndex == before[0].slotIndex,
              "Dense graph drop failed or changed automation slot");
        for (int i = 0; i < 5; ++i)
            check(after[static_cast<size_t>(i)].instanceID == before[static_cast<size_t>(i + 1)].instanceID,
                  "Dense insertion swapped neighbours");
    }
    // Drag from the actual visible enclosure at minimum zoom, not just the graph.
    viewport = dynamic_cast<PedalBoardViewport *>(findComponent(editor, "pedalboard-viewport"));
    viewportPoint = editor.getLocalArea(viewport, viewport->getLocalBounds()).getCentre();
    wheelBoard(-10, juce::ModifierKeys::ctrlModifier);
    viewport->setViewPosition(0, 0);
    const auto beforeBoard = processor.chainSnapshot();
    auto *sourcePedal = findComponent(editor, "pedal-" + beforeBoard.front().instanceID);
    auto *leftPedal = findComponent(editor, "pedal-" + beforeBoard[5].instanceID);
    auto *rightPedal = findComponent(editor, "pedal-" + beforeBoard[6].instanceID);
    const auto leftBox = editor.getLocalArea(leftPedal, leftPedal->getLocalBounds());
    const auto rightBox = editor.getLocalArea(rightPedal, rightPedal->getLocalBounds());
    const juce::Point<int> boardGap((leftBox.getRight() + rightBox.getX()) / 2, leftBox.getCentreY());
    const auto bodyPoint = editor.getLocalPoint(
        sourcePedal, juce::Point<int>(sourcePedal->getWidth() / 2, sourcePedal->getHeight() - 30));
    auto *body = editor.getComponentAt(bodyPoint);
    check(body != nullptr, "Scaled enclosure has no drag source");
    const auto oldBoardBox = editor.getLocalArea(sourcePedal, sourcePedal->getLocalBounds());
    editor.mouseDown(event(body, bodyPoint, juce::ModifierKeys::leftButtonModifier));
    editor.mouseDrag(event(body, boardGap, juce::ModifierKeys::leftButtonModifier, true));
    tick();
    snapshot("minimum-zoom-body-drag.png");
    check(static_cast<bool>(editor.getProperties()["dropValid"]), "Scaled enclosure drag lost insertion gap");
    check(editor.getLocalArea(sourcePedal, sourcePedal->getLocalBounds()) == oldBoardBox,
          "Enclosure moved during hover");
    editor.mouseUp(event(body, boardGap, 0, true));
    tick();
    const auto afterBoard = processor.chainSnapshot();
    check(afterBoard[5].instanceID == beforeBoard[0].instanceID &&
              afterBoard[5].slotIndex == beforeBoard[0].slotIndex,
          "Scaled enclosure drop did not reorder on release");
    snapshot("minimum-zoom-body-committed.png");
    std::cout << "PASS UI: plan view, library replace, release-only insertion, dense 16-slot graphs, "
                 "scaled enclosure dragging, "
                 "stable slots, compact menu, Ctrl+wheel zoom, ordinary wheel editing, narrow gap rejection "
                 "and Escape\n";
}

static void visualTests(const juce::File &root, const juce::File &previews, bool familyFixture = true) {
    const auto info = pedal::inspectPack(std::filesystem::path(root.getFullPathName().toWideCharPointer()));
    check(info.visual.render.authored && info.visual.render.labels == "artwork",
          "Authored render recipe missing");
    const auto theme = PedalStompboxComponent::themeForPack(info);
    const bool rubber = info.visual.render.footswitchStyle == "rubber";
    const bool smooth = info.visual.render.knobStyle == "smooth";
    const bool acrylic = info.visual.render.knobStyle == "acrylic";
    if (!familyFixture) {
        check(!info.visual.hardware.empty(), "Panel has no physical controls");
    } else if (rubber) {
        check(theme.knobStyle == 1 && theme.stompStyle == 1 && info.visual.treadleSize[1] > .3f &&
                  !info.visual.hardwareArtwork.empty() && info.visual.hasLed,
              "Rubber family or hardware overlay missing");
    } else if (smooth) {
        check(theme.knobStyle == 3 && theme.stompStyle == 0 && theme.finishStyle == 3 && info.visual.hasLed,
              "Smooth knob or bead-blasted metal family missing");
        check(info.visual.hardware.size() == 6 &&
                  std::none_of(info.visual.hardware.begin(), info.visual.hardware.end(),
                               [](const auto &h) { return h.id == "sw1" || h.id == "sw2"; }),
              "Internal DIP switches leaked onto front panel");
    } else if (info.visual.render.knobStyle == "acrylic") {
        check(theme.knobStyle == 2 && theme.stompStyle == 0 && theme.finishStyle == 4 && info.visual.hasLed,
              "Acrylic knob or illustrated finish family missing");
    } else
        check(theme.knobStyle == 4 && theme.stompStyle == 3 && !info.visual.hasLed,
              "Metal family or physical LED metadata changed");
    PedalLook look;
    PedalProcessor processor;
    PedalProcessor::NodeSnapshot node;
    node.instanceID = "visual-fixture";
    node.info = info;
    PedalStompboxComponent card(processor, node, {}, 0, 1);
    card.setLookAndFeel(&look);
    card.setBounds(24, 20, 420, 480);
    juce::Component canvas;
    canvas.setBounds(0, 0, 1100, 1100);
    canvas.setVisible(true);
    canvas.addAndMakeVisible(card);
    auto same = [](const juce::Image &a, const juce::Image &b) {
        if (a.getBounds() != b.getBounds())
            return false;
        for (int y = 0; y < a.getHeight(); ++y)
            for (int x = 0; x < a.getWidth(); ++x)
                if (a.getPixelAt(x, y) != b.getPixelAt(x, y))
                    return false;
        return true;
    };
    auto save = [&](const juce::Image &img, const char *name) {
        previews.createDirectory();
        auto stream = previews.getChildFile(name).createOutputStream();
        check(stream != nullptr, "Cannot save visual preview");
        stream->setPosition(0);
        stream->truncate();
        juce::PNGImageFormat png;
        check(png.writeImageToStream(img, *stream), "Cannot encode visual preview");
    };
    // Use a stable offscreen backend for exact comparisons. The native Windows
    // backend can rasterize scalloped-knob shadow masks differently on repaint.
    const auto snapshot = [](juce::Component &component, float scale = 1.f) {
        return component.createComponentSnapshot(component.getLocalBounds(), true, scale,
                                                 juce::SoftwareImageType{});
    };
    const auto baseline = snapshot(card);
    save(baseline, !familyFixture ? "front-1x.png"
                   : acrylic  ? "animals-front-1x.png"
                   : rubber ? "boss-front-1x.png"
                   : smooth ? "tcd-front-1x.png"
                            : "rat-front-1x.png");
    save(snapshot(card, 2.f), !familyFixture ? "front-2x.png"
                                                                         : acrylic  ? "animals-front-2x.png"
                                                                         : rubber ? "boss-front-2x.png"
                                                                         : smooth ? "tcd-front-2x.png"
                                                                                  : "rat-front-2x.png");
    check(same(baseline, snapshot(card)),
          "Material flickers across repaints");
    // Identical recipe under an unrelated ID must render identically. This is the
    // reuse contract: new packs do not require a renderer branch in C++.
    node.info.id = "unknown-maker-model";
    node.info.name = "Reusable recipe";
    PedalStompboxComponent reused(processor, node, {}, 0, 1);
    reused.setLookAndFeel(&look);
    reused.setBounds(card.getBounds());
    reused.setVisible(true);
    check(same(baseline, snapshot(reused)),
          "Rendering still depends on hardcoded model identity");
    for (float scale : {.2f, .5f, 1.f, 2.f}) {
        card.setTransform(juce::AffineTransform::scale(scale));
        for (const auto &hardware : info.visual.hardware) {
            auto *control = findComponent(card, "hardware-" + juce::String(hardware.id));
            check(control != nullptr, "Authored physical control missing");
            const auto point = canvas.getLocalPoint(control, control->getLocalBounds().getCentre());
            const auto *hit = canvas.getComponentAt(point);
            const auto *combo = dynamic_cast<const juce::ComboBox *>(control);
            // The selected text is a child of a dropdown and forwards clicks
            // to its parent. Also check the popup arrow independently.
            check(hit == control || (combo != nullptr && combo->isParentOf(hit)),
                  "Authored control hit test misses at zoom");
            if (combo != nullptr && hardware.style == "default") {
                const auto arrow = canvas.getLocalPoint(
                    control, juce::Point<int>{control->getWidth() - 8, control->getHeight() / 2});
                check(canvas.getComponentAt(arrow) == control, "Dropdown arrow misses at zoom");
            }
            if (hardware.id == "ir_type")
                for (size_t index = 0; index < hardware.choiceLabels.size(); ++index) {
                    auto *label = dynamic_cast<juce::Button *>(findComponent(
                        card, "hardware-ir_type-choice-" + juce::String(static_cast<int>(index))));
                    check(label != nullptr, "Printed IR type has no button");
                    const auto centre = canvas.getLocalPoint(label, label->getLocalBounds().getCentre());
                    check(canvas.getComponentAt(centre) == label, "Printed IR type misses at zoom");
                    label->onClick();
                    check(processor.readSlotParameters(node.slotIndex).irType == static_cast<int>(index),
                          "Printed IR type selects the wrong host parameter");
                }
        }
        if (info.visual.hasStomp) {
            auto *stomp = findComponent(card, "hardware-enabled");
            check(stomp != nullptr, "Authored footswitch missing");
            const auto point = canvas.getLocalPoint(stomp, stomp->getLocalBounds().getCentre());
            check(canvas.getComponentAt(point) == stomp, "Refined footswitch hit test misses at zoom");
            if (info.visual.stompHitArea) {
                const auto [x, y, width, height] = *info.visual.stompHitArea;
                const float faceHeight = 300.f * info.visual.heightMm / info.visual.widthMm;
                const juce::Rectangle<float> box{x * 300.f, y * faceHeight, width * 300.f, height * faceHeight};
                check(stomp->getBounds() ==
                          box.getSmallestIntegerContainer().getIntersection(stomp->getParentComponent()->getLocalBounds()),
                      "Authored footswitch hit area differs from pack geometry");
                const auto inside = canvas.getLocalPoint(stomp, juce::Point<int>{0, stomp->getHeight() / 2});
                const auto outside = canvas.getLocalPoint(stomp, juce::Point<int>{-8, stomp->getHeight() / 2});
                check(canvas.getComponentAt(inside + juce::Point<int>{1, 0}) == stomp &&
                          canvas.getComponentAt(outside) != stomp,
                      "Authored footswitch hit edges miss at zoom");
            }
        }
    }
    const auto a = pedal::hardware::makeFinishTexture(60, 60, 1, .85f, 7351);
    check(same(a, pedal::hardware::makeFinishTexture(60, 60, 1, .85f, 7351)),
          "Finish seed is not deterministic");
    check(!same(a, pedal::hardware::makeFinishTexture(60, 60, 1, .85f, 7352)), "Finish seed is ignored");
    std::cout << "PASS visual: data-driven recipe across model IDs, stable material, genuine hardware, "
                 "20/50/100/200% hit tests\n";
}

static void tunerDisplayTest(const juce::File &pack, const juce::File &previews) {
    PedalProcessor processor;
    auto layout = processor.getBusesLayout();
    layout.inputBuses.set(0, juce::AudioChannelSet::stereo());
    check(processor.setBusesLayout(layout), "Cannot configure stereo Tuner test input");
    processor.setLibrary(pack.getParentDirectory());
    processor.prepareToPlay(48000, 128);
    processor.setNonRealtime(true);
    const auto id = processor.addPedalNode(pack, true);
    check(id.isNotEmpty(), "Cannot insert Tuner");
    const auto nodes = processor.chainSnapshot();
    check(nodes.size() == 1, "Missing Tuner node");
    const auto &node = nodes.front();
    const auto enabled = PedalProcessor::paramIDForSlot(node.slotIndex, "enabled");
    juce::AudioBuffer<float> block(2, 128);
    juce::MidiBuffer midi;
    setParameter(processor, enabled.toRawUTF8(), 0.f);
    block.clear();
    processor.processBlock(block, midi);
    std::unique_ptr<juce::AudioProcessorEditor> editor(processor.createEditor());
    editor->setVisible(true);
    const auto capture = [&] {
        auto *display = findComponent(*editor, "hardware-native-display");
        check(display != nullptr && !display->getBounds().isEmpty(), "Tuner display missing from the editor");
        return display->createComponentSnapshot(display->getLocalBounds(), true, 1.f, juce::SoftwareImageType{});
    };
    const auto idle = capture();
    setParameter(processor, enabled.toRawUTF8(), 1.f);
    PedalDisplayState state{};
    const auto play = [&](double frequency, float leftGain, float rightGain) {
        for (int b = 0; b < 120; ++b) {
            for (int i = 0; i < block.getNumSamples(); ++i) {
                const auto sample = float(std::sin(2 * std::numbers::pi * frequency * (b * 128 + i) / 48000));
                block.setSample(0, i, leftGain * sample);
                block.setSample(1, i, rightGain * sample);
            }
            processor.processBlock(block, midi);
        }
        check(processor.readSlotDisplayState(node.slotIndex, state),
              "Tuner state never reaches the processor display cache");
        check(state.mode == PEDAL_DISPLAY_TUNER && (state.flags & PEDAL_DISPLAY_FLAG_MUTED) &&
                  block.getMagnitude(0, block.getNumSamples()) < 1e-6f,
              "Active Tuner must mute the output during analysis");
    };
    play(82.4069, .0004f, 0.f);
    check((state.flags & PEDAL_DISPLAY_FLAG_VALID) && state.midi_note == 40 &&
              std::abs(state.value_primary) < 1.f,
          "Active Tuner did not report a quiet E2");
    play(110., 0.f, .05f);
    check((state.flags & PEDAL_DISPLAY_FLAG_VALID) && state.midi_note == 45,
          "Active Tuner did not report a right-channel A2");
    play(82.4069, .05f, -.05f);
    check((state.flags & PEDAL_DISPLAY_FLAG_VALID) && state.midi_note == 40 &&
              std::abs(state.value_primary) < 1.f,
          "Active Tuner did not report an E2 with opposite stereo phase");

    const auto until = std::chrono::steady_clock::now() + std::chrono::milliseconds(120);
    while (std::chrono::steady_clock::now() < until) {
#if JUCE_WINDOWS
        MSG message{};
        while (PeekMessage(&message, nullptr, 0, 0, PM_REMOVE)) {
            TranslateMessage(&message);
            DispatchMessage(&message);
        }
#endif
        juce::Timer::callPendingTimersSynchronously();
        juce::Thread::sleep(2);
    }
    const auto tuned = capture();
    check(idle.getPixelAt(idle.getWidth() / 2, 8) != tuned.getPixelAt(tuned.getWidth() / 2, 8),
          "The panel pitch indicator never updated");
    check(previews.createDirectory().wasOk(), "Cannot create Tuner preview directory");
    auto stream = previews.getChildFile("e2.png").createOutputStream();
    check(stream != nullptr, "Cannot open Tuner preview");
    stream->setPosition(0);
    stream->truncate();
    check(juce::PNGImageFormat{}.writeImageToStream(tuned, *stream), "Cannot encode Tuner preview");
    play(0., 0.f, 0.f);
    check((state.flags & PEDAL_DISPLAY_FLAG_VALID) == 0 && state.midi_note == -1,
          "Tuner held a stale note after silence");
    std::cout << "PASS Tuner host display: quiet E2, right-only A2, opposite-phase E2, mute and silence\n";
}

static void runtimeTests(const juce::File &root, const juce::File &previews, bool exportNamStates = false) {
    const auto packs =
        pedal::discoverPacks(std::filesystem::path(root.getFullPathName().toWideCharPointer()));
    check(!packs.empty(), "Runtime library empty");
    for (const auto &pack : packs) {
        check(pack.captures.empty() && pack.hasRuntimeEngine() && pack.visual.authored,
              "Runtime pack depends on source captures or lacks visual metadata");
        PedalProcessor processor;
        processor.setLibrary(root);
        processor.prepareToPlay(48000, 128);
        processor.setNonRealtime(true);
        const auto runtimeFolder = juce::File(juce::String(pack.folder.wstring().c_str()));
        if (std::any_of(pack.controls.begin(), pack.controls.end(),
                        [](const auto& control) { return pedal::genericControlIndex(control.id) >= 0; }))
            check(processor.addPedalNode(runtimeFolder, true).isNotEmpty(), "Cannot insert native pedal");
        else
            processor.loadPack(runtimeFolder, true);
        juce::AudioBuffer<float> b(2, 128);
        juce::MidiBuffer midi;
        double energy = 0;
        for (int block = 0; block < 60; ++block) {
            for (int i = 0; i < 128; ++i)
                b.setSample(0, i, signal(block * 128 + i, 48000));
            processor.processBlock(b, midi);
            for (int i = 0; i < 128; ++i) {
                check(std::isfinite(b.getSample(0, i)), "Runtime output not finite");
                energy += std::abs(b.getSample(0, i));
            }
        }
        check(processor.ready && energy > .01, "Capture-free pack did not process audio");
        savePreview(processor, previews.getChildFile(juce::String::fromUTF8(pack.id.c_str()) + ".png"));
        setParameter(processor, "gain", 31.f);
        setParameter(processor, "tone", 72.f);
        std::vector<std::string> hiddenSwitches;
        for (const auto &control : pack.controls)
            if (control.kind == pedal::ControlKind::Switch &&
                std::none_of(pack.visual.hardware.begin(), pack.visual.hardware.end(),
                             [&](const auto &h) { return h.id == control.id; })) {
                hiddenSwitches.push_back(control.id);
                setParameter(processor, PedalProcessor::paramIDForSlot(0, control.id.c_str()).toRawUTF8(),
                             1.f);
            }
        std::vector<std::pair<std::string, float>> genericValues;
        for (const auto& control : pack.controls) {
            const auto index = pedal::genericControlIndex(control.id);
            if (index < 0)
                continue;
            const auto id = PedalProcessor::paramIDForSlot(0, control.id.c_str());
            const auto expected = 100.f * (control.defaultValue - control.minValue) /
                                  (control.maxValue - control.minValue);
            const auto* raw = processor.parameters.getRawParameterValue(id);
            check(raw && std::abs(raw->load() - expected) < .011f, "Generic control default mismatch");
            const auto testValue = std::fmod(21.f + 7.f * float(index), 97.f);
            setParameter(processor, id.toRawUTF8(), testValue);
            genericValues.emplace_back(control.id, testValue);
        }
        juce::MemoryBlock state;
        processor.getStateInformation(state);
        PedalProcessor restored;
        restored.setLibrary(root);
        restored.setStateInformation(state.getData(), static_cast<int>(state.getSize()));
        restored.prepareToPlay(48000, 128);
        restored.setNonRealtime(true);
        b.clear();
        restored.processBlock(b, midi);
        check(restored.ready && restored.readSlotParameters(0).gain == 31.f &&
                  restored.readSlotParameters(0).tone == 72.f,
              "Capture-free state restore failed");
        for (const auto& [role, value] : genericValues)
            check(std::abs(restored.parameters.getRawParameterValue(
                      PedalProcessor::paramIDForSlot(0, role.c_str()))->load() - value) < .011f,
                  "Generic control state restore failed");
        if (!genericValues.empty()) {
            const auto file = previews.getChildFile(juce::String(pack.id.c_str()) + ".state");
            check(file.replaceWithData(state.getData(), state.getSize()), "Cannot export generic control state");
        }
        for (const auto &role : hiddenSwitches)
            check(*restored.parameters.getRawParameterValue(
                      PedalProcessor::paramIDForSlot(0, role.c_str())) == 1.f,
                  "Hidden physical switch lost host/state compatibility");
        std::cout << "PASS runtime " << pack.id
                  << ": no source captures, model audio, visual metadata, independent controls restore\n";
        if (exportNamStates) {
            check(pack.hasParametric, "Expected a NAM pack");
            const auto folder = juce::File(juce::String(pack.folder.wstring().c_str()));
            for (const auto lite : {true, false}) {
                processor.loadPack(folder, lite);
                b.clear();
                processor.processBlock(b, midi);
                check(processor.ready && processor.liteQuality() == lite, "NAM quality failed to load");
                auto renderAtLevel = [&](float level) {
                    setParameter(processor, "level", level);
                    for (int block = 0; block < 90; ++block) {
                        b.clear();
                        for (int i = 0; i < 128; ++i)
                            b.setSample(0, i, .065f * std::sin(2.f * std::numbers::pi_v<float> * i / 64.f));
                        processor.processBlock(b, midi);
                    }
                    std::array<float, 128> result;
                    std::copy_n(b.getReadPointer(0), result.size(), result.begin());
                    return result;
                };
                const auto unity = renderAtLevel(0.f);
                const auto quiet = renderAtLevel(-6.f);
                float wetPeak = 0.f;
                for (size_t i = 0; i < unity.size(); ++i) {
                    check(std::isfinite(unity[i]) && std::isfinite(quiet[i]), "Nonfinite NAM Level test");
                    check(std::abs(quiet[i] - unity[i] * std::pow(10.f, -.3f)) < 3.e-5f,
                          "NAM Level did not act as a pure gain");
                    wetPeak = std::max(wetPeak, std::abs(unity[i]));
                }
                check(wetPeak > .001f, "NAM Level test output silent");
                setParameter(processor, "level", 0.f);
                processor.getStateInformation(state);
                const auto suffix = lite ? "-lite.state" : "-full.state";
                const auto output = previews.getChildFile(juce::String::fromUTF8(pack.id.c_str()) + suffix);
                check(output.replaceWithData(state.getData(), state.getSize()), "Cannot write NAM test state");
                std::cout << "PASS NAM " << pack.id << (lite ? " Lite" : " Full") << ": digital output gain\n";
            }
        }
    }
}

// Keep fixed host scenarios reproducible as the user's Library grows.
static std::array<pedal::PackInfo, 5> baselineNamPacks(const std::vector<pedal::PackInfo> &library) {
    constexpr std::array namIds{"animals-push-pull", "boss-bd2w", "jhs-wanderer", "proco-rat2", "wampler-tcd"};
    constexpr std::array nativeIds{"eqd-arrows", "ibanez-ts808-circuit", "eqd-dunes-circuit",
                                   "proco-rat2-circuit", "nobels-odr1-circuit"};
    auto resolve = [&](const std::array<const char *, 5> &ids, bool requireParametric)
        -> std::optional<std::array<pedal::PackInfo, 5>> {
        std::array<pedal::PackInfo, 5> packs;
        for (size_t i = 0; i < ids.size(); ++i) {
            const auto match = std::find_if(library.begin(), library.end(), [id = ids[i], requireParametric](const auto &pack) {
                return pack.id == id && (requireParametric ? pack.hasParametric : pack.hasNativeModule());
            });
            if (match == library.end())
                return std::nullopt;
            packs[i] = *match;
        }
        return packs;
    };
    if (auto nam = resolve(namIds, true))
        return *nam;
    if (auto native = resolve(nativeIds, false))
        return *native;
    throw std::runtime_error("Missing baseline pack fixtures for host tests");
}

#include "RoutingHostTests.h"
#include "StressTests.h"
#include "HostPerformanceTests.h"
#include "WorkspaceTests.h"
#include "EditorProfileTests.h"

static void globalLibraryTests(const juce::File &root, const juce::File &settings) {
    PedalProcessor existing;
    juce::MemoryBlock initial;
    existing.getStateInformation(initial);
    auto xml = juce::AudioProcessor::getXmlFromBinary(initial.getData(), int(initial.getSize()));
    auto legacy = juce::ValueTree::fromXml(*xml);
    legacy.setProperty("libraryRoot", root.getFullPathName(), nullptr);
    auto restoreLegacy = [&](PedalProcessor &p) {
        auto legacyXml = legacy.createXml();
        juce::MemoryBlock data;
        juce::AudioProcessor::copyXmlToBinary(*legacyXml, data);
        p.setStateInformation(data.getData(), int(data.getSize()));
    };
    restoreLegacy(existing);
    check(settings.getChildFile("library-path.txt").existsAsFile(), "Legacy library was not migrated");
    auto libraryIds = [&] {
        std::vector<std::string> ids;
        for (const auto &pack : existing.library())
            ids.push_back(pack.id);
        std::sort(ids.begin(), ids.end());
        return ids;
    };
    const auto initialIds = libraryIds();
    check(!initialIds.empty(), "Migrated Library did not discover packs");
    const auto alternate = settings.getChildFile(juce::String::fromUTF8("共享 Library 空目录"));
    check(alternate.createDirectory().wasOk(), "Cannot create preference fixture");
    PedalProcessor chooser;
    chooser.setLibrary(alternate);
    check(juce::File(existing.libraryPath()) == alternate, "Existing instance did not share selection");
    PedalProcessor fresh;
    check(juce::File(fresh.libraryPath()) == alternate, "New instance lost global selection");
    restoreLegacy(fresh);
    check(juce::File(fresh.libraryPath()) == alternate, "Old project overwrote global selection");
    juce::MemoryBlock saved;
    fresh.getStateInformation(saved);
    auto savedXml = juce::AudioProcessor::getXmlFromBinary(saved.getData(), int(saved.getSize()));
    check(!juce::ValueTree::fromXml(*savedXml).hasProperty("libraryRoot"),
          "Project contains private library root");
    juce::ChildProcess child;
    check(child.start(juce::StringArray{
              juce::File::getSpecialLocation(juce::File::currentExecutableFile).getFullPathName(),
              "--preferences-child"}),
          "Cannot start preference child");
    const auto finished = child.waitForProcessToFinish(15000);
    const auto childOutput = child.readAllProcessOutput();
    if (!finished || child.getExitCode() != 0)
        std::cerr << childOutput << std::endl;
    check(finished && child.getExitCode() == 0, "Library not persisted across processes");
    auto missing = settings.getChildFile("missing folder");
    chooser.setLibrary(missing);
    PedalProcessor missingInstance;
    std::vector<std::string> errors;
    check(juce::File(missingInstance.libraryPath()) == missing && missingInstance.library(&errors).empty() &&
              !errors.empty(),
          "Missing shared library silently changed or hid its error");
    chooser.setLibrary(root);
    check(libraryIds() == initialIds, "Shared library recovery failed");
    const auto blocker = settings.getChildFile("file-instead-of-directory");
    check(blocker.replaceWithText("blocked"), "Cannot create failure fixture");
    _putenv_s("PEDAL_LAB_SETTINGS_DIR", blocker.getFullPathName().toRawUTF8());
    chooser.setLibrary(alternate);
    check(chooser.status().contains("could not be saved"), "Preference write failure is hidden");
    _putenv_s("PEDAL_LAB_SETTINGS_DIR", settings.getFullPathName().toRawUTF8());
    check(juce::File(chooser.libraryPath()) == root, "Failed preference write overwrote stored root");
    std::cout << "PASS: shared Library instances, new process, legacy migration, missing path, save failure "
                 "and recovery"
              << std::endl;
}

#include "IRHostTests.h"
#include "TidelightHostTests.h"
int main(int argc, char **argv) try {
    check(argc > 1, "Pass the BD-2w pack folder");
    juce::ScopedJuceInitialiser_GUI juceInit;
    if (std::string(argv[1]) == "--preferences-child") {
        PedalProcessor child;
        const auto config =
            juce::File(juce::SystemStats::getEnvironmentVariable("PEDAL_LAB_SETTINGS_DIR", {}));
        check(juce::File(child.libraryPath()) ==
                  config.getChildFile(juce::String::fromUTF8("共享 Library 空目录")),
              "Child lost shared library path");
        return 0;
    }
    // Isolate every checker process from the user's shared preferences.
    const auto settings = juce::File::getSpecialLocation(juce::File::tempDirectory)
                              .getChildFile("PedalLab-check-" + juce::Uuid().toString());
    struct SettingsCleanup {
        juce::File directory;
        ~SettingsCleanup() {
            directory.deleteRecursively();
        }
    } cleanup{settings};
    _putenv_s("PEDAL_LAB_SETTINGS_DIR", settings.getFullPathName().toRawUTF8());
    if (std::string(argv[1]) == "--tidelight") {
        check(argc > 3, "Pass --tidelight pack previews [guitar-di.wav] [vst3-state]");
        return tidelightHostTests(juce::File(juce::String(argv[2])), juce::File(juce::String(argv[3])),
                                 argc > 4 ? juce::File(juce::String(argv[4])) : juce::File{},
                                 argc > 5 ? juce::File(juce::String(argv[5])) : juce::File{});
    }
    if(std::string(argv[1])=="--ir") {
        check(argc>3,"Pass --ir fixture-pack previews");
        return irHostTests(juce::File(juce::String(argv[2])),juce::File(juce::String(argv[3])));
    }
    if(std::string(argv[1])=="--ir-runtime") {
        check(argc>3,"Pass --ir-runtime real-pack previews");
        return irRuntimeTests(juce::File(juce::String(argv[2])),juce::File(juce::String(argv[3])));
    }
    if (std::string(argv[1]) == "--editor-profile") {
        check(argc > 3, "Pass --editor-profile library report");
        editorProfileTests(juce::File(juce::String(argv[2])), juce::File(juce::String(argv[3])));
        return 0;
    }
    if (std::string(argv[1]) == "--performance-compare") {
        check(argc > 3, "Pass --performance-compare library report");
        hostPerformanceTests(juce::File(juce::String(argv[2])), juce::File(juce::String(argv[3])));
        return 0;
    }
    if (std::string(argv[1]) == "--stress") {
        check(argc > 3, "Pass --stress library report [quick]");
        stressTests(juce::File(juce::String(argv[2])), juce::File(juce::String(argv[3])), argc > 4);
        return 0;
    }
    if (std::string(argv[1]) == "--workspace") {
        check(argc > 3, "Pass --workspace library previews");
        workspaceTests(juce::File(juce::String(argv[2])), juce::File(juce::String(argv[3])));
        return 0;
    }
    if (std::string(argv[1]) == "--preferences") {
        check(argc > 2, "Pass --preferences library");
        globalLibraryTests(juce::File(juce::String(argv[2])), settings);
        return 0;
    }
    if (std::string(argv[1]) == "--visual" || std::string(argv[1]) == "--panel") {
        check(argc > 3, "Pass --visual/--panel pack previews");
        visualTests(juce::File(juce::String(argv[2])), juce::File(juce::String(argv[3])),
                    std::string(argv[1]) == "--visual");
        return 0;
    }
    if (std::string(argv[1]) == "--runtime" || std::string(argv[1]) == "--nam-runtime") {
        check(argc > 3, "Pass --runtime/--nam-runtime library previews");
        runtimeTests(juce::File(juce::String(argv[2])), juce::File(juce::String(argv[3])),
                     std::string(argv[1]) == "--nam-runtime");
        return 0;
    }
    if (std::string(argv[1]) == "--interaction") {
        check(argc > 3, "Pass --interaction library previews");
        interactionTests(juce::File(juce::String(argv[2])), juce::File(juce::String(argv[3])));
        return 0;
    }
    if (std::string(argv[1]) == "--routing") {
        check(argc > 3, "Pass --routing library previews");
        routingHostTests(juce::File(juce::String(argv[2])), juce::File(juce::String(argv[3])));
        return 0;
    }
    if (std::string(argv[1]) == "--native-latency") {
        check(argc > 2, "Pass --native-latency pack");
        nativeLatencyTest(juce::File(juce::String(argv[2])));
        return 0;
    }
    if (std::string(argv[1]) == "--tuner-display") {
        check(argc > 3, "Pass --tuner-display pack previews");
        tunerDisplayTest(juce::File(juce::String(argv[2])), juce::File(juce::String(argv[3])));
        return 0;
    }
    if (std::string(argv[1]) == "--parallel") {
        parallelTests();
        return 0;
    }
    if (std::string(argv[1]) == "--library") {
        check(argc > 3, "Pass --library root preview-directory");
        return libraryTests(juce::File(juce::String(argv[2])), juce::File(juce::String(argv[3])));
    }
    PedalProcessor plugin;
    plugin.setPlayConfigDetails(1, 2, 44100, 128);
    plugin.prepareToPlay(44100, 128);
    plugin.loadPack(juce::File(juce::String(argv[1])), true);
    juce::AudioBuffer<float> block(2, 128);
    juce::MidiBuffer midi;
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(90);
    while (!plugin.ready) {
        check(std::chrono::steady_clock::now() < deadline, "Timed out loading capture grid");
        block.clear();
        plugin.processBlock(block, midi);
        std::this_thread::sleep_for(std::chrono::milliseconds(10));
    }
    double energy = 0, difference = 0;
    for (int n = 0; n < 100; ++n) {
        for (int s = 0; s < 128; ++s)
            block.setSample(0, s, 0.05f * std::sin((n * 128 + s) * 0.03f));
        plugin.processBlock(block, midi);
        for (int s = 0; s < 128; ++s) {
            check(std::isfinite(block.getSample(0, s)), "Nonfinite plugin output");
            check(block.getSample(0, s) == block.getSample(1, s), "Mono-to-stereo copy mismatch");
            energy += std::abs(block.getSample(0, s));
            if (n > 20)
                difference += std::abs(block.getSample(0, s) - 0.05f * std::sin((n * 128 + s) * 0.03f));
        }
    }
    check(energy > 0.1, "Silent plugin output");
    check(difference > 1, "Loaded model is passing dry input");
    // Bypass must settle to exact dry, including non-neutral output Level.
    plugin.parameters.getParameter("enabled")->setValueNotifyingHost(0);
    plugin.parameters.getParameter("level")->setValueNotifyingHost(0);
    for (int n = 0; n < 20; ++n) {
        for (int s = 0; s < 128; ++s)
            block.setSample(0, s, 0.03125f);
        plugin.processBlock(block, midi);
    }
    check(std::abs(block.getSample(0, 127) - 0.03125f) < 1.e-7f, "Bypass is not dry");
    plugin.parameters.getParameter("gain")->setValueNotifyingHost(0.777f);
    juce::MemoryBlock state;
    plugin.getStateInformation(state);
    PedalProcessor restored;
    restored.setStateInformation(state.getData(), static_cast<int>(state.getSize()));
    check(std::abs(restored.parameters.getRawParameterValue("gain")->load() -
                   plugin.parameters.getRawParameterValue("gain")->load()) < 1.e-6f,
          "Gain state restoration failed");
    check(restored.packPath() == plugin.packPath(), "Capture path restoration failed");
    restored.setPlayConfigDetails(1, 2, 44100, 128);
    restored.prepareToPlay(44100, 128);
    restored.setNonRealtime(true);
    block.clear();
    restored.processBlock(block, midi);
    check(restored.ready, "Offline render did not prepare restored captures");
    // The previous check explicitly expected dry at 44.1 kHz, masking the bug.
    // Exercise the actual loaded model at common host rates and odd block sizes.
    restored.parameters.getParameter("enabled")->setValueNotifyingHost(1);
    restored.parameters.getParameter("gain")->setValueNotifyingHost(50.f / 99.f);
    restored.parameters.getParameter("level")->setValueNotifyingHost(0.75f);
    for (double sr : {44100., 48000., 88200., 96000., 192000., 32000.}) {
        restored.setPlayConfigDetails(1, 2, sr, 128);
        restored.prepareToPlay(sr, 128);
        check(restored.sampleRateOK, "Common host rate was rejected");
        check((sr == 48000) == (restored.getLatencySamples() == 0), "Incorrect conversion latency");
        double wetEnergy = 0, wetDifference = 0, quietEnergy = 0;
        int time = 0;
        for (int n = 0; n < 400; ++n) {
            const int count = n % 3 == 0 ? 1 : (n % 3 == 1 ? 127 : 513);
            block.setSize(2, count);
            for (int s = 0; s < count; ++s)
                block.setSample(0, s, signal(time + s, sr));
            restored.processBlock(block, midi);
            for (int s = 0; s < count; ++s) {
                const float value = block.getSample(0, s);
                check(std::isfinite(value) && std::abs(value) < 4, "Invalid converted output");
                check(value == block.getSample(1, s), "Converted stereo copy mismatch");
                if (n > 300) {
                    wetEnergy += value * value;
                    wetDifference += std::abs(value - signal(time + s - restored.getLatencySamples(), sr));
                }
            }
            time += count;
        }
        check(wetEnergy > 0.01 && wetDifference > 1, "Converted model is silent or passing dry");
        restored.parameters.getParameter("level")->setValueNotifyingHost(0);
        for (int n = 0; n < 100; ++n) {
            block.setSize(2, 127);
            for (int s = 0; s < 127; ++s)
                block.setSample(0, s, signal(time + s, sr));
            restored.processBlock(block, midi);
            if (n > 70)
                for (int s = 0; s < 127; ++s)
                    quietEnergy += block.getSample(0, s) * block.getSample(0, s);
            time += 127;
        }
        check(quietEnergy / (29 * 127) < wetEnergy / 21000 * 0.01, "Level does not affect converted model");
        restored.parameters.getParameter("enabled")->setValueNotifyingHost(0);
        for (int n = 0; n < 100; ++n) {
            for (int s = 0; s < 127; ++s)
                block.setSample(0, s, signal(time + s, sr));
            restored.processBlock(block, midi);
            if (n > 70)
                for (int s = 0; s < 127; ++s)
                    check(std::abs(block.getSample(0, s) -
                                   signal(time + s - restored.getLatencySamples(), sr)) < 1.e-7f,
                          "Converted bypass is not delayed dry");
            time += 127;
        }
        restored.parameters.getParameter("enabled")->setValueNotifyingHost(1);
        restored.parameters.getParameter("level")->setValueNotifyingHost(0.75f);
        std::cout << "PASS: " << sr
                  << " Hz model effect, Level, variable blocks, stereo copy, delayed dry bypass; latency="
                  << restored.getLatencySamples() << '\n';
    }
    restored.prepareToPlay(22050, 128);
    block.setSize(2, 128);
    for (int s = 0; s < 128; ++s)
        block.setSample(0, s, 0.0625f);
    restored.processBlock(block, midi);
    check(!restored.sampleRateOK && block.getSample(0, 127) == 0.0625f,
          "Unsupported sample-rate fallback failed");
    check(restored.status().contains("Unsupported sample rate"), "Unsupported rate is hidden in status");
    if (argc > 2) {
        plugin.parameters.getParameter("gain")->setValueNotifyingHost(50.f / 99.f);
        plugin.parameters.getParameter("level")->setValueNotifyingHost(0.75f);
        plugin.parameters.getParameter("enabled")->setValueNotifyingHost(1);
        std::unique_ptr<juce::AudioProcessorEditor> editor(plugin.createEditor());
        auto preview = editor->createComponentSnapshot(editor->getLocalBounds());
        juce::File file{juce::String(argv[2])};
        file.getParentDirectory().createDirectory();
        auto stream = file.createOutputStream();
        check(stream != nullptr, "Cannot write preview");
        check(stream->setPosition(0), "Cannot rewind preview");
        check(stream->truncate().wasOk(), "Cannot truncate preview");
        juce::PNGImageFormat png;
        check(png.writeImageToStream(preview, *stream), "Cannot encode preview");
    }
    std::cout << "PASS: asynchronous loading, audible model processing, mono-to-stereo, dry bypass, "
                 "parameter/path restore, offline-load wait, sample-rate conversion\n";
    return 0;
} catch (const std::exception &e) {
    std::cerr << "FAIL: " << e.what() << '\n';
    return 1;
}
