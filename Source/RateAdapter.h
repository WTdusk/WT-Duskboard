#pragma once
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <numbers>
#include <vector>

namespace pedal {
// Streaming, band-limited conversion. Tables are built only in prepare(), never
// in the audio callback. Fractional positions persist across host block sizes.
class SincResampler {
  public:
    static constexpr int radius = 64;
    void prepare(double inputRate, double outputRate) {
        step = inputRate / outputRate;
        position = 0;
        fraction = 0;
        received = 0;
        history.fill(0);
        coefficients.resize((phases + 1) * taps);
        const double cutoff = 0.94 * std::min(1.0, outputRate / inputRate);
        for (int p = 0; p <= phases; ++p) {
            double sum = 0;
            for (int k = 0; k < taps; ++k) {
                const double x = k - (radius - 1) - static_cast<double>(p) / phases;
                const double a = std::numbers::pi * x;
                const double window = std::abs(x) >= radius ? 0.0
                                                            : 0.42 + 0.5 * std::cos(a / radius) +
                                                                  0.08 * std::cos(2 * a / radius);
                const double value = (std::abs(x) < 1.e-12 ? cutoff : std::sin(cutoff * a) / a) * window;
                coefficients[p * taps + k] = static_cast<float>(value);
                sum += value;
            }
            for (int k = 0; k < taps; ++k)
                coefficients[p * taps + k] /= static_cast<float>(sum);
        }
    }
    template <class Emit> void push(float sample, Emit &&emit) {
        history[static_cast<size_t>(received++) & (history.size() - 1)] = sample;
        while (position + radius < received) {
            const double phase = fraction * phases;
            const int p = std::min(phases - 1, static_cast<int>(phase));
            const float blend = static_cast<float>(phase - p);
            float result = 0;
            for (int k = 0; k < taps; ++k) {
                const auto index = position + k - (radius - 1);
                const float value =
                    index < 0 ? 0.f : history[static_cast<size_t>(index) & (history.size() - 1)];
                const auto offset = p * taps + k;
                result += value * (coefficients[offset] +
                                   blend * (coefficients[offset + taps] - coefficients[offset]));
            }
            emit(result);
            fraction += step;
            const auto advance = static_cast<std::int64_t>(fraction);
            position += advance;
            fraction -= static_cast<double>(advance);
        }
    }

  private:
    static constexpr int phases = 1024, taps = 2 * radius;
    std::vector<float> coefficients;
    std::array<float, 256> history{};
    std::int64_t position = 0, received = 0;
    double step = 1, fraction = 0;
};

class RateAdapter {
  public:
    void prepare(double hostRate) {
        converting = std::abs(hostRate - 48000.0) >= 0.01;
        latency = converting
                      ? static_cast<int>(std::ceil(SincResampler::radius * (1.0 + hostRate / 48000.0))) + 2
                      : 0;
        assert(latency < static_cast<int>(dry.size()));
        inputConverter.prepare(hostRate, 48000);
        inputConverterR.prepare(hostRate, 48000);
        outputConverter.prepare(48000, hostRate);
        outputConverterR.prepare(48000, hostRate);
        for (auto &c : extraConverters)
            c.prepare(48000, hostRate);
        extraQueues.resize(6);
        for (auto &q : extraQueues)
            q.fill(0);
        extraRead.fill(0);
        extraWritten.fill(latency);
        queue.fill(0);
        queueR.fill(0);
        dry.fill(0);
        dryR.fill(0);
        read = 0;
        written = latency;
        readR = 0;
        writtenR = latency;
        dryPosition = 0;
    }
    int latencySamples() const {
        return latency;
    }
    void delayDryStereo(float sampleL, float sampleR, float &outL, float &outR) {
        if (!latency) {
            outL = sampleL;
            outR = sampleR;
            return;
        }
        outL = dry[dryPosition];
        outR = dryR[dryPosition];
        dry[dryPosition] = sampleL;
        dryR[dryPosition] = sampleR;
        dryPosition = (dryPosition + 1) % latency;
    }
    float delayDry(float sample) {
        if (!latency)
            return sample;
        const float delayed = dry[dryPosition];
        dry[dryPosition] = sample;
        dryR[dryPosition] = sample;
        dryPosition = (dryPosition + 1) % latency;
        return delayed;
    }
    // Call with at most 128 host samples. Render always receives <=128 samples
    // at exactly 48 kHz; conversion continues while bypassed or awaiting a pack.
    template <class Render> void process(const float *input, float *output, int count, Render &&render) {
        assert(count >= 0 && count <= 128);
        if (!converting) {
            render(input, output, count);
            return;
        }
        int modelCount = 0;
        const auto flush = [&] {
            if (!modelCount)
                return;
            render(modelInput.data(), modelOutput.data(), modelCount);
            for (int i = 0; i < modelCount; ++i)
                outputConverter.push(modelOutput[i], [&](float value) {
                    assert(written - read < queue.size());
                    queue[static_cast<size_t>(written++) & (queue.size() - 1)] = value;
                });
            modelCount = 0;
        };
        for (int i = 0; i < count; ++i)
            inputConverter.push(input[i], [&](float value) {
                modelInput[modelCount++] = value;
                if (modelCount == 128)
                    flush();
            });
        flush();
        assert(written - read >= static_cast<unsigned>(count));
        for (int i = 0; i < count; ++i)
            output[i] = queue[static_cast<size_t>(read++) & (queue.size() - 1)];
    }

    // Mono-input -> Stereo-output 48 kHz conversion (for stereo Parallel Mixer panning!)
    template <class RenderStereo>
    void processMonoToStereo(const float *input, float *outL, float *outR, int count,
                             RenderStereo &&renderStereo) {
        processStereo(
            input, input, outL, outR, count,
            [&](const float *l, const float *, float *a, float *b, int n) { renderStereo(l, a, b, n); });
    }

    template <class Render>
    void processStereo(const float *inL, const float *inR, float *outL, float *outR, int count,
                       Render &&render) {
        std::array<float *, 8> outputs{outL, outR};
        processMulti(
            inL, inR, outputs, count,
            [&](const float *l, const float *r, const auto &out, int n) { render(l, r, out[0], out[1], n); },
            2);
    }
    template <class Render>
    void processMulti(const float *inL, const float *inR, const std::array<float *, 8> &outputs, int count,
                      Render &&render, int activeChannels = 8) {
        assert(count >= 0 && count <= 128);
        if (!converting) {
            render(inL, inR, outputs, count);
            return;
        }
        int modelCount = 0;
        const auto flush = [&] {
            if (!modelCount)
                return;
            std::array<float *, 8> out{modelOutput.data(), modelOutputR.data()};
            for (int c = 2; c < 8; ++c)
                out[c] = extraModel[c - 2].data();
            render(modelInput.data(), modelInputR.data(), out, modelCount);
            for (int i = 0; i < modelCount; ++i) {
                outputConverter.push(modelOutput[i], [&](float v) {
                    assert(written - read < queue.size());
                    queue[written++ & (queue.size() - 1)] = v;
                });
                outputConverterR.push(modelOutputR[i], [&](float v) {
                    assert(writtenR - readR < queueR.size());
                    queueR[writtenR++ & (queueR.size() - 1)] = v;
                });
                for (int c = 0; c < activeChannels - 2; ++c)
                    extraConverters[c].push(extraModel[c][i], [&](float v) {
                        assert(extraWritten[c] - extraRead[c] < extraQueues[c].size());
                        extraQueues[c][extraWritten[c]++ & (extraQueues[c].size() - 1)] = v;
                    });
            }
            modelCount = 0;
        };
        for (int i = 0; i < count; ++i) {
            const int begin = modelCount;
            inputConverter.push(inL[i], [&](float v) { modelInput[modelCount++] = v; });
            int r = begin;
            inputConverterR.push(inR[i], [&](float v) { modelInputR[r++] = v; });
            assert(r == modelCount);
            // At most two model samples per host sample for the supported rates.
            if (modelCount >= 126)
                flush();
        }
        flush();
        assert(written - read >= static_cast<unsigned>(count) &&
               writtenR - readR >= static_cast<unsigned>(count));
        for (int i = 0; i < count; ++i) {
            outputs[0][i] = queue[read++ & (queue.size() - 1)];
            outputs[1][i] = queueR[readR++ & (queueR.size() - 1)];
            for (int c = 0; c < activeChannels - 2; ++c) {
                assert(extraWritten[c] - extraRead[c] > 0);
                outputs[c + 2][i] = extraQueues[c][extraRead[c]++ & (extraQueues[c].size() - 1)];
            }
        }
    }

  private:
    SincResampler inputConverter, inputConverterR, outputConverter, outputConverterR;
    std::array<SincResampler, 6> extraConverters;
    std::vector<std::array<float, 2048>> extraQueues;
    std::array<std::array<float, 128>, 6> extraModel{};
    std::array<std::uint64_t, 6> extraRead{}, extraWritten{};
    std::array<float, 2048> queue{}, queueR{};
    std::array<float, 1024> dry{}, dryR{};
    std::array<float, 128> modelInput{}, modelInputR{}, modelOutput{}, modelOutputR{};
    std::uint64_t read = 0, written = 0, readR = 0, writtenR = 0;
    int latency = 0, dryPosition = 0;
    bool converting = false;
};
} // namespace pedal
