#pragma once
#include "protocol.hpp"
#include <cmath>
namespace tbo {
// Source trace: G3_Dorm_Exterior_hall_to_field_ab9df539... (frames 270-1080),
// G3_Dorm_Exterior_stable_doorway_return_97f4a865... (1314-2130).
// Pending logical positions and lower-screen controller samples, not the
// curved visible position. Long inactive DS loading spans are omitted because
// the browser already preloads both maps. Door timing is sampled from the
// original screenshots; exact skeletal timing remains a visual review item.
inline Json stage_dorm_exterior_routes(Json data){
    const auto staged=Json::parse(R"json(
    {
      "hall_to_field": {
        "checkpoint_before":[15,0,10.5],
        "stages":[
          {"scene":14,"duration":0.65,"gait":1,"dynamic_start":true,"points":[[0,15,0,11.133],[0.50,15,0,12.114],[0.65,15,0,12.114]],"fade":[0,1],"camera":[[0,-0.68164,5.147,8.125,0,-0.414,-0.91],[0.65,0,5.147,7.976,0,-0.414,-0.91]]},
          {"scene":1000,"duration":0.65,"gait":1,"points":[[0,77.25,3,41.25],[0.17,77.002,3,41.334],[0.34,76.648,3,41.453],[0.65,76.648,3,41.453]],"fade":[1,0],"door_open":[0,0],"camera":[[0,0,8.702,3.443,0,-0.897,-0.441],[0.17,0.194,8.702,3.375,0,-0.897,-0.441],[0.34,0.221,8.702,3.364,0,-0.897,-0.441],[0.65,0.027,8.702,3.427,0,-0.897,-0.441]]},
          {"scene":1000,"duration":0.55,"gait":1,"points":[[0,76.648,3,41.453],[0.18,76.722,3,41.704],[0.55,77.252,3,42.862]],"door_open":[0,1],"camera":[[0,0.027,8.702,3.427,0,-0.897,-0.441],[0.18,-0.056,8.702,3.21,0,-0.897,-0.441],[0.55,-0.26,8.702,3.039,0,-0.897,-0.441]]},
          {"scene":1000,"duration":0.5,"gait":1,"points":[[0,77.252,3,42.862],[0.5,76.875,3,43.818]],"door_open":[1,1],"camera":[[0,-0.26,8.702,3.039,0,-0.897,-0.441],[0.5,0.221,8.702,3.271,0,-0.897,-0.441]]},
          {"scene":1000,"duration":0.5,"gait":1,"points":[[0,76.875,3,43.818],[0.5,76.5205078125,3,43.10888671875]],"door_open":[1,0],"camera":[[0,0.221,8.702,3.271,0,-0.897,-0.441],[0.5,0.038,8.702,3.499,0,-0.897,-0.441]]},
          {"scene":1000,"duration":0.35,"gait":0,"heading":0,"points":[[0,76.5205078125,3,43.10888671875],[0.35,76.5205078125,3,43.10888671875]],"door_open":[0,0],"camera":[[0,0.038,8.702,3.499,0,-0.897,-0.441],[0.35,0,8.702,3.443,0,-0.897,-0.441]]}
        ]
      },
      "field_to_hall": {
        "checkpoint_before":[76.5205078125,3,43.10888671875],
        "stages":[
          {"scene":1000,"duration":0.65,"gait":1,"dynamic_start":true,"points":[[0,77.694,3,42.647],[0.3,77.203,3,42.648],[0.65,76.953,3,42.648]],"door_open":[0,0],"camera":[[0,0,8.702,3.451,0,-0.897,-0.441],[0.3,0.273,8.702,3.45,0,-0.897,-0.441],[0.65,0.021,8.702,3.449,0,-0.897,-0.441]]},
          {"scene":1000,"duration":0.65,"gait":1,"points":[[0,76.953,3,42.648],[0.17,77.16,3,42.862],[0.5,78.004,3,43.297],[0.65,77.792,3,43.08]],"door_open":[0,1],"camera":[[0,0.021,8.702,3.449,0,-0.897,-0.441],[0.5,-0.38,8.702,3.292,0,-0.897,-0.441],[0.65,0.077,8.702,3.565,0,-0.897,-0.441]]},
          {"scene":1000,"duration":0.65,"gait":1,"points":[[0,77.792,3,43.08],[0.5,76.707,2.871,41.81],[0.65,76.573,2.837,41.305]],"door_open":[1,1],"camera":[[0,0.077,8.702,3.565,0,-0.897,-0.441],[0.5,0.36,8.692,3.924,0,-0.893,-0.45],[0.65,0.183,8.569,3.997,0,-0.889,-0.458]]},
          {"scene":1000,"duration":0.65,"gait":0,"points":[[0,76.573,2.837,41.305],[0.65,76.573,2.837,41.305]],"door_open":[1,0],"fade":[0,1],"camera":[[0,0.183,8.569,3.997,0,-0.889,-0.458],[0.65,0.035,8.49,3.695,0,-0.887,-0.462]]},
          {"scene":14,"duration":0.45,"gait":0,"heading":3.14159265,"points":[[0,15,0,12.5],[0.45,15,0,12.5]],"fade":[1,0],"camera":[[0,0,5.147,8.218,0,-0.414,-0.91],[0.45,0,5.147,8.218,0,-0.414,-0.91]]},
          {"scene":14,"duration":0.8,"gait":1,"points":[[0,15,0,12.5],[0.4,15,0,11.617],[0.8,15,0,10.5]],"camera":[[0,0,5.147,8.218,0,-0.414,-0.91],[0.4,0,5.147,8.598,0,-0.414,-0.91],[0.8,-0.68164,5.147,7.718,0,-0.414,-0.91]]}
        ]
      }
    })json");
    for(auto& route:data.at("routes")){
        const auto id=route.at("id").get<std::string>();
        if(!staged.contains(id))continue;
        route["checkpoint_before"]=staged.at(id).at("checkpoint_before");
        route["stages"]=staged.at(id).at("stages");
    }
    return data;
}
}
