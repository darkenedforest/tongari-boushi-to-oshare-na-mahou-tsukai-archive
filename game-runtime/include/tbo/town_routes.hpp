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
      },
  "field_to_bank": {
    "checkpoint_before": [
      56.5,
      0,
      58.75
    ],
    "stages": [
      {
        "scene": 1000,
        "duration": 0.4,
        "gait": 1,
        "dynamic_start": true,
        "points": [
          [
            0,
            56.5,
            0,
            58.75
          ],
          [
            0.4,
            56.6,
            0,
            57.85
          ]
        ]
      },
      {
        "scene": 1000,
        "duration": 0.67,
        "gait": 0,
        "heading": 3.14159265,
        "points": [
          [
            0,
            56.6,
            0,
            57.85
          ]
        ],
        "bank_post_door": [
          0,
          0,
          20
        ]
      },
      {
        "scene": 1000,
        "duration": 0.55,
        "gait": 1,
        "heading": 3.14159265,
        "points": [
          [
            0,
            56.6,
            0,
            57.85
          ],
          [
            0.55,
            56.6,
            0,
            56.25
          ]
        ],
        "bank_post_door": [
          0,
          20,
          35
        ],
        "fade": [
          0,
          1
        ]
      },
      {
        "scene": 62,
        "duration": 0.65,
        "gait": 1,
        "heading": 3.14159265,
        "points": [
          [
            0,
            5,
            0,
            10.1
          ],
          [
            0.65,
            5,
            0,
            8.5
          ]
        ],
        "fade": [
          1,
          0
        ]
      }
    ]
  },
  "bank_to_field": {
    "checkpoint_before": [
      5,
      0,
      8.5
    ],
    "stages": [
      {
        "scene": 62,
        "duration": 0.55,
        "gait": 1,
        "dynamic_start": true,
        "points": [
          [
            0,
            5,
            0,
            9.3
          ],
          [
            0.55,
            5,
            0,
            10.1
          ]
        ],
        "fade": [
          0,
          1
        ]
      },
      {
        "scene": 1000,
        "duration": 0.55,
        "gait": 1,
        "heading": 0,
        "points": [
          [
            0,
            56.6,
            0,
            56.25
          ],
          [
            0.55,
            56.6,
            0,
            57.85
          ]
        ],
        "bank_post_door": [
          0,
          20,
          35
        ],
        "fade": [
          1,
          0
        ]
      },
      {
        "scene": 1000,
        "duration": 0.5,
        "gait": 1,
        "heading": 0,
        "points": [
          [
            0,
            56.6,
            0,
            57.85
          ],
          [
            0.5,
            56.5,
            0,
            58.75
          ]
        ],
        "bank_post_door": [
          0,
          35,
          50
        ]
      }
    ]
  },
  "field_to_post_office": {
    "checkpoint_before": [
      63.75,
      0,
      57.75
    ],
    "stages": [
      {
        "scene": 1000,
        "duration": 0.4,
        "gait": 1,
        "dynamic_start": true,
        "points": [
          [
            0,
            63.75,
            0,
            57.75
          ],
          [
            0.4,
            63.85,
            0,
            57.15
          ]
        ]
      },
      {
        "scene": 1000,
        "duration": 0.67,
        "gait": 0,
        "heading": 3.14159265,
        "points": [
          [
            0,
            63.85,
            0,
            57.15
          ]
        ],
        "bank_post_door": [
          1,
          0,
          20
        ]
      },
      {
        "scene": 1000,
        "duration": 0.55,
        "gait": 1,
        "heading": 3.14159265,
        "points": [
          [
            0,
            63.85,
            0,
            57.15
          ],
          [
            0.55,
            63.85,
            0,
            55.43
          ]
        ],
        "bank_post_door": [
          1,
          20,
          35
        ],
        "fade": [
          0,
          1
        ]
      },
      {
        "scene": 61,
        "duration": 0.65,
        "gait": 1,
        "heading": 3.14159265,
        "points": [
          [
            0,
            5,
            0,
            10.1
          ],
          [
            0.65,
            5,
            0,
            8.5
          ]
        ],
        "fade": [
          1,
          0
        ]
      }
    ]
  },
  "post_office_to_field": {
    "checkpoint_before": [
      5,
      0,
      8.5
    ],
    "stages": [
      {
        "scene": 61,
        "duration": 0.55,
        "gait": 1,
        "dynamic_start": true,
        "points": [
          [
            0,
            5,
            0,
            9.3
          ],
          [
            0.55,
            5,
            0,
            10.1
          ]
        ],
        "fade": [
          0,
          1
        ]
      },
      {
        "scene": 1000,
        "duration": 0.55,
        "gait": 1,
        "heading": 0,
        "points": [
          [
            0,
            63.85,
            0,
            55.43
          ],
          [
            0.55,
            63.85,
            0,
            57.15
          ]
        ],
        "bank_post_door": [
          1,
          20,
          35
        ],
        "fade": [
          1,
          0
        ]
      },
      {
        "scene": 1000,
        "duration": 0.5,
        "gait": 1,
        "heading": 0,
        "points": [
          [
            0,
            63.85,
            0,
            57.15
          ],
          [
            0.5,
            63.75,
            0,
            57.75
          ]
        ],
        "bank_post_door": [
          1,
          35,
          50
        ]
      }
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
