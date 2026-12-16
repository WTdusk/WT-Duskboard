#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>
#include <type_traits>

namespace pedal::routing {
constexpr int blockSize = 128, ports = 4, pedalSlots = 16, mixerSlots = 8, outputBuses = 1, maxNodes = 53;
enum class Kind { Input, Output, Pedal, Splitter, Mixer, MonoSum };
inline const char *name(Kind k) {
    switch (k) {
    case Kind::Input:
        return "Input";
    case Kind::Output:
        return "Output";
    case Kind::Pedal:
        return "Pedal";
    case Kind::Splitter:
        return "Splitter";
    case Kind::Mixer:
        return "Mixer";
    case Kind::MonoSum:
        return "Mono Sum";
    }
    return "Unknown";
}
struct Node {
    std::string id;
    Kind kind = Kind::Pedal;
    int slot = -1;
    float x = 0, y = 0;
    bool legacyMixer = false;
    int outputBus = 0;
    bool bypass = false;
    std::string label;
    bool stereo = false; // Pedal capability, derived from its pack.
};
struct Edge {
    std::string from, to;
    int out = 0, in = 0;
    std::string note;
    bool operator==(const Edge &) const = default;
};
struct Graph {
    bool enabled = false, legacySwitch = false, boardMode = false;
    std::vector<Node> nodes;
    std::vector<Edge> edges;
    const Node *find(const std::string &id) const {
        for (const auto &n : nodes)
            if (n.id == id)
                return &n;
        return nullptr;
    }
};
inline int inputs(Kind k) {
    return k == Kind::Input ? 0 : k == Kind::Mixer || k == Kind::Output ? ports : 1;
}
inline int outputs(Kind k) {
    return k == Kind::Output ? 0 : k == Kind::Splitter ? ports : 1;
}
inline bool mono(Kind k) {
    return k == Kind::Pedal || k == Kind::MonoSum;
}
inline bool mono(const Node &n) { return n.kind==Kind::Pedal?!n.stereo:mono(n.kind); }
// This compiler is independent of JUCE, model files and the UI. Latencies are
// supplied by actual processors, never serialized as editable routing settings.
struct Plan {
    struct Op {
        Node node;
        std::array<int, ports> sources{-1, -1, -1, -1};
        std::array<int, ports> delays{};
        int latency = 0;
    };
    std::vector<Op> ops;
    int output = -1, latency = 0;
    std::array<int, outputBuses> busOutputs{-1};
};
inline Plan compile(const Graph &g, const std::vector<int> &latencies = {}) {
    if (g.nodes.size() < 2 || g.nodes.size() > maxNodes)
        throw std::runtime_error("Routing node capacity exceeded");
    if (!latencies.empty() && latencies.size() != g.nodes.size())
        throw std::runtime_error("Invalid processor latencies");
    int ins = 0, outs = 0, splitters = 0, sums = 0, pedals = 0, mixers = 0;
    std::array<bool, pedalSlots> usedPedals{};
    std::array<bool, mixerSlots> usedMixers{};
    std::array<bool, outputBuses> usedOutputs{};
    for (size_t i = 0; i < g.nodes.size(); ++i) {
        const auto &n = g.nodes[i];
        if (n.label.size() > 384 || std::any_of(n.label.begin(), n.label.end(), [](unsigned char c) { return c < 32; }))
            throw std::runtime_error("Invalid routing node name");
        if (n.id.empty() || n.id.size() > 128 || !std::isfinite(n.x) || !std::isfinite(n.y) || n.x < 0 ||
            n.y < 0 || n.x > 10000 || n.y > 10000)
            throw std::runtime_error("Invalid routing node identity or position");
        for (size_t j = 0; j < i; ++j)
            if (n.id == g.nodes[j].id)
                throw std::runtime_error("Duplicate routing node identity");
        if (n.kind < Kind::Input || n.kind > Kind::MonoSum)
            throw std::runtime_error("Unknown routing node type");
        ins += n.kind == Kind::Input;
        outs += n.kind == Kind::Output;
        if (n.kind == Kind::Output) {
            if (n.outputBus < 0 || n.outputBus >= outputBuses || usedOutputs[n.outputBus])
                throw std::runtime_error("Invalid or duplicate output bus");
            usedOutputs[n.outputBus] = true;
        }
        splitters += n.kind == Kind::Splitter;
        sums += n.kind == Kind::MonoSum;
        if (n.kind == Kind::Pedal || n.kind == Kind::Mixer) {
            const int slotLimit = n.kind == Kind::Pedal ? pedalSlots : mixerSlots;
            if (n.slot < 0 || n.slot >= slotLimit)
                throw std::runtime_error("Invalid or duplicate stable routing slot");
            if (n.kind == Kind::Pedal) {
                if (usedPedals[n.slot])
                    throw std::runtime_error("Invalid or duplicate stable routing slot");
                usedPedals[n.slot] = true;
            } else {
                if (usedMixers[n.slot])
                    throw std::runtime_error("Invalid or duplicate stable routing slot");
                usedMixers[n.slot] = true;
            }
            pedals += n.kind == Kind::Pedal;
            mixers += n.kind == Kind::Mixer;
        }
        if (n.legacyMixer && (n.kind != Kind::Mixer || n.slot != 0))
            throw std::runtime_error("Invalid legacy mixer binding");
        if (!latencies.empty() && (latencies[i] < 0 || latencies[i] > 48000))
            throw std::runtime_error("Invalid algorithm latency");
    }
    if (ins != 1 || outs < 1 || outs > outputBuses || !usedOutputs[0] || splitters > 8 || sums > 16 ||
        pedals > pedalSlots || mixers > mixerSlots)
        throw std::runtime_error("Routing terminal or tool capacity exceeded");
    if (g.edges.size() > maxNodes * ports)
        throw std::runtime_error("Too many routing connections");
    auto index = [&](const std::string &id) {
        for (size_t i = 0; i < g.nodes.size(); ++i)
            if (g.nodes[i].id == id)
                return int(i);
        return -1;
    };
    std::vector<int> degree(g.nodes.size()), order, queue;
    for (size_t i = 0; i < g.edges.size(); ++i) {
        const auto &e = g.edges[i];
        if (e.note.size() > 512 || std::any_of(e.note.begin(), e.note.end(), [](unsigned char c) { return c < 32; }))
            throw std::runtime_error("Invalid cable note");
        const int a = index(e.from), b = index(e.to);
        if (a < 0 || b < 0 || a == b)
            throw std::runtime_error("Missing node or self connection");
        if (e.out < 0 || e.out >= outputs(g.nodes[a].kind) || e.in < 0 || e.in >= inputs(g.nodes[b].kind))
            throw std::runtime_error("Invalid routing port");
        if (!mono(g.nodes[a]) && mono(g.nodes[b]) && g.nodes[b].kind != Kind::MonoSum)
            throw std::runtime_error("Stereo output requires a Mono Sum before a mono pedal");
        for (size_t j = 0; j < i; ++j)
            if (g.edges[j].to == e.to && g.edges[j].in == e.in)
                throw std::runtime_error("Input already connected; disconnect or reconnect that cable");
        ++degree[b];
    }
    for (size_t i = 0; i < degree.size(); ++i)
        if (!degree[i])
            queue.push_back(int(i));
    for (size_t q = 0; q < queue.size(); ++q) {
        int a = queue[q];
        order.push_back(a);
        for (const auto &e : g.edges)
            if (index(e.from) == a) {
                int b = index(e.to);
                if (--degree[b] == 0)
                    queue.push_back(b);
            }
    }
    if (order.size() != g.nodes.size())
        throw std::runtime_error("Feedback needs delayed Send/Return; direct cycles are not allowed");
    Plan p;
    std::vector<int> mapped(g.nodes.size(), -1), pathLatency(g.nodes.size());
    for (int i : order) {
        Plan::Op op;
        op.node = g.nodes[i];
        int arrival = 0;
        for (const auto &e : g.edges)
            if (e.to == op.node.id)
                arrival = std::max(arrival, pathLatency[index(e.from)]);
        for (const auto &e : g.edges)
            if (e.to == op.node.id) {
                int a = index(e.from);
                op.sources[e.in] = mapped[a];
                op.delays[e.in] = arrival - pathLatency[a];
            }
        op.latency = arrival + (latencies.empty() ? 0 : latencies[i]);
        if (op.latency > 48000)
            throw std::runtime_error("Routing latency exceeds one second");
        mapped[i] = int(p.ops.size());
        pathLatency[i] = op.latency;
        if (op.node.kind == Kind::Output) {
            p.busOutputs[op.node.outputBus] = mapped[i];
            if (op.node.outputBus == 0)
                p.output = mapped[i];
            p.latency = std::max(p.latency, op.latency);
        }
        p.ops.push_back(op);
    }
    // All host buses share one reported latency. Align faster terminal paths as well.
    for (auto &op : p.ops)
        if (op.node.kind == Kind::Output) {
            op.delays[0] += p.latency - op.latency;
            op.latency = p.latency;
        }
    return p;
}
// Deterministic first complete Input -> main Output path. Geometry and insertion
// order never choose audio: lower output port, then input port, then stable ID.
inline std::vector<Edge> firstPath(const Graph &g) {
    std::vector<Edge> path;
    std::vector<std::string> visiting;
    std::vector<std::string> unreachable;
    const auto walk = [&](auto &&self, const std::string &id) -> bool {
        const auto *n = g.find(id);
        if (!n || std::find(visiting.begin(), visiting.end(), id) != visiting.end() ||
            std::find(unreachable.begin(), unreachable.end(), id) != unreachable.end())
            return false;
        if (n->kind == Kind::Output)
            return n->outputBus == 0;
        visiting.push_back(id);
        std::vector<Edge> next;
        for (const auto &e : g.edges)
            if (e.from == id)
                next.push_back(e);
        std::sort(next.begin(), next.end(), [](const auto &a, const auto &b) {
            if (a.out != b.out)
                return a.out < b.out;
            if (a.in != b.in)
                return a.in < b.in;
            return a.to < b.to;
        });
        for (const auto &e : next) {
            path.push_back(e);
            if (self(self, e.to))
                return true;
            path.pop_back();
        }
        visiting.pop_back();
        unreachable.push_back(id);
        return false;
    };
    for (const auto &n : g.nodes)
        if (n.kind == Kind::Input) {
            walk(walk, n.id);
            break;
        }
    return path;
}
inline Graph boardProjection(const Graph &g) {
    Graph result = g;
    result.edges = firstPath(g);
    std::erase_if(result.nodes, [&](const auto &n) {
        return n.kind != Kind::Input && !(n.kind == Kind::Output && n.outputBus == 0) &&
               std::none_of(result.edges.begin(), result.edges.end(),
                            [&](const auto &e) { return e.from == n.id || e.to == n.id; });
    });
    return result;
}
struct MixInput {
    float gainDb = 0, pan = 0;
    bool invert = false, mute = false;
    float multiplier = 1;
};
using MixerValues = std::array<std::array<MixInput, ports>, mixerSlots>;
struct StereoBlock {
    std::array<float, blockSize> l{}, r{};
};
class Executor {
  public:
    explicit Executor(Plan p)
        : plan(std::move(p)), buffers(plan.ops.size()), lines(plan.ops.size()), levels(plan.ops.size()) {
        for (size_t i = 0; i < plan.ops.size(); ++i)
            for (int port = 0; port < ports; ++port) {
                auto &line = lines[i][port];
                line.samples.resize(plan.ops[i].delays[port]);
            }
    }
    void reset() {
        for (auto &byPort : lines)
            for (auto &line : byPort) {
                std::fill(line.samples.begin(), line.samples.end(), std::array<float, 2>{});
                line.pos = 0;
            }
        initialized = false;
    }
    const Plan &getPlan() const {
        return plan;
    }
    void copyBus(int bus, float *l, float *r, int n) const {
        const int index = plan.busOutputs[bus];
        if (index < 0) {
            std::fill_n(l, n, 0.f);
            std::fill_n(r, n, 0.f);
        } else {
            std::copy_n(buffers[index].l.data(), n, l);
            std::copy_n(buffers[index].r.data(), n, r);
        }
    }
    template <class PedalRender>
    void process(const float *inL, const float *inR, float *outL, float *outR, int n, const MixerValues &mix,
                 PedalRender &&render) {
        if (n <= 0 || n > blockSize)
            return;
        for (size_t i = 0; i < plan.ops.size(); ++i) {
            const auto &op = plan.ops[i];
            auto &dest = buffers[i];
            if (op.node.kind == Kind::Input) {
                std::copy_n(inL, n, dest.l.data());
                std::copy_n(inR, n, dest.r.data());
                continue;
            }
            // A single unity connection needs neither accumulation nor smoothing.
            const bool direct = inputs(op.node.kind) == 1 && op.sources[0] >= 0 &&
                                lines[i][0].samples.empty() && op.node.kind != Kind::Mixer;
            if (direct) {
                const auto &src = buffers[op.sources[0]];
                if constexpr (std::is_invocable_v<PedalRender,int,const float*,const float*,float*,float*,int>) {
                    if (op.node.kind == Kind::Pedal) {
                        render(op.node.slot, src.l.data(), src.r.data(), dest.l.data(), dest.r.data(), n);
                        continue;
                    }
                }
                std::copy_n(src.l.data(), n, dest.l.data());
                std::copy_n(src.r.data(), n, dest.r.data());
            } else {
                std::fill_n(dest.l.data(), n, 0.f);
                std::fill_n(dest.r.data(), n, 0.f);
            }
            for (int port = 0; !direct && port < inputs(op.node.kind); ++port) {
                if (op.sources[port] < 0)
                    continue;
                const auto &src = buffers[op.sources[port]];
                auto &line = lines[i][port];
                float targetL = 1, targetR = 1;
                if (op.node.bypass && op.node.kind == Kind::Mixer && port != 0)
                    continue;
                if (op.node.kind == Kind::Mixer && !op.node.bypass) {
                    const auto &v = mix[op.node.slot][port];
                    const float gain =
                        v.mute ? 0
                               : std::pow(10.f,
                                          std::clamp(std::isfinite(v.gainDb) ? v.gainDb : 0.f, -72.f, 24.f) *
                                              .05f) *
                                     (v.invert ? -1.f : 1.f) *
                                     std::clamp(std::isfinite(v.multiplier) ? v.multiplier : 0.f, 0.f, 1.f);
                    const float angle =
                        (std::clamp(std::isfinite(v.pan) ? v.pan : 0.f, -1.f, 1.f) + 1.f) * .7853981634f;
                    targetL = gain * std::cos(angle) * 1.4142135624f;
                    targetR = gain * std::sin(angle) * 1.4142135624f;
                }
                auto &lv = levels[i][port];
                if (!initialized)
                    lv = {targetL, targetR};
                for (int s = 0; s < n; ++s) {
                    float l = src.l[s], r = src.r[s];
                    if (!line.samples.empty()) {
                        auto old = line.samples[line.pos];
                        line.samples[line.pos] = {l, r};
                        line.pos = (line.pos + 1) % line.samples.size();
                        l = old[0];
                        r = old[1];
                    }
                    for (int c = 0; c < 2; ++c) {
                        const float target = c ? targetR : targetL;
                        lv[c] += std::clamp(target - lv[c], -1.f / 480.f, 1.f / 480.f);
                    }
                    dest.l[s] += l * lv[0];
                    dest.r[s] += r * lv[1];
                }
            }
            if (op.node.kind == Kind::MonoSum)
                for (int s = 0; s < n; ++s)
                    dest.l[s] = dest.r[s] = op.node.bypass ? dest.l[s] : (dest.l[s] + dest.r[s]) * .5f;
            if (op.node.kind == Kind::Pedal) {
                if constexpr(std::is_invocable_v<PedalRender,int,const float*,const float*,float*,float*,int>) {
                    render(op.node.slot,dest.l.data(),dest.r.data(),scratch.data(),scratchR.data(),n);
                    std::copy_n(scratch.data(),n,dest.l.data()); std::copy_n(scratchR.data(),n,dest.r.data());
                } else {
                    render(op.node.slot, dest.l.data(), scratch.data(), n);
                    std::copy_n(scratch.data(), n, dest.l.data());
                    std::copy_n(scratch.data(), n, dest.r.data());
                }
            }
        }
        initialized = true;
        const auto &result = buffers[plan.output];
        std::copy_n(result.l.data(), n, outL);
        std::copy_n(result.r.data(), n, outR);
    }

  private:
    struct DelayLine {
        std::vector<std::array<float, 2>> samples;
        size_t pos = 0;
    };
    Plan plan;
    std::vector<StereoBlock> buffers;
    std::vector<std::array<DelayLine, ports>> lines;
    std::vector<std::array<std::array<float, 2>, ports>> levels;
    std::array<float, blockSize> scratch{}, scratchR{};
    bool initialized = false;
};
} // namespace pedal::routing
