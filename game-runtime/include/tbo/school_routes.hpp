#pragma once
#include "protocol.hpp"
namespace tbo {
// Original school door bind positions and 50-frame animation are verified.
// Movement/fade durations are preview staging, not an emulator timing trace.
inline Json stage_school_routes(Json data){
    const auto stages=Json::parse(R"json(
    {
      "field_to_school":{
        "checkpoint_before":[44.5,3,25.1],
        "stages":[
          {"scene":1000,"duration":0.55,"gait":1,"dynamic_start":true,"points":[[0,44,3,25.1],[0.55,44,3,24.3]]},
          {"scene":1000,"duration":0.65,"gait":0,"heading":3.14159265,"points":[[0,44,3,24.3]],"school_door_frames":[0,19]},
          {"scene":1000,"duration":0.55,"gait":1,"heading":3.14159265,"points":[[0,44,3,24.3],[0.55,44,3,22.9]],"school_door_frames":[19,34],"fade":[0,1]},
          {"scene":6,"duration":0.65,"gait":1,"heading":3.14159265,"points":[[0,12,0,20.3],[0.65,12,0,18]],"fade":[1,0]}
        ]
      },
      "school_to_field":{
        "checkpoint_before":[12,0,18],
        "stages":[
          {"scene":6,"duration":0.55,"gait":1,"dynamic_start":true,"points":[[0,12,0,19.3],[0.55,12,0,20.5]],"fade":[0,1]},
          {"scene":1000,"duration":0.55,"gait":1,"heading":0,"points":[[0,44,3,23.6],[0.55,44,3,25.1]],"school_door_frames":[19,34],"fade":[1,0]},
          {"scene":1000,"duration":0.55,"gait":1,"points":[[0,44,3,25.1],[0.55,44.5,3,25.1]],"school_door_frames":[34,50]}
        ]
      }
    })json");
    for(auto& route:data.at("routes")){
        const auto id=route.at("id").get<std::string>();
        if(!stages.contains(id))continue;
        route["checkpoint_before"]=stages.at(id).at("checkpoint_before");
        route["stages"]=stages.at(id).at("stages");
        if(id=="field_to_school"){
            route["door_surface_curve"]=true;
            route["level"]={2.8,3.2};
            route["ground_contact_adaptation"]="Original school floor y3.0 after correcting adjacent woodland overhang.";
        }
    }
    return data;
}
}
