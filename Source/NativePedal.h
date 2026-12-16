#pragma once

#include "PedalNativeAbi.h"
#include <array>

namespace pedal {
struct PackInfo;

class NativePedal {
public:
    NativePedal(const PackInfo &, int maxFrames);
    ~NativePedal();
    NativePedal(const NativePedal &) = delete;
    NativePedal &operator=(const NativePedal &) = delete;

    void process(const float *left, const float *right, float *outLeft, float *outRight, int count,
                 const std::array<float, PEDAL_NATIVE_MAX_CONTROLS> &, bool enabled,
                 const PedalHostContext *hostContext = nullptr);
    int latency48k() const { return latency; }
    double tailSeconds() const { return api->tail_seconds; }
    uint32_t abiVersion() const { return api ? api->abi_version : 0u; }
    bool hasDisplay() const { return apiV2 != nullptr && apiV2->read_display != nullptr; }
    bool readDisplay(PedalDisplayState &out) const;

private:
    bool suspendDryBypass = false;
    bool suspendSilence = false;
    int quietFrames = 0;
    std::array<float, PEDAL_NATIVE_MAX_CONTROLS> quietControls{};
    int dryFrames = 0, wakeFrames = 0;
    int latency = 0;
    void *module = nullptr;
    const PedalNativeApiV1 *api = nullptr;
    const PedalNativeApiV2 *apiV2 = nullptr;
    void *instance = nullptr;
};
} // namespace pedal
