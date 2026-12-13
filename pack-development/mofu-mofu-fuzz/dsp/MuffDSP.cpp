#include "../../../Source/PedalNativeAbi.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <new>

namespace {
#include "Circuit.inc"

constexpr double thermal = 8.617333262e-5 * 300.15;
constexpr double bjtIs = 5.911e-15, betaF = 650, betaR = 4;
constexpr double diodeIs = 2.52e-9, diodeThermal = 1.752 * thermal;
// Global output fit on the five designated SPICE training cases.
constexpr double inputScale = 1.0, outputScale = 1.0000438155683626;
constexpr double maxInput = 8.0;
constexpr double pi = 3.14159265358979323846;
constexpr int inputRadius = 12, outputRadius = 16;
constexpr int maximumSteps = 12;
constexpr int firLatency = inputRadius + outputRadius;

struct Resampler {
    using InputKernel = std::array<double, 2*inputRadius+2>;
    static constexpr int outputCapacity = 2*outputRadius*maximumSteps+1;
    std::array<InputKernel, maximumSteps> input{};
    std::array<double, outputCapacity> output{};
    int steps, outputSize;

    static double kernel(double distance, double radius, double cutoff) {
        if (std::abs(distance) >= radius) return 0;
        const double phase = pi*distance/radius;
        const double window = .42+.5*std::cos(phase)+.08*std::cos(2*phase);
        return window*(distance == 0 ? 2*cutoff : std::sin(2*pi*cutoff*distance)/(pi*distance));
    }

    explicit Resampler(int count) : steps(count), outputSize(2*outputRadius*steps+1) {
        for (int i = 0; i < steps; ++i) {
            const double shift = inputRadius+1.0-static_cast<double>(i+1)/steps;
            double sum = 0;
            for (int j = 0; j < static_cast<int>(input[i].size()); ++j)
                sum += input[i][j] = kernel(j-shift,inputRadius,.48);
            for (auto& coefficient : input[i]) coefficient /= sum;
        }
        double sum = 0;
        for (int j = 0; j < outputSize; ++j)
            sum += output[j] = kernel(static_cast<double>(j)/steps-outputRadius,outputRadius,.46);
        for (int j = 0; j < outputSize; ++j) output[j] /= sum;
    }
};

template<std::size_t Size>
struct History {
    std::array<double, 2*Size> samples{};
    int position = 0;
    void push(double x, int size) {
        if (--position < 0) position += size;
        samples[position] = samples[position+size] = x;
    }
    const double* data() const { return samples.data()+position; }
};

// Lookup with a second-order local correction. The table is created before audio starts.
struct Exponential {
    static constexpr int resolution = 64;
    std::array<double, 64 * resolution + 1> table{};
    Exponential() {
        for (int i = 0; i < static_cast<int>(table.size()); ++i)
            table[i] = std::exp(-16.0 + static_cast<double>(i) / resolution);
    }
    double operator()(double x) const {
        const double p = std::clamp((x + 16.0) * resolution, 0.0, 64.0 * resolution);
        const int i = static_cast<int>(p);
        const double d = (p - i) / resolution;
        return table[i] * (1.0 + d * (1.0 + 0.5 * d));
    }
};

using Voltages = std::array<double, nodeCount>;
using Matrix = std::array<double, matrixSize>;
constexpr int capacitorCount = sizeof(capacitors) / sizeof(capacitors[0]);

inline void add(Matrix& m, int row, int col, double v) {
    if (row >= 0 && col >= 0)
        m[slot[row][col]] += v;
}
void conductance(Matrix& m, int a, int b, double g) {
    add(m, a, a, g);
    add(m, b, b, g);
    add(m, a, b, -g);
    add(m, b, a, -g);
}
inline void inject(Voltages& r, int a, int b, double current) {
    if (a >= 0) r[a] -= current;
    if (b >= 0) r[b] += current;
}
inline double voltage(const Voltages& v, int n, double input) {
    if (n >= 0) return v[n];
    return n == -1 ? 0.0 : (n == -2 ? 9.0 : input);
}

struct PotValues {
    double sustain, tone, volume;
    static double logTaper(double x) { return std::expm1(std::log(81.0) * x) / 80.0; }
    std::array<double, 6> resistances() const {
        const auto bottom = [](double x) { return 1.0 + 99998.0 * x; };
        const double s = bottom(logTaper(sustain)), t = bottom(tone), v = bottom(logTaper(volume));
        return {100000-s, s, 100000-t, t, 100000-v, v};
    }
};

struct Circuit {
    const Exponential& exp;
    double stepRate;
    Matrix base{};
    Voltages dc{};
    std::array<double, capacitorCount> gCap{};
    explicit Circuit(const Exponential& e, double rate) : exp(e), stepRate(rate) {}

    void prepare(PotValues values) {
        Matrix dcMatrix{};
        Voltages dcRhs{};
        for (const auto& [a,b,r] : resistors) {
            conductance(dcMatrix, a, b, 1.0/r);
            if (a == -2) dcRhs[b] += 9.0/r;
        }
        const auto r = values.resistances();
        for (size_t i = 0; i < r.size(); ++i)
            conductance(dcMatrix, pots[i].a, pots[i].b, 1.0/r[i]);
        base = dcMatrix;
        for (int i = 0; i < capacitorCount; ++i) {
            const auto& [a,b,c] = capacitors[i];
            gCap[i] = 2 * stepRate * c;
            conductance(base, a, b, gCap[i]);
        }
        supply = dcRhs;
    }

    template<int C, int B, int E>
    void bjt(Matrix& m, Voltages& rhs, const Voltages& v) const {
        const double vbe = v[B] - v[E];
        const double vbc = v[B] - v[C];
        const double f = bjtIs * exp(vbe/thermal);
        const double r = bjtIs * exp(vbc/thermal);
        const double gf = f / thermal, gr = r / thermal;
        const double tf = f - bjtIs - gf*vbe, tr = r - bjtIs - gr*vbc;
        // Collector to emitter transport, plus base-emitter and base-collector currents.
        m[slot[C][B]] += gf-gr;
        m[slot[C][E]] -= gf;
        m[slot[C][C]] += gr;
        m[slot[E][B]] += gr-gf;
        m[slot[E][E]] += gf;
        m[slot[E][C]] -= gr;
        rhs[C] -= tf-tr;
        rhs[E] += tf-tr;
        conductance(m, B, E, gf/betaF);
        conductance(m, B, C, gr/betaR);
        rhs[B] -= tf/betaF + tr/betaR;
        rhs[E] += tf/betaF;
        rhs[C] += tr/betaR;
    }

    template<int A, int B>
    void clip(Matrix& m, Voltages& rhs, const Voltages& v) const {
        const double volts = v[A]-v[B];
        const double f = diodeIs * exp(volts/diodeThermal);
        const double r = diodeIs * exp(-volts/diodeThermal);
        const double g = (f+r)/diodeThermal;
        conductance(m, A, B, g);
        inject(rhs, A, B, f-r-g*volts);
    }

    static double largestJunctionChange(const Voltages& a, const Voltages& b) {
        const auto change = [&](int p, int q) { return std::abs((a[p]-a[q]) - (b[p]-b[q])); };
        return std::max({change(n_b1,n_e1),change(n_b1,n_q1),change(n_b2,n_e2),change(n_b2,n_q2),
                         change(n_b3,n_e3),change(n_b3,n_q3),change(n_b4,n_e4),change(n_b4,n_q4),
                         change(n_b2,n_d2),change(n_b3,n_d3)});
    }

    bool iterate(const Matrix& linear, const Voltages& current, Voltages& v, int limit) const {
        for (int i = 0; i < limit; ++i) {
            Matrix m = linear;
            Voltages candidate = current;
            bjt<n_q1,n_b1,n_e1>(m,candidate,v);
            bjt<n_q2,n_b2,n_e2>(m,candidate,v);
            bjt<n_q3,n_b3,n_e3>(m,candidate,v);
            bjt<n_q4,n_b4,n_e4>(m,candidate,v);
            clip<n_b2,n_d2>(m,candidate,v);
            clip<n_b3,n_d3>(m,candidate,v);
            solve(m.data(), candidate.data());
            const double largest = largestJunctionChange(v, candidate);
            if (!(largest < 1e4) || !std::isfinite(candidate[n_out]))
                return false;
            const double scale = largest > .22 ? .22/largest : 1.0;
            for (int n = 0; n < nodeCount; ++n)
                v[n] += scale*(candidate[n]-v[n]);
            if (largest < 1e-5)
                break;
        }
        return true;
    }

    void bias() {
        Matrix matrix = base;
        for (int i = 0; i < capacitorCount; ++i)
            conductance(matrix, capacitors[i].a, capacitors[i].b, -gCap[i]);
        for (int i = 0; i < nodeCount; ++i)
            add(matrix, i,i,1e-11);
        dc[n_b1] = dc[n_b2] = dc[n_b3] = dc[n_d2] = dc[n_d3] = .67;
        dc[n_e1] = dc[n_e2] = dc[n_e3] = .034;
        dc[n_q1] = dc[n_q2] = dc[n_q3] = dc[n_q4] = 4;
        dc[n_th] = 0;
        dc[n_tl] = 2.6;
        dc[n_tw] = 1.3;
        dc[n_b4] = 1.78;
        dc[n_e4] = 1.12;
        iterate(matrix, supply, dc, 36);
    }

    Voltages supply{};
};

struct Channel {
    Voltages v{};
    std::array<double, capacitorCount> capCurrent{};
    History<Resampler::InputKernel{}.size()> inputHistory;
    History<Resampler::outputCapacity> outputHistory;

    void resetBias(const Circuit& c) {
        v = c.dc;
        for (int i = 0; i < capacitorCount; ++i) {
            const auto& [a,b,uf] = capacitors[i];
            capCurrent[i] = c.gCap[i]*(voltage(v,a,0)-voltage(v,b,0));
        }
    }

    void reset(const Circuit& c) {
        resetBias(c);
        inputHistory = {};
        outputHistory = {};
    }

    double tick(const Circuit& c, double input) {
        Voltages rhs = c.supply;
        rhs[n_jack] += input/10000.0;
        for (int i = 0; i < capacitorCount; ++i)
            inject(rhs,capacitors[i].a,capacitors[i].b,-capCurrent[i]);
        if (!c.iterate(c.base,rhs,v,8)) {
            resetBias(c);
            return 0;
        }
        for (int i = 0; i < capacitorCount; ++i) {
            const auto& [a,b,uf] = capacitors[i];
            capCurrent[i] = 2*c.gCap[i]*(voltage(v,a,input)-voltage(v,b,input))-capCurrent[i];
        }
        return v[n_out];
    }

    float process(const Circuit& c, const Resampler& rate, float sample) {
        const double input = std::clamp(static_cast<double>(sample)*inputScale,-maxInput,maxInput);
        inputHistory.push(input,static_cast<int>(Resampler::InputKernel{}.size()));
        for (int phase = 0; phase < rate.steps; ++phase) {
            double filtered = 0;
            for (std::size_t j = 0; j < rate.input[phase].size(); ++j)
                filtered += rate.input[phase][j]*inputHistory.data()[j];
            outputHistory.push(tick(c,filtered),rate.outputSize);
        }
        double output = 0;
        for (int j = 0; j < rate.outputSize; ++j)
            output += rate.output[j]*outputHistory.data()[j];
        return static_cast<float>(outputScale*output);
    }
};

struct Instance {
    Exponential exp;
    Resampler resampler;
    Circuit circuit;
    std::array<Channel,2> channels;
    PotValues pots{.5,.5,.5};
    double controlAlpha;
    History<firLatency+1> dryL, dryR;
    bool needsBias = true;
    bool equal = true;
    bool wasBypassed = false;
    float wet = 1.f;
    unsigned fadeSamples;
    float wetStep;

    explicit Instance(double rate)
        : resampler(steps(rate)), circuit(exp,rate*resampler.steps), controlAlpha(-std::expm1(-1.0/(rate*.008))),
          fadeSamples(firLatency), wetStep(static_cast<float>(1.0/(rate*.002))) {}

    static int steps(double rate) { return std::clamp(static_cast<int>(std::ceil(384000/rate)),2,maximumSteps); }
};

void* create(double rate, uint32_t) noexcept {
    if (!std::isfinite(rate) || rate < 8000 || rate > 768000) return nullptr;
    return new (std::nothrow) Instance(rate);
}
void destroy(void* p) noexcept { delete static_cast<Instance*>(p); }

void process(void* instance, const float* const* in, float* const* out,
             uint32_t frames, const float* controls, uint32_t enabled) noexcept {
    if (frames == 0) return;
    auto& dsp = *static_cast<Instance*>(instance);
    const auto finite = [](float x) { return std::isfinite(x) ? x : 0.f; };
    if (!enabled) {
        for (uint32_t i = 0; i < frames; ++i) {
            const auto l = finite(in[0][i]), r = finite(in[1][i]);
            dsp.dryL.push(l,firLatency+1);
            dsp.dryR.push(r,firLatency+1);
            out[0][i] = static_cast<float>(dsp.dryL.data()[firLatency]);
            out[1][i] = static_cast<float>(dsp.dryR.data()[firLatency]);
        }
        dsp.wasBypassed = true;
        return;
    }

    const auto normalized = [](float x) -> double { return std::isfinite(x) ? std::clamp(x,0.f,1.f) : .5; };
    const PotValues target{normalized(controls[0]),normalized(controls[1]),normalized(controls[2])};
    if (dsp.needsBias || dsp.wasBypassed) {
        dsp.pots = target;
        dsp.circuit.prepare(target);
        dsp.circuit.bias();
        for (auto& channel : dsp.channels) channel.reset(dsp.circuit);
        dsp.equal = true;
        dsp.wet = dsp.wasBypassed ? 0.f : 1.f;
        dsp.fadeSamples = dsp.wasBypassed ? firLatency : 0;
        dsp.needsBias = dsp.wasBypassed = false;
    }
    for (uint32_t i = 0; i < frames; ++i) {
        const auto smooth = [&](double& x, double t) {
            if (x == t) return false;
            x = std::abs(x-t)<1e-6 ? t : x+dsp.controlAlpha*(t-x);
            return true;
        };
        bool changed = smooth(dsp.pots.sustain,target.sustain);
        changed |= smooth(dsp.pots.tone,target.tone);
        changed |= smooth(dsp.pots.volume,target.volume);
        if (changed) dsp.circuit.prepare(dsp.pots);
        const float l = finite(in[0][i]), r = finite(in[1][i]);
        if (dsp.equal && l != r) {
            dsp.channels[1] = dsp.channels[0];
            dsp.equal = false;
        }
        dsp.dryL.push(l,firLatency+1);
        dsp.dryR.push(r,firLatency+1);
        const float dryL = static_cast<float>(dsp.dryL.data()[firLatency]);
        const float dryR = static_cast<float>(dsp.dryR.data()[firLatency]);
        const float yl = dsp.channels[0].process(dsp.circuit,dsp.resampler,l);
        const float yr = dsp.equal ? yl : dsp.channels[1].process(dsp.circuit,dsp.resampler,r);
        out[0][i] = dsp.wet == 1.f ? yl : dryL+dsp.wet*(yl-dryL);
        out[1][i] = dsp.wet == 1.f ? yr : dryR+dsp.wet*(yr-dryR);
        if (dsp.fadeSamples != 0) --dsp.fadeSamples;
        else dsp.wet = std::min(dsp.wet+dsp.wetStep,1.f);
    }
}

const char* const roles[] = {"gain","tone","aux1"};
const PedalNativeApiV1 api{PEDAL_NATIVE_ABI_V1,3,roles,0.,create,destroy,process};
} // namespace

extern "C" __declspec(dllexport) uint32_t pedal_native_latency_48k() noexcept { return firLatency; }

extern "C" __declspec(dllexport) const PedalNativeApiV1* pedal_native_get_api(uint32_t version) noexcept {
    return version == PEDAL_NATIVE_ABI_V1 ? &api : nullptr;
}


