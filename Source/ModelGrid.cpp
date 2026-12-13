#include "ModelGrid.h"
#include <NAM/slimmable.h>
#include <algorithm>
#include <cmath>
#include <regex>
#include <stdexcept>

namespace pedal {
namespace {
constexpr std::array<int, 10> gains{0, 15, 30, 40, 50, 60, 70, 85, 90, 99};
constexpr std::array<int, 9> tones{0, 15, 30, 40, 50, 60, 70, 85, 99};
void requireFiniteModel(const nlohmann::json &model) {
    const auto architecture = model.at("architecture").get<std::string>();
    if (architecture == "WaveNet")
        return;
    if (architecture == "SlimmableContainer") {
        for (const auto &submodel : model.at("config").at("submodels"))
            requireFiniteModel(submodel.at("model"));
        return;
    }
    throw std::runtime_error("This version requires WaveNet captures for finite-history switching");
}
template <size_t N> int interval(const std::array<int, N> &values, float value) {
    return std::clamp(
        static_cast<int>(std::upper_bound(values.begin(), values.end(), value) - values.begin()) - 1, 0,
        static_cast<int>(N) - 2);
}
} // namespace
Cell locate(float gain, float tone, int mode) {
    gain = std::isfinite(gain) ? std::clamp(gain, 0.f, 99.f) : 0.f;
    tone = std::isfinite(tone) ? std::clamp(tone, 0.f, 99.f) : 0.f;
    const int g = interval(gains, gain), t = interval(tones, tone), base = std::clamp(mode, 0, 1) * 90;
    const float u = (gain - gains[g]) / static_cast<float>(gains[g + 1] - gains[g]);
    const float v = (tone - tones[t]) / static_cast<float>(tones[t + 1] - tones[t]);
    return {{{{base + g * 9 + t, (1 - u) * (1 - v)},
              {base + (g + 1) * 9 + t, u * (1 - v)},
              {base + g * 9 + t + 1, (1 - u) * v},
              {base + (g + 1) * 9 + t + 1, u * v}}},
            g,
            t};
}
std::vector<Capture> scan(const std::filesystem::path &folder) {
    const std::regex pattern(R"(^BD (Standard|Custom) Gain_(\d+)% Tone_(\d+)%\.nam$)");
    std::array<std::filesystem::path, 180> paths{};
    for (const auto &entry : std::filesystem::directory_iterator(folder)) {
        if (!entry.is_regular_file())
            continue;
        std::smatch match;
        const auto name = entry.path().filename().string();
        if (!std::regex_match(name, match, pattern))
            continue;
        const int mode = match[1] == "Custom" ? 1 : 0, g = std::stoi(match[2]), t = std::stoi(match[3]);
        auto gi = std::find(gains.begin(), gains.end(), g);
        auto ti = std::find(tones.begin(), tones.end(), t);
        if (gi == gains.end() || ti == tones.end())
            throw std::runtime_error("Unknown capture coordinate: " + name);
        const auto index =
            mode * 90 + static_cast<int>(gi - gains.begin()) * 9 + static_cast<int>(ti - tones.begin());
        if (!paths[index].empty())
            throw std::runtime_error("Duplicate capture coordinate: " + name);
        paths[index] = entry.path();
    }
    std::vector<Capture> result;
    for (int i = 0; i < 180; ++i) {
        if (paths[i].empty())
            throw std::runtime_error("Incomplete BD-2w grid; missing coordinate index " + std::to_string(i));
        result.push_back({i / 90, gains[(i % 90) / 9], tones[i % 9], paths[i]});
    }
    return result;
}
void ModelGrid::load(const std::filesystem::path &folder, bool lite,
                     const std::function<bool(int)> &progress) {
    pack = inspectPack(folder);
    if (pack.continuous) {
        pack.captures.clear();
        for (const auto &capture : scan(folder))
            pack.captures.push_back(capture.path);
    }
    const auto size = pack.captures.size();
    models.clear();
    models.reserve(size);
    rendered.resize(size);
    weights.assign(size, 0);
    targetWeights.assign(size, 0);
    needed.assign(size, 0);
    ran.assign(size, 0);
    maxWarmup = 0;
    clock = 0;
    fadeRemaining = 0;
    history.fill(0);
    for (const auto &capture : pack.captures) {
        const auto configuration = nam::validate_nam_file(capture);
        requireFiniteModel(configuration);
        auto dsp = nam::get_dsp(configuration, nam::DspLoadOptions{false});
        if (dsp->GetExpectedSampleRate() != 48000 || dsp->NumInputChannels() != 1 ||
            dsp->NumOutputChannels() != 1)
            throw std::runtime_error("This prototype requires mono 48 kHz models");
        dsp->SetPrewarmOnReset(false);
        if (auto *slim = dynamic_cast<nam::SlimmableModel *>(dsp.get()))
            slim->SetSlimmableSize(lite ? 0.0 : 1.0);
        dsp->Reset(48000, quantum);
        const int warmup = dsp->GetPrewarmSamples();
        if (warmup + quantum * 8 >= historySize)
            throw std::runtime_error("Model history exceeds prototype capacity");
        maxWarmup = std::max(maxWarmup, warmup);
        // Settle silence before the first real sample, off the audio thread.
        std::array<float, quantum> zeros{}, discard{};
        float *in = zeros.data();
        float *out = discard.data();
        for (int n = 0; n < warmup; n += quantum)
            dsp->process(&in, &out, std::min(quantum, warmup - n));
        models.push_back({std::move(dsp), 0, warmup});
        if (progress && !progress(static_cast<int>(models.size())))
            throw std::runtime_error("Loading cancelled");
    }
    weights[pack.continuous ? locate(50, 50, 0).corners[0].index : 0] = 1;
    targetWeights = weights;
}
void ModelGrid::run(int index, const float *input, float *output, int count) {
    auto *in = const_cast<float *>(input);
    auto *out = output;
    models[index].dsp->process(&in, &out, count);
}
void ModelGrid::process(const float *input, float *output, int count, float gain, float tone, int mode,
                        int snapshot) {
    if (models.empty() || count <= 0 || count > quantum) {
        if (count > 0)
            std::copy_n(input, count, output);
        return;
    }
    const int size = static_cast<int>(models.size());
    auto cell = locate(gain, tone, mode);
    if (!pack.continuous)
        cell.corners = {{{std::clamp(snapshot, 0, size - 1), 1.f}, {0, 0}, {0, 0}, {0, 0}}};
    const auto end = clock + count;
    for (int i = 0; i < count; ++i)
        history[static_cast<size_t>(clock + i) % historySize] = input[i];
    std::fill(needed.begin(), needed.end(), 0);
    std::fill(ran.begin(), ran.end(), 0);
    if (fadeRemaining > 0) {
        for (int i = 0; i < size; ++i)
            needed[i] = targetWeights[i] > 0;
    } else
        for (const auto &corner : cell.corners)
            if (corner.weight > 0)
                needed[corner.index] = true;
    lastModels = 0;
    // Keep the sounding bank and any already-current destination models current.
    for (int i = 0; i < size; ++i)
        if (weights[i] > 1.e-7f || (needed[i] && models[i].cursor == clock)) {
            run(i, input, rendered[i].data(), count);
            models[i].cursor = end;
            ran[i] = true;
            ++lastModels;
        }
    // At most one stale model is caught up per block; no allocation/reset/file IO.
    // Replay is bounded to 4x the input block. A finite WaveNet receptive field
    // overwrites its stale state before it is allowed into the mix.
    for (int i = 0; i < size; ++i)
        if (needed[i] && models[i].cursor < end) {
            auto &model = models[i];
            model.cursor = std::max(model.cursor, clock - model.warmup);
            int budget = count * 4;
            while (model.cursor < end && budget > 0) {
                const int n = static_cast<int>(std::min<std::int64_t>({quantum, end - model.cursor, budget}));
                for (int k = 0; k < n; ++k)
                    workInput[k] = history[static_cast<size_t>(model.cursor + k + historySize) % historySize];
                run(i, workInput.data(), workOutput.data(), n);
                model.cursor += n;
                budget -= n;
            }
            // Its current block will be rendered in full next time; do not mix partial output.
            break;
        }
    catchingUp = false;
    for (int i = 0; i < size; ++i)
        if (needed[i] && !ran[i])
            catchingUp = true;
    if (fadeRemaining == 0 && !catchingUp) {
        std::fill(targetWeights.begin(), targetWeights.end(), 0.f);
        for (const auto &corner : cell.corners)
            targetWeights[corner.index] += corner.weight;
        bool changed = false;
        for (int i = 0; i < size; ++i)
            changed = changed || std::abs(targetWeights[i] - weights[i]) > 1.e-7f;
        if (changed)
            fadeRemaining = 720; // 15 ms, finite fade bounds active model count to eight.
    }
    std::array<int, 8> active{};
    int activeCount = 0;
    for (int i = 0; i < size; ++i)
        if (ran[i] && (weights[i] > 0 || targetWeights[i] > 0))
            active[activeCount++] = i;
    for (int s = 0; s < count; ++s) {
        float sum = 0;
        for (int a = 0; a < activeCount; ++a) {
            const int i = active[a];
            if (fadeRemaining > 0)
                weights[i] += (targetWeights[i] - weights[i]) / static_cast<float>(fadeRemaining);
            sum += weights[i] * rendered[i][s];
        }
        output[s] = std::isfinite(sum) ? sum : 0.f;
        if (fadeRemaining > 0 && --fadeRemaining == 0)
            std::copy(targetWeights.begin(), targetWeights.end(), weights.begin());
    }
    clock = end;
}
} // namespace pedal
