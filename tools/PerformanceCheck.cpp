#include "PedalChain.h"
#include <NAM/conv1d.h>
#include <NAM/small_matrix.h>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <numeric>
#include <random>
#include <stdexcept>
#if defined(_WIN32)
#include <windows.h>
#endif

namespace {
using Clock = std::chrono::steady_clock;
void check(bool ok, const char *reason) {
    if (!ok)
        throw std::runtime_error(reason);
}
double median(std::vector<double> values) {
    std::sort(values.begin(), values.end());
    return values[values.size() / 2];
}
void kernelChecks() {
    std::mt19937 rng(65001);
    std::uniform_real_distribution<float> value(-.3f, .3f);
    for (bool useAvx2 : {false, true}) {
        nam::small_matrix::allowAvx2 = useAvx2;
        for (int channels : {4, 8})
            for (int kernel : {1, 3, 6, 15, 65}) {
                nam::Conv1D reference(channels, channels, kernel, true, 3),
                    candidate(channels, channels, kernel, true, 3);
                std::vector<float> weights(size_t(reference.get_num_weights()));
                for (auto &x : weights)
                    x = value(rng);
                auto a = weights.begin(), b = weights.begin();
                reference.set_weights_(a);
                candidate.set_weights_(b);
                reference.SetMaxBufferSize(128);
                candidate.SetMaxBufferSize(128);
                Eigen::MatrixXf input(channels, 128);
                for (int block = 0; block < 500; ++block) {
                    int frames = std::array<int, 5>{1, 3, 32, 127, 128}[block % 5];
                    for (int i = 0; i < input.size(); ++i)
                        input.data()[i] = value(rng);
                    nam::small_matrix::enabled = channels != 8;
                    nam::small_matrix::enabled4 = false;
                    reference.Process(input, frames);
                    nam::small_matrix::enabled = true;
                    nam::small_matrix::enabled4 = true;
                    candidate.Process(input, frames);
                    for (int i = 0; i < channels * frames; ++i)
                        check(reference.GetOutput().data()[i] == candidate.GetOutput().data()[i],
                              "Conv1D reference output changed");
                }
            }
    }
    nam::small_matrix::allowAvx2 = true;
    // Conv1x1 also accepts topRows() views with a larger column stride.
    for (int channels : {4, 8})
        for (bool bias : {false, true})
            for (int stride : {8, 16}) {
                nam::Conv1x1 reference(channels, channels, bias), candidate(channels, channels, bias);
                std::vector<float> weights(size_t(channels * channels + (bias ? channels : 0)));
                for (auto &x : weights)
                    x = value(rng);
                auto a = weights.begin(), b = weights.begin();
                reference.set_weights_(a);
                candidate.set_weights_(b);
                reference.SetMaxBufferSize(128);
                candidate.SetMaxBufferSize(128);
                Eigen::MatrixXf input(stride, 128);
                for (int block = 0; block < 100; ++block) {
                    int frames = block % 2 ? 127 : 1;
                    for (int i = 0; i < input.size(); ++i)
                        input.data()[i] = value(rng);
                    nam::small_matrix::enabled = channels != 8;
                    nam::small_matrix::enabled4 = false;
                    reference.process_(input.topRows(channels), frames);
                    nam::small_matrix::enabled = true;
                    nam::small_matrix::enabled4 = true;
                    candidate.process_(input.topRows(channels), frames);
                    for (int i = 0; i < channels * frames; ++i)
                        check(reference.GetOutput().data()[i] == candidate.GetOutput().data()[i],
                              "Strided Conv1x1 reference output changed");
                }
            }
}
} // namespace

int main(int argc, char **argv) {
    try {
        check(argc == 3, "Usage: PedalPerformanceCheck library report.json");
#if defined(_WIN32)
        // Both paths run on the same available logical CPU, in alternating order.
        DWORD_PTR processMask = 0, systemMask = 0;
        if (GetProcessAffinityMask(GetCurrentProcess(), &processMask, &systemMask) && processMask)
            SetThreadAffinityMask(GetCurrentThread(), processMask & (~processMask + 1));
        const auto oldControl = _mm_getcsr();
        _mm_setcsr(oldControl | 0x8040);
#endif
        kernelChecks();
        nlohmann::json report;
#if defined(_MSC_VER) && defined(_M_X64)
        report["selectedKernel"] = *nam::small_matrix::avx2CapabilityAddress() ? "AVX2" : "SSE2";
#else
        report["selectedKernel"] = NAM_PEDAL_SSE2 ? "SSE2" : "scalar";
#endif
        report["method"] = "Same executable, same CPU, 0.65 baseline versus 0.66 4x4 SSE2 kernels (8x8 "
                           "unchanged); alternating 5 "
                           "paired trials; median time; model loading excluded";
        report["cases"] = nlohmann::json::array();
        auto packs = pedal::discoverPacks(std::filesystem::path(argv[1]));
        std::erase_if(packs,[](const auto &p){return !p.hasParametric;});
        if (packs.empty()) {
            report["passed"] = true;
            report["skipped"] = "No parametric NAM packs in open-source library";
            std::ofstream output(argv[2]);
            output << report.dump(2) << std::endl;
            std::cout << "PASS performance_comparison (no parametric NAM packs in library)" << std::endl;
            return 0;
        }
        for (const auto &pack : packs)
            for (bool lite : {true, false}) {
                pedal::PedalUnit reference, candidate;
                nam::small_matrix::enabled4 = false;
                reference.load(pack.folder, lite, true);
                nam::small_matrix::enabled4 = true;
                candidate.load(pack.folder, lite, true);
                std::array<float, 128> input{}, a{}, b{};
                pedal::SlotParameterValues p;
                p.enabled = true;
                double energy = 0, maxError = 0;
                for (int block = 0; block < 250; ++block) {
                    int frames = std::array<int, 5>{1, 3, 32, 127, 128}[block % 5];
                    for (int i = 0; i < frames; ++i)
                        input[i] = float(.08 * std::sin((block * 128 + i) * .083) +
                                         .02 * std::sin((block * 128 + i) * .731));
                    p.gain = float(block % 100);
                    p.tone = float((block * 7) % 100);
                    p.aux1 = float((block * 3) % 101);
                    p.aux2 = float((block * 11) % 101);
                    p.mode = block % 2;
                    p.sw1 = block % 2;
                    p.sw2 = (block / 2) % 2;
                    p.enabled = block % 60 < 40;
                    p.levelDb = float(block % 13 - 6);
                    nam::small_matrix::enabled4 = false;
                    reference.process48k(input.data(), a.data(), frames, p);
                    nam::small_matrix::enabled4 = true;
                    candidate.process48k(input.data(), b.data(), frames, p);
                    for (int i = 0; i < frames; ++i) {
                        check(std::isfinite(b[i]), "Nonfinite optimized model output");
                        maxError = std::max(maxError, double(std::abs(a[i] - b[i])));
                        energy += std::abs(b[i]);
                    }
                }
                check(maxError == 0 && energy > .01, "Model output differs from 0.65 arithmetic");
                for (int size : {32, 128}) {
                    std::vector<double> times[2];
                    p.enabled = true;
                    p.levelDb = 0;
                    auto measure = [&](bool optimized) {
                        nam::small_matrix::enabled4 = optimized;
                        auto &unit = optimized ? candidate : reference;
                        for (int block = 0; block < 16; ++block)
                            unit.process48k(input.data(), b.data(), size, p);
                        const auto start = Clock::now();
                        for (int block = 0; block < 200; ++block) {
                            p.gain = float(block % 100);
                            unit.process48k(input.data(), b.data(), size, p);
                        }
                        return std::chrono::duration<double, std::milli>(Clock::now() - start).count() / 200;
                    };
                    for (int trial = 0; trial < 5; ++trial) {
                        if (trial % 2) {
                            times[1].push_back(measure(true));
                            times[0].push_back(measure(false));
                        } else {
                            times[0].push_back(measure(false));
                            times[1].push_back(measure(true));
                        }
                    }
                    double before = median(times[0]), after = median(times[1]);
                    report["cases"].push_back({{"pack", pack.id},
                                               {"quality", lite ? "Lite" : "Full"},
                                               {"buffer", size},
                                               {"referenceMs", before},
                                               {"optimizedMs", after},
                                               {"reductionPercent", 100 * (1 - after / before)},
                                               {"maxSampleError", maxError},
                                               {"referenceTrialsMs", times[0]},
                                               {"optimizedTrialsMs", times[1]}});
                    std::cout << "PASS " << pack.id << " " << (lite ? "Lite" : "Full") << " " << size
                              << ": error=" << maxError << ", median reduction=" << 100 * (1 - after / before)
                              << "%" << std::endl;
                }
            }
        nam::small_matrix::enabled4 = true;
        report["passed"] = true;
        std::ofstream output(argv[2]);
        output << report.dump(2) << std::endl;
        check(bool(output), "Cannot write performance comparison");
        return 0;
    } catch (const std::exception &e) {
        std::cerr << "FAIL " << e.what() << std::endl;
        return 1;
    }
}
