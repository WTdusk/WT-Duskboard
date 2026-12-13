#include "RateAdapter.h"
#include <cstdlib>
#include <iostream>
#include <new>
#include <stdexcept>

static bool watchAllocations = false;
static size_t allocations = 0;
void *operator new(size_t n) {
    if (watchAllocations)
        ++allocations;
    if (auto *p = std::malloc(n ? n : 1))
        return p;
    throw std::bad_alloc();
}
void *operator new[](size_t n) {
    return ::operator new(n);
}
void operator delete(void *p) noexcept {
    std::free(p);
}
void operator delete[](void *p) noexcept {
    std::free(p);
}
void operator delete(void *p, size_t) noexcept {
    std::free(p);
}
void operator delete[](void *p, size_t) noexcept {
    std::free(p);
}
static void check(bool ok, const char *why) {
    if (!ok)
        throw std::runtime_error(why);
}
static float tone(int n, double rate) {
    return static_cast<float>(0.2 * std::sin(2 * std::numbers::pi * 731 * n / rate));
}
int main() try {
    pedal::RateAdapter adapter;
    std::array<float, 128> input{}, output{};
    for (double rate : {32000., 44100., 47999., 48000., 48001., 88200., 96000., 176400., 192000.}) {
        adapter.prepare(rate);
        double error = 0, energy = 0;
        int samples = 0, peakIndex = -1;
        float peak = 0;
        for (int offset = 0; offset < static_cast<int>(rate);) {
            const int count = std::min(static_cast<int>(rate) - offset, 1 + (offset * 17) % 128);
            for (int i = 0; i < count; ++i)
                input[i] = tone(offset + i, rate);
            watchAllocations = true;
            adapter.process(input.data(), output.data(), count,
                            [](const float *in, float *out, int n) { std::copy_n(in, n, out); });
            watchAllocations = false;
            for (int i = 0; i < count; ++i) {
                check(std::isfinite(output[i]), "Nonfinite conversion");
                const float dry = adapter.delayDry(input[i]);
                if (offset + i > 1000) {
                    const double expected = tone(offset + i - adapter.latencySamples(), rate);
                    error += (output[i] - expected) * (output[i] - expected);
                    energy += expected * expected;
                    ++samples;
                    check(dry == static_cast<float>(expected), "Dry delay differs from declared latency");
                }
            }
            offset += count;
        }
        check(error / energy < 1.e-7, "Round-trip conversion changed pitch, timing or passband amplitude");
        adapter.prepare(rate);
        for (int offset = 0; offset < 1024; offset += 128) {
            input.fill(0);
            if (offset == 0)
                input[0] = 1;
            adapter.process(input.data(), output.data(), 128,
                            [](const float *in, float *out, int n) { std::copy_n(in, n, out); });
            for (int i = 0; i < 128; ++i)
                if (std::abs(output[i]) > peak) {
                    peak = std::abs(output[i]);
                    peakIndex = offset + i;
                }
        }
        check(peakIndex == adapter.latencySamples(), "Impulse peak differs from declared latency");
        std::cout << "PASS: " << rate << " Hz round-trip, variable blocks, impulse latency=" << peakIndex
                  << "; relative RMS error=" << std::sqrt(error / energy) << '\n';
    }
    // Stereo conversion must preserve independent channel values and timing at
    // odd block boundaries, including both near-unity conversion ratios.
    std::array<float, 128> left{}, right{};
    for (double rate : {32000., 44100., 47999., 48000., 48001., 88200., 96000., 176400., 192000.}) {
        adapter.prepare(rate);
        double stereoError = 0, stereoEnergy = 0;
        for (int offset = 0; offset < static_cast<int>(rate / 4);) {
            const int count = std::min(static_cast<int>(rate / 4) - offset, 1 + (offset * 31) % 128);
            for (int i = 0; i < count; ++i)
                input[i] = tone(offset + i, rate);
            watchAllocations = true;
            adapter.processMonoToStereo(input.data(), left.data(), right.data(), count,
                                        [](const float *in, float *l, float *r, int n) {
                                            check(n > 0 && n <= 128, "Stereo callback exceeds model quantum");
                                            for (int i = 0; i < n; ++i) {
                                                l[i] = in[i];
                                                r[i] = -0.375f * in[i];
                                            }
                                        });
            watchAllocations = false;
            for (int i = 0; i < count; ++i) {
                float dryL = 0, dryR = 0;
                adapter.delayDryStereo(input[i], -0.25f * input[i], dryL, dryR);
                check(std::isfinite(left[i]) && std::isfinite(right[i]), "Nonfinite stereo conversion");
                check(std::abs(right[i] + 0.375f * left[i]) < 2.e-7f,
                      "Stereo conversion mixed or desynchronized channels");
                if (offset + i > 1000) {
                    const float expected = tone(offset + i - adapter.latencySamples(), rate);
                    stereoError += (left[i] - expected) * (left[i] - expected);
                    stereoEnergy += expected * expected;
                    check(dryL == expected && dryR == -0.25f * expected,
                          "Stereo dry delay lost channel identity or latency");
                }
            }
            offset += count;
        }
        check(stereoError / stereoEnergy < 1.e-7, "Stereo round-trip pitch, amplitude or timing error");
        // Reset must clear both queues and both histories. A right-only impulse
        // must not leak to L and must peak at the same declared host latency.
        adapter.prepare(rate);
        int rightPeakIndex = -1;
        float rightPeak = 0;
        for (int offset = 0; offset < 1024; offset += 128) {
            input.fill(0);
            if (offset == 0)
                input[0] = 1;
            adapter.processMonoToStereo(input.data(), left.data(), right.data(), 128,
                                        [](const float *in, float *l, float *r, int n) {
                                            std::fill_n(l, n, 0.f);
                                            std::copy_n(in, n, r);
                                        });
            for (int i = 0; i < 128; ++i) {
                check(left[i] == 0.f, "Right-only impulse leaked to left or reset retained old output");
                if (std::abs(right[i]) > rightPeak) {
                    rightPeak = std::abs(right[i]);
                    rightPeakIndex = offset + i;
                }
            }
        }
        check(rightPeakIndex == adapter.latencySamples(), "Right impulse latency mismatch");
        std::cout << "PASS: " << rate
                  << " Hz independent stereo, stereo dry delay, reset and right impulse latency\n";
    }
    // Eight host channels share one input conversion and one model quantum.
    std::array<std::array<float, 128>, 8> multi{};
    std::array<float *, 8> multiPointers{};
    for (int c = 0; c < 8; ++c)
        multiPointers[c] = multi[c].data();
    for (double rate : {32000., 44100., 47999., 48000., 48001., 96000., 192000.}) {
        adapter.prepare(rate);
        for (int offset = 0; offset < int(rate * .1);) {
            const int n = std::min(int(rate * .1) - offset, 1 + (offset * 17) % 128);
            for (int i = 0; i < n; ++i)
                input[i] = tone(offset + i, rate);
            watchAllocations = true;
            adapter.processMulti(input.data(), input.data(), multiPointers, n,
                                 [](const float *l, const float *, const auto &out, int count) {
                                     for (int c = 0; c < 8; ++c)
                                         for (int i = 0; i < count; ++i)
                                             out[c][i] = l[i] * float(c + 1) * .125f;
                                 });
            watchAllocations = false;
            for (int c = 1; c < 8; ++c)
                for (int i = 0; i < n; ++i)
                    check(std::abs(multi[c][i] - multi[0][i] * float(c + 1)) < 5.e-7f,
                          "Multi-output conversion desynchronized host channels");
            offset += n;
        }
    }
    std::cout
        << "PASS: eight independent channels across seven rates, odd blocks and zero streaming allocations\n";
    // Stereo-only optimization must be bit-identical to the former eight-channel conversion.
    for (double rate : {32000., 44100., 48000., 88200., 96000., 192000.}) {
        pedal::RateAdapter stereoOnly, eightChannels;
        stereoOnly.prepare(rate); eightChannels.prepare(rate);
        std::array<float,128> il{}, ir{}, sl{}, sr{};
        std::array<std::array<float,128>,8> all{};
        std::array<float*,8> pointers{};
        for(int c=0;c<8;++c) pointers[c]=all[c].data();
        for(int offset=0;offset<4096;) {
            const int n=std::min(4096-offset,1+(offset*17)%128);
            for(int i=0;i<n;++i) { il[i]=tone(offset+i,rate); ir[i]=-.23f*il[i]; }
            stereoOnly.processStereo(il.data(),ir.data(),sl.data(),sr.data(),n,
                [](const float *l,const float *r,float *a,float *b,int count) {
                    for(int i=0;i<count;++i) {a[i]=l[i]*.7f+r[i]*.2f;b[i]=r[i]*.8f-l[i]*.1f;}
                });
            eightChannels.processMulti(il.data(),ir.data(),pointers,n,
                [](const float *l,const float *r,const auto &out,int count) {
                    for(int i=0;i<count;++i) {out[0][i]=l[i]*.7f+r[i]*.2f;out[1][i]=r[i]*.8f-l[i]*.1f;}
                    for(int c=2;c<8;++c) std::fill_n(out[c],count,0.f);
                });
            for(int i=0;i<n;++i) check(sl[i]==all[0][i] && sr[i]==all[1][i],"Stereo optimization changed audio");
            offset+=n;
        }
    }
    std::cout << "PASS: stereo-only conversion bit-identical to former eight-channel path at six rates" << std::endl;
    // A 30 kHz host component must be removed before a 48 kHz NAM sees it.
    pedal::SincResampler down;
    down.prepare(96000, 48000);
    double rejectedEnergy = 0;
    int emitted = 0, measured = 0;
    for (int n = 0; n < 96000; ++n)
        down.push(static_cast<float>(std::sin(2 * std::numbers::pi * 30000 * n / 96000.)), [&](float value) {
            if (++emitted > 1000) {
                rejectedEnergy += value * value;
                ++measured;
            }
        });
    check(std::sqrt(rejectedEnergy / measured) < 0.001, "Input converter aliases ultrasonic energy into NAM");
    // Distortion can generate harmonics above the host Nyquist frequency.
    down.prepare(48000, 44100);
    rejectedEnergy = 0;
    emitted = 0;
    measured = 0;
    for (int n = 0; n < 48000; ++n)
        down.push(static_cast<float>(std::sin(2 * std::numbers::pi * 23000 * n / 48000.)), [&](float value) {
            if (++emitted > 1000) {
                rejectedEnergy += value * value;
                ++measured;
            }
        });
    check(std::sqrt(rejectedEnergy / measured) < 0.001, "Output converter aliases model harmonics into host");
    check(allocations == 0, "Allocation in streaming converter");
    std::cout << "PASS: input/output alias rejection, zero C++ allocations in streaming conversion\n";
    return 0;
} catch (const std::exception &e) {
    std::cerr << "FAIL: " << e.what() << '\n';
    return 1;
}
