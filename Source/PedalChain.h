#pragma once
#include "ModelGrid.h"
#include "ParametricPedal.h"
#include "IRPedal.h"
#include "NativePedal.h"
#include "UserIRLoader.h"
#include "UserNAMLoader.h"
#include "PackControlRoles.h"
#include <array>
#include <filesystem>
#include <functional>
#include <memory>
#include <string>
#include <vector>

namespace pedal {

// Stable NAM automation slots. The first eight IDs remain unchanged; slots
// nine through sixteen are appended for larger boards.
constexpr int maxChainSlots = 16;

enum class BranchAssignment : int {
    Serial = 0,   // Full-width main serial path (before Split, or after Merge)
    ParallelA = 1, // Parallel Branch A (active inside Parallel Split/Merge region)
    ParallelB = 2, // Parallel Branch B (active inside Parallel Split/Merge region)
};

struct ParallelMixerParams {
    bool splitEnabled = false;
    float gainADb = 0.f;  // -36..+12 dB
    float gainBDb = 0.f;  // -36..+12 dB
    float panA = 0.f;     // -1.0 (Left) .. +1.0 (Right)
    float panB = 0.f;     // -1.0 (Left) .. +1.0 (Right)
    bool phaseInvertA = false;
    bool phaseInvertB = false;
    bool muteA = false;
    bool muteB = false;
    float dryBlend = 0.f; // 0..100 % aligned dry blend across the parallel split block
};

struct SlotParameterValues {
    bool enabled = true;
    float gain = 50.f;   // 0..99 (mapped to pack's primary drive range or normalized)
    float tone = 50.f;   // 0..99 (mapped to pack's primary tone range or normalized)
    float levelDb = 0.f; // -36..+12 dB post-pedal output level
    float aux1 = 50.f;   // 0..100 (Bass / Rat Vol / Out Trim)
    float aux2 = 50.f;   // 0..100 (Mids)
    int mode = 0;        // 0..3 (Standard/Custom, Trad/Cascade, Wanderer Circuit)
    int sw1 = 0;         // 0..1 (Fat, Hot/Red)
    int sw2 = 0;         // 0..1 (Diode)
    int capture = 0;     // 0..511 discrete capture preset index (when rawCaptureMode == true or no parametric)
    int irType = 8;      // Appended host parameter; legacy four-choice mode is unchanged.
    std::array<float, genericControlRoles.size()> generic{}; // Normalized native controls.
    float mix = 30.f;    // IR dry/wet, 0..100.
};

// Runtime audio DSP unit for one pedal instance slot.
// Supports both Distilled Parametric single-model mode (fast, continuous all-knobs, zero catch-up spikes)
// and Raw Capture mode (exact original .nam snapshots / 2D BD-2w grid).
class PedalUnit {
  public:
    void load(const std::filesystem::path &folder, bool lite, bool preferParametric = true,
              const std::function<bool(int)> &progress = {}, int initialIRType = 8,
              const std::filesystem::path &userFile = {});

    void process48k(const float *input, float *output, int count, const SlotParameterValues &params,
                    const PedalHostContext *hostContext = nullptr);
    void processStereo48k(const float *left, const float *right, float *outLeft, float *outRight, int count,
                          const SlotParameterValues &params, const PedalHostContext *hostContext = nullptr);
    bool hasNativeDisplay() const { return native && native->hasDisplay(); }
    bool readNativeDisplay(PedalDisplayState &out) const { return native && native->readDisplay(out); }
    bool isIRActive() const { return bool(ir); }
    bool isUserLoaderActive() const { return bool(userIR) || bool(userNAM); }
    int irType() const { return ir?ir->loadedType():8; }
    int latency48k() const { return native ? native->latency48k() : 0; }
    double tailSeconds() const {
        if (native) return native->tailSeconds();
        if (ir) return ir->tailSeconds();
        if (userIR) return userIR->tailSeconds();
        return 0.;
    }

    const PackInfo &info() const {
        return packInfo;
    }
    bool isParametricActive() const {
        return useParametric && parametric.isLoaded();
    }
    bool isCatchingUp() const {
        return !isParametricActive() && rawGrid && rawGrid->isCatchingUp();
    }
    bool isLite() const {
        return loadedLite;
    }
    unsigned generation = 0;
    std::string instanceID;
    int slotIndex = 0;

    // Helper: convert SlotParameterValues to normalized [0, 1] conditioning array for PackInfo
    static std::array<float, maxConditionControls> mapControls(const PackInfo &pack,
                                                               const SlotParameterValues &p);

  private:
    PackInfo packInfo;
    ParametricPedal parametric;
    std::unique_ptr<IRPedal> ir;
    std::unique_ptr<NativePedal> native;
    std::unique_ptr<UserIRLoader> userIR;
    std::unique_ptr<UserNAMLoader> userNAM;
    std::unique_ptr<ModelGrid> rawGrid;
    bool useParametric = false;
    bool loadedLite = true;
    float smoothedBypass = 1.f;
    float smoothedLevelGain = 1.f;
    bool initializedSmoothing = false;
    std::array<float, quantum> wetScratch{};
    std::array<float, quantum> wetScratchR{};
};

struct ChainNodeState {
    std::string instanceID;
    int slotIndex = 0;
    BranchAssignment branch = BranchAssignment::Serial;
    std::string packID;
    std::filesystem::path packFolder;
    std::string captureFile;
    bool lite = true;
    bool rawMode = false;
};

} // namespace pedal
