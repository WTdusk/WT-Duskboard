#pragma once

static void editorProfileTests(const juce::File &root, const juce::File &file) {
    auto median = [](std::vector<double> values) {
        std::sort(values.begin(), values.end());
        return values[values.size() / 2];
    };
    juce::var report(new juce::DynamicObject());
    report.getDynamicObject()->setProperty(
        "method", "Eight Lite pedals; warm synchronous software snapshots and canvas refresh/drop-hit "
                  "probes; five library scans; single editor; no audio deadline; diagnostic timings only");
    PedalProcessor p;
    p.setLibrary(root);
    std::vector<double> scans;
    std::vector<pedal::PackInfo> packs;
    for (int trial = 0; trial < 5; ++trial) {
        const auto start = juce::Time::getMillisecondCounterHiRes();
        packs = p.library();
        scans.push_back(juce::Time::getMillisecondCounterHiRes() - start);
    }
    const auto baseline = baselineNamPacks(packs);
    report.getDynamicObject()->setProperty("libraryScanMedianMs", median(scans));
    p.setPlayConfigDetails(2, 2, 48000, 128);
    p.prepareToPlay(48000, 128);
    p.setNonRealtime(true);
    juce::AudioBuffer<float> audio(2, 128);
    juce::MidiBuffer midi;
    const auto loadStart = juce::Time::getMillisecondCounterHiRes();
    for (size_t i = 0; i < 8; ++i) {
        const auto &pack = baseline[i % baseline.size()];
        p.addPedalNode(juce::File(juce::String(pack.folder.wstring().c_str())), true, false, -1, pack.id);
    }
    audio.clear();
    p.processBlock(audio, midi);
    for (const auto &n : p.chainSnapshot())
        check(!n.loading && !n.failed, "Editor profile model load failed");
    report.getDynamicObject()->setProperty("eightPedalLoadAndSettleMs",
                                           juce::Time::getMillisecondCounterHiRes() - loadStart);
    const auto openStart = juce::Time::getMillisecondCounterHiRes();
    PedalEditor editor(p);
    editor.setSize(1280, 900);
    report.getDynamicObject()->setProperty("editorConstructionMs",
                                           juce::Time::getMillisecondCounterHiRes() - openStart);
    auto *panel = dynamic_cast<RoutingCanvas *>(findComponent(editor, "free-routing"));
    check(panel, "Editor profile canvas missing");
    juce::Array<juce::var> rows;
    for (bool routing : {false, true}) {
        if (routing) {
            auto *button = dynamic_cast<juce::TextButton *>(findComponent(editor, "routing-toggle"));
            check(button && button->onClick, "Editor profile routing button missing");
            button->onClick();
            panel->fit();
        }
        std::vector<double> frames, refreshes, probes;
        for (int trial = -2; trial < 20; ++trial) {
            const auto start = juce::Time::getMillisecondCounterHiRes();
            const auto snapshot = editor.createComponentSnapshot(editor.getLocalBounds());
            const auto elapsed = juce::Time::getMillisecondCounterHiRes() - start;
            check(snapshot.isValid(), "Editor profile snapshot failed");
            if (trial >= 0)
                frames.push_back(elapsed);
        }
        if (routing)
            for (int trial = 0; trial < 100; ++trial) {
                const auto start = juce::Time::getMillisecondCounterHiRes();
                panel->refresh();
                refreshes.push_back(juce::Time::getMillisecondCounterHiRes() - start);
                const auto hitStart = juce::Time::getMillisecondCounterHiRes();
                panel->previewDrop({20 + (trial * 37) % 900, 90 + (trial * 23) % 500});
                panel->clearDrop();
                probes.push_back(juce::Time::getMillisecondCounterHiRes() - hitStart);
            }
        juce::var row(new juce::DynamicObject());
        row.getDynamicObject()->setProperty("view", routing ? "Routing" : "Pedalboard");
        row.getDynamicObject()->setProperty("snapshotMedianMs", median(frames));
        std::sort(frames.begin(), frames.end());
        row.getDynamicObject()->setProperty("snapshotP95Ms", frames[18]);
        if (routing) {
            row.getDynamicObject()->setProperty("refreshMedianMs", median(refreshes));
            row.getDynamicObject()->setProperty("dropHitMedianMs", median(probes));
        }
        rows.add(row);
    }
    report.getDynamicObject()->setProperty("views", rows);
    report.getDynamicObject()->setProperty("passed", true);
    check(file.getParentDirectory().createDirectory().wasOk() &&
              file.replaceWithText(juce::JSON::toString(report)),
          "Cannot save editor profile");
    std::cout
        << "PASS editor profile: library scan, eight-pedal load, board/canvas snapshots, refresh and drop hit"
        << std::endl;
}
