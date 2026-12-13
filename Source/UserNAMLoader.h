#pragma once
#include <NAM/get_dsp.h>
#include <array>
#include <filesystem>
#include <memory>

namespace pedal {

// Zero-allocation user .nam model loader pedal engine with Input Trim,
// pre-amp Noise Gate, and switchable 3-band Bass/Mid/Treble EQ.
class UserNAMLoader {
  public:
    static constexpr int maxBlock = 128;

    struct Controls {
        float inputNorm = 0.5f;  // 0..1 -> -24..+24 dB (0.5 = 0 dB)
        float gateNorm = 0.f;    // 0..1 -> 0 = off, >0 = -90..-24 dB threshold
        float bassNorm = 0.5f;   // 0..1 -> -12..+12 dB
        float midNorm = 0.5f;    // 0..1 -> -12..+12 dB
        float trebleNorm = 0.5f; // 0..1 -> -12..+12 dB
        bool eqEnabled = true;
    };

    UserNAMLoader();
    ~UserNAMLoader();

    // Load a user .nam file off the audio thread. Empty path clears the model (pass-through).
    void load(const std::filesystem::path &namFile);
    void clear();

    bool isLoaded() const { return dsp != nullptr; }
    double expectedSampleRate() const { return modelRate; }

    void process(const float *input, float *output, int count, const Controls &controls) noexcept;

  private:
    struct Biquad {
        float b0 = 1.f, b1 = 0.f, b2 = 0.f, a1 = 0.f, a2 = 0.f;
        float z1 = 0.f, z2 = 0.f;
        void reset() noexcept { z1 = z2 = 0.f; }
        void setLowShelf(float freqHz, float gainDb, float sr) noexcept;
        void setPeak(float freqHz, float q, float gainDb, float sr) noexcept;
        void setHighShelf(float freqHz, float gainDb, float sr) noexcept;
        float tick(float x) noexcept {
            const float y = b0 * x + z1;
            z1 = b1 * x - a1 * y + z2;
            z2 = b2 * x - a2 * y;
            return y;
        }
    };

    std::unique_ptr<nam::DSP> dsp;
    double modelRate = 48000.0;

    std::array<float, maxBlock> inBuf{};
    std::array<float, maxBlock> outBuf{};
    Biquad bassFilter{}, midFilter{}, trebleFilter{};
    float smoothedInputGain = 1.f;
    float smoothedEqMix = 1.f;
    float gateEnvelope = 0.f;
    float gateGain = 1.f;
    bool gateOpen = true;
    float lastBass = -1.f;
    float lastMid = -1.f;
    float lastTreble = -1.f;
    bool initialized = false;
};

} // namespace pedal
