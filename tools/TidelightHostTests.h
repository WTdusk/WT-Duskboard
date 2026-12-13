#pragma once

#include <juce_audio_formats/juce_audio_formats.h>

static int tidelightHostTests(const juce::File &pack, const juce::File &previews, const juce::File &di,
                             const juce::File &statePath) {
    constexpr int block = 128;
    constexpr int rate = 48000;
    juce::AudioBuffer<float> performance;
    if (di != juce::File{}) {
        juce::WavAudioFormat format;
        std::unique_ptr<juce::AudioFormatReader> reader(format.createReaderFor(di.createInputStream().release(), true));
        check(reader && reader->sampleRate == rate && reader->lengthInSamples >= rate &&
              (reader->numChannels == 1 || reader->numChannels == 2), "Expected a 48 kHz guitar DI WAV");
        performance.setSize(int(reader->numChannels), rate);
        check(reader->read(&performance, 0, rate, 0, true, reader->numChannels == 2), "Guitar DI read failed");
    }
    std::array<float, block> left{}, right{}, outputL{}, outputR{};
    for (int initialMode : {0, 1, 2}) {
        pedal::PedalUnit unit;
        unit.load(std::filesystem::path(pack.getFullPathName().toWideCharPointer()), true);
        pedal::SlotParameterValues params;
        params.gain = 99.f * (325.f / 950.f);
        params.aux1 = 34.f;
        params.aux2 = 20.f;
        params.mix = 28.f;
        params.mode = initialMode;

        double stereo = 0, wetTrail = 0;
        for (int offset = 0; offset < rate * 3; offset += block) {
            for (int i = 0; i < block; ++i) {
                const int pos = offset + i;
                left[i] = pos < rate ? signal(pos, rate) : 0.f;
                right[i] = pos < rate ? .7f * signal(pos + 17, rate) : 0.f;
                if (pos < rate && performance.getNumSamples() > 0) {
                    left[i] = performance.getSample(0, pos);
                    right[i] = performance.getSample(performance.getNumChannels() - 1, pos);
                }
            }
            if (offset >= rate / 2 && offset < rate) {
                const float requested = 375.f - 95.f * float(offset - rate / 2) / (rate / 2);
                params.gain = 99.f * ((requested - 50.f) / 950.f);
            }
            if (offset >= rate)
                params.enabled = false;
            if (offset >= rate * 5 / 4)
                params.mode = (initialMode + 1) % 3;

            trackedAudioAllocations = 0;
            trackAudioAllocations = true;
            unit.processStereo48k(left.data(), right.data(), outputL.data(), outputR.data(), block, params);
            trackAudioAllocations = false;
            check(trackedAudioAllocations == 0, "Tidelight audio callback allocated");
            for (int i = 0; i < block; ++i) {
                check(std::isfinite(outputL[i]) && std::isfinite(outputR[i]), "Nonfinite Tidelight audio");
                if (offset >= 125 * block) {
                    stereo += std::abs(outputL[i] - outputR[i]);
                    if (offset >= 400 * block && offset < 460 * block)
                        wetTrail += std::abs(outputL[i]) + std::abs(outputR[i]);
                }
            }
        }
        std::cout << "Tidelight module mode " << initialMode << ", stereo difference " << stereo
                  << ", bypass trail " << wetTrail << std::endl;
        check(stereo > .01 && wetTrail > .01, "Tidelight lost stereo or bypass trails");
    }

    PedalProcessor host;
    host.setLibrary(pack.getParentDirectory());
    host.setPlayConfigDetails(2, 2, rate, block);
    host.prepareToPlay(rate, block);
    host.setNonRealtime(true);
    const auto added = host.addPedalNode(pack, true, false, -1, "wtdusk-tidelight-delay");
    check(added.isNotEmpty(), "Could not add Tidelight to the board");
    juce::MidiBuffer midi;
    juce::AudioBuffer<float> audio(2, block);
    auto settle = [&](PedalProcessor &p) {
        for (int i = 0; i < 24; ++i) {
            audio.clear();
            p.processBlock(audio, midi);
        }
    };
    settle(host);
    check(host.loadedInfo().hasNativeModule() && host.getTailLengthSeconds() >= 12.0,
          "Native pack load or tail reporting failed");
    const auto node = host.chainSnapshot().front();
    const auto defaults = host.readSlotParameters(node.slotIndex);
    check(std::abs(defaults.gain / 99.f * 950.f + 50.f - 375.f) < .06f &&
          std::abs(defaults.aux1 - 34.f) < .01f && std::abs(defaults.aux2 - 20.f) < .01f &&
          std::abs(defaults.mix - 28.f) < .01f,
          "Standalone Pedal defaults were not restored");
    auto set = [&](const char *role, float value) {
        setParameter(host, PedalProcessor::paramIDForSlot(node.slotIndex, role).toRawUTF8(), value);
    };
    {
        PedalEditor editor(host);
        editor.setVisible(true);
        auto *card = findComponent(editor, "pedal-" + node.instanceID);
        auto *lever = card ? dynamic_cast<juce::ComboBox *>(findComponent(*card, "hardware-mode")) : nullptr;
        check(lever && lever->getProperties()["physicalSwitchStyle"].toString() == "toggle3" &&
                  lever->getNumItems() == 3, "Tidelight mode is not a three-position lever");

        auto event = [&](juce::Point<int> local, int modifiers) {
            const auto position = editor.getLocalPoint(lever, local).toFloat();
            check(editor.getComponentAt(position.toInt()) == lever, "Lever position misses its hit target");
            const auto now = juce::Time::getCurrentTime();
            return juce::MouseEvent(juce::Desktop::getInstance().getMainMouseSource(), position,
                                    juce::ModifierKeys(modifiers), 1, 0, 0, 0, 0, &editor, lever,
                                    now, position, now, 1, false).getEventRelativeTo(lever);
        };
        auto choose = [&](int index) {
            const auto point = juce::Point<int>{lever->getWidth() * 3 / 4, lever->getHeight() * (2 * index + 1) / 6};
            lever->mouseDown(event(point, juce::ModifierKeys::leftButtonModifier));
            check(host.readSlotParameters(node.slotIndex).mode == index && lever->getSelectedItemIndex() == index,
                  "Direct lever choice did not update its automation slot");
        };
        for (int index : {2, 1, 0})
            choose(index);

        const juce::MouseWheelDetails next{0, -.25f, false, false, false};
        auto centre = lever->getLocalBounds().getCentre();
        lever->mouseWheelMove(event(centre, 0), next);
        const auto until = std::chrono::steady_clock::now() + std::chrono::milliseconds(100);
        while (host.readSlotParameters(node.slotIndex).mode != 1 && std::chrono::steady_clock::now() < until) {
#if JUCE_WINDOWS
            MSG message{};
            while (PeekMessage(&message, nullptr, 0, 0, PM_REMOVE)) {
                TranslateMessage(&message);
                DispatchMessage(&message);
            }
#endif
            juce::Thread::sleep(1);
        }
        check(host.readSlotParameters(node.slotIndex).mode == 1, "Normal wheel did not move the lever");

        const auto oldZoom = static_cast<float>(editor.getProperties()["boardZoom"]);
        lever->mouseWheelMove(event(centre, juce::ModifierKeys::ctrlModifier), next);
        check(static_cast<float>(editor.getProperties()["boardZoom"]) < oldZoom &&
                  host.readSlotParameters(node.slotIndex).mode == 1, "Ctrl+wheel changed the lever instead of zooming");
        for (int index : {0, 1, 2})
            choose(index);
        set("mode", 0);
        check(lever->getSelectedItemIndex() == 0, "Host automation did not reposition the lever");
    }
    set("mode", 2);
    set("gain", 0.f);
    set("mix", 100.f);
    host.openRouting();
    for (bool board : {true, false}) {
        host.setBoardMode(board);
        settle(host);
        audio.clear();
        audio.setSample(1, 0, .3f);
        host.processBlock(audio, midi);
        set("enabled", 0.f);
        double energy = 0;
        for (int i = 0; i < 60; ++i) {
            audio.clear();
            trackedAudioAllocations = 0;
            trackAudioAllocations = true;
            host.processBlock(audio, midi);
            trackAudioAllocations = false;
            check(trackedAudioAllocations == 0, "Tidelight routed callback allocated");
            if (i >= 17 && i < 35)
                energy += audio.getMagnitude(1, 0, block);
        }
        check(energy > .04, "Right input or bypass trail lost through routed host");
        set("enabled", 1.f);
        settle(host);
        savePreview(host, previews.getChildFile(board ? "Tidelight-board.png" : "Tidelight-canvas.png"));
    }

    juce::MemoryBlock state;
    host.getStateInformation(state);
    if (statePath != juce::File{})
        check(statePath.replaceWithData(state.getData(), state.getSize()), "Cannot save VST3 test state");
    PedalProcessor restored;
    restored.setPlayConfigDetails(2, 2, rate, block);
    restored.prepareToPlay(rate, block);
    restored.setNonRealtime(true);
    restored.setStateInformation(state.getData(), int(state.getSize()));
    settle(restored);
    const auto nodes = restored.chainSnapshot();
    check(nodes.size() == 1 && nodes.front().instanceID == node.instanceID &&
          nodes.front().slotIndex == node.slotIndex && restored.loadedInfo().hasNativeModule() &&
          restored.readSlotParameters(node.slotIndex).mode == 2,
          "Tidelight restore lost engine, state or automation identity");

    const auto settings = juce::File(juce::SystemStats::getEnvironmentVariable("PEDAL_LAB_SETTINGS_DIR", {}));
    const auto relocatedLibrary = settings.getChildFile("relocated-library");
    const auto relocatedPack = relocatedLibrary.getChildFile("wtdusk-tidelight-delay");
    check(relocatedPack.createDirectory().wasOk() &&
              pack.getChildFile("pack.json").copyFileTo(relocatedPack.getChildFile("pack.json")) &&
              pack.getChildFile("LICENSE").copyFileTo(relocatedPack.getChildFile("LICENSE")) &&
              pack.getChildFile("runtime").copyDirectoryTo(relocatedPack.getChildFile("runtime")) &&
              pack.getChildFile("visual").copyDirectoryTo(relocatedPack.getChildFile("visual")),
          "Cannot create relocated Tidelight fixture");
    const auto imagePath = host.loadedInfo().image;
    if (!imagePath.empty()) {
        const juce::File image(juce::String(imagePath.wstring().c_str()));
        const auto target = relocatedPack.getChildFile(image.getRelativePathFrom(pack));
        check(target.getParentDirectory().createDirectory().wasOk() && image.copyFileTo(target),
              "Cannot copy Tidelight thumbnail into relocated fixture");
    }
    PedalProcessor relocated;
    relocated.setLibrary(relocatedLibrary);
    relocated.setPlayConfigDetails(2, 2, rate, block);
    relocated.prepareToPlay(rate, block);
    relocated.setNonRealtime(true);
    relocated.setStateInformation(state.getData(), int(state.getSize()));
    settle(relocated);
    check(relocated.loadedInfo().folder == std::filesystem::path(relocatedPack.getFullPathName().toWideCharPointer()) &&
              relocated.getTailLengthSeconds() >= 12.0 &&
              relocated.chainSnapshot().front().slotIndex == node.slotIndex,
          "Tidelight restore did not resolve the Pack ID within the selected Library");
    std::cout << "PASS native runtime Pack, stereo board and canvas, trails, state, slot and Library relocation\n";
    return 0;
}
