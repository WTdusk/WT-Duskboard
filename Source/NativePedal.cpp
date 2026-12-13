#include "NativePedal.h"
#include "PackLibrary.h"

#include <cmath>
#include <cstring>
#include <stdexcept>
#if defined(_WIN64)
#include <windows.h>
#endif

namespace pedal {

NativePedal::NativePedal(const PackInfo &pack, int maxFrames) {
#if defined(_WIN64)
    // The inspected path is absolute and confined to the selected pack.
    const auto handle = LoadLibraryExW(pack.nativeModule.c_str(), nullptr,
                                      LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!handle)
        throw std::runtime_error("Cannot load native DSP module (Windows error " + std::to_string(GetLastError()) + ")");
    try {
        const auto getApi = reinterpret_cast<PedalNativeGetApi>(GetProcAddress(handle, "pedal_native_get_api"));
        const PedalNativeApiV1 *probed = getApi ? getApi(PEDAL_NATIVE_ABI_V2) : nullptr;
        if (!probed || (probed->abi_version != PEDAL_NATIVE_ABI_V2 && probed->abi_version != PEDAL_NATIVE_ABI_V1))
            probed = getApi ? getApi(PEDAL_NATIVE_ABI_V1) : nullptr;

        api = probed;
        if (api && api->abi_version == PEDAL_NATIVE_ABI_V2)
            apiV2 = reinterpret_cast<const PedalNativeApiV2 *>(api);

        const bool hasProcess = api && (api->process != nullptr || (apiV2 && apiV2->process_v2 != nullptr));
        if (!api || (api->abi_version != PEDAL_NATIVE_ABI_V1 && api->abi_version != PEDAL_NATIVE_ABI_V2) ||
            api->control_count != pack.controls.size() || !api->control_roles ||
            !api->create || !api->destroy || !hasProcess ||
            !std::isfinite(api->tail_seconds) || api->tail_seconds < 0.0)
            throw std::runtime_error("Incompatible native DSP interface");
        for (size_t i = 0; i < pack.controls.size(); ++i)
            if (!api->control_roles[i] || pack.controls[i].id != api->control_roles[i])
                throw std::runtime_error("Native DSP controls do not match the Pack order");

        const auto getLatency = reinterpret_cast<PedalNativeLatency48k>(
            GetProcAddress(handle, "pedal_native_latency_48k"));
        if (getLatency) {
            const auto delay = getLatency();
            if (delay > 2048)
                throw std::runtime_error("Invalid native DSP latency");
            latency = static_cast<int>(delay);
        }

        instance = api->create(48000.0, static_cast<uint32_t>(maxFrames));
        if (!instance)
            throw std::runtime_error("Native DSP could not create an instance");
        module = handle;
    } catch (...) {
        FreeLibrary(handle);
        throw;
    }
#else
    (void)pack;
    (void)maxFrames;
    throw std::runtime_error("Native DSP modules require Windows x64");
#endif
}

NativePedal::~NativePedal() {
#if defined(_WIN64)
    api->destroy(instance);
    FreeLibrary(static_cast<HMODULE>(module));
#endif
}

void NativePedal::process(const float *left, const float *right, float *outLeft, float *outRight, int count,
                          const std::array<float, PEDAL_NATIVE_MAX_CONTROLS> &controls, bool enabled,
                          const PedalHostContext *hostContext) {
    const float *input[]{left, right};
    float *output[]{outLeft, outRight};
    if (apiV2 && apiV2->process_v2) {
        PedalHostContext fallback{};
        if (!hostContext) {
            fallback.size = sizeof(PedalHostContext);
            fallback.bpm = 120.0;
            fallback.time_sig_num = 4;
            fallback.time_sig_den = 4;
            hostContext = &fallback;
        }
        apiV2->process_v2(instance, input, output, static_cast<uint32_t>(count), controls.data(),
                          enabled ? 1u : 0u, hostContext);
        return;
    }
    api->process(instance, input, output, static_cast<uint32_t>(count), controls.data(), enabled ? 1u : 0u);
}

bool NativePedal::readDisplay(PedalDisplayState &out) const {
    if (!apiV2 || !apiV2->read_display || !instance)
        return false;
    std::memset(&out, 0, sizeof(out));
    out.size = sizeof(PedalDisplayState);
    if (apiV2->read_display(instance, &out) == 0)
        return false;
    out.text[sizeof(out.text) - 1] = '\0';
    out.subtext[sizeof(out.subtext) - 1] = '\0';
    return out.mode != PEDAL_DISPLAY_NONE;
}
} // namespace pedal
