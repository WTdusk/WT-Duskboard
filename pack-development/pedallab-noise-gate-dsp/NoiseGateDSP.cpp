/*
 * Pedal Lab Factory Noise Gate DSP (Native ABI v2)
 * Copyright (c) 2026 Pedal Lab Factory. All rights reserved.
 *
 * Original C++17 single-knob studio/guitar noise gate with stereo-linked
 * guitar-voiced bandpass sidechain, true hysteresis + hold, program-dependent
 * adaptive release (smooth on natural sustain, tight on palm-muted stops),
 * zero latency, and click-free bypass.
 */

#include "../../Source/PedalNativeAbi.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <new>

namespace {

constexpr const char *kControlRoles[1] = {"param1"};
constexpr float kTwoPi = 6.28318530717958647692f;
constexpr float kMinLinear = 1.0e-6f; // -120 dB floor

class NoiseGateEngine {
  public:
    explicit NoiseGateEngine(double sampleRate) {
        prepare(sampleRate);
    }

    void prepare(double sampleRate) {
        sr = std::clamp(sampleRate, 8000.0, 768000.0);

        // Guitar-voiced sidechain bandpass: 110 Hz HPF + 4.8 kHz LPF
        const float hpfFc = std::min(110.0f, static_cast<float>(sr) * 0.25f);
        const float lpfFc = std::min(4800.0f, static_cast<float>(sr) * 0.42f);
        scHpfCoeff = std::exp(-kTwoPi * hpfFc / static_cast<float>(sr));
        scLpfAlpha = 1.0f - std::exp(-kTwoPi * lpfFc / static_cast<float>(sr));

        envAttackAlpha = timeToAlpha(0.00025f);     // 0.25 ms fast transient capture
        envReleaseAlpha = timeToAlpha(0.018f);      // 18 ms detector release
        slowEnvAttackAlpha = timeToAlpha(0.015f);   // 15 ms reference rise
        slowEnvReleaseAlpha = timeToAlpha(0.180f);  // 180 ms reference decay
        openAlpha = timeToAlpha(0.0005f);           // 0.5 ms transparent attack
        holdSamples = static_cast<uint32_t>(std::round(sr * 0.020)); // 20 ms hold
        bypassRampStep = 1.0f / std::max(1.0f, static_cast<float>(sr * 0.005)); // 5 ms click-free bypass

        resetState();
    }

    void resetState() {
        scHpfPrevIn = 0.0f;
        scHpfPrevOut = 0.0f;
        scLpfState = 0.0f;
        fastEnv = 0.0f;
        slowEnv = 0.0f;
        currentGrDb = 0.0f;
        bypassMix = 0.0f;
        holdRemaining = 0;
        gateState = GateState::Closed;
    }

    void process(const float *const *inputs, float *const *outputs, uint32_t frames,
                 const float *controls, uint32_t enabled, const PedalHostContext *hostContext) {
        (void)hostContext;
        if (!inputs || !outputs || !inputs[0] || !outputs[0] || frames == 0)
            return;

        const float *inL = inputs[0];
        const float *inR = inputs[1] ? inputs[1] : inputs[0];
        float *outL = outputs[0];
        float *outR = outputs[1] ? outputs[1] : outputs[0];

        const float normGate = controls ? sanitizeNorm(controls[0], 0.428571f) : 0.428571f; // default -50 dB
        const bool isEnabled = enabled != 0;
        const bool gateActive = normGate > 0.003f; // Fully counter-clockwise = wide open

        const float threshDb = -80.0f + normGate * 70.0f; // -80 .. -10 dB
        constexpr float kHysteresisDb = 4.5f;
        constexpr float kMaxReductionDb = 75.0f;
        const float closeThreshDb = threshDb - kHysteresisDb;

        // Higher threshold settings naturally tighten base release slightly for high-gain riffing
        const float baseCloseSec = 0.032f - 0.014f * normGate; // 32 ms .. 18 ms
        const float targetBypass = isEnabled ? 1.0f : 0.0f;

        for (uint32_t i = 0; i < frames; ++i) {
            const float l = std::isfinite(inL[i]) ? inL[i] : 0.0f;
            const float r = std::isfinite(inR[i]) ? inR[i] : 0.0f;

            const float mono = 0.5f * (l + r);
            const float rawPeak = std::max(std::abs(l), std::abs(r));

            const float hpOut = scHpfCoeff * (scHpfPrevOut + mono - scHpfPrevIn);
            scHpfPrevIn = mono;
            scHpfPrevOut = hpOut;
            scLpfState += scLpfAlpha * (hpOut - scLpfState);

            const float detectorIn = std::max(std::abs(scLpfState) * 1.15f, rawPeak * 0.28f);

            const float fAlpha = (detectorIn > fastEnv) ? envAttackAlpha : envReleaseAlpha;
            fastEnv += fAlpha * (detectorIn - fastEnv);

            const float sAlpha = (detectorIn > slowEnv) ? slowEnvAttackAlpha : slowEnvReleaseAlpha;
            slowEnv += sAlpha * (detectorIn - slowEnv);

            const float envDb = 20.0f * std::log10(std::max(fastEnv, kMinLinear));

            if (!gateActive) {
                gateState = GateState::Open;
                holdRemaining = 0;
            } else {
                switch (gateState) {
                case GateState::Open:
                    if (envDb < closeThreshDb) {
                        gateState = GateState::Hold;
                        holdRemaining = holdSamples;
                    }
                    break;
                case GateState::Hold:
                    if (envDb >= threshDb) {
                        gateState = GateState::Open;
                        holdRemaining = 0;
                    } else if (holdRemaining > 1) {
                        --holdRemaining;
                    } else {
                        holdRemaining = 0;
                        gateState = GateState::Closed;
                    }
                    break;
                case GateState::Closed:
                    if (envDb >= threshDb) {
                        gateState = GateState::Open;
                        holdRemaining = 0;
                    }
                    break;
                }
            }

            float targetGrDb = 0.0f;
            if (gateActive && gateState == GateState::Closed) {
                // Smooth musical downward expansion rapidly reaching full attenuation
                const float belowDb = std::max(0.0f, closeThreshDb - envDb);
                targetGrDb = std::min(kMaxReductionDb, belowDb * 3.5f + 8.0f);
            }

            // Program-dependent release: smooth on sustained tails, tight on abrupt palm-muted stops
            float closeSec = baseCloseSec;
            if (slowEnv > kMinLinear) {
                const float ratio = std::clamp(fastEnv / slowEnv, 0.0f, 1.0f);
                closeSec = baseCloseSec * (0.75f + 0.95f * ratio);
            }
            const float closeAlpha = timeToAlpha(closeSec);

            const float grAlpha = (targetGrDb < currentGrDb) ? openAlpha : closeAlpha;
            currentGrDb += grAlpha * (targetGrDb - currentGrDb);
            currentGrDb = std::clamp(currentGrDb, 0.0f, kMaxReductionDb);

            float gateGain = 1.0f;
            if (currentGrDb > 0.001f) {
                gateGain = (currentGrDb >= kMaxReductionDb - 0.5f)
                               ? 0.0f
                               : std::pow(10.0f, -0.05f * currentGrDb);
            }

            if (std::abs(targetBypass - bypassMix) <= bypassRampStep)
                bypassMix = targetBypass;
            else
                bypassMix += (targetBypass > bypassMix) ? bypassRampStep : -bypassRampStep;

            const float finalGain = 1.0f + bypassMix * (gateGain - 1.0f);
            outL[i] = l * finalGain;
            outR[i] = r * finalGain;
        }
    }

  private:
    enum class GateState { Closed, Open, Hold };

    static float sanitizeNorm(float v, float fallback) {
        return std::isfinite(v) ? std::clamp(v, 0.0f, 1.0f) : fallback;
    }

    float timeToAlpha(float seconds) const {
        const float denom = std::max(1.0f, static_cast<float>(sr) * std::max(seconds, 1.0e-5f));
        return 1.0f - std::exp(-1.0f / denom);
    }

    double sr = 48000.0;
    float scHpfCoeff = 0.985f;
    float scLpfAlpha = 0.46f;
    float envAttackAlpha = 0.08f;
    float envReleaseAlpha = 0.0012f;
    float slowEnvAttackAlpha = 0.0014f;
    float slowEnvReleaseAlpha = 0.00012f;
    float openAlpha = 0.04f;
    uint32_t holdSamples = 960;
    float bypassRampStep = 1.0f / 240.0f;

    float scHpfPrevIn = 0.0f;
    float scHpfPrevOut = 0.0f;
    float scLpfState = 0.0f;
    float fastEnv = 0.0f;
    float slowEnv = 0.0f;
    float currentGrDb = 0.0f;
    float bypassMix = 0.0f;
    uint32_t holdRemaining = 0;
    GateState gateState = GateState::Closed;
};

void *createInstance(double sampleRate, uint32_t maxFrames) {
    (void)maxFrames;
    try {
        return new NoiseGateEngine(sampleRate);
    } catch (...) {
        return nullptr;
    }
}

void destroyInstance(void *instance) {
    try {
        delete static_cast<NoiseGateEngine *>(instance);
    } catch (...) {
    }
}

void processV1(void *instance, const float *const *inputs, float *const *outputs, uint32_t frames,
               const float *normalizedControls, uint32_t enabled) {
    if (!instance)
        return;
    try {
        static_cast<NoiseGateEngine *>(instance)->process(inputs, outputs, frames, normalizedControls, enabled, nullptr);
    } catch (...) {
    }
}

void processV2(void *instance, const float *const *inputs, float *const *outputs, uint32_t frames,
               const float *normalizedControls, uint32_t enabled, const PedalHostContext *hostContext) {
    if (!instance)
        return;
    try {
        static_cast<NoiseGateEngine *>(instance)->process(inputs, outputs, frames, normalizedControls, enabled, hostContext);
    } catch (...) {
    }
}

uint32_t readDisplayCallback(void *instance, PedalDisplayState *outState) {
    (void)instance;
    (void)outState;
    return 0;
}

const PedalNativeApiV1 kApiV1 = {
    PEDAL_NATIVE_ABI_V1,
    1,
    kControlRoles,
    0.0,
    createInstance,
    destroyInstance,
    processV1,
};

const PedalNativeApiV2 kApiV2 = {
    PEDAL_NATIVE_ABI_V2,
    1,
    kControlRoles,
    0.0,
    createInstance,
    destroyInstance,
    processV1,
    processV2,
    readDisplayCallback,
};

} // namespace

#if defined(_WIN32)
#define PEDAL_EXPORT __declspec(dllexport)
#else
#define PEDAL_EXPORT
#endif

extern "C" PEDAL_EXPORT const PedalNativeApiV1 *pedal_native_get_api(uint32_t requested_abi) {
    if (requested_abi >= PEDAL_NATIVE_ABI_V2)
        return reinterpret_cast<const PedalNativeApiV1 *>(&kApiV2);
    if (requested_abi == PEDAL_NATIVE_ABI_V1)
        return &kApiV1;
    return nullptr;
}

extern "C" PEDAL_EXPORT uint32_t pedal_native_latency_48k(void) {
    return 0;
}
