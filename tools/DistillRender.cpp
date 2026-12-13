#include <NAM/dsp.h>
#include <NAM/get_dsp.h>
#include <NAM/slimmable.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <numbers>
#include <random>
#include <string>
#include <vector>

namespace {
// Generate a diverse 48 kHz mono guitar-like & calibration excitation corpus:
// - Realistic plucked multi-harmonic notes with varying velocity, pick attack, palm-mute decay, vibrato/bends
// - Dyads / power chords / open chords (critical for intermodulation distortion!)
// - Logarithmic sine sweeps at multiple amplitudes (critical for frequency & phase response!)
// - Dynamic amplitude ramps and transient bursts + silence tails
std::vector<float> generateExcitation(int totalSamples, uint32_t seed = 20261112) {
    constexpr double sr = 48000.0;
    std::vector<float> out(totalSamples, 0.0f);
    std::mt19937 rng(seed);
    std::uniform_real_distribution<double> uni(0.0, 1.0);

    auto renderNote = [&](int start, int length, double freq, double amp, double muteFactor, double bendSemis) {
        if (start >= totalSamples)
            return;
        const int end = std::min(totalSamples, start + length);
        const int numHarmonics = std::min(28, static_cast<int>((sr * 0.44) / freq));
        std::vector<double> phases(numHarmonics);
        for (int h = 0; h < numHarmonics; ++h)
            phases[h] = uni(rng) * 2.0 * std::numbers::pi;

        const double pickPos = 0.11 + 0.18 * uni(rng);
        for (int i = start; i < end; ++i) {
            const double t = (i - start) / sr;
            const double bend = bendSemis * 0.5 * (1.0 - std::cos(std::min(1.0, t * 2.5) * std::numbers::pi));
            const double vibrato = (t > 0.18 ? 0.08 * std::sin(2.0 * std::numbers::pi * 5.6 * (t - 0.18)) : 0.0);
            const double instFreq = freq * std::pow(2.0, (bend + vibrato) / 12.0);
            const double attack = 1.0 - std::exp(-t / (0.0008 + 0.0025 * uni.min()));
            double sample = 0.0;
            for (int h = 1; h <= numHarmonics; ++h) {
                const double hf = instFreq * h;
                if (hf >= sr * 0.45)
                    break;
                // Plucked stringcomb + high-harmonic damping (faster decay on upper harmonics and palm mutes)
                const double comb = std::abs(std::sin(std::numbers::pi * h * pickPos)) + 0.15;
                const double decayRate = (1.1 + 3.5 * muteFactor) * (1.0 + 0.22 * h * h * (0.25 + muteFactor));
                const double env = std::exp(-t * decayRate);
                const double harmAmp = (comb / std::pow(static_cast<double>(h), 0.85)) * env;
                phases[h - 1] += 2.0 * std::numbers::pi * hf / sr;
                sample += harmAmp * std::sin(phases[h - 1]);
            }
            // Pick transient click
            if (t < 0.006) {
                const double pickEnv = std::exp(-t / 0.0012);
                sample += 0.35 * (uni(rng) * 2.0 - 1.0) * pickEnv * (1.0 - 0.5 * muteFactor);
            }
            out[i] += static_cast<float>(amp * attack * sample * 0.42);
        }
    };

    // Standard guitar pitches (E2 = 82.41 Hz up to E5 = 659.25 Hz)
    const double midiBase[] = {40, 43, 45, 47, 50, 52, 55, 57, 59, 62, 64, 67, 69, 71, 74, 76};
    int cursor = static_cast<int>(0.05 * sr);

    // Section 1 (0..62%): Guitar phrases, single notes, palm mutes, dyads, open chords across dynamics
    const int sec1End = static_cast<int>(totalSamples * 0.62);
    while (cursor < sec1End) {
        const double mode = uni(rng);
        // Log-uniform amplitude from very clean (-42 dBFS) to hot humbucker/boosted hit (-2 dBFS)
        const double db = -40.0 + 38.0 * uni(rng);
        const double amp = std::pow(10.0, db / 20.0);
        const int durSamples = static_cast<int>((0.12 + 0.95 * uni(rng)) * sr);
        const double mute = uni(rng) < 0.28 ? (0.5 + 0.5 * uni(rng)) : 0.0;

        if (mode < 0.42) {
            const double m = midiBase[rng() % 16] + (rng() % 5);
            const double bend = (uni(rng) < 0.25) ? (uni(rng) < 0.5 ? 2.0 : 1.0) : 0.0;
            renderNote(cursor, durSamples, 440.0 * std::pow(2.0, (m - 69.0) / 12.0), amp, mute, bend);
        } else if (mode < 0.75) {
            const double root = 40 + (rng() % 18);
            const double iv1 = (uni(rng) < 0.65) ? 7.0 : (uni(rng) < 0.5 ? 4.0 : 3.0);
            renderNote(cursor, durSamples, 440.0 * std::pow(2.0, (root - 69.0) / 12.0), amp * 0.65, mute, 0.0);
            renderNote(cursor + static_cast<int>(0.004 * sr), durSamples,
                       440.0 * std::pow(2.0, (root + iv1 - 69.0) / 12.0), amp * 0.58, mute, 0.0);
            if (uni(rng) < 0.6)
                renderNote(cursor + static_cast<int>(0.008 * sr), durSamples,
                           440.0 * std::pow(2.0, (root + 12.0 - 69.0) / 12.0), amp * 0.48, mute, 0.0);
        } else {
            const double offsets[] = {0, 7, 12, 16, 19, 24};
            const double root = 40 + (rng() % 10);
            for (int s = 0; s < 6; ++s) {
                renderNote(cursor + static_cast<int>(s * 0.011 * sr), durSamples,
                           440.0 * std::pow(2.0, (root + offsets[s] - 69.0) / 12.0), amp * 0.34, mute * 0.4, 0.0);
            }
        }
        cursor += static_cast<int>(durSamples * (0.45 + 0.65 * uni(rng)));
    }

    // Section 2 (62%..82%): Multi-level logarithmic sine sweeps + two-tone intermodulation sweeps
    const int sec2End = static_cast<int>(totalSamples * 0.82);
    const double sweepLevels[] = {0.015, 0.06, 0.18, 0.45, 0.80};
    const int sweepLen = (sec2End - cursor) / 5;
    for (int k = 0; k < 5 && cursor + sweepLen <= sec2End; ++k) {
        double phase1 = 0.0, phase2 = 0.0;
        for (int i = 0; i < sweepLen; ++i) {
            const double p = static_cast<double>(i) / sweepLen;
            const double f1 = 45.0 * std::pow(12000.0 / 45.0, p);
            const double f2 = f1 * 1.4983;
            const double win = std::sin(std::numbers::pi * std::min(1.0, p * 20.0) * 0.5) *
                               std::sin(std::numbers::pi * std::min(1.0, (1.0 - p) * 20.0) * 0.5);
            phase1 += 2.0 * std::numbers::pi * f1 / sr;
            phase2 += 2.0 * std::numbers::pi * f2 / sr;
            const double s = (k % 2 == 0) ? std::sin(phase1) : (0.65 * std::sin(phase1) + 0.35 * std::sin(phase2));
            out[cursor + i] += static_cast<float>(sweepLevels[k] * win * s);
        }
        cursor += sweepLen;
    }

    // Section 3 (82%..88%): Filtered transient bursts
    const int sec3End = static_cast<int>(totalSamples * 0.88);
    double lpState = 0.0;
    while (cursor < sec3End) {
        const int burst = std::min(sec3End - cursor, static_cast<int>((0.04 + 0.18 * uni(rng)) * sr));
        const double amp = 0.01 + 0.45 * uni(rng) * uni(rng);
        const double alpha = 0.05 + 0.45 * uni(rng);
        for (int i = 0; i < burst; ++i) {
            const double env = std::exp(-3.5 * i / burst);
            const double white = uni(rng) * 2.0 - 1.0;
            lpState += alpha * (white - lpState);
            out[cursor + i] += static_cast<float>(amp * env * lpState);
        }
        cursor += burst + static_cast<int>((0.02 + 0.08 * uni(rng)) * sr);
    }

    // Section 4 (88%..100%): Held-out validation guitar riffs, chords, palm mutes & dynamic swells!
    cursor = static_cast<int>(totalSamples * 0.90) + static_cast<int>(0.05 * sr);
    const int sec4End = totalSamples - static_cast<int>(0.20 * sr);
    while (cursor < sec4End) {
        const double mode = uni(rng);
        const double db = -36.0 + 34.0 * uni(rng);
        const double amp = std::pow(10.0, db / 20.0);
        const int durSamples = static_cast<int>((0.18 + 0.75 * uni(rng)) * sr);
        const double mute = uni(rng) < 0.25 ? 0.65 : 0.0;
        const double root = midiBase[rng() % 16];
        if (mode < 0.5) {
            renderNote(cursor, durSamples, 440.0 * std::pow(2.0, (root - 69.0) / 12.0), amp, mute, 1.0);
        } else {
            renderNote(cursor, durSamples, 440.0 * std::pow(2.0, (root - 69.0) / 12.0), amp * 0.62, mute, 0.0);
            renderNote(cursor + static_cast<int>(0.005 * sr), durSamples,
                       440.0 * std::pow(2.0, (root + 7.0 - 69.0) / 12.0), amp * 0.55, mute, 0.0);
            renderNote(cursor + static_cast<int>(0.010 * sr), durSamples,
                       440.0 * std::pow(2.0, (root + 12.0 - 69.0) / 12.0), amp * 0.45, mute, 0.0);
        }
        cursor += static_cast<int>(durSamples * 0.6);
    }

    // Soft safety clamp at +-0.98
    for (float &v : out)
        v = std::clamp(v, -0.98f, 0.98f);
    return out;
}

void renderModel(const std::filesystem::path &namPath, bool fullQuality, const std::vector<float> &input,
                 std::vector<float> &output) {
    auto dsp = nam::get_dsp(namPath, nam::DspLoadOptions{false});
    if (!dsp)
        throw std::runtime_error("Failed to load: " + namPath.string());
    dsp->SetPrewarmOnReset(false);
    if (auto *slim = dynamic_cast<nam::SlimmableModel *>(dsp.get()))
        slim->SetSlimmableSize(fullQuality ? 1.0 : 0.0);
    constexpr int blockSize = 128;
    dsp->Reset(48000.0, blockSize);

    std::vector<float> zeroIn(blockSize, 0.0f), discardOut(blockSize, 0.0f);
    float *zin = zeroIn.data();
    float *zout = discardOut.data();
    const int warmup = dsp->GetPrewarmSamples();
    for (int n = 0; n < warmup; n += blockSize)
        dsp->process(&zin, &zout, std::min(blockSize, warmup - n));

    output.resize(input.size());
    std::vector<float> inBuf(blockSize), outBuf(blockSize);
    float *ip = inBuf.data();
    float *op = outBuf.data();
    for (size_t pos = 0; pos < input.size(); pos += blockSize) {
        const int n = static_cast<int>(std::min<size_t>(blockSize, input.size() - pos));
        std::copy_n(input.data() + pos, n, inBuf.data());
        dsp->process(&ip, &op, n);
        std::copy_n(outBuf.data(), n, output.data() + pos);
    }
}
} // namespace

#ifdef _WIN32
#include <windows.h>
#include <shellapi.h>
#endif

int main(int argc, char **argv) try {
    std::vector<std::filesystem::path> uArgs;
#ifdef _WIN32
    int wargc = 0;
    if (wchar_t **wargv = CommandLineToArgvW(GetCommandLineW(), &wargc)) {
        for (int i = 0; i < wargc; ++i)
            uArgs.emplace_back(wargv[i]);
        LocalFree(wargv);
    }
#endif
    if (uArgs.empty()) {
        for (int i = 0; i < argc; ++i)
            uArgs.emplace_back(std::filesystem::u8path(argv[i]));
    }
    if (uArgs.size() < 4) {
        std::cerr << "Usage:\n"
                  << "  PedalDistillRender --generate-input <out_f32.bin> <seconds>\n"
                  << "  PedalDistillRender --render-list <list.txt> <in_f32.bin> <out_matrix_f32.bin> [--lite]\n"
                  << "  PedalDistillRender --eval-parametric <parametric.nam> <in_cond_f32.bin> <num_channels> <out_f32.bin>\n";
        return 1;
    }
    const std::string cmd = uArgs[1].string();
    if (cmd == "--generate-input") {
        const std::filesystem::path outPath = uArgs[2];
        const double seconds = std::stod(uArgs[3].string());
        const int samples = static_cast<int>(seconds * 48000.0);
        const auto audio = generateExcitation(samples);
        std::ofstream out(outPath, std::ios::binary);
        if (!out)
            throw std::runtime_error("Cannot open output file");
        out.write(reinterpret_cast<const char *>(audio.data()),
                  static_cast<std::streamsize>(audio.size() * sizeof(float)));
        std::cout << "Generated " << samples << " samples (" << seconds << "s) -> " << outPath.string() << "\n";
        return 0;
    }
    if (cmd == "--render-list") {
        if (uArgs.size() < 5)
            throw std::runtime_error("Missing arguments for --render-list");
        const auto listPath = uArgs[2];
        const auto inPath = uArgs[3];
        const auto outPath = uArgs[4];
        const bool fullQuality = !(uArgs.size() > 5 && uArgs[5].string() == "--lite");

        std::ifstream inFile(inPath, std::ios::binary | std::ios::ate);
        if (!inFile)
            throw std::runtime_error("Cannot read input binary");
        const size_t numBytes = static_cast<size_t>(inFile.tellg());
        inFile.seekg(0);
        std::vector<float> input(numBytes / sizeof(float));
        inFile.read(reinterpret_cast<char *>(input.data()), static_cast<std::streamsize>(numBytes));

        std::ifstream listFile(listPath);
        if (!listFile)
            throw std::runtime_error("Cannot read model list");
        std::vector<std::filesystem::path> models;
        std::string line;
        while (std::getline(listFile, line)) {
            if (!line.empty() && line.back() == '\r')
                line.pop_back();
            if (!line.empty())
                models.push_back(std::filesystem::u8path(line));
        }

        std::ofstream outFile(outPath, std::ios::binary);
        if (!outFile)
            throw std::runtime_error("Cannot open output matrix file");

        std::vector<float> rendered;
        for (size_t i = 0; i < models.size(); ++i) {
            renderModel(models[i], fullQuality, input, rendered);
            outFile.write(reinterpret_cast<const char *>(rendered.data()),
                          static_cast<std::streamsize>(rendered.size() * sizeof(float)));
            if ((i + 1) % 10 == 0 || i + 1 == models.size())
                std::cout << "Rendered " << (i + 1) << "/" << models.size() << "\n";
        }
        return 0;
    }
    if (cmd == "--eval-parametric") {
        if (uArgs.size() < 6)
            throw std::runtime_error("Missing arguments for --eval-parametric");
        const auto modelPath = uArgs[2];
        const auto inPath = uArgs[3];
        const int numCh = std::stoi(uArgs[4].string());
        const auto outPath = uArgs[5];
        const bool lite = (uArgs.size() > 6 && uArgs[6].string() == "--lite");

        std::ifstream inFile(inPath, std::ios::binary | std::ios::ate);
        if (!inFile)
            throw std::runtime_error("Cannot read input cond binary");
        const size_t numFloats = static_cast<size_t>(inFile.tellg()) / sizeof(float);
        inFile.seekg(0);
        std::vector<float> raw(numFloats);
        inFile.read(reinterpret_cast<char *>(raw.data()), static_cast<std::streamsize>(numFloats * sizeof(float)));
        const size_t frames = numFloats / static_cast<size_t>(numCh);

        auto dsp = nam::get_dsp(modelPath, nam::DspLoadOptions{false});
        if (!dsp)
            throw std::runtime_error("Failed to load parametric model");
        if (dsp->NumInputChannels() != numCh || dsp->NumOutputChannels() != 1)
            throw std::runtime_error("Channel mismatch in parametric model");
        dsp->SetPrewarmOnReset(false);
        if (auto *slim = dynamic_cast<nam::SlimmableModel *>(dsp.get()))
            slim->SetSlimmableSize(lite ? 0.0 : 1.0);
        constexpr int blockSize = 128;
        dsp->Reset(48000.0, blockSize);

        std::vector<std::vector<float>> chBuf(numCh, std::vector<float>(blockSize, 0.0f));
        std::vector<float *> inPtrs(numCh);
        for (int c = 0; c < numCh; ++c) {
            inPtrs[c] = chBuf[c].data();
            if (c > 0 && frames > 0)
                std::fill(chBuf[c].begin(), chBuf[c].end(), raw[c * frames]);
        }
        std::vector<float> outBuf(blockSize, 0.0f);
        float *op = outBuf.data();
        const int warmup = dsp->GetPrewarmSamples();
        for (int n = 0; n < warmup; n += blockSize)
            dsp->process(inPtrs.data(), &op, std::min(blockSize, warmup - n));

        std::vector<float> output(frames);
        for (size_t pos = 0; pos < frames; pos += blockSize) {
            const int n = static_cast<int>(std::min<size_t>(blockSize, frames - pos));
            for (int c = 0; c < numCh; ++c)
                std::copy_n(raw.data() + c * frames + pos, n, chBuf[c].data());
            dsp->process(inPtrs.data(), &op, n);
            std::copy_n(outBuf.data(), n, output.data() + pos);
        }

        std::ofstream outFile(outPath, std::ios::binary);
        outFile.write(reinterpret_cast<const char *>(output.data()),
                      static_cast<std::streamsize>(output.size() * sizeof(float)));
        std::cout << "Evaluated parametric model (" << frames << " frames, warmup=" << warmup << ")\n";
        return 0;
    }
    throw std::runtime_error("Unknown command: " + cmd);
} catch (const std::exception &e) {
    std::cerr << "ERROR: " << e.what() << "\n";
    return 1;
}
