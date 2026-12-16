#pragma once
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <numbers>
#include <memory>
#if defined(_M_X64) || defined(__SSE2__)
#include <emmintrin.h>
#endif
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
        auto table = std::make_shared<std::vector<float>>((phases + 1) * taps);
        auto &coefficients = *table;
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
        kernel = std::move(table);
    }
    template <class Emit> void push(float sample, Emit &&emit) {
        // Mirror the ring so the full convolution window is contiguous even at wrap.
        const auto write = static_cast<size_t>(received++) & (taps - 1);
        history[write] = history[write + taps] = sample;
        while (position + radius < received) {
            const double phase = fraction * phases;
            const int p = std::min(phases - 1, static_cast<int>(phase));
            const float blend = static_cast<float>(phase - p);
            const float *data = history.data() + (static_cast<size_t>(position - (radius - 1)) & (taps - 1));
            const float *row = kernel->data() + p * taps;
#if defined(_M_X64) || defined(__SSE2__)
            const auto weight = _mm_set1_ps(blend);
            auto a = _mm_setzero_ps(), b = _mm_setzero_ps();
            auto product = [&](int k) {
                const auto base = _mm_loadu_ps(row + k);
                const auto diff = _mm_sub_ps(_mm_loadu_ps(row + taps + k), base);
                return _mm_mul_ps(_mm_loadu_ps(data + k), _mm_add_ps(base, _mm_mul_ps(weight, diff)));
            };
            for (int k = 0; k < taps; k += 8) {
                a = _mm_add_ps(a, product(k));
                b = _mm_add_ps(b, product(k + 4));
            }
            const auto sum = _mm_add_ps(a, b);
            const auto pair = _mm_add_ps(sum, _mm_movehl_ps(sum, sum));
            const float result = _mm_cvtss_f32(_mm_add_ss(pair, _mm_shuffle_ps(pair, pair, 0x55)));
#else
            float result = 0;
            for (int k = 0; k < taps; ++k) {
                result += data[k] * (row[k] + blend * (row[k + taps] - row[k]));
            }
#endif
            emit(result);
            fraction += step;
            const auto advance = static_cast<std::int64_t>(fraction);
            position += advance;
            fraction -= static_cast<double>(advance);
        }
    }

  private:
    static constexpr int phases = 1024, taps = 2 * radius;
    static_assert((taps & (taps - 1)) == 0 && taps % 8 == 0);
    std::shared_ptr<const std::vector<float>> kernel;
    std::array<float, 2 * taps> history{};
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
        inputConverter = {};
        outputConverter = {};
        if (converting) {
            inputConverter.prepare(hostRate, 48000);
            outputConverter.prepare(48000, hostRate);
        }
        // Copy only freshly reset states. Each channel owns its sample history.
        inputConverterR = inputConverter;
        outputConverterR = outputConverter;
        for (auto &c : extraConverters)
            c = outputConverter;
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
