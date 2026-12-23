#include "tbo/text.hpp"
#include <utf8proc.h>
namespace tbo {
std::string render_dialogue_player_name(std::string_view text,std::string_view player_name){
    constexpr std::string_view marker="{player_name}";
    std::string result;std::size_t from=0;
    while(true){const auto at=text.find(marker,from);if(at==std::string_view::npos)break;
        result.append(text.substr(from,at-from));result.append(player_name);from=at+marker.size();}
    result.append(text.substr(from));return result;
}
NameValidation validate_character_name(std::string_view name){
    NameValidation result{false,0,name.size()};if(name.empty()||name.size()>1024)return result;
    utf8proc_int32_t previous=-1,current=0,state=0;bool visible=false,last_space=false;
    for(std::size_t offset=0;offset<name.size();){
        auto size=utf8proc_iterate(reinterpret_cast<const utf8proc_uint8_t*>(name.data()+offset),static_cast<utf8proc_ssize_t>(name.size()-offset),&current);
        if(size<1)return result;auto category=utf8proc_category(current);
        if(category==UTF8PROC_CATEGORY_CC||category==UTF8PROC_CATEGORY_CS||category==UTF8PROC_CATEGORY_ZL||category==UTF8PROC_CATEGORY_ZP
           ||(category==UTF8PROC_CATEGORY_CF&&current!=0x200C&&current!=0x200D)||(current>=0xFDD0&&current<=0xFDEF)||(current&0xFFFF)==0xFFFE||(current&0xFFFF)==0xFFFF)return result;
        const bool space=category==UTF8PROC_CATEGORY_ZS;if(offset==0&&space)return result;last_space=space;
        if((category>=UTF8PROC_CATEGORY_LU&&category<=UTF8PROC_CATEGORY_LO)||(category>=UTF8PROC_CATEGORY_ND&&category<=UTF8PROC_CATEGORY_SO))visible=true;
        if(previous<0||utf8proc_grapheme_break_stateful(previous,current,&state))++result.graphemes;
        previous=current;offset+=static_cast<std::size_t>(size);
    }
    result.valid=visible&&!last_space&&result.graphemes<=24;return result;
}
}
