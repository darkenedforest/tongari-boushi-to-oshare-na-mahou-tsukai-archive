#pragma once
#include "protocol.hpp"
namespace tbo {
// Original 74-frame G4 shop_magic motion, with preview travel staging.
inline Json stage_town_routes(Json data){
    const auto stages=Json::parse(R"json(
    {
      "field_to_magic_shop":{
        "checkpoint_before":[61.12907409667969,3,7.723826503753662],
        "stages":[
          {"scene":1000,"duration":0.4,"gait":1,"dynamic_start":true,"points":[[0,61.129,3,7.724],[0.4,60.85,3,7.4]]},
          {"scene":1000,"duration":0.73,"gait":0,"heading":3.14159265,"points":[[0,60.85,3,7.4]],"magic_door_frames":[0,22]},
          {"scene":1000,"duration":0.55,"gait":1,"heading":3.14159265,"points":[[0,60.85,3,7.4],[0.55,60.85,3,5.85]],"magic_door_frames":[22,34],"fade":[0,1]},
          {"scene":51,"duration":0.65,"gait":1,"heading":3.14159265,"points":[[0,5.5,0,10.1],[0.65,5.5,0,8.5]],"fade":[1,0]}
        ]
      },
      "magic_shop_to_field":{
        "checkpoint_before":[5.5,0,8.5],
        "stages":[
          {"scene":51,"duration":0.55,"gait":1,"dynamic_start":true,"points":[[0,5.5,0,9.3],[0.55,5.5,0,10.1]],"fade":[0,1]},
          {"scene":1000,"duration":0.55,"gait":1,"heading":0,"points":[[0,60.85,3,5.85],[0.55,60.85,3,7.724]],"magic_door_frames":[22,34],"fade":[1,0]},
          {"scene":1000,"duration":1.05,"gait":0,"heading":0,"points":[[0,60.85,3,7.724],[1.05,61.12907409667969,3,7.723826503753662]],"magic_door_frames":[34,74]}
        ]
      }
    }
    )json");
    for(auto& route:data.at("routes")){
        const auto id=route.at("id").get<std::string>();
        if(!stages.contains(id))continue;
        route["checkpoint_before"]=stages.at(id).at("checkpoint_before");
        route["stages"]=stages.at(id).at("stages");
    }
    return data;
}
}
