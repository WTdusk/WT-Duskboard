#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

namespace pedal {

// 48 kHz feedback tail. Gains at DC and Nyquist stay below unity, and the
// eight-line Hadamard matrix preserves energy before frequency damping.
class HybridReverbTail {
public:
    struct Topology {
        bool echo = false;
        float scale = 1;
        std::vector<int> onsets{0};
    };
    struct Parameters {
        std::array<float, 2> t60{}, gain{};
        float echoSamples = 4800;
    };

    explicit HybridReverbTail(const Topology &topology)
        : echo(topology.echo), onset(topology.onsets)
    {
        constexpr std::array<int, 8> base{683, 887, 1039, 1289, 1499, 1723, 1949, 2213};
        if (echo) {
            for (int i = 0; i < 2; ++i)
                lines[i].data.resize(maxEchoSamples + 2);
        } else {
            for (int i = 0; i < 8; ++i)
                lines[i].data.resize(2 * int(base[i] * topology.scale / 2) + 1);
        }
    }

    static constexpr int maxEchoSamples = 72000;
    static constexpr float maxT60 = 90.f;

    void setOnset(int lower, int upper, float mix) noexcept
    {
        onset.set(lower, upper, mix);
    }

    void set(const Parameters &p) noexcept
    {
        if (configured && p.t60 == previous.t60 && p.gain == previous.gain
                       && p.echoSamples == previous.echoSamples)
            return;
        previous = p;
        outputTarget = p.gain;
        const int count = echo ? 2 : 8;
        for (int i = 0; i < count; ++i) {
            const float time = echo ? p.echoSamples : float(lines[i].data.size());
            for (int band = 0; band < 2; ++band)
                feedbackTarget[i][band] = std::min(.99995f, std::exp(-6.90775528f * time / (48000.f * p.t60[band])));
        }
        if (!configured) {
            feedback = feedbackTarget;
            output = outputTarget;
            delay = p.echoSamples;
            configured = true;
        }
    }

    std::array<float, 2> tick(float left, float right) noexcept
    {
        const auto input = onset.tick({left, right});
        std::array<float, 2> wet{};
        if (echo) {
            delay += (previous.echoSamples - delay) * .0002f;
            const float l = lines[0].read(delay), r = lines[1].read(delay);
            lines[0].write(input[0] + damp(0, r));
            lines[1].write(input[1] + damp(1, l));
            wet = {l, r};
        } else {
            constexpr float orthogonal = .3535533905932738f;
            std::array<float, 8> v{};
            for (int i = 0; i < 8; ++i) {
                const auto &line = lines[i];
                const float x = line.data[line.pos];
                wet[0] += (i & 2) ? -x : x;
                wet[1] += (i & 4) ? -x : x;
                v[i] = damp(i, x);
            }
            for (int span = 1; span < 8; span *= 2)
                for (int start = 0; start < 8; start += 2 * span)
                    for (int i = start; i < start + span; ++i) {
                        const float a = v[i], b = v[i + span];
                        v[i] = a + b;
                        v[i + span] = a - b;
                    }
            for (int i = 0; i < 8; ++i)
                lines[i].write(orthogonal * (v[i] + input[0] + ((i & 1) ? -input[1] : input[1])));
            wet[0] *= orthogonal;
            wet[1] *= orthogonal;
        }
        for (int band = 0; band < 2; ++band)
            output[band] += (outputTarget[band] - output[band]) * smoothing;
        for (int channel = 0; channel < 2; ++channel)
            wet[channel] = shelf(wet[channel], outputLow[channel], output);
        return wet;
    }

private:
    static constexpr float smoothing = 1.f / 1440;
    static constexpr float poleFeed = .152f;
    static constexpr float nyquistLeak = poleFeed / (2.f - poleFeed);

    static float shelf(float x, float &low, const std::array<float, 2> &gain) noexcept
    {
        low += poleFeed * (x - low);
        // Normalize the one-pole split to exact low/high endpoint gains.
        return gain[1] * x + (gain[0] - gain[1]) * ((low - nyquistLeak * x) / (1.f - nyquistLeak));
    }

    float damp(int i, float x) noexcept
    {
        auto &g = feedback[i];
        for (int band = 0; band < 2; ++band)
            g[band] += (feedbackTarget[i][band] - g[band]) * smoothing;
        return shelf(x, loopLow[i], g);
    }

    struct Line {
        std::vector<float> data;
        int pos = 0;

        float read(float distance) const noexcept
        {
            const int samples = int(distance);
            const float fraction = distance - samples;
            int near = pos - samples;
            if (near < 0)
                near += int(data.size());
            const int far = near == 0 ? int(data.size()) - 1 : near - 1;
            return data[near] + fraction * (data[far] - data[near]);
        }

        void write(float x) noexcept
        {
            data[pos] = x;
            if (++pos == int(data.size()))
                pos = 0;
        }
    };

    struct InputDelay {
        explicit InputDelay(const std::vector<int> &taps)
            : delays(taps), data(*std::max_element(taps.begin(), taps.end()) + 1) {}

        void set(int lower, int upper, float mix) noexcept
        {
            if (delays.size() == 1)
                return;
            target.fill(0);
            target[lower] += 1.f - mix;
            target[upper] += mix;
            if (!initialized) {
                weight = target;
                initialized = true;
            }
        }

        std::array<float, 2> tick(std::array<float, 2> in) noexcept
        {
            data[pos] = in;
            std::array<float, 2> result{};
            if (delays.size() == 1) {
                const int read = pos - delays.front();
                result = data[read < 0 ? read + int(data.size()) : read];
            } else {
                // Fixed taps retain the shared input history. Changing Decay
                // crossfades the taps without pitching the transition delay.
                for (size_t i = 0; i < delays.size(); ++i) {
                    weight[i] += smoothing * (target[i] - weight[i]);
                    if (target[i] == 0 && weight[i] < 1.e-7f)
                        weight[i] = 0;
                    const int read = pos - delays[i];
                    const auto &sample = data[read < 0 ? read + int(data.size()) : read];
                    for (size_t c = 0; c < result.size(); ++c)
                        result[c] += weight[i] * sample[c];
                }
            }
            if (++pos == int(data.size()))
                pos = 0;
            return result;
        }
        std::vector<int> delays;
        std::vector<std::array<float, 2>> data;
        std::array<float, 9> weight{}, target{};
        int pos = 0;
        bool initialized = false;
    };

    bool echo;
    bool configured = false;
    InputDelay onset;
    Parameters previous;
    std::array<Line, 8> lines;
    std::array<std::array<float, 2>, 8> feedback{}, feedbackTarget{};
    std::array<float, 8> loopLow{};
    std::array<float, 2> output{}, outputTarget{}, outputLow{};
    float delay = 4800.f;
};

} // namespace pedal
