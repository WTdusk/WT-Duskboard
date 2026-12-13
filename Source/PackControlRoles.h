#pragma once
#include <array>
#include <string_view>

namespace pedal {
inline constexpr std::array genericControlRoles{
    "param1",  "param2",  "param3",  "param4",  "param5",  "param6",  "param7",  "param8",
    "param9",  "param10", "param11", "param12", "param13", "param14", "param15", "param16",
    "param17", "param18", "param19", "param20", "param21", "param22", "param23", "param24",
    "param25", "param26", "param27", "param28", "param29", "param30", "param31", "param32"};
inline constexpr std::array slotControlRoles{
    "enabled", "gain",    "tone",    "level",   "aux1",    "aux2",    "mode",    "sw1",
    "sw2",     "ir_type", "mix",     "param1",  "param2",  "param3",  "param4",  "param5",
    "param6",  "param7",  "param8",  "param9",  "param10", "param11", "param12", "param13",
    "param14", "param15", "param16", "param17", "param18", "param19", "param20", "param21",
    "param22", "param23", "param24", "param25", "param26", "param27", "param28", "param29",
    "param30", "param31", "param32"};

inline int genericControlIndex(std::string_view role) noexcept {
    if (role.size() < 6 || role.size() > 7 || role.substr(0, 5) != "param")
        return -1;
    int value = 0;
    for (size_t i = 5; i < role.size(); ++i) {
        const char ch = role[i];
        if (ch < '0' || ch > '9' || (i == 5 && ch == '0'))
            return -1;
        value = value * 10 + (ch - '0');
    }
    if (value < 1 || value > static_cast<int>(genericControlRoles.size()))
        return -1;
    return value - 1;
}
} // namespace pedal
