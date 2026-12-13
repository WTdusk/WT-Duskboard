#include "PluginProcessor.h"

juce::String PedalProcessor::mixerParamID(int slot, int port, const char *role) {
    return "rm" + juce::String(slot + 1) + "_i" + juce::String(port + 1) + "_" + role;
}

pedal::routing::Graph PedalProcessor::legacyRoutingLocked() const {
    using namespace pedal::routing;
    Graph g;
    g.enabled = routingState.enabled;
    g.legacySwitch = true;
    g.boardMode = routingState.boardMode;
    g.nodes.push_back({"input", Kind::Input, -1, 40, 240});
    g.nodes.push_back({"output", Kind::Output, -1, 40, 240});
    std::string tail = "input";
    // Preserve independent input channels when the first pedal accepts stereo.
    // Existing NAM-only boards keep their established input Mono Sum.
    if(nodes.empty() || !nodes.front().activeInfo.isStereo()) {
        g.nodes.push_back({"legacy-mono", Kind::MonoSum, -1, 230, 240});
        g.edges.push_back({"input", "legacy-mono"});
        tail = "legacy-mono";
    }
    float x = 420;
    auto addPedal = [&](const ManagedNode &n, std::string &source, float px, float y) {
        auto id = n.instanceID.toStdString();
        if(const auto *from=g.find(source);from && !mono(*from) && !n.activeInfo.isStereo()) {
            const auto sum="legacy-sum-"+id;
            g.nodes.push_back({sum,Kind::MonoSum,-1,px,y+120});
            g.edges.push_back({source,sum}); source=sum;
        }
        g.nodes.push_back({id, Kind::Pedal, n.slotIndex, px, y});
        g.nodes.back().stereo=n.activeInfo.isStereo();
        g.edges.push_back({source, id});
        source = id;
    };
    int first = -1, last = -1;
    if (isSplitEnabled())
        for (int i = 0; i < int(nodes.size()); ++i)
            if (nodes[i].branch != pedal::BranchAssignment::Serial) {
                if (first < 0)
                    first = i;
                last = i;
            }
    const int pre = first < 0 ? int(nodes.size()) : first;
    for (int i = 0; i < pre; ++i) {
        addPedal(nodes[i], tail, x, 240);
        x += 250;
    }
    if (isSplitEnabled()) {
        const auto split = std::string("legacy-split"), mix = std::string("legacy-mixer");
        g.nodes.push_back({split, Kind::Splitter, -1, x, 240});
        g.edges.push_back({tail, split});
        std::string a = split, b = split;
        float ax = x + 250, bx = ax;
        // Splitter outputs carry the same signal. Explicit Mono Sum preserves mono type at each branch.
        for (int branch = 0; branch < 2; ++branch) {
            std::string id = "legacy-branch-" + std::to_string(branch);
            g.nodes.push_back({id, Kind::MonoSum, -1, x + 250, float(branch ? 390 : 90)});
            g.edges.push_back({split, id, branch, 0});
            (branch ? b : a) = id;
        }
        ax += 250;
        bx += 250;
        if (first >= 0)
            for (int i = first; i <= last; ++i) {
                bool isB = nodes[i].branch == pedal::BranchAssignment::ParallelB;
                addPedal(nodes[i], isB ? b : a, isB ? bx : ax, isB ? 390.f : 90.f);
                (isB ? bx : ax) += 250;
            }
        x = std::max(ax, bx);
        g.nodes.push_back({mix, Kind::Mixer, 0, x, 240, true});
        g.edges.push_back({a, mix, 0, 0});
        g.edges.push_back({b, mix, 0, 1});
        g.edges.push_back({split, mix, 2, 2});
        tail = mix;
        x += 250;
        if (last >= 0 && last + 1 < int(nodes.size())) {
            g.nodes.push_back({"legacy-post-mono", Kind::MonoSum, -1, x, 240});
            g.edges.push_back({tail, "legacy-post-mono"});
            tail = "legacy-post-mono";
            x += 250;
            for (int i = last + 1; i < int(nodes.size()); ++i) {
                addPedal(nodes[i], tail, x, 240);
                x += 250;
            }
        }
    }
    g.nodes[1].x = x;
    g.edges.push_back({tail, "output"});
    if (routingState.enabled && routingState.legacySwitch && routingState.nodes.size() == g.nodes.size() &&
        std::all_of(g.nodes.begin(), g.nodes.end(),
                    [&](const auto &n) { return routingState.find(n.id) != nullptr; }))
        for (auto &n : g.nodes)
            if (const auto *old = routingState.find(n.id)) {
                n.x = old->x;
                n.y = old->y;
                n.label = old->label;
            }
    for (auto &edge : g.edges)
        for (const auto &old : routingState.edges)
            if (edge.from == old.from && edge.to == old.to && edge.out == old.out && edge.in == old.in)
                edge.note = old.note;
    return g;
}

pedal::routing::Graph PedalProcessor::routingSnapshot() const {
    std::lock_guard lock(stateMutex);
    return !routingState.enabled || routingState.legacySwitch ? legacyRoutingLocked() : routingState;
}

void PedalProcessor::openRouting() {
    Edit edit(*this, "Canvas view");
    std::lock_guard lock(stateMutex);
    if (routingState.enabled) {
        if (routingState.boardMode) {
            routingState.boardMode = false;
            publishActiveGraphLocked(++requestVersion);
        }
        return;
    }
    routingState = legacyRoutingLocked();
    routingState.enabled = true;
    for (const auto &n : routingState.nodes)
        if (n.kind == pedal::routing::Kind::Mixer)
            mixerEverUsed[n.slot] = true;
    publishActiveGraphLocked(++requestVersion);
}
void PedalProcessor::setBoardMode(bool board) {
    Edit edit(*this, "Board view");
    std::lock_guard lock(stateMutex);
    if (!routingState.enabled || routingState.boardMode == board)
        return;
    routingState.boardMode = board;
    publishActiveGraphLocked(++requestVersion);
}

void PedalProcessor::syncRoutingPedalsLocked() {
    using namespace pedal::routing;
    if (!routingState.enabled)
        return;
    if (routingState.legacySwitch) {
        routingState = legacyRoutingLocked();
        return;
    }
    auto &g = routingState;
    for (auto it = g.nodes.begin(); it != g.nodes.end();) {
        if (it->kind == Kind::Pedal && std::none_of(nodes.begin(), nodes.end(), [&](const auto &n) {
                return n.instanceID.toStdString() == it->id;
            })) {
            const auto id = it->id;
            std::erase_if(g.edges, [&](const auto &e) { return e.from == id || e.to == id; });
            it = g.nodes.erase(it);
        } else
            ++it;
    }
    for (const auto &n : nodes)
        if (!g.find(n.instanceID.toStdString()))
            g.nodes.push_back(
                {n.instanceID.toStdString(), Kind::Pedal, n.slotIndex, float(60 + n.slotIndex * 250), 600});
    for(auto &node:g.nodes) if(node.kind==Kind::Pedal)
        for(const auto &n:nodes) if(node.id==n.instanceID.toStdString() && !n.activeInfo.id.empty()) node.stereo=n.activeInfo.isStereo();
}

bool PedalProcessor::commitRouting(pedal::routing::Graph g, juce::String &error, bool structure) {
    Edit edit(*this, "Edit routing");
    using namespace pedal::routing;
    try {
        std::lock_guard lock(stateMutex);
        compile(g);
        const auto previousGraph =
            routingState.enabled && routingState.legacySwitch ? legacyRoutingLocked() : routingState;
        if (!structure) {
            const bool sameCables = g.edges.size() == previousGraph.edges.size() &&
                std::equal(g.edges.begin(), g.edges.end(), previousGraph.edges.begin(), [](const auto &a, const auto &b) {
                    return a.from == b.from && a.to == b.to && a.out == b.out && a.in == b.in;
                });
            if (!sameCables || g.nodes.size() != previousGraph.nodes.size())
                throw std::runtime_error("A layout move cannot change audio connections");
            for (const auto &n : g.nodes) {
                const auto *old = previousGraph.find(n.id);
                if (!old || old->kind != n.kind || old->slot != n.slot || old->legacyMixer != n.legacyMixer ||
                    old->outputBus != n.outputBus || old->bypass != n.bypass)
                    throw std::runtime_error("A layout move cannot change node identity");
            }
        }
        int count = 0;
        for (const auto &n : g.nodes) {
            if (n.kind == Kind::Pedal) {
                ++count;
                if (std::none_of(nodes.begin(), nodes.end(), [&](const auto &m) {
                        return m.instanceID.toStdString() == n.id && m.slotIndex == n.slot;
                    }))
                    throw std::runtime_error("Pedal identity or automation slot changed");
            }
            if (n.kind == Kind::Mixer) {
                const auto *previous = previousGraph.find(n.id);
                if (previous && (previous->kind != n.kind || previous->slot != n.slot ||
                                 previous->legacyMixer != n.legacyMixer))
                    throw std::runtime_error("Mixer automation binding cannot be changed");
                if (!previous && mixerEverUsed[n.slot])
                    throw std::runtime_error(
                        "Mixer slot was already used in this project; choose a fresh slot");
            }
        }
        if (count != int(nodes.size()))
            throw std::runtime_error("Use pedal Delete to remove a pedal and its model together");
        g.enabled = true;
        g.legacySwitch = structure ? false : routingState.legacySwitch;
        for (const auto &n : previousGraph.nodes)
            if (n.kind == Kind::Mixer)
                mixerEverUsed[n.slot] = true;
        for (const auto &n : g.nodes)
            if (n.kind == Kind::Mixer)
                mixerEverUsed[n.slot] = true;
        routingState = std::move(g);
        if (structure)
            publishActiveGraphLocked(++requestVersion);
        message = structure ? "Free routing active" : "Routing layout saved";
        error.clear();
        return true;
    } catch (const std::exception &e) {
        error = juce::String(e.what());
        return false;
    }
}

pedal::routing::MixerValues PedalProcessor::readRoutingMixers(const RuntimeGraph &graph) const {
    pedal::routing::MixerValues values{};
    for (int m = 0; m < 8; ++m)
        for (int i = 0; i < 4; ++i) {
            const auto &p = mixerParams[m][i];
            values[m][i] = {p.gain->load(), p.pan->load(), p.invert->load() > .5f, p.mute->load() > .5f};
        }
    if (graph.legacyMixerSlot >= 0) {
        const auto p = readParallelMixerParameters();
        auto &v = values[graph.legacyMixerSlot];
        v[0] = {p.gainADb, p.panA, p.phaseInvertA, p.muteA};
        v[1] = {p.gainBDb, p.panB, p.phaseInvertB, p.muteB};
        v[2] = {0, 0, false, false, std::clamp(p.dryBlend * .01f, 0.f, 1.f)};
    }
    return values;
}

void PedalProcessor::processFreeRouting(juce::AudioBuffer<float> &buffer) {
    const auto start = juce::Time::getHighResolutionTicks();
    const int count = buffer.getNumSamples();
    if (!count)
        return;
    auto &graph = *currentGraph;
    const auto mix = readRoutingMixers(graph);
    const auto hostContext = readHostTransport();
    std::array<pedal::SlotParameterValues, numSlots> params{};
    bool catchup = false;
    for (int s = 0; s < numSlots; ++s)
        if (graph.bySlot[s])
            params[s] = readSlotParameters(s);
    inputGain.setTargetValue(juce::Decibels::decibelsToGain(globalInputTrim->load()));
    masterGain.setTargetValue(juce::Decibels::decibelsToGain(globalMasterOut->load()));
    chainFade.setTargetValue(1.f);
    std::array<float, 128> l{}, r{};
    std::array<std::array<float, 128>, 8> output{};
    std::array<float *, 8> pointers{};
    for (int c = 0; c < 8; ++c)
        pointers[c] = output[c].data();
    float inMax = 0, outMax = 0;
    for (int offset = 0; offset < count; offset += 128) {
        const int n = std::min(128, count - offset);
        for (int i = 0; i < n; ++i) {
            const float gain = inputGain.getNextValue();
            l[i] = buffer.getSample(0, offset + i) * gain;
            r[i] = (getTotalNumInputChannels() > 1 ? buffer.getSample(1, offset + i)
                                                   : buffer.getSample(0, offset + i)) *
                   gain;
            l[i] = std::isfinite(l[i]) ? l[i] : 0;
            r[i] = std::isfinite(r[i]) ? r[i] : 0;
            inMax = std::max({inMax, std::abs(l[i]), std::abs(r[i])});
        }
        rateAdapter.processMulti(
            l.data(), r.data(), pointers, n,
            [&](const float *il, const float *ir, const auto &out, int samples) {
                graph.routing->process(
                    il, ir, out[0], out[1], samples, mix,
                    [&](int slot, const float *in,const float *inR, float *out,float *outR, int size) {
                        if (graph.bySlot[slot])
                            graph.bySlot[slot]->processStereo48k(in, inR, out, outR, size, params[slot], &hostContext);
                        else {
                            std::fill_n(out, size,
                                        0.f); // Missing models never become an unintended dry cable.
                            std::fill_n(outR,size,0.f);
                        }
                    });
                for (int bus = 1; bus < pedal::routing::outputBuses; ++bus)
                    graph.routing->copyBus(bus, out[bus * 2], out[bus * 2 + 1], samples);
            },
            2);
        for (int i = 0; i < n; ++i) {
            float dl, dr;
            rateAdapter.delayDryStereo(l[i], r[i], dl, dr);
            const float gain = masterGain.getNextValue(), fade = chainFade.getNextValue();
            for (int bus = 0; bus < getBusCount(false); ++bus) {
                auto dest = getBusBuffer(buffer, false, bus);
                if (!dest.getNumChannels())
                    continue;
                float a = fade * output[bus * 2][i] * gain, b = fade * output[bus * 2 + 1][i] * gain;
                a = std::isfinite(a) ? std::clamp(a, -4.f, 4.f) : 0;
                b = std::isfinite(b) ? std::clamp(b, -4.f, 4.f) : 0;
                outMax = std::max({outMax, std::abs(a), std::abs(b)});
                if (dest.getNumChannels() == 1)
                    dest.setSample(0, offset + i, (a + b) * .5f);
                else {
                    dest.setSample(0, offset + i, a);
                    dest.setSample(1, offset + i, b);
                }
            }
        }
    }
    for (int s = 0; s < numSlots; ++s) {
        if (const auto &unit = graph.bySlot[s]) {
            catchup |= unit->isCatchingUp();
            if (unit->hasNativeDisplay()) {
                PedalDisplayState ds{};
                if (unit->readNativeDisplay(ds))
                    writeSlotDisplayState(s, ds);
            }
        }
    }
    catchingUp = catchup;
    inputPeak = inMax;
    outputPeak = outMax;
    blockLoad = float(juce::Time::highResolutionTicksToSeconds(juce::Time::getHighResolutionTicks() - start) /
                      (count / rate));
}

namespace {
void detachBoardPedal(pedal::routing::Graph &g, const std::string &id) {
    auto path = pedal::routing::firstPath(g);
    for (size_t i = 0; i + 1 < path.size(); ++i)
        if (path[i].to == id && path[i + 1].from == id) {
            const auto a = path[i], b = path[i + 1];
            std::erase(g.edges, a);
            std::erase(g.edges, b);
            g.edges.push_back({a.from, b.to, a.out, b.in});
            return;
        }
}
} // namespace
bool PedalProcessor::editBoardPedal(const juce::String &instance, int index) {
    Edit edit(*this, "Edit board path");
    using namespace pedal::routing;
    {
        std::lock_guard lock(stateMutex);
        syncRoutingPedalsLocked();
    }
    auto g = routingSnapshot();
    if (!g.enabled || g.legacySwitch)
        return true;
    const auto id = instance.toStdString();
    if (!g.find(id))
        return false;
    detachBoardPedal(g, id);
    auto path = firstPath(g);
    std::vector<Edge> targets;
    for (const auto &e : path)
        if (const auto *n = g.find(e.to); n && n->kind == Kind::Pedal && n->id != id)
            targets.push_back(e);
    if (path.empty()) {
        const auto input =
            std::find_if(g.nodes.begin(), g.nodes.end(), [](const auto &n) { return n.kind == Kind::Input; });
        const auto output = std::find_if(g.nodes.begin(), g.nodes.end(), [](const auto &n) {
            return n.kind == Kind::Output && n.outputBus == 0;
        });
        if (input == g.nodes.end() || output == g.nodes.end())
            return false;
        std::erase_if(g.edges, [&](const auto &e) { return e.to == output->id; });
        path.push_back({input->id, output->id});
        g.edges.push_back(path.back());
    }
    const auto edge = index >= 0 && index < int(targets.size()) ? targets[index] : path.back();
    std::erase(g.edges, edge);
    std::string from = edge.from;
    int out = edge.out;
    if (const auto *n = g.find(from); n && !mono(*n) && !g.find(id)->stereo) {
        const auto sum = juce::Uuid().toString().toStdString();
        const float x = n->x + 180, y = n->y + 180;
        g.nodes.push_back({sum, Kind::MonoSum, -1, x, y});
        g.edges.push_back({from, sum, out, 0});
        from = sum;
        out = 0;
    }
    g.edges.push_back({from, id, out, 0});
    g.edges.push_back({id, edge.to, 0, edge.in});
    juce::String error;
    const bool ok = commitRouting(g, error);
    if (!ok) {
        std::lock_guard lock(stateMutex);
        message = error;
    }
    return ok;
}
void PedalProcessor::routingAction(const std::vector<std::string> &ids, int action) {
    Edit edit(*this, "Node action");
    using namespace pedal::routing;
    auto g = routingSnapshot();
    const auto snaps = chainSnapshot();
    auto chosen = [&](const std::string &id) { return std::find(ids.begin(), ids.end(), id) != ids.end(); };
    const auto *first = ids.empty() ? nullptr : g.find(ids.front());
    bool bypass = first ? !first->bypass : true;
    for (const auto &sn : snaps)
        if (!ids.empty() && sn.instanceID.toStdString() == ids.front())
            bypass = readSlotParameters(sn.slotIndex).enabled;
    for (const auto &sn : snaps)
        if (chosen(sn.instanceID.toStdString())) {
            if (action == 5)
                resetSlotParametersToDefault(sn.slotIndex, &sn.info);
            if (action == 1)
                if (auto *p = parameters.getParameter(paramIDForSlot(sn.slotIndex, "enabled"))) {
                    p->beginChangeGesture();
                    p->setValueNotifyingHost(bypass ? 0.f : 1.f);
                    p->endChangeGesture();
                }
            if (action == 3 || action == 4)
                setPedalNodeQuality(sn.instanceID, action == 3);
        }
    if (action == 3 || action == 4)
        return;
    bool structural = false;
    for (auto &n : g.nodes)
        if (chosen(n.id) && n.kind != Kind::Pedal) {
            if (action == 1) {
                n.bypass = bypass;
                structural = true;
            }
            if (action == 5) {
                n.bypass = false;
                structural = true;
                if (n.kind == Kind::Mixer) {
                    auto reset = [&](juce::String id) {
                        if (auto *p = parameters.getParameter(id)) {
                            p->beginChangeGesture();
                            p->setValueNotifyingHost(p->getDefaultValue());
                            p->endChangeGesture();
                        }
                    };
                    for (int port = 0; port < 4; ++port)
                        for (const auto *role : {"gain", "pan", "phase", "mute"})
                            reset(mixerParamID(n.slot, port, role));
                    if (n.legacyMixer) {
                        for (const auto *branch : {"a_", "b_"})
                            for (const auto *role : {"gain", "pan", "phase", "mute"})
                                reset(juce::String("mix_") + branch + role);
                        reset("mix_dry_blend");
                    }
                }
            }
        }
    if (action == 5)
        std::erase_if(g.edges, [&](const auto &e) {
            const auto *a = g.find(e.from), *b = g.find(e.to);
            return (a && a->kind != Kind::Pedal && chosen(a->id)) ||
                   (b && b->kind != Kind::Pedal && chosen(b->id));
        });
    if (action == 2) {
        if (g.boardMode)
            for (const auto &id : ids)
                if (const auto *n = g.find(id); n && n->kind == Kind::Pedal)
                    detachBoardPedal(g, id);
        std::vector<std::string> deleted;
        for (const auto &n : g.nodes)
            if (chosen(n.id) && n.kind != Kind::Input && !(n.kind == Kind::Output && n.outputBus == 0))
                deleted.push_back(n.id);
        auto removing = [&](const std::string &id) {
            return std::find(deleted.begin(), deleted.end(), id) != deleted.end();
        };
        std::erase_if(g.edges, [&](const auto &e) { return removing(e.from) || removing(e.to); });
        std::erase_if(g.nodes, [&](const auto &n) { return removing(n.id); });
        std::lock_guard lock(stateMutex);
        std::erase_if(nodes, [&](const auto &n) { return removing(n.instanceID.toStdString()); });
        g.enabled = routingState.enabled;
        if (g.enabled) {
            g.legacySwitch = false;
            routingState = std::move(g);
        }
        publishActiveGraphLocked(++requestVersion);
        return;
    }
    if (structural) {
        juce::String error;
        commitRouting(g, error);
    }
}
void PedalProcessor::clearWorkspace(bool canvas) {
    Edit edit(*this, "Clear workspace");
    using namespace pedal::routing;
    auto g = routingSnapshot();
    std::vector<std::string> ids;
    if (canvas) {
        for (const auto &n : g.nodes)
            if (n.kind != Kind::Input && !(n.kind == Kind::Output && n.outputBus == 0))
                ids.push_back(n.id);
        g.edges.clear();
    } else {
        if (!g.enabled) {
            for (const auto &n : g.nodes)
                if (n.kind == Kind::Pedal)
                    ids.push_back(n.id);
        } else {
            for (const auto &e : firstPath(g))
                if (const auto *n = g.find(e.to); n && n->kind == Kind::Pedal)
                    ids.push_back(n->id);
        }
        for (const auto &id : ids)
            detachBoardPedal(g, id);
    }
    auto removing = [&](const std::string &id) { return std::find(ids.begin(), ids.end(), id) != ids.end(); };
    std::erase_if(g.edges, [&](const auto &e) { return removing(e.from) || removing(e.to); });
    std::erase_if(g.nodes, [&](const auto &n) { return removing(n.id); });
    std::lock_guard lock(stateMutex);
    std::erase_if(nodes, [&](const auto &n) { return removing(n.instanceID.toStdString()); });
    if (canvas || routingState.enabled) {
        g.enabled = true;
        g.legacySwitch = false;
        routingState = std::move(g);
    }
    publishActiveGraphLocked(++requestVersion);
}
