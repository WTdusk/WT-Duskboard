/*
 * Pedal Lab Factory Chromatic Tuner DSP (Native ABI v2)
 * Copyright (c) 2026 Pedal Lab Factory. All rights reserved.
 *
 * Pitch estimation uses an independent C++17 implementation of the YIN
 * fundamental frequency estimator (de Cheveigné & Kawahara, "YIN, a fundamental
 * frequency estimator for speech and music", JASA 111(4), 2002).
 */

#include "../../Source/PedalNativeAbi.h"

#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <new>
#include <vector>

namespace {

constexpr const char *kControlRoles[2] = {"param1", "sw1"};

struct TunerDisplaySnapshot {
    uint32_t mode = PEDAL_DISPLAY_TUNER;
    uint32_t flags = 0;
    float cents = 0.0f;
    float detectedHz = 0.0f;
    float referenceHz = 440.0f;
    int32_t midiNote = -1;
    char text[32]{};
    char subtext[32]{};
};

class TunerEngine {
  public:
    explicit TunerEngine(double sampleRate) {
        prepare(sampleRate);
    }

    void prepare(double sampleRate) {
        sr = std::clamp(sampleRate, 8000.0, 768000.0);
        // Decimate to ~16 kHz for reliable low-B0 (30.87 Hz) detection with low CPU cost.
        decimation = std::max(1, static_cast<int>(std::round(sr / 16000.0)));
        analysisSr = sr / static_cast<double>(decimation);
        lpfAlpha = 1.0f - std::exp(-6.2831853f * 1400.0f / static_cast<float>(sr));
        lpfState.fill(0.0f);
        decimCounter = 0;
        hopCounter = 0;

        // Window size W ~ 42 ms, tauMax ~ 37 ms (~27 Hz minimum)
        windowSize = std::clamp(static_cast<int>(std::round(analysisSr * 0.042)), 256, 1024);
        tauMin = std::max(4, static_cast<int>(std::floor(analysisSr / 1500.0)));
        tauMax = std::max(tauMin + 8, static_cast<int>(std::ceil(analysisSr / 27.0)));
        ringSize = windowSize + tauMax + 8;
        hopSize = std::max(64, windowSize / 4);

        for (auto &channel : rings)
            channel.assign(static_cast<size_t>(ringSize), 0.0f);
        cmndf.assign(static_cast<size_t>(tauMax + 1), 1.0f);
        ringWrite = 0;
        samplesFilled = 0;
        rmsAccum.fill(0.0);
        rmsCount = 0;
        analysisChannel = 0;
        holdCounter = 0;
        smoothedHz = 0.0f;
        publishSnapshot(false, false, false, 0.0f, 0.0f, 440.0f, -1);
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

        const float normA4 = controls ? std::clamp(controls[0], 0.0f, 1.0f) : 0.5f;
        const float refHz = 430.0f + normA4 * 20.0f;
        const bool thruMode = controls && controls[1] >= 0.5f;
        const bool isEnabled = enabled != 0;
        const bool isMuted = isEnabled && !thruMode;

        const float targetGain = isMuted ? 0.0f : 1.0f;
        const float gainStep = 1.0f / std::max(1.0f, static_cast<float>(sr * 0.005));

        for (uint32_t i = 0; i < frames; ++i) {
            const float l = std::isfinite(inL[i]) ? inL[i] : 0.0f;
            const float r = std::isfinite(inR[i]) ? inR[i] : 0.0f;
            lpfState[0] += lpfAlpha * (l - lpfState[0]);
            lpfState[1] += lpfAlpha * (r - lpfState[1]);
            rmsAccum[0] += static_cast<double>(l) * l;
            rmsAccum[1] += static_cast<double>(r) * r;
            ++rmsCount;

            if (++decimCounter >= decimation) {
                decimCounter = 0;
                rings[0][static_cast<size_t>(ringWrite)] = lpfState[0];
                rings[1][static_cast<size_t>(ringWrite)] = lpfState[1];
                ringWrite = (ringWrite + 1) % ringSize;
                if (samplesFilled < ringSize)
                    ++samplesFilled;
                if (++hopCounter >= hopSize) {
                    hopCounter = 0;
                    runPitchAnalysis(refHz, isMuted);
                }
            }

            if (std::abs(targetGain - muteGain) <= gainStep)
                muteGain = targetGain;
            else
                muteGain += (targetGain > muteGain) ? gainStep : -gainStep;

            outL[i] = l * muteGain;
            outR[i] = r * muteGain;
        }
    }

    uint32_t readDisplay(PedalDisplayState *out) const {
        if (!out)
            return 0;
        TunerDisplaySnapshot snap{};
        for (int attempt = 0; attempt < 4; ++attempt) {
            const uint32_t s1 = seq.load(std::memory_order_acquire);
            if (s1 & 1u)
                continue;
            const TunerDisplaySnapshot copy = snapshot;
            const uint32_t s2 = seq.load(std::memory_order_acquire);
            if (s1 == s2) {
                snap = copy;
                break;
            }
        }
        out->size = sizeof(PedalDisplayState);
        out->mode = snap.mode;
        out->flags = snap.flags;
        out->value_primary = snap.cents;
        out->value_secondary = snap.detectedHz;
        out->reference_hz = snap.referenceHz;
        out->midi_note = snap.midiNote;
        std::memcpy(out->text, snap.text, sizeof(out->text));
        std::memcpy(out->subtext, snap.subtext, sizeof(out->subtext));
        return 1;
    }

  private:
    void runPitchAnalysis(float refHz, bool isMuted) {
        // Follow one input so stereo phase differences cannot erase the note.
        // Keep the current input until the other channel is at least 3 dB louder.
        const auto other = 1 - analysisChannel;
        constexpr double minRms = 0.0001; // -80 dBFS
        const double minimumEnergy = minRms * minRms * rmsCount;
        if (rmsAccum[other] > std::max(minimumEnergy, 2.0 * rmsAccum[analysisChannel]))
            analysisChannel = other;
        const bool hasSignal = rmsAccum[analysisChannel] > minimumEnergy;
        rmsAccum.fill(0.0);
        rmsCount = 0;

        if (!hasSignal || samplesFilled < windowSize + tauMax) {
            if (holdCounter > 0) {
                --holdCounter;
                if (holdCounter > 0 && smoothedHz > 0.0f) {
                    updateNoteAndPublish(smoothedHz, refHz, isMuted, true);
                    return;
                }
            }
            smoothedHz = 0.0f;
            publishSnapshot(false, isMuted, false, 0.0f, 0.0f, refHz, -1);
            return;
        }

        const auto &ring = rings[analysisChannel];
        const int start = (ringWrite - (windowSize + tauMax) + ringSize) % ringSize;
        cmndf[0] = 1.0f;
        double runningSum = 0.0;

        for (int tau = 1; tau <= tauMax; ++tau) {
            double sum = 0.0;
            for (int j = 0; j < windowSize; ++j) {
                const int idxA = (start + j) % ringSize;
                const int idxB = (start + j + tau) % ringSize;
                const double d = static_cast<double>(ring[static_cast<size_t>(idxA)]) -
                                 static_cast<double>(ring[static_cast<size_t>(idxB)]);
                sum += d * d;
            }
            runningSum += sum;
            cmndf[static_cast<size_t>(tau)] = runningSum > 1e-12
                                                  ? static_cast<float>(sum * static_cast<double>(tau) / runningSum)
                                                  : 1.0f;
        }

        constexpr float kThreshold = 0.16f;
        int bestTau = -1;
        for (int tau = tauMin; tau <= tauMax; ++tau) {
            if (cmndf[static_cast<size_t>(tau)] < kThreshold) {
                while (tau + 1 <= tauMax && cmndf[static_cast<size_t>(tau + 1)] < cmndf[static_cast<size_t>(tau)])
                    ++tau;
                bestTau = tau;
                break;
            }
        }
        if (bestTau < 0) {
            float minVal = 1.0f;
            for (int tau = tauMin; tau <= tauMax; ++tau) {
                if (cmndf[static_cast<size_t>(tau)] < minVal) {
                    minVal = cmndf[static_cast<size_t>(tau)];
                    bestTau = tau;
                }
            }
            if (minVal > 0.35f)
                bestTau = -1;
        }

        if (bestTau <= 0) {
            if (holdCounter > 0) {
                --holdCounter;
                if (holdCounter > 0 && smoothedHz > 0.0f) {
                    updateNoteAndPublish(smoothedHz, refHz, isMuted, true);
                    return;
                }
            }
            smoothedHz = 0.0f;
            publishSnapshot(false, isMuted, false, 0.0f, 0.0f, refHz, -1);
            return;
        }

        float betterTau = static_cast<float>(bestTau);
        if (bestTau > 0 && bestTau < tauMax) {
            const float s0 = cmndf[static_cast<size_t>(bestTau - 1)];
            const float s1 = cmndf[static_cast<size_t>(bestTau)];
            const float s2 = cmndf[static_cast<size_t>(bestTau + 1)];
            const float denom = 2.0f * (s0 + s2 - 2.0f * s1);
            if (std::abs(denom) > 1e-9f)
                betterTau += std::clamp((s0 - s2) / denom, -0.5f, 0.5f);
        }

        const float hz = static_cast<float>(analysisSr / static_cast<double>(betterTau));
        if (hz < 27.0f || hz > 1550.0f) {
            publishSnapshot(false, isMuted, false, 0.0f, 0.0f, refHz, -1);
            return;
        }

        if (smoothedHz > 0.0f && std::abs(std::log2(hz / smoothedHz)) < 0.05f)
            smoothedHz = smoothedHz * 0.65f + hz * 0.35f;
        else
            smoothedHz = hz;

        holdCounter = 18;
        updateNoteAndPublish(smoothedHz, refHz, isMuted, true);
    }

    void updateNoteAndPublish(float hz, float refHz, bool isMuted, bool valid) {
        const double midiFloat = 69.0 + 12.0 * std::log2(static_cast<double>(hz) / static_cast<double>(refHz));
        const int midi = static_cast<int>(std::lround(midiFloat));
        const float cents = static_cast<float>((midiFloat - static_cast<double>(midi)) * 100.0);
        const bool inTune = valid && std::abs(cents) <= 3.0f;
        publishSnapshot(valid, isMuted, inTune, std::clamp(cents, -50.0f, 50.0f), hz, refHz, midi);
    }

    void publishSnapshot(bool valid, bool isMuted, bool inTune, float cents, float hz, float refHz, int32_t midi) {
        TunerDisplaySnapshot next{};
        next.mode = PEDAL_DISPLAY_TUNER;
        next.flags = (valid ? PEDAL_DISPLAY_FLAG_VALID : 0u) |
                     (isMuted ? PEDAL_DISPLAY_FLAG_MUTED : 0u) |
                     (inTune ? PEDAL_DISPLAY_FLAG_IN_TUNE : 0u);
        next.cents = cents;
        next.detectedHz = hz;
        next.referenceHz = refHz;
        next.midiNote = midi;

        static constexpr const char *kNoteNames[12] = {
            "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"
        };
        if (valid && midi >= 0) {
            const int noteIdx = ((midi % 12) + 12) % 12;
            const int octave = (midi / 12) - 1;
            std::snprintf(next.text, sizeof(next.text), "%s%d", kNoteNames[noteIdx], octave);
            std::snprintf(next.subtext, sizeof(next.subtext), "%.1f Hz", static_cast<double>(hz));
        } else {
            std::snprintf(next.text, sizeof(next.text), "--");
            std::snprintf(next.subtext, sizeof(next.subtext), "A4=%.0fHz", static_cast<double>(refHz));
        }

        seq.fetch_add(1, std::memory_order_release);
        snapshot = next;
        seq.fetch_add(1, std::memory_order_release);
    }

    double sr = 48000.0;
    double analysisSr = 12000.0;
    int decimation = 4;
    int decimCounter = 0;
    int hopCounter = 0;
    int windowSize = 512;
    int tauMin = 8;
    int tauMax = 445;
    int ringSize = 965;
    int hopSize = 128;
    float lpfAlpha = 0.17f;
    std::array<float, 2> lpfState{};
    float muteGain = 1.0f;
    std::array<double, 2> rmsAccum{};
    int rmsCount = 0;
    size_t analysisChannel = 0;
    int holdCounter = 0;
    float smoothedHz = 0.0f;
    int ringWrite = 0;
    int samplesFilled = 0;
    std::array<std::vector<float>, 2> rings;
    std::vector<float> cmndf;

    std::atomic<uint32_t> seq{0};
    TunerDisplaySnapshot snapshot{};
};

void *createInstance(double sampleRate, uint32_t maxFrames) {
    (void)maxFrames;
    try {
        return new TunerEngine(sampleRate);
    } catch (...) {
        return nullptr;
    }
}

void destroyInstance(void *instance) {
    try {
        delete static_cast<TunerEngine *>(instance);
    } catch (...) {
    }
}

void processV1(void *instance, const float *const *inputs, float *const *outputs, uint32_t frames,
               const float *normalizedControls, uint32_t enabled) {
    if (!instance)
        return;
    try {
        static_cast<TunerEngine *>(instance)->process(inputs, outputs, frames, normalizedControls, enabled, nullptr);
    } catch (...) {
    }
}

void processV2(void *instance, const float *const *inputs, float *const *outputs, uint32_t frames,
               const float *normalizedControls, uint32_t enabled, const PedalHostContext *hostContext) {
    if (!instance)
        return;
    try {
        static_cast<TunerEngine *>(instance)->process(inputs, outputs, frames, normalizedControls, enabled, hostContext);
    } catch (...) {
    }
}

uint32_t readDisplayCallback(void *instance, PedalDisplayState *outState) {
    if (!instance)
        return 0;
    try {
        return static_cast<TunerEngine *>(instance)->readDisplay(outState);
    } catch (...) {
        return 0;
    }
}

const PedalNativeApiV1 kApiV1 = {
    PEDAL_NATIVE_ABI_V1,
    2,
    kControlRoles,
    0.0,
    createInstance,
    destroyInstance,
    processV1,
};

const PedalNativeApiV2 kApiV2 = {
    PEDAL_NATIVE_ABI_V2,
    2,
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
