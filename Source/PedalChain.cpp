#include "PedalChain.h"
#include <algorithm>
#include <cmath>

namespace pedal {
static_assert(maxConditionControls == PEDAL_NATIVE_MAX_CONTROLS);
namespace {
float dbToGain(float db) {
    if (!std::isfinite(db) || db <= -72.f)
        return 0.f;
    return std::pow(10.f, std::clamp(db, -72.f, 24.f) * 0.05f);
}
} // namespace

std::array<float, maxConditionControls> PedalUnit::mapControls(const PackInfo &pack,
                                                               const SlotParameterValues &p) {
    std::array<float, maxConditionControls> out{};
    int ci = 0;
    for (const auto &ctrl : pack.controls) {
        if (ctrl.kind == ControlKind::PostLevelDb)
            continue;
        if (ci >= maxConditionControls)
            break;
        float norm = 0.5f;
        if (ctrl.id == "gain") {
            norm = std::clamp(p.gain / 99.f, 0.f, 1.f);
        } else if (ctrl.id == "tone") {
            norm = std::clamp(p.tone / 99.f, 0.f, 1.f);
        } else if (ctrl.id == "aux1") {
            norm = std::clamp(p.aux1 / 100.f, 0.f, 1.f);
        } else if (ctrl.id == "aux2") {
            norm = std::clamp(p.aux2 / 100.f, 0.f, 1.f);
        } else if (ctrl.id == "mix") {
            norm = std::clamp(p.mix / 100.f, 0.f, 1.f);
        } else if (ctrl.id == "mode") {
            const float denom = std::max(1.f, ctrl.maxValue);
            norm = std::clamp(static_cast<float>(p.mode) / denom, 0.f, 1.f);
        } else if (ctrl.id == "sw1") {
            const float denom = std::max(1.f, ctrl.maxValue);
            norm = std::clamp(static_cast<float>(p.sw1) / denom, 0.f, 1.f);
        } else if (const auto index = genericControlIndex(ctrl.id); index >= 0) {
            norm = std::clamp(p.generic[static_cast<size_t>(index)], 0.f, 1.f);
        } else if (ctrl.id == "sw2") {
            const float denom = std::max(1.f, ctrl.maxValue);
            norm = std::clamp(static_cast<float>(p.sw2) / denom, 0.f, 1.f);
        }
        out[ci++] = norm;
    }
    return out;
}

void PedalUnit::load(const std::filesystem::path &folder, bool lite, bool preferParametric,
                     const std::function<bool(int)> &progress, int initialIRType,
                     const std::filesystem::path &userFile) {
    packInfo = inspectPack(folder);
    loadedLite = lite;
    initializedSmoothing = false;

    native.reset();
    ir.reset();
    userIR.reset();
    userNAM.reset();
    if (packInfo.hasLoader()) {
        rawGrid.reset();
        useParametric = false;
        if (packInfo.loaderKind == PackInfo::LoaderKind::IR) {
            userIR = std::make_unique<UserIRLoader>();
            if (!userFile.empty())
                userIR->load(userFile);
        } else if (packInfo.loaderKind == PackInfo::LoaderKind::NAM) {
            userNAM = std::make_unique<UserNAMLoader>();
            if (!userFile.empty())
                userNAM->load(userFile);
        }
        if (progress && !progress(1))
            throw std::runtime_error("Loading cancelled");
        return;
    }
    if (packInfo.hasNativeModule()) {
        native = std::make_unique<NativePedal>(packInfo, quantum);
        rawGrid.reset();
        useParametric = false;
        if (progress && !progress(1))
            throw std::runtime_error("Loading cancelled");
        return;
    }

    if (packInfo.hasIR) {
        ir=std::make_unique<IRPedal>();
        ir->load(folder,packInfo.irManifest,progress,initialIRType);
        rawGrid.reset(); useParametric=false;
        return;
    }

    if (preferParametric && packInfo.hasParametric) {
        parametric.load(packInfo, lite);
        rawGrid.reset();
        useParametric = true;
        if (progress && !progress(1))
            throw std::runtime_error("Loading cancelled");
        return;
    }

    useParametric = false;
    rawGrid = std::make_unique<ModelGrid>();
    rawGrid->load(folder, lite, progress);
}

void PedalUnit::process48k(const float *input, float *output, int count, const SlotParameterValues &params,
                           const PedalHostContext *hostContext) {
    if(count<1 || count>quantum) { if(count>0) std::copy_n(input,count,output); return; }
    if(ir || native || userIR) {
        processStereo48k(input,input,output,wetScratchR.data(),count,params,hostContext);
        for(int i=0;i<count;++i) output[i]=.5f*(output[i]+wetScratchR[i]);
        return;
    }
    if (count <= 0 || count > quantum) {
        if (count > 0)
            std::copy_n(input, count, output);
        return;
    }

    const float targetBypass = params.enabled ? 1.f : 0.f;
    const float targetLevel = dbToGain(params.levelDb);
    if (!initializedSmoothing) {
        smoothedBypass = targetBypass;
        smoothedLevelGain = targetLevel;
        if (isParametricActive())
            parametric.resetSmoothing(mapControls(packInfo, params));
        initializedSmoothing = true;
    }

    // Even while bypassed, keep running the model if lightweight parametric (or transitioning) so stomp switch is instant and click-free!
    const bool needsWet = (targetBypass > 0.f) || (smoothedBypass > 1.e-5f) || isParametricActive() || bool(userNAM);
    if (needsWet) {
        if (userNAM) {
            UserNAMLoader::Controls uc;
            uc.inputNorm = std::clamp(params.gain / 99.f, 0.f, 1.f);
            uc.gateNorm = std::clamp(params.generic[0], 0.f, 1.f);
            uc.bassNorm = std::clamp(params.aux1 / 100.f, 0.f, 1.f);
            uc.midNorm = std::clamp(params.tone / 99.f, 0.f, 1.f);
            uc.trebleNorm = std::clamp(params.aux2 / 100.f, 0.f, 1.f);
            uc.eqEnabled = params.sw1 != 0;
            userNAM->process(input, wetScratch.data(), count, uc);
        } else if (isParametricActive()) {
            const auto cond = mapControls(packInfo, params);
            parametric.process(input, wetScratch.data(), count, cond);
        } else if (rawGrid) {
            rawGrid->process(input, wetScratch.data(), count, params.gain, params.tone, params.mode,
                             params.capture);
        } else {
            std::copy_n(input, count, wetScratch.data());
        }
    }

    // Smooth linear 10 ms stomp bypass & level ramp -> exact bit-transparent dry in finite samples!
    constexpr float step = 1.f / 480.f;
    for (int s = 0; s < count; ++s) {
        if (std::abs(targetBypass - smoothedBypass) <= step)
            smoothedBypass = targetBypass;
        else
            smoothedBypass += (targetBypass > smoothedBypass) ? step : -step;

        if (std::abs(targetLevel - smoothedLevelGain) <= step)
            smoothedLevelGain = targetLevel;
        else
            smoothedLevelGain += (targetLevel > smoothedLevelGain ? 1.f : -1.f) *
                                 std::min(std::abs(targetLevel - smoothedLevelGain), step * 4.f);

        const float dry = input[s];
        if (smoothedBypass == 0.f) {
            output[s] = dry;
            continue;
        }
        const float wet = needsWet ? (wetScratch[s] * smoothedLevelGain) : dry;
        const float y = dry + smoothedBypass * (wet - dry);
        output[s] = std::isfinite(y) ? y : 0.f;
    }
}

void PedalUnit::processStereo48k(const float *l, const float *r, float *ol, float *orr, int count,
                                 const SlotParameterValues &params, const PedalHostContext *hostContext) {
    if(count<1 || count>quantum) return;
    if (native) {
        native->process(l, r, ol, orr, count, mapControls(packInfo, params), params.enabled, hostContext);
        return;
    }
    if (userIR) {
        const float target = params.enabled ? 1.f : 0.f, level = dbToGain(params.levelDb);
        if (!initializedSmoothing) {
            smoothedBypass = target;
            smoothedLevelGain = level;
            initializedSmoothing = true;
        }
        UserIRLoader::Controls uc;
        uc.lowCutNorm = std::clamp(params.aux1 / 100.f, 0.f, 1.f);
        uc.highCutNorm = std::clamp(params.aux2 / 100.f, 0.f, 1.f);
        uc.mix = std::clamp(params.mix / 100.f, 0.f, 1.f);
        uc.phaseInvert = params.sw1 != 0;
        userIR->process(l, r, wetScratch.data(), wetScratchR.data(), count, uc);
        for (int i = 0; i < count; ++i) {
            smoothedBypass += std::clamp(target - smoothedBypass, -1.f / 480.f, 1.f / 480.f);
            smoothedLevelGain += std::clamp(level - smoothedLevelGain, -1.f / 120.f, 1.f / 120.f);
            const float a = l[i] + smoothedBypass * (wetScratch[i] * smoothedLevelGain - l[i]);
            const float b = r[i] + smoothedBypass * (wetScratchR[i] * smoothedLevelGain - r[i]);
            ol[i] = std::isfinite(a) ? a : 0.f;
            orr[i] = std::isfinite(b) ? b : 0.f;
        }
        return;
    }
    if(!ir) {
        // Explicit graph validation prevents stereo connections to NAM. Legacy
        // serial boards retain their established left-channel mono behaviour.
        process48k(l,ol,count,params); std::copy_n(ol,count,orr); return;
    }
    const float target=params.enabled?1.f:0.f,level=dbToGain(params.levelDb);
    if(!initializedSmoothing) { smoothedBypass=target; smoothedLevelGain=level; initializedSmoothing=true; }
    ir->process(l,r,wetScratch.data(),wetScratchR.data(),count,
        {params.irType,params.gain/99.f,params.tone/99.f,params.aux1/100.f,params.aux2/100.f,params.mix/100.f});
    for(int i=0;i<count;++i) {
        smoothedBypass+=std::clamp(target-smoothedBypass,-1.f/480.f,1.f/480.f);
        smoothedLevelGain+=std::clamp(level-smoothedLevelGain,-1.f/120.f,1.f/120.f);
        const float a=l[i]+smoothedBypass*(wetScratch[i]*smoothedLevelGain-l[i]);
        const float b=r[i]+smoothedBypass*(wetScratchR[i]*smoothedLevelGain-r[i]);
        ol[i]=std::isfinite(a)?a:0; orr[i]=std::isfinite(b)?b:0;
    }
}

} // namespace pedal
