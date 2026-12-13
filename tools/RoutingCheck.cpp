#include "RoutingGraph.h"
#include <atomic>
#include <cstdlib>
#include <iostream>
#include <limits>
static std::atomic<int> allocations{0};
void *operator new(std::size_t n) {
    ++allocations;
    if (auto *p = std::malloc(n))
        return p;
    throw std::bad_alloc();
}
void operator delete(void *p) noexcept {
    std::free(p);
}
void operator delete(void *p, std::size_t) noexcept {
    std::free(p);
}
using namespace pedal::routing;
void require(bool value, const char *message) {
    if (!value)
        throw std::runtime_error(message);
}
void rejects(Graph g, const char *message) {
    try {
        compile(g);
    } catch (const std::exception &) {
        return;
    }
    throw std::runtime_error(message);
}
int main() try {
    Graph g;
    g.enabled = true;
    g.nodes = {{"in", Kind::Input},   {"out", Kind::Output},  {"sum", Kind::MonoSum}, {"p", Kind::Pedal, 0},
               {"s", Kind::Splitter}, {"m1", Kind::Mixer, 0}, {"m2", Kind::Mixer, 1}};
    g.edges = {{"in", "sum"},     {"sum", "p"},       {"p", "s"},        {"s", "m1", 0, 0},
               {"s", "m1", 1, 1}, {"m1", "m2", 0, 0}, {"s", "m2", 2, 1}, {"m2", "out"}};
    Executor run(compile(g));
    MixerValues mix{};
    StereoBlock in, out;
    in.l.fill(.2f);
    in.r.fill(.6f);
    int calls = 0;
    const auto before = allocations.load();
    for (int n : {1, 17, 127, 128})
        run.process(in.l.data(), in.r.data(), out.l.data(), out.r.data(), n, mix,
                    [&](int slot, const float *input, float *output, int size) {
                        ++calls;
                        require(slot == 0, "Slot changed");
                        for (int i = 0; i < size; ++i)
                            output[i] = input[i] * .5f;
                    });
    require(allocations.load() == before, "Audio executor allocated memory");
    require(calls == 4, "Fan-out processed a model more than once per block");
    require(std::abs(out.l[0] - .6f) < 1.e-6f && std::abs(out.r[0] - .6f) < 1.e-6f,
            "Nested branch or mono sum is incorrect");
    auto bad = g;
    bad.edges.push_back({"m2", "sum"});
    rejects(bad, "Cycle accepted");
    bad = g;
    bad.edges[0].to = "p";
    rejects(bad, "Implicit stereo-to-mono accepted");
    bad = g;
    bad.edges[3].out = 4;
    rejects(bad, "Invalid port accepted");
    bad = g;
    bad.nodes[5].slot = 1;
    rejects(bad, "Duplicate mixer automation slot accepted");
    bad = g;
    bad.nodes[4].id = "p";
    rejects(bad, "Duplicate node ID accepted");
    bad = g;
    bad.nodes[4].x = std::numeric_limits<float>::quiet_NaN();
    rejects(bad, "Invalid layout accepted");
    bad = g;
    bad.edges.push_back({"in", "sum"});
    rejects(bad, "Multiple cables into one input accepted");
    auto silent = g;
    silent.edges.clear();
    Executor silence(compile(silent));
    silence.process(in.l.data(), in.r.data(), out.l.data(), out.r.data(), 128, mix,
                    [](int, const float *, float *output, int n) { std::fill_n(output, n, 0.f); });
    require(out.l[0] == 0 && out.r[127] == 0, "Disconnected output is not silent");
    auto multi = g;
    multi.edges.push_back({"in", "out", 0, 1});
    multi.edges.push_back({"p", "out", 0, 2});
    multi.edges.push_back({"s", "out", 3, 3});
    Executor multiRun(compile(multi));
    calls = 0;
    multiRun.process(in.l.data(), in.r.data(), out.l.data(), out.r.data(), 128, mix,
                     [&](int, const float *a, float *b, int n) {
                         ++calls;
                         std::copy_n(a, n, b);
                     });
    require(calls == 1, "Output fan-in repeated NAM execution");
    require(std::abs(out.l[0] - 2.2f) < 1.e-6f && std::abs(out.r[0] - 2.6f) < 1.e-6f,
            "Four output inputs must sum stereo and mono at unity");
    auto invalidOutput = multi;
    invalidOutput.nodes.push_back({"aux", Kind::Output});
    rejects(invalidOutput, "Second Output accepted");
    invalidOutput = multi;
    invalidOutput.nodes[1].outputBus = 1;
    rejects(invalidOutput, "Additional output bus accepted");
    invalidOutput = multi;
    invalidOutput.edges.back().in = 4;
    rejects(invalidOutput, "Fifth output input accepted");
    invalidOutput = multi;
    invalidOutput.edges.back().in = 1;
    rejects(invalidOutput, "Duplicate cable into output input accepted");
    const auto first = firstPath(multi);
    std::reverse(multi.edges.begin(), multi.edges.end());
    std::reverse(multi.nodes.begin(), multi.nodes.end());
    require(first == firstPath(multi), "First path changed with storage order");
    const auto board = boardProjection(multi);
    require(board.nodes.size() == 7 && board.edges.size() == 6, "Board did not isolate first complete path");
    compile(board);
    auto branched = g;
    branched.nodes.push_back({"sum-b", Kind::MonoSum});
    branched.nodes.push_back({"pedal-b", Kind::Pedal, 1});
    std::erase_if(branched.edges, [](const auto &e) { return e.to == "m1" && e.in == 1; });
    branched.edges.push_back({"s", "sum-b", 1, 0});
    branched.edges.push_back({"sum-b", "pedal-b"});
    branched.edges.push_back({"pedal-b", "m1", 0, 1});
    const auto firstBranch = boardProjection(branched);
    require(!firstBranch.find("pedal-b") && firstBranch.find("p"), "Board retained a second-branch pedal");
    Executor boardRun(compile(firstBranch));
    int branchCalls = 0;
    boardRun.process(in.l.data(), in.r.data(), out.l.data(), out.r.data(), 128, mix,
                     [&](int slot, const float *a, float *b, int n) {
                         require(slot == 0, "Board executed a hidden branch model");
                         ++branchCalls;
                         std::copy_n(a, n, b);
                     });
    require(branchCalls == 1, "Board first path did not execute exactly its own pedal");
    std::cout << "PASS: single output fan-in, one NAM render, invalid output rejection and deterministic "
                 "board path\n";
    Graph bypassGraph;
    bypassGraph.nodes = {{"in", Kind::Input}, {"mix", Kind::Mixer, 0}, {"out", Kind::Output}};
    bypassGraph.edges = {{"in", "mix", 0, 0}, {"in", "mix", 0, 1}, {"mix", "out"}};
    bypassGraph.nodes[1].bypass = true;
    Executor bypassMixer(compile(bypassGraph));
    in.l.fill(.2f);
    in.r.fill(.4f);
    bypassMixer.process(in.l.data(), in.r.data(), out.l.data(), out.r.data(), 128, mix,
                        [](int, const float *a, float *b, int n) { std::copy_n(a, n, b); });
    require(std::abs(out.l[100] - .2f) < 1.e-6f && std::abs(out.r[100] - .4f) < 1.e-6f,
            "Bypassed Mixer must pass only input 1 at unity");
    bypassGraph.nodes[1].kind = Kind::MonoSum;
    bypassGraph.nodes[1].slot = -1;
    bypassGraph.edges.erase(bypassGraph.edges.begin() + 1);
    Executor bypassSum(compile(bypassGraph));
    bypassSum.process(in.l.data(), in.r.data(), out.l.data(), out.r.data(), 128, mix,
                      [](int, const float *a, float *b, int n) { std::copy_n(a, n, b); });
    require(std::abs(out.l[100] - .2f) < 1.e-6f && std::abs(out.r[100] - .2f) < 1.e-6f,
            "Bypassed Mono Sum must retain mono port contract using input left");
    std::cout << "PASS: tool bypass audio semantics" << std::endl;
    Graph delay;
    delay.nodes = {{"in", Kind::Input},
                   {"sum", Kind::MonoSum},
                   {"p", Kind::Pedal, 0},
                   {"mix", Kind::Mixer, 0},
                   {"out", Kind::Output}};
    delay.edges = {{"in", "sum"}, {"sum", "p"}, {"p", "mix", 0, 0}, {"sum", "mix", 0, 1}, {"mix", "out"}};
    auto plan = compile(delay, {0, 0, 19, 0, 0});
    require(plan.latency == 19, "Latency report mismatch");
    Executor compensated(plan);
    std::array<float, 19> line{};
    int pos = 0;
    in.l.fill(0);
    in.r.fill(0);
    in.l[0] = in.r[0] = 1;
    compensated.process(in.l.data(), in.r.data(), out.l.data(), out.r.data(), 128, mix,
                        [&](int, const float *source, float *dest, int n) {
                            for (int i = 0; i < n; ++i) {
                                dest[i] = line[pos];
                                line[pos] = source[i];
                                pos = (pos + 1) % 19;
                            }
                        });
    for (int i = 0; i < 128; ++i)
        require(std::abs(out.l[i] - (i == 19 ? 2.f : 0.f)) < 1.e-6f,
                "Branch delay compensation impulse misaligned");
    auto outputDelay = delay;
    std::erase_if(outputDelay.edges, [](const auto &e) { return e.to == "mix" || e.from == "mix"; });
    outputDelay.edges.push_back({"p", "out", 0, 0});
    outputDelay.edges.push_back({"sum", "out", 0, 1});
    Executor outputCompensated(compile(outputDelay, {0, 0, 19, 0, 0}));
    line.fill(0);
    pos = 0;
    outputCompensated.process(in.l.data(), in.r.data(), out.l.data(), out.r.data(), 128, mix,
                              [&](int, const float *source, float *dest, int n) {
                                  for (int i = 0; i < n; ++i) {
                                      dest[i] = line[pos];
                                      line[pos] = source[i];
                                      pos = (pos + 1) % 19;
                                  }
                              });
    for (int i = 0; i < 128; ++i)
        require(std::abs(out.l[i] - (i == 19 ? 2.f : 0.f)) < 1.e-6f,
                "Output fan-in delay compensation impulse misaligned");
    compensated.reset();
    line.fill(0);
    pos = 0;
    mix[0][0].gainDb = std::numeric_limits<float>::quiet_NaN();
    mix[0][1].pan = std::numeric_limits<float>::infinity();
    compensated.process(in.l.data(), in.r.data(), out.l.data(), out.r.data(), 128, mix,
                        [](int, const float *source, float *dest, int n) { std::copy_n(source, n, dest); });
    for (float v : out.l)
        require(std::isfinite(v), "Invalid mixer value produced nonfinite output");
    std::cout << "PASS: nested DAG, mono/stereo typing, fan-out once, stable slots, invalid edits, silence, "
                 "PDC impulse, finite coefficients, allocation-free rendering\n";
    return 0;
} catch (const std::exception &e) {
    std::cerr << "FAIL: " << e.what() << '\n';
    return 1;
}
