#pragma once
#include "PedalChain.h"
#include "RateAdapter.h"
#include "RoutingGraph.h"
#include <array>
#include <atomic>
#include <juce_audio_utils/juce_audio_utils.h>
#include <map>
#include <memory>
#include <mutex>
#include <thread>
#include <vector>

class PedalProcessor : public juce::AudioProcessor, private juce::Timer {
  public:
    static constexpr int numSlots = pedal::maxChainSlots; // 16 stable NAM automation slots

    struct NodeSnapshot {
        juce::String instanceID;
        int slotIndex = 0;
        pedal::BranchAssignment branch = pedal::BranchAssignment::Serial;
        pedal::PackInfo info;
        bool lite = true;
        bool rawMode = false;
        bool loading = false;
        bool failed = false;
        juce::String error;
        int activeIRType = -1;
        juce::String userFile;
    };

    PedalProcessor();
    ~PedalProcessor() override;
    void prepareToPlay(double, int) override;
    void releaseResources() override {}
    bool isBusesLayoutSupported(const BusesLayout &) const override;
    void processBlock(juce::AudioBuffer<float> &, juce::MidiBuffer &) override;
    juce::AudioProcessorEditor *createEditor() override;
    bool hasEditor() const override {
        return true;
    }
    const juce::String getName() const override {
        return "WT Duskboard";
    }
    bool acceptsMidi() const override {
        return false;
    }
    bool producesMidi() const override {
        return false;
    }
    double getTailLengthSeconds() const override {
        return tailSeconds.load();
    }
    int getNumPrograms() override {
        return 1;
    }
    int getCurrentProgram() override {
        return 0;
    }
    void setCurrentProgram(int) override {}
    const juce::String getProgramName(int) override {
        return {};
    }
    void changeProgramName(int, const juce::String &) override {}
    void getStateInformation(juce::MemoryBlock &) override;
    void setStateInformation(const void *, int) override;

    // Edit transactions run on the control thread, never on the audio callback.
    class Edit {
      public:
        Edit(PedalProcessor &p, juce::String name) : owner(p), lock(p.historyMutex) {
            owner.beginEdit(name);
        }
        ~Edit() {
            owner.endEdit();
        }

      private:
        PedalProcessor &owner;
        std::unique_lock<std::recursive_mutex> lock;
    };
    bool undo();
    bool redo();
    bool canUndo() const {
        std::lock_guard lock(historyMutex);
        return !undoEdits.empty();
    }
    bool canRedo() const {
        std::lock_guard lock(historyMutex);
        return !redoEdits.empty();
    }
    juce::String undoName() const;
    juce::String redoName() const;
    bool savePreset(const juce::File &, juce::String &error);
    bool loadPreset(const juce::File &, juce::String &error);

    // Legacy single-pedal API (routes to first active node / slot 0, preserving 100% 0.1.x & 0.2.0
    // compatibility!)
    void loadPack(const juce::File &, bool lite, const juce::String &id = {},
                  const juce::String &captureFile = {}, bool rawMode = false);
    juce::String status() const;
    juce::String packPath() const;
    juce::String libraryPath() const;
    void setLibrary(const juce::File &);
    std::vector<pedal::PackInfo> library(std::vector<std::string> *errors = nullptr) const;
    pedal::PackInfo loadedInfo() const;
    bool liteQuality() const;

    // Multi-pedal node & chain API (stable instance ID + stable slot parameter binding)
    std::vector<NodeSnapshot> chainSnapshot() const;
    juce::String addPedalNode(const juce::File &folder, bool lite, bool rawMode = false,
                              int insertPosition = -1, const juce::String &packID = {},
                              pedal::BranchAssignment branch = pedal::BranchAssignment::Serial);
    juce::String duplicatePedalNode(const juce::String &instanceID);
    void removePedalNode(const juce::String &instanceID);
    void movePedalNode(const juce::String &instanceID, int newOrderIndex);
    void setPedalNodeBranch(const juce::String &instanceID, pedal::BranchAssignment branch);
    void setSplitEnabled(bool enabled);
    bool isSplitEnabled() const;
    pedal::ParallelMixerParams readParallelMixerParameters() const;
    void replacePedalNodePack(const juce::String &instanceID, const juce::File &folder, bool lite,
                              bool rawMode = false, const juce::String &packID = {},
                              const juce::String &captureFile = {});
    void setPedalNodeQuality(const juce::String &instanceID, bool lite);
    void setPedalNodeUserFile(const juce::String &instanceID, const juce::File &file);

    pedal::routing::Graph routingSnapshot() const;
    bool editBoardPedal(const juce::String &, int index);
    void routingAction(const std::vector<std::string> &ids, int action);
    bool copyRoutingSelection(const std::vector<std::string> &, juce::String &error);
    std::vector<std::string> pasteRoutingSelection(float x, float y, juce::String &error);
    void clearWorkspace(bool canvas);
    void openRouting();
    void setBoardMode(bool);
    bool commitRouting(pedal::routing::Graph, juce::String &error, bool structure = true);
    static juce::String mixerParamID(int slot, int port, const char *role);

    static juce::String paramIDForSlot(int slotIndex, const char *role);
    pedal::SlotParameterValues readSlotParameters(int slotIndex) const;
    bool readSlotDisplayState(int slotIndex, PedalDisplayState &out) const;

    juce::AudioProcessorValueTreeState parameters;
    std::atomic<float> inputPeak{0}, outputPeak{0}, loadPercent{0}, blockLoad{0};
    std::atomic<bool> catchingUp{false}, ready{false}, sampleRateOK{false};
    std::atomic<double> hostSampleRate{0};
    std::atomic<unsigned> activeGeneration{0};

  private:
    mutable std::recursive_mutex historyMutex;
    struct EditRecord {
        juce::String name;
        juce::MemoryBlock before, after;
    };
    std::vector<EditRecord> undoEdits, redoEdits;
    int editDepth = 0;
    bool restoringEdit = false;
    EditRecord pendingEdit;
    void beginEdit(const juce::String &);
    void endEdit();
    bool replayEdit(bool forward);
    bool restoreState(const void *, int);
    void notifyRestoredParameters(const std::vector<float> &);

    static juce::AudioProcessorValueTreeState::ParameterLayout layout();

    struct RuntimeNode {
        std::shared_ptr<pedal::PedalUnit> unit;
        pedal::BranchAssignment branch = pedal::BranchAssignment::Serial;
    };

    struct RuntimeGraph {
        unsigned generation = 0;
        std::vector<RuntimeNode> orderedNodes;
        std::vector<RuntimeNode> preSplit;
        std::vector<RuntimeNode> branchA;
        std::vector<RuntimeNode> branchB;
        std::vector<RuntimeNode> postMerge;
        bool hasParallelRegion = false;
        bool freeRouting = false;
        std::unique_ptr<pedal::routing::Executor> routing;
        std::array<std::shared_ptr<pedal::PedalUnit>, numSlots> bySlot{};
        int legacyMixerSlot = -1;
        int latency48k = 0;
    };

    struct ManagedNode {
        juce::String instanceID;
        int slotIndex = 0;
        pedal::BranchAssignment branch = pedal::BranchAssignment::Serial;
        juce::String requestedFolder;
        juce::String requestedPackID;
        juce::String requestedCapture;
        bool requestedLite = true;
        bool requestedRawMode = false;

        std::shared_ptr<pedal::PedalUnit> activeUnit;
        pedal::PackInfo activeInfo;
        bool activeLite = true;
        bool activeRawMode = false;
        bool loading = false;
        bool failed = false;
        juce::String error;
        unsigned nodeRequestVersion = 0;
        unsigned nodeCompletedVersion = 0;
        int requestedIRType=8;
        juce::String requestedUserFile, activeUserFile;
    };

    std::vector<ManagedNode> historyModels; // Bounded control-thread cache, never serialized.

    struct SlotParamPtrs {
        std::atomic<float> *enabled = nullptr;
        std::atomic<float> *gain = nullptr;
        std::atomic<float> *tone = nullptr;
        std::atomic<float> *level = nullptr;
        std::atomic<float> *aux1 = nullptr;
        std::atomic<float> *aux2 = nullptr;
        std::atomic<float> *mode = nullptr;
        std::atomic<float> *sw1 = nullptr;
        std::atomic<float> *sw2 = nullptr;
        std::atomic<float> *irType = nullptr, *mix = nullptr;
        std::array<std::atomic<float>*, pedal::genericControlRoles.size()> generic{};
    };
    std::array<SlotParamPtrs, numSlots> slotParams{};
    std::atomic<double> tailSeconds{0};
    std::atomic<float> *globalInputTrim = nullptr;
    std::atomic<float> *globalMasterOut = nullptr;
    struct ParallelParamPtrs {
        std::atomic<float> *splitEnabled = nullptr;
        std::atomic<float> *gainA = nullptr;
        std::atomic<float> *gainB = nullptr;
        std::atomic<float> *panA = nullptr;
        std::atomic<float> *panB = nullptr;
        std::atomic<float> *phaseA = nullptr;
        std::atomic<float> *phaseB = nullptr;
        std::atomic<float> *muteA = nullptr;
        std::atomic<float> *muteB = nullptr;
        std::atomic<float> *dryBlend = nullptr;
    } parallelParams{};

    struct MixerPtrs {
        std::atomic<float> *gain, *pan, *invert, *mute;
    };
    std::array<std::array<MixerPtrs, 4>, 8> mixerParams{};
    pedal::routing::Graph routingState;
    std::array<bool, 8> mixerEverUsed{};
    pedal::routing::Graph legacyRoutingLocked() const;
    void syncRoutingPedalsLocked();
    pedal::routing::MixerValues readRoutingMixers(const RuntimeGraph &) const;
    void processFreeRouting(juce::AudioBuffer<float> &);
    PedalHostContext readHostTransport() const;
    void writeSlotDisplayState(int slotIndex, const PedalDisplayState &in);

    struct DisplaySlotCache {
        std::atomic<uint32_t> seq{0};
        PedalDisplayState state{};
    };
    mutable std::array<DisplaySlotCache, numSlots> displayCaches{};

    std::unique_ptr<RuntimeGraph> currentGraph;
    std::atomic<RuntimeGraph *> pendingGraph{nullptr}, retiredGraph{nullptr};

    std::atomic<bool> stopping{false};
    std::atomic<unsigned> requestVersion{0};
    std::atomic<unsigned> publishedVersion{0}, failedVersion{0};
    std::thread loader;

    mutable std::mutex stateMutex;
    std::vector<ManagedNode> nodes; // Ordered signal chain: Input -> nodes[0] -> nodes[1] ... -> Output
    std::array<bool, numSlots> slotEverAutomated{};
    juce::String message = "Choose or add a pedal from the library", libraryRoot;

    juce::SmoothedValue<float> inputGain, masterGain, chainFade;
    juce::SmoothedValue<float> smoothMixAL, smoothMixAR, smoothMixBL, smoothMixBR, smoothParallelDry;
    void timerCallback() override;
    void updateGraphLatency();
    void adoptPendingGraph();
    std::atomic<int> desiredLatency{0};
    pedal::RateAdapter rateAdapter;
    double rate = 48000;

    int allocateSlotLocked(int preferredSlot = -1);
    void resetSlotParametersToDefault(int slotIndex, const pedal::PackInfo *pack = nullptr);
    void publishActiveGraphLocked(unsigned generation);
    void stopLoader();
    void runLoader();

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR(PedalProcessor)
};
