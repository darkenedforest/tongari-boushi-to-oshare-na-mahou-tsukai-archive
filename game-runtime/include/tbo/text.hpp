#pragma once
#include <cstddef>
#include <string>
#include <string_view>
namespace tbo {
struct NameValidation {bool valid{};std::size_t graphemes{},bytes{};};
NameValidation validate_character_name(std::string_view name);
std::string render_dialogue_player_name(std::string_view text,std::string_view player_name);
}
