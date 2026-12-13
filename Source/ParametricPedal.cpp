#include "ParametricPedal.h"
#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace pedal {

void ParametricPedal::load(const std::filesystem::path &folder, bool lite) {
    load(inspectPack(folder), lite);
}

void ParametricPedal::load(const PackInfo &info, bool lite) {
    pack = info;
    if (!pack.hasParametric)
        throw std::runtime_error("Pack does not have a parametric model");

    const auto &modelPath = lite ? pack.parametricLite : pack.parametricFull;
    const auto cfg = nam::validate_nam_file(modelPath);
    auto loaded = nam::get_dsp(cfg, nam::DspLoadOptions{false});
    if (!loaded)
        throw std::runtime_error("Failed to instantiate parametric NAM model");
    if (loaded->GetExpectedSampleRate() != 48000.0 || loaded->NumOutputChannels() != 1)
        throw std::runtime_error("Parametric NAM model must be 48 kHz mono output");

    const int inCh = loaded->NumInputChannels();
    if (inCh < 1 || inCh > 1 + maxConditionControls)
        throw std::runtime_error("Parametric NAM model input channels out of supported range");

    condCount = inCh - 1;
    const auto controlCount = std::count_if(pack.controls.begin(), pack.controls.end(),
                                            [](const auto &c) { return c.kind != ControlKind::PostLevelDb; });
    if (controlCount != condCount)
        throw std::runtime_error("Model conditioning channels do not match pack controls");
    loaded->SetPrewarmOnReset(false);
    loaded->Reset(48000.0, maxBlock);
    warmup = loaded->GetPrewarmSamples();

    for (size_t i = 0; i < inPtrs.size(); ++i) {
        inBuffers[i].fill(0.f);
        inPtrs[i] = inBuffers[i].data();
    }

    // Settle initial state at default knob coordinates off the audio thread
    int ci = 0;
    for (const auto &ctrl : pack.controls) {
        if (ctrl.kind == ControlKind::PostLevelDb)
            continue;
        if (ci < condCount) {
            const float span = std::max(1.e-6f, ctrl.maxValue - ctrl.minValue);
            const float norm = std::clamp((ctrl.defaultValue - ctrl.minValue) / span, 0.f, 1.f);
            smoothed[ci] = norm;
            inBuffers[1 + ci].fill(norm);
            ++ci;
        }
    }
    outBuffer.fill(0.f);
    float *outPtr = outBuffer.data();
    for (int n = 0; n < warmup; n += maxBlock)
        loaded->process(inPtrs.data(), &outPtr, std::min(maxBlock, warmup - n));

    dsp = std::move(loaded);
}

void ParametricPedal::resetSmoothing(const std::array<float, maxConditionControls> &normalizedControls) {
    for (int c = 0; c < condCount; ++c) {
        const float v =
            std::isfinite(normalizedControls[c]) ? std::clamp(normalizedControls[c], 0.f, 1.f) : 0.5f;
        smoothed[c] = v;
    }
}

void ParametricPedal::process(const float *input, float *output, int count,
                              const std::array<float, maxConditionControls> &targetNormalized) {
    if (!dsp || count <= 0 || count > maxBlock) {
        if (count > 0)
            std::copy_n(input, count, output);
        return;
    }

    // One-pole 12 ms smoothing at 48 kHz (alpha ~= 1 / 576) prevents zipper noise on rapid knob sweeps
    constexpr float smoothAlpha = 1.f / 576.f;
    std::copy_n(input, count, inBuffers[0].data());
    for (int c = 0; c < condCount; ++c) {
        const float target =
            std::isfinite(targetNormalized[c]) ? std::clamp(targetNormalized[c], 0.f, 1.f) : smoothed[c];
        float cur = smoothed[c];
        auto &buf = inBuffers[1 + c];
        if (std::abs(target - cur) < 1.e-6f) {
            cur = target;
            std::fill_n(buf.data(), count, cur);
        } else {
            for (int s = 0; s < count; ++s) {
                cur += smoothAlpha * (target - cur);
                buf[s] = cur;
            }
        }
        smoothed[c] = cur;
    }

    float *outPtr = outBuffer.data();
    dsp->process(inPtrs.data(), &outPtr, count);
    for (int s = 0; s < count; ++s)
        output[s] = std::isfinite(outBuffer[s]) ? outBuffer[s] : 0.f;
}

} // namespace pedal
