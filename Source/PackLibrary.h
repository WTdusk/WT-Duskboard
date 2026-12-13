#pragma once
#include <array>
#include <filesystem>
#include <optional>
#include <string>
#include <vector>

namespace pedal {

constexpr int maxConditionControls = 32;
constexpr int maxPanelLeds = 64;

enum class ControlKind {
    Knob,
    Switch,
    PostLevelDb,
};

struct ControlSpec {
    std::string id;
    std::string name, unit;
    ControlKind kind = ControlKind::Knob;
    float minValue = 0.f;
    float maxValue = 10.f;
    float defaultValue = 5.f;
    std::vector<std::string> choices;
};

struct AnchorPreset {
    std::string name;
    std::vector<float> normalizedValues;
};

// Pack-authored physical geometry and hardware. UI controls never depend on filenames.
struct HardwareControl {
    std::string id, label, style = "default";
    float x = 0.5f, y = 0.2f, size = 0.2f;
    std::optional<std::array<float, 2>> faderSize;
    std::array<float, 2> rotaryAngles{225.f, 495.f}; // Clockwise degrees, zero points up.
    std::vector<std::array<float, 4>> choiceLabels; // Normalized hit rectangles in host order.
    std::optional<bool> choiceLabelsPrinted;
    bool momentary = false;
};
// Optional visual-v1 extension. Complete, pack-owned paint recipe; no model-ID
// branches are needed when a new pack uses these reusable hardware families.
struct RenderSpec {
    bool authored = false;
    std::string finish = "powder", edge = "rounded", labels = "generated";
    std::string knobStyle = "fluted", footswitchStyle = "chrome";
    unsigned bodyTop = 0xff30343a, bodyBottom = 0xff15181c, silk = 0xffefede3;
    unsigned knobCap = 0xff15181c, knobSkirt = 0xff07090b, pointer = 0xffefede3;
    float grain = .5f, footswitchSize = .20f;
    int seed = 7351;
    unsigned ledColor = 0; // Optional; zero retains the legacy theme colour.
};
struct LedSpec {
    std::array<float, 2> position{0.5f, 0.65f};
    unsigned color = 0; // Optional; zero falls back to render.led_color / theme.ledColor.
    float size = 0.f;   // Optional normalized width ratio; zero falls back to 10/300.
    std::string bind = "enabled";
    std::optional<int> choice; // When set, lights when bound switch == choice.
};
struct VisualSpec {
    float widthMm = 70.f, heightMm = 120.f, depthMm = 32.f, bevelMm = 2.f, slopeMm = 0.f;
    std::vector<std::array<float, 2>> outline; // Normalized convex outline, arbitrary shape.
    std::vector<HardwareControl> hardware;
    bool hasStomp = true;
    std::array<float, 2> stomp{0.5f, 0.8f}, led{0.5f, 0.65f};
    std::vector<LedSpec> leds; // Pack-authored LED array (0..64), optional.
    std::optional<std::array<float, 4>> stompHitArea; // Normalized x, y, width, height.
    float stompDiameterMm = 0.f;
    std::filesystem::path artwork, hardwareArtwork;
    std::array<float, 2> treadleSize{0.f, 0.f};
    std::optional<std::array<float, 4>> displaySlot; // Normalized x, y, width, height for loader OLED display.
    float panelBreak = 0.f;
    std::vector<float> sideJackLeftY, sideJackRightY; // Normalized Y positions (0..8 per side).
    bool sideJackBrass = false;
    RenderSpec render;
    float metalStompRatio() const {
        return stompDiameterMm > 0 ? stompDiameterMm / widthMm : render.footswitchSize;
    }
    bool hasLed = true;
    bool authored = false;
};

struct PackInfo {
    std::string id, name, description;
    std::string manufacturer = "Unknown";
    std::vector<std::string> effectTypes{"Uncategorized"};
    int builtinTool = -1; // Library-only, never read from a pedal pack.
    std::filesystem::path folder, image;
    std::vector<std::filesystem::path> captures;
    bool continuous = false;

    // Parametric distilled single-model support (optional, non-destructive)
    enum class LoaderKind { None, IR, NAM };
    bool hasParametric = false;
    bool hasIR = false;
    LoaderKind loaderKind = LoaderKind::None;
    std::filesystem::path nativeModule;
    bool hasNativeModule() const { return !nativeModule.empty(); }
    bool hasLoader() const { return loaderKind != LoaderKind::None; }
    bool supportsQualitySelection() const {
        return !id.empty() && builtinTool < 0 && !hasIR && !hasNativeModule() && !hasLoader();
    }
    const char *buildTypeLabel() const {
        if (builtinTool >= 0)
            return "";
        if (loaderKind == LoaderKind::IR)
            return "IR Loader";
        if (loaderKind == LoaderKind::NAM)
            return "NAM Loader";
        if (hasNativeModule())
            return "DSP Model";
        return hasIR ? "IR" : "Sampled";
    }
    bool nativeIsInLibrary(const std::filesystem::path &) const;
    bool isStereo() const { return hasIR || hasNativeModule() || loaderKind == LoaderKind::IR; }
    bool hasRuntimeEngine() const { return hasParametric || isStereo() || hasLoader(); }
    bool hasRuntimeAssets(bool lite) const {
        if (hasLoader())
            return true;
        if (hasNativeModule())
            return std::filesystem::is_regular_file(nativeModule);
        return hasRuntimeEngine() && std::filesystem::is_regular_file(
            hasIR ? irManifest : lite ? parametricLite : parametricFull);
    }
    std::filesystem::path irManifest;
    std::filesystem::path parametricLite;
    std::filesystem::path parametricFull;
    VisualSpec visual;
    std::vector<ControlSpec> controls;
    std::vector<AnchorPreset> anchorPresets;
};

PackInfo inspectPack(const std::filesystem::path &folder);
std::vector<PackInfo> discoverPacks(const std::filesystem::path &root,
                                    std::vector<std::string> *errors = nullptr);
std::filesystem::path resolvePack(const std::filesystem::path &root, const std::string &id,
                                  const std::filesystem::path &previous);
} // namespace pedal
