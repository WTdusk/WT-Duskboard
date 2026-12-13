#include "PackLibrary.h"
#include "PackControlRoles.h"
#include "ModelGrid.h"
#include <algorithm>
#include <cctype>
#include <cmath>
#include <fstream>
#include <json.hpp>
#include <sstream>
#include <stdexcept>

namespace pedal {
namespace {
std::string utf8(const std::filesystem::path &p) {
    const auto s = p.u8string();
    return {s.begin(), s.end()};
}
std::string extension(const std::filesystem::path &p) {
    auto s = p.extension().string();
    std::transform(s.begin(), s.end(), s.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return s;
}
std::string text(const std::filesystem::path &p) {
    std::ifstream file(p, std::ios::binary);
    if (!file)
        throw std::runtime_error("Cannot read pack asset: " + utf8(p.filename()));
    std::ostringstream stream;
    stream << file.rdbuf();
    return stream.str();
}
std::filesystem::path safeRelativeAsset(const std::filesystem::path &folder, const std::string &relName) {
    const auto relative = std::filesystem::u8path(relName);
    if (relative.is_absolute())
        throw std::runtime_error("Pack asset must be relative to its folder");
    for (const auto &part : relative)
        if (part == "..")
            throw std::runtime_error("Pack asset cannot traverse outside its folder");
    return folder / relative;
}
} // namespace

bool PackInfo::nativeIsInLibrary(const std::filesystem::path &library) const {
    return std::filesystem::is_directory(library) &&
           std::filesystem::equivalent(std::filesystem::canonical(folder).parent_path(), library);
}

PackInfo inspectPack(const std::filesystem::path &folder) {
    PackInfo info;
    info.folder = folder;
    info.id = info.name = utf8(folder.filename());
    if (!std::filesystem::is_directory(folder))
        throw std::runtime_error("Pack folder is missing");
    for (const auto &entry : std::filesystem::directory_iterator(folder)) {
        if (!entry.is_regular_file())
            continue;
        auto ext = entry.path().extension().string();
        std::transform(ext.begin(), ext.end(), ext.begin(),
                       [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
        if (ext == ".nam")
            info.captures.push_back(entry.path());
    }
    std::sort(info.captures.begin(), info.captures.end());
    const auto manifest = folder / "pack.json";
    if (std::filesystem::is_regular_file(manifest)) {
        const auto json = nlohmann::json::parse(text(manifest));
        if (json.contains("schema_version") && json["schema_version"] != 1)
            throw std::runtime_error("Unsupported pack schema");
        info.id = json.at("id").get<std::string>();
        info.name = json.value("name", info.name);
        auto validToken = [](const std::string &v) {
            return !v.empty() && v.size() <= 120 && v.find_first_not_of(" ") != std::string::npos &&
                   std::none_of(v.begin(), v.end(), [](unsigned char c) { return c < 32; });
        };
        if (json.contains("manufacturer")) {
            if (!json["manufacturer"].is_string())
                throw std::runtime_error("manufacturer must be a string");
            info.manufacturer = json["manufacturer"].get<std::string>();
            if (!validToken(info.manufacturer))
                throw std::runtime_error("Invalid manufacturer");
        }
        if (json.contains("effect_types")) {
            const auto &types = json["effect_types"];
            if (!types.is_array() || types.empty() || types.size() > 16)
                throw std::runtime_error("effect_types must contain 1 to 16 names");
            info.effectTypes.clear();
            for (const auto &t : types) {
                if (!t.is_string())
                    throw std::runtime_error("Effect type must be a string");
                auto v = t.get<std::string>();
                if (!validToken(v) ||
                    std::find(info.effectTypes.begin(), info.effectTypes.end(), v) != info.effectTypes.end())
                    throw std::runtime_error("Invalid or duplicate effect type");
                info.effectTypes.push_back(v);
            }
        }
        const auto child = [&](const std::string &name) {
            const auto relative = std::filesystem::u8path(name);
            if (relative.has_parent_path() || relative.is_absolute())
                throw std::runtime_error("Pack asset must be a file in its folder");
            return folder / relative;
        };
        if (json.contains("image"))
            info.image = child(json.at("image").get<std::string>());
        if (json.contains("description"))
            info.description = text(child(json.at("description").get<std::string>()));
        if (json.contains("captures")) {
            std::vector<std::filesystem::path> ordered;
            for (const auto &capture : json.at("captures")) {
                auto path = child(capture.get<std::string>());
                if (!std::filesystem::is_regular_file(path) || extension(path) != ".nam")
                    throw std::runtime_error("Manifest capture is missing");
                if (std::find(ordered.begin(), ordered.end(), path) != ordered.end())
                    throw std::runtime_error("Duplicate manifest capture");
                ordered.push_back(path);
            }
            if (ordered.size() != info.captures.size())
                throw std::runtime_error(
                    "Manifest capture list does not match folder; update the pack manifest");
            info.captures = std::move(ordered);
        }
        if (json.contains("visual")) {
            const auto v =
                nlohmann::json::parse(text(safeRelativeAsset(folder, json.at("visual").get<std::string>())));
            if (v.value("version", 0) != 1)
                throw std::runtime_error("Unsupported visual version");
            auto &vs = info.visual;
            const auto dimensions = v.at("dimensions_mm").get<std::array<float, 3>>();
            vs.widthMm = dimensions[0];
            vs.heightMm = dimensions[1];
            vs.depthMm = dimensions[2];
            for (float n : dimensions)
                if (!std::isfinite(n) || n < 1.f || n > 1000.f)
                    throw std::runtime_error("Invalid visual dimensions");
            vs.bevelMm = v.value("bevel_mm", 2.f);
            vs.slopeMm = v.value("slope_mm", 0.f);
            if (!std::isfinite(vs.slopeMm) || std::abs(vs.slopeMm) > vs.depthMm * .8f)
                throw std::runtime_error("Invalid top slope");
            if (!std::isfinite(vs.bevelMm) || vs.bevelMm < 0 || vs.bevelMm > vs.depthMm / 2)
                throw std::runtime_error("Invalid bevel");
            vs.outline = v.at("outline").get<std::vector<std::array<float, 2>>>();
            if (vs.outline.size() < 3 || vs.outline.size() > 128)
                throw std::runtime_error("Visual outline needs 3..128 vertices");
            const auto point = [](const auto &p) {
                for (float n : p)
                    if (!std::isfinite(n) || n < 0 || n > 1)
                        throw std::runtime_error("Visual coordinates must be 0..1");
            };
            float sign = 0;
            for (size_t i = 0; i < vs.outline.size(); ++i) {
                const auto &a = vs.outline[i], &b = vs.outline[(i + 1) % vs.outline.size()],
                           &c = vs.outline[(i + 2) % vs.outline.size()];
                point(a);
                const float cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]);
                if (std::abs(cross) > 1.e-6f) {
                    if (sign * cross < 0)
                        throw std::runtime_error("Visual outline must be convex and ordered");
                    sign = cross;
                }
            }
            for (size_t i = 0; i < vs.outline.size(); ++i) {
                const auto &a = vs.outline[i], &b = vs.outline[(i + 1) % vs.outline.size()];
                for (const auto &p : vs.outline)
                    if (((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) * sign < -1.e-7f)
                        throw std::runtime_error("Outline self-intersects or is concave");
            }
            if (sign == 0)
                throw std::runtime_error("Visual outline has zero area");
            for (const auto &h : v.at("hardware")) {
                HardwareControl control;
                control.id = h.at("id");
                control.label = h.value("label", control.id);
                auto pos = h.at("position").get<std::array<float, 2>>();
                point(pos);
                control.x = pos[0];
                control.y = pos[1];
                control.size = h.value("size", 0.2f);
                control.style = h.value("style", "default");
                if (h.contains("rotary_angles")) control.rotaryAngles=h.at("rotary_angles").get<std::array<float,2>>();
                if (h.contains("choice_labels")) control.choiceLabels=h.at("choice_labels").get<std::vector<std::array<float,4>>>();
                if (h.contains("choice_labels_printed")) {
                    const auto &printed = h.at("choice_labels_printed");
                    if (!printed.is_boolean() || control.choiceLabels.empty() || control.style != "rotary")
                        throw std::runtime_error("Choice label artwork flag requires clickable rotary labels");
                    control.choiceLabelsPrinted = printed.get<bool>();
                }
                const auto angles=control.rotaryAngles;
                if (!std::isfinite(angles[0]) || !std::isfinite(angles[1]) || angles[0]<0 || angles[1]>720 ||
                    angles[1]<=angles[0] || angles[1]-angles[0]>360)
                    throw std::runtime_error("Invalid rotary angles");
                if ((h.contains("rotary_angles") || h.contains("choice_labels")) && control.style!="rotary")
                    throw std::runtime_error("Rotary geometry requires rotary style");
                for (const auto &box:control.choiceLabels) {
                    for (float value:box) if (!std::isfinite(value) || value<0 || value>1)
                        throw std::runtime_error("Invalid rotary label box");
                    if (box[2]<=0 || box[3]<=0 || box[0]+box[2]>1.00001f || box[1]+box[3]>1.00001f)
                        throw std::runtime_error("Rotary label outside panel");
                }
                if (control.style != "default" && control.style != "slide" && control.style != "toggle" &&
                    control.style != "rotary" && control.style != "toggle3" && control.style != "footswitch" &&
                    control.style != "footswitch_brass" && control.style != "button" &&
                    control.style != "fader_v" && control.style != "fader_h")
                    throw std::runtime_error("Unsupported physical control style");
                if (h.contains("fader_size")) {
                    if (control.style != "fader_v" && control.style != "fader_h")
                        throw std::runtime_error("Fader size requires fader_v or fader_h style");
                    const auto &fs = h.at("fader_size");
                    if (!fs.is_array() || fs.size() != 2 || !fs[0].is_number() || !fs[1].is_number())
                        throw std::runtime_error("Fader size must be [width, height]");
                    const auto sz = fs.get<std::array<float, 2>>();
                    if (!std::isfinite(sz[0]) || !std::isfinite(sz[1]) || sz[0] < 0.01f || sz[0] > 0.8f ||
                        sz[1] < 0.01f || sz[1] > 0.8f)
                        throw std::runtime_error("Invalid fader size");
                    control.faderSize = sz;
                }
                if (control.style != "default" && control.style != "rotary" && control.style != "fader_v" &&
                    control.style != "fader_h" && control.id != "mode" && control.id != "sw1" &&
                    control.id != "sw2" && control.id != "ir_type" && genericControlIndex(control.id) < 0)
                    throw std::runtime_error(
                        "Physical switch presentation requires a switch or generic control");
                if (h.contains("momentary")) {
                    if (!h.at("momentary").is_boolean())
                        throw std::runtime_error("Momentary flag must be boolean");
                    control.momentary = h.at("momentary").get<bool>();
                    if (control.momentary && control.style != "footswitch" &&
                        control.style != "footswitch_brass" && control.style != "button" &&
                        control.style != "toggle" && control.style != "slide")
                        throw std::runtime_error(
                            "Momentary mode requires a two-state physical switch style");
                }
                if (!std::isfinite(control.size) || control.size < 0.01f || control.size > 0.8f)
                    throw std::runtime_error("Invalid hardware size");
                if (std::any_of(vs.hardware.begin(), vs.hardware.end(),
                                [&](const auto &x) { return x.id == control.id; }))
                    throw std::runtime_error("Duplicate physical control");
                vs.hardware.push_back(control);
            }
            vs.hasStomp = !v.contains("stomp") || !v["stomp"].is_null();
            if (vs.hasStomp) {
                vs.stomp = v.value("stomp", vs.stomp);
                point(vs.stomp);
            }
            if (v.contains("stomp_hit_area")) {
                if (!vs.hasStomp)
                    throw std::runtime_error("Stomp hit area requires a stomp position");
                const auto &area = v.at("stomp_hit_area");
                if (!area.is_array() || area.size() != 4 ||
                    !std::all_of(area.begin(), area.end(), [](const auto &n) { return n.is_number(); }))
                    throw std::runtime_error("Stomp hit area needs four numeric coordinates");
                const auto box = area.get<std::array<float, 4>>();
                point(box);
                const auto [x, y, width, height] = box;
                if (width <= 0 || height <= 0 || x + width > 1 || y + height > 1 ||
                    vs.stomp[0] <= x || vs.stomp[0] >= x + width ||
                    vs.stomp[1] <= y || vs.stomp[1] >= y + height)
                    throw std::runtime_error("Stomp hit area must fit on the panel and contain its centre");
                vs.stompHitArea = box;
            }
            vs.hasLed = !v.contains("led") || !v["led"].is_null();
            if (vs.hasLed) {
                vs.led = v.value("led", vs.led);
                point(vs.led);
            }
            if (v.contains("leds")) {
                const auto &ledList = v.at("leds");
                if (!ledList.is_array() || ledList.size() > static_cast<size_t>(maxPanelLeds))
                    throw std::runtime_error("Panel LED array supports 0 to 64 LEDs");
                auto parseHex = [](const std::string &value) -> unsigned {
                    if (value.size() != 7 || value[0] != '#' ||
                        !std::all_of(value.begin() + 1, value.end(),
                                     [](unsigned char ch) { return std::isxdigit(ch); }))
                        throw std::runtime_error("Expected #RRGGBB LED colour");
                    return 0xff000000u | static_cast<unsigned>(std::stoul(value.substr(1), nullptr, 16));
                };
                for (const auto &entry : ledList) {
                    if (!entry.is_object())
                        throw std::runtime_error("LED entry must be an object");
                    LedSpec led;
                    led.position = entry.at("position").get<std::array<float, 2>>();
                    point(led.position);
                    if (entry.contains("color"))
                        led.color = parseHex(entry.at("color").get<std::string>());
                    if (entry.contains("size")) {
                        if (!entry.at("size").is_number())
                            throw std::runtime_error("LED size must be numeric");
                        led.size = entry.at("size").get<float>();
                        if (!std::isfinite(led.size) || led.size < 0.005f || led.size > 0.15f)
                            throw std::runtime_error("LED size must be 0.005..0.15");
                    }
                    if (entry.contains("bind")) {
                        if (!entry.at("bind").is_string())
                            throw std::runtime_error("LED bind must be a string");
                        led.bind = entry.at("bind").get<std::string>();
                    }
                    if (entry.contains("choice")) {
                        if (!entry.at("choice").is_number_integer())
                            throw std::runtime_error("LED choice must be an integer");
                        const auto ch = entry.at("choice").get<int64_t>();
                        if (ch < 0 || ch > 1024)
                            throw std::runtime_error("LED choice out of range");
                        led.choice = static_cast<int>(ch);
                    }
                    vs.leds.push_back(std::move(led));
                }
            }
            if (v.contains("artwork")) {
                vs.artwork = safeRelativeAsset(folder, v.at("artwork").get<std::string>());
                if (!std::filesystem::is_regular_file(vs.artwork))
                    throw std::runtime_error("Missing surface artwork");
            }
            if (v.contains("hardware_artwork")) {
                vs.hardwareArtwork = safeRelativeAsset(folder, v.at("hardware_artwork").get<std::string>());
                if (!std::filesystem::is_regular_file(vs.hardwareArtwork))
                    throw std::runtime_error("Missing hardware overlay artwork");
            }
            if (v.contains("treadle_size")) {
                if (!vs.hasStomp)
                    throw std::runtime_error("Treadle footprint requires a stomp position");
                vs.treadleSize = v.at("treadle_size").get<std::array<float, 2>>();
                for (size_t i = 0; i < 2; ++i)
                    if (!std::isfinite(vs.treadleSize[i]) || vs.treadleSize[i] < .1f ||
                        vs.treadleSize[i] > .95f || vs.stomp[i] - vs.treadleSize[i] * .5f < 0 ||
                        vs.stomp[i] + vs.treadleSize[i] * .5f > 1)
                        throw std::runtime_error("Treadle footprint exceeds the physical face");
            }
            if (v.contains("display_slot")) {
                const auto &area = v.at("display_slot");
                if (!area.is_array() || area.size() != 4 ||
                    !std::all_of(area.begin(), area.end(), [](const auto &n) { return n.is_number(); }))
                    throw std::runtime_error("Display slot needs four numeric coordinates");
                const auto box = area.get<std::array<float, 4>>();
                point(box);
                if (box[2] <= 0.02f || box[3] <= 0.02f || box[0] + box[2] > 1.00001f || box[1] + box[3] > 1.00001f)
                    throw std::runtime_error("Display slot must fit on the panel");
                vs.displaySlot = box;
            }
            vs.panelBreak = v.value("panel_break", 0.f);
            if (!std::isfinite(vs.panelBreak) ||
                (v.contains("panel_break") && (vs.panelBreak < .1f || vs.panelBreak > .6f)))
                throw std::runtime_error("Panel break must be 0.1..0.6");
            if (v.contains("side_jacks")) {
                const auto &jacks = v.at("side_jacks");
                if (!jacks.is_object() || !jacks.contains("metal"))
                    throw std::runtime_error("Side jacks need positions and metal");
                const bool aligned = jacks.size() == 2 && jacks.contains("y");
                if (!aligned && (jacks.size() != 3 || !jacks.contains("left_y") || !jacks.contains("right_y")))
                    throw std::runtime_error("Side jacks need y or both left_y and right_y");
                const auto readPositions = [&](const char *key) {
                    std::vector<float> out;
                    const auto &value = jacks.at(key);
                    auto checkOne = [](const nlohmann::json &vItem) {
                        if (!vItem.is_number())
                            throw std::runtime_error("Side jack position must be numeric");
                        const auto y = vItem.get<float>();
                        if (!std::isfinite(y) || y < .05f || y > .95f)
                            throw std::runtime_error("Side jack position must be 0.05..0.95");
                        return y;
                    };
                    if (value.is_array()) {
                        if (value.size() > 8)
                            throw std::runtime_error("Side jacks support at most 8 jacks per side");
                        for (const auto &item : value)
                            out.push_back(checkOne(item));
                    } else {
                        out.push_back(checkOne(value));
                    }
                    return out;
                };
                vs.sideJackLeftY = readPositions(aligned ? "y" : "left_y");
                vs.sideJackRightY = readPositions(aligned ? "y" : "right_y");
                const auto metal = jacks.at("metal").get<std::string>();
                if (metal != "nickel" && metal != "brass")
                    throw std::runtime_error("Side jack metal must be nickel or brass");
                vs.sideJackBrass = metal == "brass";
            }
            vs.authored = true;
            if (v.contains("render")) {
                const auto &r = v.at("render");
                const std::vector<std::string> fields{
                    "finish",   "edge",        "labels", "knob_style",     "footswitch_style",
                    "body_top", "body_bottom", "silk",   "knob_cap",       "knob_skirt",
                    "pointer",  "grain",       "seed",   "footswitch_size"};
                if (!r.is_object() || r.size() < fields.size() || r.size() > fields.size() + 1)
                    throw std::runtime_error("Render recipe must contain the complete supported fields");
                for (const auto &key : fields)
                    if (!r.contains(key))
                        throw std::runtime_error("Missing render field: " + key);
                for (const auto &[key, value] : r.items())
                    if (key != "led_color" && std::find(fields.begin(), fields.end(), key) == fields.end())
                        throw std::runtime_error("Unknown render field: " + key);
                auto token = [&](const char *key, std::initializer_list<const char *> allowed) {
                    const auto value = r.at(key).get<std::string>();
                    if (std::none_of(allowed.begin(), allowed.end(), [&](auto s) { return value == s; }))
                        throw std::runtime_error(std::string("Unknown render style: ") + key);
                    return value;
                };
                auto colour = [&](const char *key) {
                    const auto value = r.at(key).get<std::string>();
                    if (value.size() != 7 || value[0] != '#' ||
                        !std::all_of(value.begin() + 1, value.end(),
                                     [](unsigned char ch) { return std::isxdigit(ch); }))
                        throw std::runtime_error(std::string("Expected #RRGGBB: ") + key);
                    return 0xff000000u | static_cast<unsigned>(std::stoul(value.substr(1), nullptr, 16));
                };
                auto &paint = vs.render;
                paint.finish = token("finish", {"powder", "crinkle", "sparkle", "bead", "illustrated"});
                paint.edge = token("edge", {"rounded", "folded", "cast"});
                paint.labels = token("labels", {"generated", "artwork"});
                paint.knobStyle = token("knob_style", {"fluted", "boss", "acrylic", "smooth", "knurled", "scalloped"});
                paint.footswitchStyle = token("footswitch_style", {"chrome", "brass", "rubber", "button"});
                paint.bodyTop = colour("body_top");
                paint.bodyBottom = colour("body_bottom");
                paint.silk = colour("silk");
                paint.knobCap = colour("knob_cap");
                paint.knobSkirt = colour("knob_skirt");
                paint.pointer = colour("pointer");
                if (r.contains("led_color"))
                    paint.ledColor = colour("led_color");
                paint.grain = r.at("grain").get<float>();
                paint.footswitchSize = r.at("footswitch_size").get<float>();
                if (!r.at("seed").is_number_integer())
                    throw std::runtime_error("Texture seed must be an integer");
                const auto seed = r.at("seed").get<int64_t>();
                if (!std::isfinite(paint.grain) || paint.grain < 0 || paint.grain > 1 || seed < 0 ||
                    seed > 65535 || !std::isfinite(paint.footswitchSize) || paint.footswitchSize < .02f ||
                    paint.footswitchSize > .5f)
                    throw std::runtime_error("Render amount, seed or footswitch size out of range");
                if (paint.labels == "artwork" && vs.artwork.empty())
                    throw std::runtime_error("Artwork labels require an artwork asset");
                paint.seed = static_cast<int>(seed);
                paint.authored = true;
            }
            if (v.contains("stomp_diameter_mm")) {
                if (!vs.hasStomp)
                    throw std::runtime_error("Stomp diameter requires a stomp position");
                const auto &diameter = v.at("stomp_diameter_mm");
                if (!diameter.is_number())
                    throw std::runtime_error("Stomp diameter must be numeric");
                vs.stompDiameterMm = diameter.get<float>();
                const auto ratio = vs.stompDiameterMm / vs.widthMm;
                if (!vs.render.authored || vs.render.footswitchStyle == "rubber" || vs.treadleSize[0] > 0 ||
                    !std::isfinite(ratio) || ratio < .02f || ratio > .5f)
                    throw std::runtime_error("Stomp diameter requires a non-rubber footswitch and 2 to 50% panel width");
            }
        }
        const bool native = json.contains("native");
        const bool isIR = json.contains("ir");
        const bool neural = json.contains("parametric");
        const bool isLoader = json.contains("loader");
        if (int(native) + int(isIR) + int(neural) + int(isLoader) > 1)
            throw std::runtime_error("Choose exactly one audio engine");
        if (isLoader) {
            const auto &engine = json.at("loader");
            if (!engine.is_object() || engine.size() != 3 || !engine.at("version").is_number_integer() ||
                engine.at("version") != 1 || !engine.at("kind").is_string() || !engine.at("controls").is_array())
                throw std::runtime_error("Unsupported loader engine contract");
            const auto kind = engine.at("kind").get<std::string>();
            if (kind == "ir")
                info.loaderKind = PackInfo::LoaderKind::IR;
            else if (kind == "nam")
                info.loaderKind = PackInfo::LoaderKind::NAM;
            else
                throw std::runtime_error("Unsupported loader kind: " + kind);
        }
        if (native) {
            const auto &engine = json.at("native");
            if (!engine.is_object() || engine.size() != 4 || !engine.at("version").is_number_integer() ||
                engine.at("version") != 1 || engine.at("platform") != "windows-x64" ||
                !engine.at("controls").is_array())
                throw std::runtime_error("Unsupported native DSP contract");
            const auto path = engine.at("module").get<std::string>();
            const auto module = safeRelativeAsset(folder, path);
            if (path.find(':') != std::string::npos || extension(module) != ".dll" ||
                !std::filesystem::is_regular_file(module))
                throw std::runtime_error("Missing or invalid native DSP module");
            const auto resolved = std::filesystem::canonical(module);
            const auto withinPack = resolved.lexically_relative(std::filesystem::canonical(folder));
            if (withinPack.empty() || withinPack.is_absolute() || *withinPack.begin() == "..")
                throw std::runtime_error("Native DSP module must stay inside its Pack");
            const auto license = safeRelativeAsset(folder, json.at("license").get<std::string>());
            if (!std::filesystem::is_regular_file(license))
                throw std::runtime_error("Missing native DSP license");
            info.nativeModule = resolved;
        }
        if ((json.contains("parametric") && json["parametric"].is_object()) || (isIR && json["ir"].is_object()) || native || isLoader) {
            const auto &pm = json[native ? "native" : isLoader ? "loader" : isIR ? "ir" : "parametric"];
            if(isIR) {
                if(pm.at("version")!=1 || pm.at("sample_rate")!=48000) throw std::runtime_error("Unsupported IR engine");
                info.irManifest=safeRelativeAsset(folder,pm.at("bank").get<std::string>());
                if(!std::filesystem::is_regular_file(info.irManifest)) throw std::runtime_error("Missing IR bank");
                const auto bank=nlohmann::json::parse(text(info.irManifest));
                const auto version=bank.at("version");
                if((version!=1 && version!=2 && version!=3) || bank.at("sample_rate")!=48000 || bank.at("matrix_channels")!="LL,RL,LR,RR" || bank.at("types").size()!=12 || bank.at("states").empty() || bank.at("states").size()>512) throw std::runtime_error("Invalid IR bank");
                for(const auto &s:bank.at("states")) {
                    const auto wav=safeRelativeAsset(folder,s.at("file").get<std::string>());
                    const auto length=s.at("samples").get<int>();
                    if(length<32 || length>48000*180 || extension(wav)!=".wav" || !std::filesystem::is_regular_file(wav)) throw std::runtime_error("Missing or invalid IR matrix");
                }
            }
            const auto litePath = (isIR || native || isLoader)?info.irManifest:safeRelativeAsset(folder, pm.value("lite", ""));
            const auto fullPath = (isIR || native || isLoader)?info.irManifest:safeRelativeAsset(folder, pm.value("full", ""));
            if (isIR || native || isLoader || (std::filesystem::is_regular_file(litePath) && std::filesystem::is_regular_file(fullPath) &&
                extension(litePath) == ".nam" && extension(fullPath) == ".nam")) {
                info.parametricLite = litePath;
                info.parametricFull = fullPath;
                if (pm.contains("controls") && pm["controls"].is_array()) {
                    for (const auto &cj : pm["controls"]) {
                        ControlSpec spec;
                        spec.id = cj.at("id").get<std::string>();
                        spec.name = cj.value("name", spec.id);
                        if (native || isLoader)
                            spec.unit = cj.value("unit", "");
                        const auto typeStr = cj.value("type", "knob");
                        if (typeStr == "switch") {
                            spec.kind = ControlKind::Switch;
                            if (cj.contains("choices"))
                                for (const auto &ch : cj["choices"])
                                    spec.choices.push_back(ch.get<std::string>());
                            spec.minValue = 0.f;
                            spec.maxValue = std::max(0.f, static_cast<float>(spec.choices.size()) - 1.f);
                            spec.defaultValue = cj.value("default", 0.f);
                        } else if (typeStr == "post_level_db") {
                            spec.kind = ControlKind::PostLevelDb;
                            spec.minValue = cj.value("min", -24.f);
                            spec.maxValue = cj.value("max", 12.f);
                            spec.defaultValue = cj.value("default", 0.f);
                        } else {
                            if (typeStr != "knob")
                                throw std::runtime_error("Unsupported control type");
                            spec.kind = ControlKind::Knob;
                            spec.minValue = cj.value("min", 0.f);
                            spec.maxValue = cj.value("max", 10.f);
                            spec.defaultValue = cj.value("default", 5.f);
                        }
                        info.controls.push_back(std::move(spec));
                    }
                }
                if (pm.contains("anchor_presets") && pm["anchor_presets"].is_array()) {
                    for (const auto &aj : pm["anchor_presets"]) {
                        AnchorPreset ap;
                        ap.name = aj.value("name", "");
                        if (aj.contains("values") && aj["values"].is_array())
                            for (const auto &v : aj["values"])
                                ap.normalizedValues.push_back(v.get<float>());
                        info.anchorPresets.push_back(std::move(ap));
                    }
                }
                info.hasParametric = !isIR && !native && !isLoader && !info.controls.empty();
                info.hasIR = isIR && !info.controls.empty();
            }
        }

    }
    std::vector<std::string> controlIDs;
    const std::vector<std::string> allowed = info.hasNativeModule()
        ? std::vector<std::string>{"gain","tone","aux1","aux2","mix","mode","sw1","sw2"}
        : info.hasLoader() ? std::vector<std::string>{"gain","tone","level","aux1","aux2","mix","mode","sw1","sw2"}
        : info.hasIR ? std::vector<std::string>{"gain","tone","level","aux1","aux2","ir_type","mix"}
                     : std::vector<std::string>{"gain","tone","level","aux1","aux2","mode","sw1","sw2"};
    for (const auto &c : info.controls) {
        if ((std::find(allowed.begin(), allowed.end(), c.id) == allowed.end() &&
             !((info.hasNativeModule() || info.hasLoader()) && genericControlIndex(c.id) >= 0)) ||
            std::find(controlIDs.begin(), controlIDs.end(), c.id) != controlIDs.end())
            throw std::runtime_error("Unsupported or duplicate control role");
        const bool isGenericNative = (info.hasNativeModule() || info.hasLoader()) && genericControlIndex(c.id) >= 0;
        if ((c.id == "level") != (c.kind == ControlKind::PostLevelDb) ||
            (!isGenericNative &&
             ((c.id == "mode" || c.id == "sw1" || c.id == "sw2" || c.id == "ir_type") !=
              (c.kind == ControlKind::Switch))) ||
            (isGenericNative && c.kind != ControlKind::Knob && c.kind != ControlKind::Switch))
            throw std::runtime_error("Parameter role and type do not match");
        controlIDs.push_back(c.id);
        if (!std::isfinite(c.minValue) || !std::isfinite(c.maxValue) || !std::isfinite(c.defaultValue) ||
            c.maxValue <= c.minValue || c.defaultValue < c.minValue || c.defaultValue > c.maxValue)
            throw std::runtime_error("Invalid control range/default");
        if (c.kind == ControlKind::PostLevelDb && c.id != "level")
            throw std::runtime_error("Post level must use level role");
        if (c.kind == ControlKind::Switch &&
            (c.choices.size() < 2 ||
             (!isGenericNative && c.choices.size() > (c.id == "ir_type" ? 12u : c.id == "mode" ? 4u : 2u))))
            throw std::runtime_error("Unsupported switch choices");
    }
    if (info.hasNativeModule()) {
        if (controlIDs.empty() || controlIDs.size() > maxConditionControls || !info.captures.empty())
            throw std::runtime_error("Native DSP requires 1 to 32 controls and no captures");
        for (const auto &c : info.controls)
            if (c.unit.size() > 16 ||
                (c.kind == ControlKind::Switch &&
                 (!c.unit.empty() || std::floor(c.defaultValue) != c.defaultValue)) ||
                c.minValue < -1000000.f || c.maxValue > 1000000.f)
                throw std::runtime_error("Invalid native DSP control range, default or unit");
    }
    for (const auto &h : info.visual.hardware)
        if (std::none_of(info.controls.begin(), info.controls.end(),
                         [&](const auto &c) { return c.id == h.id; }))
            throw std::runtime_error("Physical control has no audio parameter: " + h.id);
    for (const auto &h : info.visual.hardware)
        if (h.style != "default") {
            const auto c = std::find_if(info.controls.begin(), info.controls.end(),
                                        [&](const auto &v) { return v.id == h.id; });
            if (h.style == "fader_v" || h.style == "fader_h") {
                if (c == info.controls.end() || c->kind == ControlKind::Switch)
                    throw std::runtime_error("Physical fader style requires a continuous knob or level control");
                continue;
            }
            const bool anyChoiceSwitch =
                h.style == "rotary" || h.style == "footswitch" || h.style == "footswitch_brass" || h.style == "button";
            if (c == info.controls.end() || c->kind != ControlKind::Switch ||
                ((!anyChoiceSwitch || h.momentary) && c->choices.size() != (h.style == "toggle3" ? 3u : 2u)))
                throw std::runtime_error("Physical switch style does not match the number of choices");
            if (!h.choiceLabels.empty() && h.choiceLabels.size() != c->choices.size())
                throw std::runtime_error("Rotary labels must match every switch choice");
        }
    for (const auto &led : info.visual.leds) {
        if (led.bind == "enabled") {
            if (led.choice.has_value())
                throw std::runtime_error("LED choice requires a bound switch parameter");
            continue;
        }
        const auto c = std::find_if(info.controls.begin(), info.controls.end(),
                                    [&](const auto &v) { return v.id == led.bind; });
        if (c == info.controls.end())
            throw std::runtime_error("LED binds to unknown audio parameter: " + led.bind);
        if (led.choice.has_value()) {
            if (c->kind != ControlKind::Switch || *led.choice < 0 ||
                static_cast<size_t>(*led.choice) >= c->choices.size())
                throw std::runtime_error("LED choice out of range for bound switch");
        }
    }
    if (info.visual.treadleSize[0] > 0 &&
        (!info.visual.render.authored || info.visual.render.footswitchStyle != "rubber"))
        throw std::runtime_error("Treadle footprint requires the rubber hardware family");
    if (info.description.empty() && std::filesystem::exists(folder / "Description.txt"))
        info.description = text(folder / "Description.txt");
    if (info.image.empty()) {
        std::vector<std::filesystem::path> pictures;
        for (const auto &entry : std::filesystem::directory_iterator(folder)) {
            auto ext = entry.path().extension().string();
            std::transform(ext.begin(), ext.end(), ext.begin(),
                           [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
            if (ext == ".png" || ext == ".jpg" || ext == ".jpeg")
                pictures.push_back(entry.path());
        }
        std::sort(pictures.begin(), pictures.end());
        if (!pictures.empty())
            info.image = pictures.front();
    }
    if ((!info.hasRuntimeEngine() && info.captures.empty()) || info.captures.size() > 512)
        throw std::runtime_error("Pack requires 1 to 512 captures");
    if (info.id.empty())
        throw std::runtime_error("Pack ID is empty");
    if (!info.image.empty() && !std::filesystem::is_regular_file(info.image))
        throw std::runtime_error("Pack image is missing");
    // Only recognize the exact verified full grid; sparse packs remain snapshots in raw capture mode.
    if (info.captures.size() == 180) {
        try {
            scan(folder);
            info.continuous = true;
        } catch (...) {
        }
    }
    return info;
}

std::vector<PackInfo> discoverPacks(const std::filesystem::path &root, std::vector<std::string> *errors) {
    std::vector<PackInfo> packs;
    if (!std::filesystem::is_directory(root))
        return packs;

    // If the user pointed directly at a single pack directory (contains pack.json), step up if parent has
    // packs, else return that pack!
    if (std::filesystem::is_regular_file(root / "pack.json")) {
        const auto parent = root.parent_path();
        if (!parent.empty() && parent != root && std::filesystem::is_directory(parent)) {
            bool siblingPackFound = false;
            for (const auto &sib : std::filesystem::directory_iterator(parent)) {
                if (sib.is_directory() && sib.path() != root &&
                    std::filesystem::is_regular_file(sib.path() / "pack.json")) {
                    siblingPackFound = true;
                    break;
                }
            }
            if (siblingPackFound)
                return discoverPacks(parent, errors);
        }
        try {
            packs.push_back(inspectPack(root));
        } catch (const std::exception &e) {
            if (!errors)
                throw;
            errors->push_back(utf8(root.filename()) + ": " + e.what());
        }
        return packs;
    }

    for (const auto &entry : std::filesystem::directory_iterator(root)) {
        if (!entry.is_directory())
            continue;
        // Skip internal distilled model subdirectories ("parametric") so they are never mistaken for raw
        // packs!
        auto dirLower = utf8(entry.path().filename());
        std::transform(dirLower.begin(), dirLower.end(), dirLower.begin(),
                       [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
        if (dirLower == "parametric")
            continue;

        bool hasCapture = false;
        for (const auto &asset : std::filesystem::directory_iterator(entry.path()))
            if (asset.is_regular_file() && extension(asset.path()) == ".nam") {
                hasCapture = true;
                break;
            }
        if (!hasCapture && !std::filesystem::is_regular_file(entry.path() / "pack.json"))
            continue;
        try {
            auto info = inspectPack(entry.path());
            if (std::any_of(packs.begin(), packs.end(), [&](const auto &p) { return p.id == info.id; }))
                throw std::runtime_error("Duplicate pack ID: " + info.id);
            packs.push_back(std::move(info));
        } catch (const std::exception &e) {
            if (!errors)
                throw;
            errors->push_back(utf8(entry.path().filename()) + ": " + e.what());
        }
    }
    std::sort(packs.begin(), packs.end(), [](const auto &a, const auto &b) { return a.name < b.name; });
    return packs;
}

std::filesystem::path resolvePack(const std::filesystem::path &root, const std::string &id,
                                  const std::filesystem::path &previous) {
    if (std::filesystem::is_directory(previous)) {
        auto info = inspectPack(previous);
        if ((id.empty() || info.id == id) && (!info.hasNativeModule() || info.nativeIsInLibrary(root)))
            return previous;
    }
    std::vector<std::string> ignoredErrors;
    if (std::filesystem::is_directory(root))
        for (const auto &pack : discoverPacks(root, &ignoredErrors))
            if (((!id.empty() && pack.id == id) ||
                 (id.empty() && pack.folder.filename() == previous.filename())) &&
                (!pack.hasNativeModule() || pack.nativeIsInLibrary(root)))
                return pack.folder;
    throw std::runtime_error("Pack not found. Choose the Pedal Pack library folder.");
}
} // namespace pedal
