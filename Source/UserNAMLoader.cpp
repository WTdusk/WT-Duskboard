#include "UserNAMLoader.h"
#include <algorithm>
#include <cmath>
#include <numbers>
#include <stdexcept>

namespace pedal {
namespace {

float dbToGain(float db) noexcept {
    if (!std::isfinite(db) || db <= -96.f)
        return 0.f;
    return std::pow(10.f, std::clamp(db, -96.f, 36.f) * 0.05f);
}

} // namespace

void UserNAMLoader::Biquad::setLowShelf(float freqHz, float gainDb, float sr) noexcept {
    const float A = std::pow(10.f, std::clamp(gainDb, -15.f, 15.f) / 40.f);
    const float w0 = 2.f * std::numbers::pi_v<float> * freqHz / sr;
    const float c = std::cos(w0);
    const float s = std::sin(w0);
    const float alpha = s * 0.5f * std::sqrt((A + 1.f / A) * (1.f / 0.7071f - 1.f) + 2.f);
    const float twoSqrtAAlpha = 2.f * std::sqrt(A) * alpha;
    const float a0 = (A + 1.f) + (A - 1.f) * c + twoSqrtAAlpha;
    b0 = (A * ((A + 1.f) - (A - 1.f) * c + twoSqrtAAlpha)) / a0;
    b1 = (2.f * A * ((A - 1.f) - (A + 1.f) * c)) / a0;
    b2 = (A * ((A + 1.f) - (A - 1.f) * c - twoSqrtAAlpha)) / a0;
    a1 = (-2.f * ((A - 1.f) + (A + 1.f) * c)) / a0;
    a2 = ((A + 1.f) + (A - 1.f) * c - twoSqrtAAlpha) / a0;
}

void UserNAMLoader::Biquad::setPeak(float freqHz, float q, float gainDb, float sr) noexcept {
    const float A = std::pow(10.f, std::clamp(gainDb, -15.f, 15.f) / 40.f);
    const float w0 = 2.f * std::numbers::pi_v<float> * freqHz / sr;
    const float c = std::cos(w0);
    const float s = std::sin(w0);
    const float alpha = s / (2.f * q);
    const float a0 = 1.f + alpha / A;
    b0 = (1.f + alpha * A) / a0;
    b1 = (-2.f * c) / a0;
    b2 = (1.f - alpha * A) / a0;
    a1 = (-2.f * c) / a0;
    a2 = (1.f - alpha / A) / a0;
}

void UserNAMLoader::Biquad::setHighShelf(float freqHz, float gainDb, float sr) noexcept {
    const float A = std::pow(10.f, std::clamp(gainDb, -15.f, 15.f) / 40.f);
    const float w0 = 2.f * std::numbers::pi_v<float> * freqHz / sr;
    const float c = std::cos(w0);
    const float s = std::sin(w0);
    const float alpha = s * 0.5f * std::sqrt((A + 1.f / A) * (1.f / 0.7071f - 1.f) + 2.f);
    const float twoSqrtAAlpha = 2.f * std::sqrt(A) * alpha;
    const float a0 = (A + 1.f) - (A - 1.f) * c + twoSqrtAAlpha;
    b0 = (A * ((A + 1.f) + (A - 1.f) * c + twoSqrtAAlpha)) / a0;
    b1 = (-2.f * A * ((A - 1.f) + (A + 1.f) * c)) / a0;
    b2 = (A * ((A + 1.f) + (A - 1.f) * c - twoSqrtAAlpha)) / a0;
    a1 = (2.f * ((A - 1.f) - (A + 1.f) * c)) / a0;
    a2 = ((A + 1.f) - (A - 1.f) * c - twoSqrtAAlpha) / a0;
}

UserNAMLoader::UserNAMLoader() = default;
UserNAMLoader::~UserNAMLoader() = default;

void UserNAMLoader::clear() {
    dsp.reset();
    modelRate = 48000.0;
    bassFilter.reset();
    midFilter.reset();
    trebleFilter.reset();
    gateEnvelope = 0.f;
    gateGain = 1.f;
    gateOpen = true;
    initialized = false;
}

void UserNAMLoader::load(const std::filesystem::path &namFile) {
    if (namFile.empty()) {
        clear();
        return;
    }
    const auto cfg = nam::validate_nam_file(namFile);
    auto loaded = nam::get_dsp(cfg, nam::DspLoadOptions{false});
    if (!loaded)
        throw std::runtime_error("Failed to load NAM model");
    if (loaded->NumInputChannels() != 1 || loaded->NumOutputChannels() != 1)
        throw std::runtime_error("NAM Loader requires a standard mono (.nam) model");

    const double sr = loaded->GetExpectedSampleRate();
    modelRate = (std::isfinite(sr) && sr > 0.0) ? sr : 48000.0;

    loaded->SetPrewarmOnReset(false);
    loaded->Reset(48000.0, maxBlock);
    const int warmup = std::clamp(loaded->GetPrewarmSamples(), 0, 48000 * 2);

    inBuf.fill(0.f);
    outBuf.fill(0.f);
    float *inPtr = inBuf.data();
    float *outPtr = outBuf.data();
    for (int n = 0; n < warmup; n += maxBlock)
        loaded->process(&inPtr, &outPtr, std::min(maxBlock, warmup - n));

    dsp = std::move(loaded);
    bassFilter.reset();
    midFilter.reset();
    trebleFilter.reset();
    gateEnvelope = 0.f;
    gateGain = 1.f;
    gateOpen = true;
    initialized = false;
}

void UserNAMLoader::process(const float *input, float *output, int count, const Controls &controls) noexcept {
    if (count < 1 || count > maxBlock) {
        if (count > 0)
            std::copy_n(input, count, output);
        return;
    }

    const float inNorm = std::isfinite(controls.inputNorm) ? std::clamp(controls.inputNorm, 0.f, 1.f) : 0.5f;
    const float gateNorm = std::isfinite(controls.gateNorm) ? std::clamp(controls.gateNorm, 0.f, 1.f) : 0.f;
    const float bassNorm = std::isfinite(controls.bassNorm) ? std::clamp(controls.bassNorm, 0.f, 1.f) : 0.5f;
    const float midNorm = std::isfinite(controls.midNorm) ? std::clamp(controls.midNorm, 0.f, 1.f) : 0.5f;
    const float trebleNorm = std::isfinite(controls.trebleNorm) ? std::clamp(controls.trebleNorm, 0.f, 1.f) : 0.5f;

    const float targetInGain = dbToGain((inNorm - 0.5f) * 48.f); // -24 .. +24 dB
    const float targetEqMix = controls.eqEnabled ? 1.f : 0.f;

    if (!initialized) {
        smoothedInputGain = targetInGain;
        smoothedEqMix = targetEqMix;
        initialized = true;
    }

    if (std::abs(bassNorm - lastBass) > 1e-4f) {
        lastBass = bassNorm;
        bassFilter.setLowShelf(100.f, (bassNorm - 0.5f) * 24.f, 48000.f);
    }
    if (std::abs(midNorm - lastMid) > 1e-4f) {
        lastMid = midNorm;
        midFilter.setPeak(800.f, 0.8f, (midNorm - 0.5f) * 24.f, 48000.f);
    }
    if (std::abs(trebleNorm - lastTreble) > 1e-4f) {
        lastTreble = trebleNorm;
        trebleFilter.setHighShelf(3500.f, (trebleNorm - 0.5f) * 24.f, 48000.f);
    }

    const bool gateActive = gateNorm > 0.005f;
    const float openThreshDb = -90.f + gateNorm * 66.f; // -90 .. -24 dB
    const float openThresh = dbToGain(openThreshDb);
    const float closeThresh = openThresh * 0.5f; // 6 dB hysteresis
    constexpr float envAttack = 1.f - 0.993f;    // ~3 ms
    constexpr float envRelease = 1.f - 0.9994f;  // ~35 ms
    constexpr float gateAttack = 1.f / 72.f;     // 1.5 ms
    constexpr float gateRelease = 1.f / 3840.f;  // 80 ms

    constexpr float gainSmooth = 1.f / 480.f;
    for (int i = 0; i < count; ++i) {
        const float x = std::isfinite(input[i]) ? input[i] : 0.f;
        const float absX = std::abs(x);
        gateEnvelope += (absX > gateEnvelope ? envAttack : envRelease) * (absX - gateEnvelope);

        if (gateActive) {
            if (gateOpen) {
                if (gateEnvelope < closeThresh)
                    gateOpen = false;
            } else {
                if (gateEnvelope > openThresh)
                    gateOpen = true;
            }
            const float targetGate = gateOpen ? 1.f : 0.f;
            const float step = (targetGate > gateGain) ? gateAttack : gateRelease;
            gateGain += std::clamp(targetGate - gateGain, -step, step);
        } else {
            gateOpen = true;
            gateGain += std::clamp(1.f - gateGain, -gateAttack, gateAttack);
        }

        smoothedInputGain += (targetInGain - smoothedInputGain) * gainSmooth;
        inBuf[i] = x * gateGain * smoothedInputGain;
    }

    if (dsp) {
        float *inPtr = inBuf.data();
        float *outPtr = outBuf.data();
        dsp->process(&inPtr, &outPtr, count);
    } else {
        std::copy_n(inBuf.data(), count, outBuf.data());
    }

    constexpr float eqStep = 1.f / 480.f;
    for (int i = 0; i < count; ++i) {
        smoothedEqMix += std::clamp(targetEqMix - smoothedEqMix, -eqStep, eqStep);
        const float raw = std::isfinite(outBuf[i]) ? outBuf[i] : 0.f;
        const float shaped = trebleFilter.tick(midFilter.tick(bassFilter.tick(raw)));
        const float y = raw + smoothedEqMix * (shaped - raw);
        output[i] = std::isfinite(y) ? y : 0.f;
    }
}

} // namespace pedal
