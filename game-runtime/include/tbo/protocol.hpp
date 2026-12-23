#pragma once
#include <nlohmann/json.hpp>
#include <cmath>
#include <cstdint>
#include <set>
#include <string>
#include <string_view>

namespace tbo {
using Json = nlohmann::json;
inline constexpr int protocol_version = 5;
inline constexpr float tick_seconds = 0.05f;
inline constexpr float view_radius = 28.0f;
inline constexpr float spatial_cell_size = 8.0f;
inline constexpr std::size_t max_visible_detail = 256;
struct Vec2 { float x{}, z{}; };
inline float distance2(Vec2 a, Vec2 b) { return (a.x-b.x)*(a.x-b.x)+(a.z-b.z)*(a.z-b.z); }
inline bool exact_keys(const Json& value, std::initializer_list<std::string_view> keys) {
    if (!value.is_object() || value.size() != keys.size()) return false;
    for (auto key : keys) if (!value.contains(std::string(key))) return false;
    return true;
}
inline bool bounded_string(const Json& value, std::size_t min, std::size_t max) {
    return value.is_string() && value.get_ref<const std::string&>().size() >= min && value.get_ref<const std::string&>().size() <= max;
}
inline bool finite_number(const Json& value, float min, float max) {
    if (!value.is_number()) return false;
    const double v = value.get<double>();
    return std::isfinite(v) && v >= min && v <= max;
}
inline bool valid_move(const Json& j) {
    return exact_keys(j,{"type","seq","x","z","run"}) && j["type"] == "move" && j["seq"].is_number_unsigned()
        && finite_number(j["x"],-1,1) && finite_number(j["z"],-1,1) && j["run"].is_boolean();
}
inline bool valid_interact(const Json& j) {
    return exact_keys(j,{"type","request","object"}) && j["type"] == "interact"
        && bounded_string(j["request"],16,64) && bounded_string(j["object"],1,64);
}
inline bool valid_enter(const Json& j) {
    return exact_keys(j,{"type","route"}) && j["type"] == "enter"
        && bounded_string(j["route"],1,64);
}
inline bool valid_dialogue(const Json& j) {
    return exact_keys(j,{"type","request","action","phase"}) && j["type"]=="dialogue"
        && bounded_string(j["request"],16,64) && bounded_string(j["action"],1,32)
        && bounded_string(j["phase"],1,16);
}
}
