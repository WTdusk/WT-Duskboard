#pragma once
#include <numeric>
#include "NativePedal.h"
static void stressTests(const juce::File &root, const juce::File &report, bool quick) {
    juce::var results(new juce::DynamicObject());
    results.getDynamicObject()->setProperty("scope",
                                            "Local processor benchmark; not a DAW hardware guarantee");
    results.getDynamicObject()->setProperty("cpu", juce::SystemStats::getCpuModel());
    results.getDynamicObject()->setProperty("logicalCores", juce::SystemStats::getNumCpus());
    juce::Array<juce::var> rows;
    const auto packs = baselineNamPacks(
        pedal::discoverPacks(std::filesystem::path(root.getFullPathName().toWideCharPointer())));
    juce::MidiBuffer midi;
    juce::Array<juce::var> bypassRows;
    for (const auto &pack : packs) {
        if (!pack.hasNativeModule())
            continue;
        pedal::NativePedal unit(pack, 128);
        auto referencePack = pack;
        referencePack.id = "unsuspended-reference";
        pedal::NativePedal reference(referencePack, 128);
        std::array<float, 128> l{}, r{}, a{}, b{}, x{}, y{};
        std::array<float, PEDAL_NATIVE_MAX_CONTROLS> controls{};
        controls.fill(.5f);
        double raw = 0, optimized = 0;
        for (int block = 0; block < 100; ++block) {
            const bool on = block < 4 || block >= 90;
            controls[0] = block / 100.f;
            for (int i = 0; i < 128; ++i) {
                l[i] = signal(block * 128 + i, 48000);
                r[i] = -.35f * l[i];
            }
            auto t = juce::Time::getHighResolutionTicks();
            reference.process(l.data(), r.data(), x.data(), y.data(), 128, controls, on);
            auto u = juce::Time::getHighResolutionTicks();
            unit.process(l.data(), r.data(), a.data(), b.data(), 128, controls, on);
            auto v = juce::Time::getHighResolutionTicks();
            if (block < 90)
                check(a == x && b == y, "Active or bypass audio differs from reference");
            if (block >= 26 && block < 90) {
                raw += juce::Time::highResolutionTicksToSeconds(u - t);
                optimized += juce::Time::highResolutionTicksToSeconds(v - u);
            }
            if (block >= 90)
                for (int i = 0; i < 128; ++i)
                    check(std::isfinite(a[i]) && std::isfinite(b[i]) && std::abs(a[i]) < 8 && std::abs(b[i]) < 8,
                          "Invalid output on re-enable");
        }
        check(a != l || b != r, "Pedal remained bypassed");
        juce::var stats(new juce::DynamicObject());
        stats.getDynamicObject()->setProperty("id", juce::String(pack.id));
        stats.getDynamicObject()->setProperty("referenceUs", raw * 1e6 / 64);
        stats.getDynamicObject()->setProperty("bypassUs", optimized * 1e6 / 64);
        pedal::NativePedal idle(pack, 128), continuous(referencePack, 128);
        l.fill(0); r.fill(0);
        double idleTime = 0, continuousTime = 0;
        for (int block = 0; block < 205; ++block) {
            if (block == 192)
                r[0] = .05f;
            if (block == 193)
                r[0] = 0.f;
            if (block == 201)
                controls[0] = .25f;
            auto start = juce::Time::getHighResolutionTicks();
            continuous.process(l.data(), r.data(), x.data(), y.data(), 128, controls, true);
            auto mid = juce::Time::getHighResolutionTicks();
            idle.process(l.data(), r.data(), a.data(), b.data(), 128, controls, true);
            auto end = juce::Time::getHighResolutionTicks();
            if (block >= 128 && block < 192) {
                continuousTime += juce::Time::highResolutionTicksToSeconds(mid - start);
                idleTime += juce::Time::highResolutionTicksToSeconds(end - mid);
            }
            for (int i = 0; i < 128; ++i)
                check(std::abs(a[i] - x[i]) < 1.e-6f && std::abs(b[i] - y[i]) < 1.e-6f,
                      "Idle or right-only wake mismatch");
        }
        stats.getDynamicObject()->setProperty("continuousSilenceUs", continuousTime * 1e6 / 64);
        stats.getDynamicObject()->setProperty("idleUs", idleTime * 1e6 / 64);
        bypassRows.add(stats);
    }
    results.getDynamicObject()->setProperty("bypass48k128", bypassRows);
    const std::vector<double> rates =
        quick ? std::vector<double>{44100, 96000} : std::vector<double>{44100, 48000, 96000};
    for (bool lite : {true, false}) {
        for (double rate : rates) {
            for (int size : {32, 128, 513}) {
                PedalProcessor p;
                p.setLibrary(root);
                p.setPlayConfigDetails(2, 2, rate, size);
                p.prepareToPlay(rate, size);
                p.setNonRealtime(true);
                for (size_t i = 0; i < 8; ++i) {
                    const auto &pack = packs[i % packs.size()];
                    check(p.addPedalNode(juce::File(juce::String(pack.folder.wstring().c_str())), lite,
                                         false, -1, pack.id).isNotEmpty(),
                          "Eight-pedal fixture failed");
                }
                juce::AudioBuffer<float> b(2, size);
                b.clear();
                p.processBlock(b, midi);
                check(p.chainSnapshot().size() == 8, "Eight slots unavailable");
                for (const auto &node : p.chainSnapshot())
                    check(!node.loading && !node.failed, "Stress model did not load");
                p.openRouting();
                b.clear();
                p.processBlock(b, midi);
                p.setNonRealtime(false);
                std::vector<double> elapsed;
                const int iterations = quick ? 32 : 120;
                int allocations = 0;
                for (int block = -16; block < iterations; ++block) {
                    for (int i = 0; i < size; ++i) {
                        b.setSample(0, i, signal(i + (block + 16) * size, rate));
                        b.setSample(1, i, -.02f);
                    }
                    for (int slot = 0; slot < 8; ++slot)
                        setParameter(p, PedalProcessor::paramIDForSlot(slot, "gain").toRawUTF8(),
                                     float((block + 17 + slot) % 100));
                    trackedAudioAllocations = 0;
                    trackAudioAllocations = true;
                    const auto start = juce::Time::getHighResolutionTicks();
                    p.processBlock(b, midi);
                    const auto end = juce::Time::getHighResolutionTicks();
                    trackAudioAllocations = false;
                    allocations += trackedAudioAllocations;
                    if (block >= 0)
                        elapsed.push_back(juce::Time::highResolutionTicksToSeconds(end - start) * 1000);
                    for (int c = 0; c < 2; ++c)
                        for (int i = 0; i < size; ++i)
                            check(std::isfinite(b.getSample(c, i)) && std::abs(b.getSample(c, i)) <= 4.001f,
                                  "Stress nonfinite/unbounded audio");
                }
                check(allocations == 0, "Real-time processor allocated C++ memory");
                std::sort(elapsed.begin(), elapsed.end());
                const double average = std::accumulate(elapsed.begin(), elapsed.end(), 0.) / elapsed.size();
                juce::var row(new juce::DynamicObject());
                auto *r = row.getDynamicObject();
                r->setProperty("quality", lite ? "Lite" : "Full");
                r->setProperty("rate", rate);
                r->setProperty("buffer", size);
                r->setProperty("pedals", 8);
                r->setProperty("meanMs", average);
                r->setProperty("p95Ms", elapsed[size_t(elapsed.size() * .95)]);
                r->setProperty("maxMs", elapsed.back());
                r->setProperty("meanBudgetPercent", average / (1000 * size / rate) * 100);
                const double budget = 1000.0 * size / rate;
                const int misses = int(elapsed.end() - std::upper_bound(elapsed.begin(), elapsed.end(), budget));
                r->setProperty("deadlineMs", budget);
                r->setProperty("missedBlocks", misses);
                r->setProperty("measuredBlocks", iterations);
                r->setProperty("withinDeadline", misses == 0);
                r->setProperty("cppAllocations", allocations);
                rows.add(row);
                std::cout << "Stress misses=" << misses << "/" << iterations << " " << (lite ? "Lite " : "Full ") << rate << " Hz / " << size
                          << ": eight models, automation, mean=" << average << "ms, C++ allocations=0"
                          << std::endl;
            }
        }
    }
    // Four independent plugin instances process concurrently with separate models and state.
    std::vector<std::unique_ptr<PedalProcessor>> instances;
    for (int i = 0; i < 4; ++i) {
        auto p = std::make_unique<PedalProcessor>();
        p->setLibrary(root);
        p->setPlayConfigDetails(2, 2, 48000, 32);
        p->prepareToPlay(48000, 32);
        p->setNonRealtime(true);
        for (int j = 0; j < 2; ++j)
            p->addPedalNode(juce::File(juce::String(packs[size_t(i)].folder.wstring().c_str())), true, false,
                            -1, packs[size_t(i)].id);
        juce::AudioBuffer<float> b(2, 32);
        b.clear();
        p->processBlock(b, midi);
        p->setNonRealtime(false);
        instances.push_back(std::move(p));
    }
    std::atomic<bool> finite{true};
    std::vector<std::thread> workers;
    for (auto &p : instances)
        workers.emplace_back([&, processor = p.get()] {
            juce::AudioBuffer<float> b(2, 32);
            juce::MidiBuffer localMidi;
            for (int n = 0; n < 400; ++n) {
                for (int i = 0; i < 32; ++i)
                    b.setSample(0, i, .03f);
                b.clear(1, 0, 32);
                processor->processBlock(b, localMidi);
                for (int c = 0; c < 2; ++c)
                    for (int i = 0; i < 32; ++i)
                        if (!std::isfinite(b.getSample(c, i)))
                            finite = false;
            }
        });
    for (auto &worker : workers)
        worker.join();
    check(finite, "Concurrent instances produced invalid audio");
    auto &live = *instances.front();
    live.openRouting();
    std::atomic<bool> run{true};
    std::atomic<int> blocks{0}, audioAllocations{0};
    std::thread playback([&] {
        juce::AudioBuffer<float> b(2, 32);
        juce::MidiBuffer events;
        while (run) {
            for (int i = 0; i < 32; ++i) {
                b.setSample(0, i, .01f);
                b.setSample(1, i, .02f);
            }
            trackedAudioAllocations = 0;
            trackAudioAllocations = true;
            live.processBlock(b, events);
            trackAudioAllocations = false;
            audioAllocations += trackedAudioAllocations;
            for (int c = 0; c < 2; ++c)
                for (int i = 0; i < 32; ++i)
                    if (!std::isfinite(b.getSample(c, i)))
                        finite = false;
            ++blocks;
        }
    });
    bool editsOK = true;
    juce::String editError;
    for (int i = 0; i < 100; ++i) {
        auto graph = live.routingSnapshot();
        graph.nodes.front().x += 1;
        editsOK = live.commitRouting(graph, editError, false) && editsOK;
        if (i % 3 == 0) {
            editsOK = live.undo() && editsOK;
            editsOK = live.redo() && editsOK;
        }
        if (i % 10 == 0) {
            live.clearWorkspace(true);
            editsOK = live.undo() && editsOK;
        }
    }
    run = false;
    playback.join();
    check(editsOK && finite && audioAllocations == 0 && blocks > 0,
          "Concurrent routing edits/undo/clear allocated or damaged playback");
    results.getDynamicObject()->setProperty("concurrentEditBlocks", blocks.load());
    results.getDynamicObject()->setProperty("concurrentEditCppAllocations", audioAllocations.load());
    // Two fresh state restores must produce identical online and offline rendering.
    juce::MemoryBlock state;
    live.getStateInformation(state);
    PedalProcessor online, offline;
    for (auto *p : {&online, &offline}) {
        p->setPlayConfigDetails(2, 2, 44100, 513);
        p->prepareToPlay(44100, 513);
        p->setNonRealtime(true);
        p->setStateInformation(state.getData(), int(state.getSize()));
        juce::AudioBuffer<float> b(2, 513);
        b.clear();
        p->processBlock(b, midi);
    }
    online.setNonRealtime(false);
    juce::AudioBuffer<float> a(2, 513), b(2, 513);
    double energy = 0;
    for (int block = 0; block < 80; ++block) {
        const int size = block % 3 == 0 ? 1 : block % 3 == 1 ? 127 : 513;
        a.setSize(2, size, false, false, true);
        b.setSize(2, size, false, false, true);
        for (int i = 0; i < size; ++i) {
            const float v = signal(block * 513 + i, 44100);
            a.setSample(0, i, v);
            a.setSample(1, i, -v * .5f);
            b.setSample(0, i, v);
            b.setSample(1, i, -v * .5f);
        }
        online.processBlock(a, midi);
        offline.processBlock(b, midi);
        for (int c = 0; c < 2; ++c)
            for (int i = 0; i < size; ++i) {
                check(std::abs(a.getSample(c, i) - b.getSample(c, i)) < 1.e-7f,
                      "Online/offline render mismatch");
                energy += std::abs(a.getSample(c, i));
            }
    }
    check(energy > 0.01, "Offline render became silent");
    results.getDynamicObject()->setProperty("onlineOfflineMatch", true);
    results.getDynamicObject()->setProperty("concurrentInstances", 4);
    results.getDynamicObject()->setProperty("cases", rows);
    check(report.getParentDirectory().createDirectory().wasOk() &&
              report.replaceWithText(juce::JSON::toString(results)),
          "Cannot save performance report");
    std::cout << "PASS stress: four concurrent instances, eight models total, 32-sample buffers, concurrent "
                 "edits and offline parity; report saved"
              << std::endl;
}
