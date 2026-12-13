#include "PedalChain.h"
#include <algorithm>
#include <chrono>
#include <fstream>
#include <iostream>
#include <stdexcept>
#if defined(_WIN32)
#include <windows.h>
#include <xmmintrin.h>
#endif

// Diagnostic layer measurements, not additive per-function attribution: each
// layer runs independently, with fixed controls and model loading excluded.
int main(int argc, char **argv) try {
    if (argc != 3)
        throw std::runtime_error("Usage: PedalEngineProfile library report.json");
#if defined(_WIN32)
    DWORD_PTR processMask = 0, systemMask = 0;
    if (GetProcessAffinityMask(GetCurrentProcess(), &processMask, &systemMask) && processMask)
        SetThreadAffinityMask(GetCurrentThread(), processMask & (~processMask + 1));
    _mm_setcsr(_mm_getcsr() | 0x8040);
#endif
    using Clock = std::chrono::steady_clock;
    nlohmann::json report;
    report["method"] =
        "Independent raw NAM / ParametricPedal / PedalUnit measurements; same logical CPU; "
        "five rotating-order trials, medians; fixed controls; warmed state; 128-frame blocks; "
        "loading excluded. Layer differences include measurement noise, not additive attribution.";
    report["cases"] = nlohmann::json::array();
    double checksum = 0;
    auto packs=pedal::discoverPacks(std::filesystem::path(argv[1]));
    std::erase_if(packs,[](const auto &p){return !p.hasParametric;});
    for (const auto &pack : packs)
        for (bool lite : {true, false}) {
            const auto cfg = nam::validate_nam_file(lite ? pack.parametricLite : pack.parametricFull);
            auto raw = nam::get_dsp(cfg, nam::DspLoadOptions{false});
            raw->SetPrewarmOnReset(false);
            raw->Reset(48000, 128);
            pedal::ParametricPedal parametric;
            parametric.load(pack, lite);
            pedal::PedalUnit unit;
            unit.load(pack.folder, lite, true);
            pedal::SlotParameterValues params;
            const auto controls = pedal::PedalUnit::mapControls(pack, params);
            parametric.resetSmoothing(controls);
            std::array<std::array<float, 128>, 1 + pedal::maxConditionControls> input{};
            std::array<float *, 1 + pedal::maxConditionControls> pointers{};
            for (size_t c = 0; c < pointers.size(); ++c) {
                pointers[c] = input[c].data();
                if (c > 0)
                    input[c].fill(controls[c - 1]);
            }
            for (int i = 0; i < 128; ++i)
                input[0][i] = float(.08 * std::sin(i * .083) + .02 * std::sin(i * .731));
            std::array<float, 128> output{};
            auto process = [&](int stage) {
                if (stage == 0) {
                    float *out = output.data();
                    raw->process(pointers.data(), &out, 128);
                } else if (stage == 1)
                    parametric.process(input[0].data(), output.data(), 128, controls);
                else
                    unit.process48k(input[0].data(), output.data(), 128, params);
            };
            for (int stage = 0; stage < 3; ++stage)
                for (int i = 0; i < 128; ++i)
                    process(stage);
            std::array<std::vector<double>, 3> trials;
            for (int trial = 0; trial < 5; ++trial)
                for (int order = 0; order < 3; ++order) {
                    const int stage = (trial + order) % 3;
                    const auto start = Clock::now();
                    for (int block = 0; block < 256; ++block)
                        process(stage);
                    trials[stage].push_back(
                        std::chrono::duration<double, std::milli>(Clock::now() - start).count() / 256);
                    for (auto x : output) {
                        if (!std::isfinite(x))
                            throw std::runtime_error("Nonfinite profile output");
                        checksum += std::abs(x);
                    }
                }
            nlohmann::json row{{"pack", pack.id}, {"quality", lite ? "Lite" : "Full"}, {"buffer", 128}};
            for (int stage = 0; stage < 3; ++stage) {
                const char *key = stage == 0 ? "rawNam" : stage == 1 ? "parametric" : "pedalUnit";
                row[std::string(key) + "TrialsMs"] = trials[stage];
                auto sorted = trials[stage];
                std::sort(sorted.begin(), sorted.end());
                row[std::string(key) + "MedianMs"] = sorted[2];
            }
            report["cases"].push_back(row);
            std::cout << "PASS profile " << pack.id << " " << (lite ? "Lite" : "Full") << std::endl;
        }
    if (packs.empty()) {
        report["passed"] = true;
        report["skipped"] = "No parametric NAM packs in open-source library";
        std::ofstream output(argv[2]);
        output << report.dump(2) << std::endl;
        std::cout << "PASS engine_profile (no parametric NAM packs in library)" << std::endl;
        return 0;
    }
    if (report["cases"].size() != 2 * packs.size() || checksum < .01)
        throw std::runtime_error("Incomplete engine profile");
    report["passed"] = true;
    std::ofstream output(argv[2]);
    output << report.dump(2) << std::endl;
    if (!output)
        throw std::runtime_error("Cannot write engine profile");
    return 0;
} catch (const std::exception &e) {
    std::cerr << "FAIL " << e.what() << std::endl;
    return 1;
}
