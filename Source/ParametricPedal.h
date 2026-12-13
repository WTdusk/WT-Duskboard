#pragma once
#include "PackLibrary.h"
#include <NAM/get_dsp.h>
#include <array>
#include <filesystem>
#include <memory>

namespace pedal {

// Zero-allocation, sample-smoothed single-instance Parametric WaveNet+FiLM processor.
// Accepts 1 audio channel + up to maxConditionControls normalized [0, 1] parameter channels.
class ParametricPedal {
  public:
    static constexpr int maxBlock = 128;

    void load(const std::filesystem::path &folder, bool lite);
    void load(const PackInfo &info, bool lite);
    void resetSmoothing(const std::array<float, maxConditionControls> &normalizedControls);
    void process(const float *input, float *output, int count,
                 const std::array<float, maxConditionControls> &targetNormalized);

    bool isLoaded() const {
        return dsp != nullptr;
    }
    int numConditionControls() const {
        return condCount;
    }
    int warmupSamples() const {
        return warmup;
    }
    const PackInfo &info() const {
        return pack;
    }

  private:
    PackInfo pack;
    std::unique_ptr<nam::DSP> dsp;
    int condCount = 0;
    int warmup = 0;
    std::array<float, maxConditionControls> smoothed{};
    std::array<std::array<float, maxBlock>, 1 + maxConditionControls> inBuffers{};
    std::array<float *, 1 + maxConditionControls> inPtrs{};
    std::array<float, maxBlock> outBuffer{};
};

} // namespace pedal
