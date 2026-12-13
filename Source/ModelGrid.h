#pragma once
#include "PackLibrary.h"
#include <NAM/get_dsp.h>
#include <array>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <memory>
#include <vector>

namespace pedal {
constexpr int quantum = 128;
constexpr int historySize = 65536;
struct Corner {
    int index = 0;
    float weight = 0;
};
struct Cell {
    std::array<Corner, 4> corners{};
    int gainLow = 0, toneLow = 0;
};
Cell locate(float gain, float tone, int mode);
struct Capture {
    int mode, gain, tone;
    std::filesystem::path path;
};
std::vector<Capture> scan(const std::filesystem::path &);

// Initial validation implementation: preload the full pack off the audio thread.
// Inactive WaveNets catch up from finite input history with a bounded work budget.
class ModelGrid {
  public:
    void load(const std::filesystem::path &, bool lite, const std::function<bool(int)> &progress = {});
    void process(const float *input, float *output, int count, float gain, float tone, int mode,
                 int snapshot = 0);
    const PackInfo &info() const {
        return pack;
    }
    unsigned generation = 0;
    int loaded() const {
        return static_cast<int>(models.size());
    }
    int warmupSamples() const {
        return maxWarmup;
    }
    bool isCatchingUp() const {
        return catchingUp;
    }
    int activeModels() const {
        return lastModels;
    }

  private:
    struct Model {
        std::unique_ptr<nam::DSP> dsp;
        std::int64_t cursor = 0;
        int warmup = 0;
    };
    std::vector<Model> models;
    std::array<float, historySize> history{};
    std::vector<std::array<float, quantum>> rendered;
    std::array<float, quantum> workInput{}, workOutput{};
    std::vector<float> weights, targetWeights;
    std::vector<unsigned char> needed, ran;
    PackInfo pack;
    std::int64_t clock = 0;
    int maxWarmup = 0, lastModels = 0, fadeRemaining = 0;
    bool catchingUp = false;
    void run(int index, const float *input, float *output, int count);
};
} // namespace pedal
