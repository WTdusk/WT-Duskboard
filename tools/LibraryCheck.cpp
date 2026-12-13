#include "ModelGrid.h"
#include "ParametricPedal.h"
#include <NAM/slimmable.h>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <new>
static thread_local bool watch = false;
static size_t allocations = 0;
void *operator new(size_t n) {
    if (watch)
        ++allocations;
    if (auto *p = std::malloc(n ? n : 1))
        return p;
    throw std::bad_alloc();
}
void *operator new[](size_t n) {
    return ::operator new(n);
}
void operator delete(void *p) noexcept {
    std::free(p);
}
void operator delete[](void *p) noexcept {
    std::free(p);
}
void operator delete(void *p, size_t) noexcept {
    std::free(p);
}
void operator delete[](void *p, size_t) noexcept {
    std::free(p);
}
static void check(bool b, const char *m) {
    if (!b)
        throw std::runtime_error(m);
}
int main(int argc, char **argv) try {
    check(argc > 1, "Pass library root");
    const auto root = std::filesystem::u8path(argv[1]);
    auto packs = pedal::discoverPacks(root);
    // This checker compares the original 306 NAM captures. IR has its own
    // matrix and real-pack host checks and must not enter the NAM loader.
    std::erase_if(packs,[](const auto &p){return !p.hasParametric;});
    check(packs.size() == 5, "Expected five packs");
    size_t total = 0;
    for (const auto &pack : packs) {
        total += pack.captures.size();
        check(std::filesystem::is_regular_file(pack.image), "Image missing");
        check(pedal::resolvePack(root, pack.id, root / "missing") == pack.folder, "ID recovery failed");
        check(pedal::resolvePack(root, "", root.parent_path() / pack.folder.filename()) == pack.folder,
              "Legacy folder recovery failed");
        for (bool lite : {true, false}) {
            pedal::ModelGrid grid;
            grid.load(pack.folder, lite);
            std::array<float, pedal::quantum> input{}, output{}, reference{};
            double energy = 0, maxError = 0;
            long long time = 0;
            const int tests = pack.continuous ? 1 : static_cast<int>(pack.captures.size());
            for (int index = 0; index < tests; ++index) {
                auto direct = nam::get_dsp(grid.info().captures[pack.continuous ? 40 : index],
                                           nam::DspLoadOptions{false});
                direct->SetPrewarmOnReset(false);
                if (auto *slim = dynamic_cast<nam::SlimmableModel *>(direct.get()))
                    slim->SetSlimmableSize(lite ? 0 : 1);
                direct->Reset(48000, pedal::quantum);
                float *ip = input.data();
                float *rp = reference.data();
                for (int n = 0; n < direct->GetPrewarmSamples(); n += pedal::quantum)
                    direct->process(&ip, &rp, std::min(pedal::quantum, direct->GetPrewarmSamples() - n));
                for (int b = 0; b < 100; ++b) {
                    for (int s = 0; s < pedal::quantum; ++s)
                        input[s] = 0.035f * std::sin(static_cast<float>(time + s) * 0.057f);
                    watch = true;
                    grid.process(input.data(), output.data(), pedal::quantum, 50, 50, 0, index);
                    watch = false;
                    direct->process(&ip, &rp, pedal::quantum);
                    time += pedal::quantum;
                    for (int s = 0; s < pedal::quantum; ++s) {
                        check(std::isfinite(output[s]), "Nonfinite output");
                        energy += output[s] * output[s];
                        if (b > 90)
                            maxError =
                                std::max(maxError, static_cast<double>(std::abs(output[s] - reference[s])));
                    }
                }
            }
            check(energy > 1.e-7, "Silent pack");
            check(maxError < 1.e-5, "Settled preset differs from official NAM");
            check(allocations == 0, "Audio allocation");
            std::cout << "PASS " << pack.id << " " << (lite ? "Lite" : "Full")
                      << " captures=" << grid.loaded() << " max_error=" << maxError
                      << " allocations=" << allocations << std::endl;

            if (pack.hasParametric) {
                pedal::ParametricPedal paramPedal;
                paramPedal.load(pack.folder, lite);
                std::array<float, pedal::maxConditionControls> cond{};
                cond.fill(0.5f);
                paramPedal.resetSmoothing(cond);
                double pEnergy = 0, maxDelta = 0, totalMs = 0, maxMs = 0;
                float prevSample = 0.f;
                constexpr int sweepBlocks = 600;
                for (int b = 0; b < sweepBlocks; ++b) {
                    const float sweep = 0.5f + 0.49f * std::sin(b * 0.04f);
                    cond[0] = sweep;
                    cond[1] = 1.f - sweep;
                    for (int s = 0; s < pedal::quantum; ++s)
                        input[s] = 0.05f * std::sin(static_cast<float>(b * pedal::quantum + s) * 0.061f);
                    const auto t0 = std::chrono::steady_clock::now();
                    watch = true;
                    paramPedal.process(input.data(), output.data(), pedal::quantum, cond);
                    watch = false;
                    const double ms =
                        std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0)
                            .count();
                    totalMs += ms;
                    maxMs = std::max(maxMs, ms);
                    for (int s = 0; s < pedal::quantum; ++s) {
                        check(std::isfinite(output[s]), "Nonfinite parametric output");
                        pEnergy += output[s] * output[s];
                        if (b > 2)
                            maxDelta = std::max(maxDelta, static_cast<double>(std::abs(output[s] - prevSample)));
                        prevSample = output[s];
                    }
                }
                check(pEnergy > 1.e-7, "Silent parametric model");
                check(allocations == 0, "Parametric audio allocation");
                std::cout << "PASS PARAMETRIC " << pack.id << " " << (lite ? "Lite" : "Full")
                          << " controls=" << paramPedal.numConditionControls()
                          << " mean_block_ms=" << (totalMs / sweepBlocks) << " max_block_ms=" << maxMs
                          << " max_step=" << maxDelta << " allocations=" << allocations << std::endl;
            }
        }
    }
    check(total == 306, "Expected 306 models");
    std::cout << "PASS five packs, 306 captures, asset discovery, stable ID and legacy path recovery"
              << std::endl;
} catch (const std::exception &e) {
    std::cerr << "FAIL: " << e.what() << std::endl;
    return 1;
}
