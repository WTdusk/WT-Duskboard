#pragma once
#include <NAM/small_matrix.h>
static void hostPerformanceTests(const juce::File &root, const juce::File &file) {
    juce::ScopedNoDenormals noDenormals;
    const auto packs = baselineNamPacks(
        pedal::discoverPacks(std::filesystem::path(root.getFullPathName().toWideCharPointer())));
    juce::var report(new juce::DynamicObject());
    report.getDynamicObject()->setProperty("cpu", juce::SystemStats::getCpuModel());
#if defined(_MSC_VER) && defined(_M_X64)
    report.getDynamicObject()->setProperty("selectedKernel",
                                           *nam::small_matrix::avx2CapabilityAddress() ? "AVX2" : "SSE2");
#endif
    report.getDynamicObject()->setProperty(
        "method", "Same executable; eight pedals; paired alternating callbacks; loading excluded; 0.65 "
                  "baseline vs 0.66 4x4 SSE2 (8x8 unchanged); exact output equality");
    juce::Array<juce::var> rows;
    juce::MidiBuffer midi;
    for (bool lite : {true, false})
        for (double rate : {32000., 44100., 48000., 88200., 96000., 192000.}) {
            PedalProcessor fixture;
            fixture.setLibrary(root);
            fixture.setPlayConfigDetails(2, 2, rate, 513);
            fixture.prepareToPlay(rate, 513);
            fixture.setNonRealtime(true);
            for (size_t i = 0; i < 8; ++i) {
                const auto &pack = packs[i % packs.size()];
                check(fixture.addPedalNode(juce::File(juce::String(pack.folder.wstring().c_str())),
                                           lite, false, -1, pack.id).isNotEmpty(),
                      "Host comparison could not add NAM fixture");
            }
            juce::AudioBuffer<float> warm(2, 513);
            warm.clear();
            fixture.processBlock(warm, midi);
            for (const auto &n : fixture.chainSnapshot())
                check(!n.loading && !n.failed, "Host comparison model load failed");
            fixture.openRouting();
            auto graph = fixture.routingSnapshot();
            graph.legacySwitch = false;
            juce::String error;
            check(fixture.commitRouting(graph, error, true), "Host comparison graph failed");
            juce::MemoryBlock state;
            fixture.getStateInformation(state);
            PedalProcessor reference, candidate;
            for (auto *p : {&reference, &candidate}) {
                p->setPlayConfigDetails(2, 2, rate, 513);
                p->prepareToPlay(rate, 513);
                p->setNonRealtime(true);
                p->setStateInformation(state.getData(), int(state.getSize()));
                warm.clear();
                p->processBlock(warm, midi);
                p->setNonRealtime(false);
            }
            for (int size : {32, 128, 513}) {
                juce::AudioBuffer<float> a(2, size), b(2, size);
                double elapsed[2]{};
                double energy = 0;
                for (int block = -16; block < 64; ++block) {
                    for (int i = 0; i < size; ++i) {
                        float v = signal((block + 16) * size + i, rate);
                        a.setSample(0, i, v);
                        b.setSample(0, i, v);
                        a.setSample(1, i, -v * .5f);
                        b.setSample(1, i, -v * .5f);
                    }
                    for (int slot = 0; slot < 8; ++slot)
                        for (auto *p : {&reference, &candidate}) {
                            setParameter(*p, PedalProcessor::paramIDForSlot(slot, "gain").toRawUTF8(),
                                         float((block + 17 + slot) % 100));
                            setParameter(*p, PedalProcessor::paramIDForSlot(slot, "enabled").toRawUTF8(),
                                         block % 23 == 0 ? 0.f : 1.f);
                        }
                    auto run = [&](bool optimized) {
                        nam::small_matrix::enabled4 = optimized;
                        trackedAudioAllocations = 0;
                        trackAudioAllocations = true;
                        auto start = juce::Time::getHighResolutionTicks();
                        (optimized ? candidate : reference).processBlock(optimized ? b : a, midi);
                        auto end = juce::Time::getHighResolutionTicks();
                        trackAudioAllocations = false;
                        check(trackedAudioAllocations == 0, "Host comparison audio allocation");
                        if (block >= 0)
                            elapsed[optimized ? 1 : 0] +=
                                juce::Time::highResolutionTicksToSeconds(end - start) * 1000;
                    };
                    if (block % 2) {
                        run(true);
                        run(false);
                    } else {
                        run(false);
                        run(true);
                    }
                    for (int c = 0; c < 2; ++c)
                        for (int i = 0; i < size; ++i) {
                            check(std::isfinite(b.getSample(c, i)) && a.getSample(c, i) == b.getSample(c, i),
                                  "Host output differs from 0.65 reference");
                            energy += std::abs(b.getSample(c, i));
                        }
                }
                check(energy > .01, "Host comparison output silent");
                juce::var row(new juce::DynamicObject());
                auto *r = row.getDynamicObject();
                r->setProperty("quality", lite ? "Lite" : "Full");
                r->setProperty("rate", rate);
                r->setProperty("buffer", size);
                r->setProperty("referenceMs", elapsed[0] / 64);
                r->setProperty("optimizedMs", elapsed[1] / 64);
                r->setProperty("reductionPercent", 100 * (1 - elapsed[1] / elapsed[0]));
                r->setProperty("exactSamples", true);
                r->setProperty("cppAllocations", 0);
                rows.add(row);
                std::cout << "PASS paired host " << (lite ? "Lite " : "Full ") << rate << " / " << size
                          << ": exact samples; reduction=" << 100 * (1 - elapsed[1] / elapsed[0]) << "%"
                          << std::endl;
            }
        }
    nam::small_matrix::enabled4 = true;
    report.getDynamicObject()->setProperty("cases", rows);
    check(file.getParentDirectory().createDirectory().wasOk() &&
              file.replaceWithText(juce::JSON::toString(report)),
          "Cannot save host comparison");
}
