#include "renderer.hpp"
#include "tbo/protocol.hpp"
#include "tbo/text.hpp"
#include <SDL3/SDL.h>
#include <SDL3/SDL_main.h>
#include <emscripten.h>
#include <emscripten/heap.h>
#include "tbo/world.hpp"
#include "tbo/dorm_exterior_routes.hpp"
#include "tbo/school_routes.hpp"
#include "tbo/town_routes.hpp"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iterator>
#include <unordered_map>
#include <unordered_set>
#include <utility>

using tbo::Json;
SDL_Window* window=nullptr;SDL_GLContext context=nullptr;tbo::Renderer renderer;
tbo::World local_world;bool connected=false;std::string self_id;std::uint64_t sequence=0,last_tick=0;
std::unordered_map<std::string,tbo::RenderCharacter> characters;Json objects=Json::array();float touch_x=0,touch_z=0;bool touch_run=false;double last_send=0;
float camera_x=15,camera_y=0,camera_z=8;double last_frame_ms=0;
int current_scene=14;
int loading_scene=-1;
Json route_asset,exterior_routes;
std::unordered_map<std::string,Json> npc_assets;
bool dialogue_active=false;
bool counter_dialogue=false;
float counter_camera_mix=0.f;
std::string dialogue_phase;
bool pointer_consumed=false;
bool opening_active=false,singing_preview=false,singing_portrait=false;double opening_start_ms=0;
EM_JS(void,notify,(const char* type,const char* data),{if(window.gameEvent)window.gameEvent(UTF8ToString(type),UTF8ToString(data));});
void receive(Json j);
void send(const Json& j){
    if(!connected)return;
    const auto type=j.value("type","");
    if(type=="move"){
        local_world.move("player",j.at("seq"),{j.at("x"),j.at("z")},j.value("run",false));
        local_world.step();receive(local_world.snapshot("player",false));
    }else if(type=="enter"){
        local_world.enter_route("player",j.at("route"));receive(local_world.snapshot("player",true));
    }else if(type=="interact"){
        const auto id=j.at("object").get<std::string>();
        if(const auto* object=local_world.interactable("player",id)){
            auto& c=local_world.characters.at("player");c.dialogue_locked=true;
            c.input={};c.velocity={};c.running=false;
            if(object->kind=="npc"){
                const float dx=object->position.x-c.position.x,dz=object->position.z-c.position.z;
                if(std::hypot(dx,dz)>.0001f)c.heading=std::atan2(dx,dz);
            }
            counter_dialogue=id=="gateway.counter.npc2013"&&c.scene==14;
            receive(local_world.snapshot("player",true));
            dialogue_active=true;touch_x=touch_z=0;touch_run=false;SDL_ResetKeyboard();pointer_consumed=true;
            auto event=Json{{"id",id}};notify("interaction",event.dump().c_str());
        }
    }
}
void receive(Json j){
    try{auto type=j.value("type","");
        if(type=="baseline"||type=="delta"||type=="snapshot"){
            if(j.value("protocol",0)!=tbo::protocol_version){notify("error","error.protocol");return;}
            const auto incoming_tick=j.at("tick").get<std::uint64_t>();
            // A forced same-tick baseline can follow a route command. Only
            // strictly older packets are stale; neither kind may reset a walk.
            if(incoming_tick<last_tick)return;
            if(type=="delta"&&j.value("base",0ull)!=last_tick){return;}
            std::unordered_set<std::string> present;
            if(type=="delta")for(const auto& id:j.value("removed",Json::array()))characters.erase(id.get<std::string>());
            for(const auto& row:j["characters"]){
                auto id=row["id"].get<std::string>();present.insert(id);
                float x=row["x"],y=row.value("y",0.f),z=row["z"],heading=row.value("heading",0.f);int scene=row.value("scene",14);
                auto it=characters.find(id);
                if(it==characters.end())it=characters.emplace(id,tbo::RenderCharacter{id,scene,x,y,z,x,y,z,heading,heading,row.value("style",0),row.value("gait",0)}).first;
                auto& c=it->second;
                if(c.scene!=scene){c.x=x;c.y=y;c.z=z;c.heading=heading;}
                c.target_x=x;c.target_y=y;c.target_z=z;c.target_heading=heading;c.scene=scene;
                c.style=row.value("style",c.style);c.gait=row.value("gait",c.gait);
                const auto travel=row.value("travel",Json::array({-1,-1,0}));
                const int route=travel[0],stage=travel[1];const float time=travel[2];
                if(c.travel_route!=route||c.travel_stage!=stage)c.travel_time=time;
                c.travel_route=route;c.travel_stage=stage;c.target_travel_time=time;
            }
            if(type!="delta")for(auto it=characters.begin();it!=characters.end();){
                if(!present.count(it->first))it=characters.erase(it);else ++it;
            }
            self_id=j["self"];last_tick=j["tick"];objects=j["objects"];
            std::vector<std::string> removed_objects;for(const auto& object:objects)if(object.value("kind","")=="pickup"&&object.value("version",0ull)>0)removed_objects.push_back(object.at("id").get<std::string>());
            renderer.set_removed_objects(removed_objects);
            renderer.set_residents(j.value("residents",Json::array()));
            const int scene=j.value("scene",14);
            if(scene!=current_scene){current_scene=scene;auto self=characters.find(self_id);if(self!=characters.end()){self->second.x=self->second.target_x;self->second.y=self->second.target_y;self->second.z=self->second.target_z;camera_x=self->second.x;camera_y=self->second.y;camera_z=self->second.z;}}
            const bool needs_assets=!renderer.scene_loaded(current_scene)&&loading_scene!=current_scene;
            if(needs_assets){loading_scene=current_scene;touch_x=touch_z=0;touch_run=false;SDL_ResetKeyboard();}
            auto summary=Json{{"online",j["online"]},{"tick",last_tick},{"visible",characters.size()},{"scene",current_scene},{"loading_scene",loading_scene},{"residents",j.value("residents",Json::array())}}; if(auto it=local_world.characters.find("player");it!=local_world.characters.end()){const auto& c=it->second;summary["checkpoint"]={c.scene,c.position.x,c.elevation,c.position.z};summary["traveling"]=c.traveling()||c.stair_phase>=0;} notify("world",summary.dump().c_str());
            if(needs_assets){const auto request=Json{{"scene",current_scene}};notify("scene_assets",request.dump().c_str());}
        }else{
            if(type=="dialogue"){
                dialogue_active=j.value("active",false);dialogue_phase=j.value("phase","");
                touch_x=touch_z=0;touch_run=false;SDL_ResetKeyboard();pointer_consumed=true;
            }
            notify(type.c_str(),j.dump().c_str());
        }
    }catch(...){notify("error","error.server_data");}
}
bool route_reachable(const Json& route,const tbo::RenderCharacter& c){
    if(c.travel_route>=0||route.at("from").get<int>()!=c.scene||route.at("mode")!="interact")return false;
    const auto& level=route.at("level");const auto& rect=route.at("rect");
    if(c.y<level[0].get<float>()||c.y>level[1].get<float>())return false;
    const float dx=std::max({rect[0].get<float>()-c.x,0.f,c.x-rect[1].get<float>()});
    const float dz=std::max({rect[2].get<float>()-c.z,0.f,c.z-rect[3].get<float>()});
    return dx*dx+dz*dz<=2.25f;
}
std::array<float,6> sample_camera(const Json& points,float time){
    std::size_t right=0;while(right<points.size()&&points[right][0].get<float>()<=time)++right;
    const auto& a=points[right?right-1:0];const auto& b=points[std::min(right,points.size()-1)];
    const float start=a[0],end=b[0];const float mix=end>start?std::clamp((time-start)/(end-start),0.f,1.f):0;
    std::array<float,6> result{};for(int i=0;i<6;++i)result[i]=a[i+1].get<float>()+(b[i+1].get<float>()-a[i+1].get<float>())*mix;
    return result;
}
extern "C" {
EMSCRIPTEN_KEEPALIVE int tbo_opening_start(){
    if(connected||opening_active||!renderer.load_opening())return 0;
    opening_active=true;opening_start_ms=emscripten_get_now();SDL_ResetKeyboard();touch_x=touch_z=0;touch_run=false;
    return 1;
}
EMSCRIPTEN_KEEPALIVE double tbo_opening_elapsed(){return opening_active?(emscripten_get_now()-opening_start_ms)/1000.0:0;}
EMSCRIPTEN_KEEPALIVE int tbo_heap_bytes(){return static_cast<int>(emscripten_get_heap_size());}
EMSCRIPTEN_KEEPALIVE int tbo_name_valid(const char* name){return name&&tbo::validate_character_name(name).valid?1:0;}
EMSCRIPTEN_KEEPALIVE void tbo_local_start(const char* name,int style,int scene,float x,float y,float z){
    if(!name||!tbo::validate_character_name(name).valid)return;
    opening_active=false;singing_preview=false;renderer.set_singing_audience(false);
    local_world.leave("player");characters.clear();self_id.clear();sequence=0;last_tick=0;last_frame_ms=0;
    current_scene=-1;loading_scene=-1;dialogue_active=false;counter_dialogue=false;counter_camera_mix=0.f;touch_x=touch_z=0;touch_run=false;SDL_ResetKeyboard();pointer_consumed=false;
    tbo::Character c;c.id="player";c.name=name;c.appearance=style;c.scene=scene;c.position={x,z};c.elevation=y;
    if(!local_world.join(c)){notify("error","Could not start player");return;}
    connected=true;receive(local_world.snapshot("player",true));
}
EMSCRIPTEN_KEEPALIVE void tbo_singing_resize(int portrait){
    singing_portrait=portrait!=0;SDL_SetWindowSize(window,singing_portrait?400:640,singing_portrait?240:360);
}
EMSCRIPTEN_KEEPALIVE void tbo_singing_start(int portrait){
    // Native singing camera witness: source view and inverse pair, FOV 30 degrees.
    tbo_singing_resize(portrait);
    tbo_local_start("Apprentice",0,8,4.2421875f,0.f,11.08f);singing_preview=true;
}
EMSCRIPTEN_KEEPALIVE int tbo_singing_audience(){return singing_preview&&renderer.set_singing_audience(true)?1:0;}
EMSCRIPTEN_KEEPALIVE int tbo_scene_ready(int scene){
    if(loading_scene!=scene||current_scene!=scene)return 0;
    if(!renderer.load_scene(scene)){notify("error","Could not load scene assets");return 0;}
    loading_scene=-1;last_frame_ms=0;last_send=emscripten_get_now();touch_x=touch_z=0;touch_run=false;SDL_ResetKeyboard();pointer_consumed=false;
    receive(local_world.snapshot("player",true));return 1;
}
EMSCRIPTEN_KEEPALIVE void tbo_local_resume(){
    if(auto it=local_world.characters.find("player");it!=local_world.characters.end())it->second.dialogue_locked=false;
    dialogue_active=false;counter_dialogue=false;touch_x=touch_z=0;touch_run=false;SDL_ResetKeyboard();
}
EMSCRIPTEN_KEEPALIVE void tbo_disconnect(){connected=false;local_world.leave("player");characters.clear();}
EMSCRIPTEN_KEEPALIVE void tbo_axis(float x,float z){if(loading_scene<0){touch_x=x;touch_z=z;}}
EMSCRIPTEN_KEEPALIVE void tbo_run(int pressed){touch_run=loading_scene<0&&pressed!=0;}
EMSCRIPTEN_KEEPALIVE void tbo_interact(){
    if(opening_active||dialogue_active||loading_scene>=0)return;
    auto self=characters.find(self_id);if(self==characters.end())return;float closest=10;std::string selected;
    if(self->second.travel_route>=0)return;
    for(const auto& route:route_asset.at("routes"))if(route_reachable(route,self->second)){
        send({{"type","enter"},{"route",route.at("id")}});return;
    }
    for(const auto& o:objects){if(o.value("scene",14)!=current_scene||std::abs(self->second.y-o.value("y",0.f))>.5f||(o.value("kind","")=="pickup"&&o.value("version",0ull)>0))continue;float dx=self->second.x-o.value("x",0.f),dz=self->second.z-o.value("z",0.f);float d=dx*dx+dz*dz;const float range=o.value("range",std::sqrt(10.f));if(d<closest&&d<=range*range){closest=d;selected=o["id"];}}
    if(selected.empty()){notify("hint","interaction.out_of_reach");return;}
    auto request=std::to_string(SDL_GetTicksNS())+"-"+std::to_string(++sequence)+"-interaction";send({{"type","interact"},{"request",request},{"object",selected}});
}

}
void loading_frame(){
    glClearColor(0.f,0.f,0.f,1.f);glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);SDL_GL_SwapWindow(window);
}
void frame(){
    if(opening_active){
        SDL_Event ignored;while(SDL_PollEvent(&ignored)){}SDL_ResetKeyboard();
        int w,h;SDL_GetWindowSizeInPixels(window,&w,&h);renderer.draw_opening(w,h,static_cast<float>(tbo_opening_elapsed()));SDL_GL_SwapWindow(window);return;
    }
    if(loading_scene>=0){SDL_Event ignored;while(SDL_PollEvent(&ignored)){}SDL_ResetKeyboard();loading_frame();return;}
    bool pointer_pressed=false;float pressed_x=0,pressed_y=0;
    SDL_Event e;while(SDL_PollEvent(&e)){
        if(!singing_preview&&e.type==SDL_EVENT_KEY_DOWN&&!e.key.repeat&&e.key.scancode==SDL_SCANCODE_E)tbo_interact();
        if(e.type==SDL_EVENT_MOUSE_BUTTON_DOWN&&e.button.button==SDL_BUTTON_LEFT){pointer_pressed=true;pressed_x=e.button.x;pressed_y=e.button.y;}
        if(e.type==SDL_EVENT_MOUSE_BUTTON_UP||e.type==SDL_EVENT_WINDOW_FOCUS_LOST)pointer_consumed=false;
    }
    const auto* keys=SDL_GetKeyboardState(nullptr);float x=touch_x+(keys[SDL_SCANCODE_D]||keys[SDL_SCANCODE_RIGHT])-(keys[SDL_SCANCODE_A]||keys[SDL_SCANCODE_LEFT]);float z=touch_z+(keys[SDL_SCANCODE_S]||keys[SDL_SCANCODE_DOWN])-(keys[SDL_SCANCODE_W]||keys[SDL_SCANCODE_UP]);
    bool run=touch_run||keys[SDL_SCANCODE_B]||keys[SDL_SCANCODE_LSHIFT]||keys[SDL_SCANCODE_RSHIFT];
    if(singing_preview){x=z=0;run=false;pointer_pressed=false;SDL_ResetKeyboard();}
    double time=emscripten_get_now();
    const float dt=last_frame_ms>0?std::clamp(static_cast<float>((time-last_frame_ms)/1000.0),0.f,.05f):0.f;last_frame_ms=time;
    const float actor_follow=1.f-std::exp(-dt/.085f),angle_follow=1.f-std::exp(-dt/.075f),camera_follow=1.f-std::exp(-dt/.13f);
    std::vector<tbo::RenderCharacter> render;for(auto& [id,c]:characters){
        const float dx=c.target_x-c.x,dy=c.target_y-c.y,dz=c.target_z-c.z;
        if(dx*dx+dy*dy+dz*dz>16.f){c.x=c.target_x;c.y=c.target_y;c.z=c.target_z;}
        else{c.x+=dx*actor_follow;c.y+=dy*actor_follow;c.z+=dz*actor_follow;}
        c.heading+=std::remainder(c.target_heading-c.heading,6.283185307179586f)*angle_follow;
        c.travel_time+=(c.target_travel_time-c.travel_time)*actor_follow;
        render.push_back(c);
    }
    int w,h;SDL_GetWindowSizeInPixels(window,&w,&h);
    auto self=characters.find(self_id);if(self!=characters.end()){
        // Browser-viewport adaptation to the authored hall (x=0..30, front z=12).
        // The source follow trace is retained; exact native edge clamps remain unverified.
        // At 16:9, the lower rear wall spans about 5.05 world units from the
        // view center to either side; scale that span with the browser aspect.
        const float half_span=std::min(14.f,5.05f*(static_cast<float>(w)/std::max(h,1))/(16.f/9.f));
        const float field_margin=std::min(20.f,std::max(4.f,6.f*(static_cast<float>(w)/std::max(h,1))/(16.f/9.f)));
        float target_x=current_scene==tbo::exterior_scene?std::clamp(self->second.x,field_margin,88.f-field_margin):current_scene==14?std::clamp(self->second.x,half_span+.681640625f,30.f-half_span+.681640625f):
            (current_scene==22||current_scene==24)?5.f:std::clamp(self->second.x,4.f,8.f);
        float target_z=current_scene==tbo::exterior_scene?std::clamp(self->second.z,4.f,100.f):current_scene==14?std::clamp(self->second.z,1.5f,10.f):
            (current_scene==22||current_scene==24)?std::clamp(self->second.z,4.f,10.f):std::clamp(self->second.z,4.f,15.5f);
        if(auto target=renderer.interior_camera_target(current_scene,self->second.x,self->second.y,self->second.z,static_cast<float>(w)/std::max(h,1))){target_x=(*target)[0];target_z=(*target)[2];}
        camera_x+=(target_x-camera_x)*camera_follow;
        camera_y+=(self->second.y-camera_y)*camera_follow;
        camera_z+=(target_z-camera_z)*camera_follow;
    }
    renderer.transition_view(false,{},{0,0,-1},0);renderer.set_dorm_door_frame(0);renderer.set_school_door_frame(0);renderer.set_magic_door_frame(0);renderer.set_bank_post_door(-1,0);renderer.set_mall_door_frame(0);renderer.set_pastry_door_frame(0);
    // Two native camera controllers are retained by the DS. The first is the
    // actual LOWER screen: G3_Font_Display Step19-21, stable counter dialogue.
    // The global camera held the upper screen at capture time; using it here
    // would wrongly look at the upper floor rather than Reginald.
    const float desired_mix=counter_dialogue&&current_scene==14?1.f:0.f;
    counter_camera_mix+=(desired_mix-counter_camera_mix)*(1.f-std::exp(-dt/.14f));
    if(current_scene!=14)counter_camera_mix=0.f;
    if(counter_camera_mix>.001f&&current_scene==14){
        const float t=counter_camera_mix;
        const std::array<float,3> normal_eye{camera_x-.681640625f,camera_y+5.14697265625f,camera_z+8.218017578125f};
        const std::array<float,3> normal_forward{0,-.41357421875f,-.910400390625f};
        const std::array<float,3> conversation_eye{61440.f/4096,22446.f/4096,56284.f/4096};
        const std::array<float,3> conversation_forward{0,-2122.f/4096,-3504.f/4096};
        std::array<float,3> eye{},forward{};
        for(int i=0;i<3;++i){eye[i]=normal_eye[i]+(conversation_eye[i]-normal_eye[i])*t;forward[i]=normal_forward[i]+(conversation_forward[i]-normal_forward[i])*t;}
        renderer.transition_view(true,eye,forward,0);
    }
    if(self!=characters.end()&&self->second.travel_route>=0){
        const auto& c=self->second;
        const auto& stage=route_asset.at("routes").at(c.travel_route).at("stages").at(c.travel_stage);
        float fade=0;
        if(stage.contains("fade")){const float a=stage["fade"][0],b=stage["fade"][1];fade=a+(b-a)*std::clamp(c.travel_time/stage.at("duration").get<float>(),0.f,1.f);}
        std::array<float,3> eye{},forward{0,0,-1};
        if(stage.contains("camera")){const auto sample=sample_camera(stage.at("camera"),c.travel_time);
            eye={c.x+sample[0],c.y+sample[1],c.z+sample[2]};forward={sample[3],sample[4],sample[5]};}
        renderer.transition_view(stage.contains("camera"),eye,forward,fade);
        if(stage.contains("door_open")){const float a=stage["door_open"][0],b=stage["door_open"][1],t=std::clamp(c.travel_time/stage.at("duration").get<float>(),0.f,1.f);
            // Authored 3DS curve: opening frames 0â€“20; hold 20â€“35; close 35â€“50.
            renderer.set_dorm_door_frame(a<b?20*t:a>b?35+15*t:a==1?20+15*t:0);}
        if(stage.contains("magic_door_frames")){const float a=stage["magic_door_frames"][0],b=stage["magic_door_frames"][1],t=std::clamp(c.travel_time/stage.at("duration").get<float>(),0.f,1.f);renderer.set_magic_door_frame(a+(b-a)*t);}
        if(stage.contains("school_door_frames")){const float a=stage["school_door_frames"][0],b=stage["school_door_frames"][1],t=std::clamp(c.travel_time/stage.at("duration").get<float>(),0.f,1.f);renderer.set_school_door_frame(a+(b-a)*t);}
        if(stage.contains("mall_door_frames")){const float a=stage["mall_door_frames"][0],b=stage["mall_door_frames"][1],t=std::clamp(c.travel_time/stage.at("duration").get<float>(),0.f,1.f);renderer.set_mall_door_frame(a+(b-a)*t);}
        if(stage.contains("pastry_door_frames")){const float a=stage["pastry_door_frames"][0],b=stage["pastry_door_frames"][1],t=std::clamp(c.travel_time/stage.at("duration").get<float>(),0.f,1.f);renderer.set_pastry_door_frame(a+(b-a)*t);}
        if(stage.contains("bank_post_door")){const auto& d=stage["bank_post_door"];const float a=d[1],b=d[2],t=std::clamp(c.travel_time/stage.at("duration").get<float>(),0.f,1.f);renderer.set_bank_post_door(d[0],a+(b-a)*t);}

    }
    if(singing_preview&&current_scene==8){
        // Desktop overlays the source HUD; portrait restores the native upper
        // camera above an equal-width lower control panel.
        renderer.transition_view(true,{4.2421875f,4.33799982f,19.56000137f},{0,-.3536709249f,-.9353699088f},0);
    }
    if(render.empty())render.push_back({"preview",14,15,0,8,15,0,8,0,0,0,0});
    float mouse_x,mouse_y;const auto mouse_buttons=SDL_GetMouseState(&mouse_x,&mouse_y);
    int logical_w,logical_h;SDL_GetWindowSize(window,&logical_w,&logical_h);
    if(pointer_pressed&&!dialogue_active&&self!=characters.end()&&self->second.travel_route<0&&logical_w>0&&logical_h>0){
        float nearest=140;std::string selected;
        for(const auto& route:route_asset.at("routes")){
            if(route.at("from").get<int>()!=current_scene||!route.contains("door_bounds"))continue;
            const auto low=route["door_bounds"]["min"].get<std::array<float,3>>(),high=route["door_bounds"]["max"].get<std::array<float,3>>();
            if(current_scene==14&&((camera_y<1&&low[1]>5.5f)||(camera_y>5&&high[1]<5.5f)))continue;
            const float distance=renderer.pointer_box(current_scene,pressed_x*w/logical_w,pressed_y*h/logical_h,
                camera_x,camera_y,camera_z,low,high,w,h,route.value("door_origin",std::array<float,3>{}),route.value("door_surface_curve",false));
            if(distance>=0&&distance<nearest){nearest=distance;selected=route.at("id").get<std::string>();}
        }
        std::string selected_npc;
        for(const auto& object:objects){
            if(object.value("kind","")=="pickup"){
                if(object.value("scene",14)!=current_scene||object.value("version",0ull)>0||std::abs(self->second.y-object.value("y",0.f))>.5f)continue;
                const float dx=self->second.x-object.value("x",0.f),dz=self->second.z-object.value("z",0.f),range=object.value("range",0.f);
                if(dx*dx+dz*dz>range*range)continue;
                const auto low=object.at("bounds")[0].get<std::array<float,3>>(),high=object.at("bounds")[1].get<std::array<float,3>>();
                const std::array<float,3> origin{object.value("x",0.f),object.value("y",0.f),object.value("z",0.f)};
                const float distance=renderer.pointer_box(current_scene,pressed_x*w/logical_w,pressed_y*h/logical_h,camera_x,camera_y,camera_z,low,high,w,h,origin);
                if(distance>=0&&distance<nearest){nearest=distance;selected_npc=object.at("id");}
                continue;
            }
            if(object.value("kind","")!="npc"||object.value("scene",14)!=current_scene||std::abs(self->second.y-object.value("y",0.f))>.5f)continue;
            const auto model=npc_assets.find(object.at("id").get<std::string>());if(model==npc_assets.end())continue;
            auto low=model->second.at("bounds")[0].get<std::array<float,3>>(),high=model->second.at("bounds")[1].get<std::array<float,3>>();
            const float angle=model->second.value("instance_heading",0.f),c=std::cos(angle),s=std::sin(angle);
            std::array<float,3> rotated_low{1e9f,1e9f,1e9f},rotated_high{-1e9f,-1e9f,-1e9f};
            for(int corner=0;corner<8;++corner){
                const float px=corner&1?high[0]:low[0],py=corner&2?high[1]:low[1],pz=corner&4?high[2]:low[2];
                const std::array<float,3> point{c*px+s*pz,py,-s*px+c*pz};
                for(int axis=0;axis<3;++axis){rotated_low[axis]=std::min(rotated_low[axis],point[axis]);rotated_high[axis]=std::max(rotated_high[axis],point[axis]);}
            }
            low=rotated_low;high=rotated_high;
            const std::array<float,3> pos{object.value("x",0.f),object.value("y",0.f),object.value("z",0.f)};
            for(int axis=0;axis<3;++axis){low[axis]+=pos[axis];high[axis]+=pos[axis];}
            const float distance=renderer.pointer_box(current_scene,pressed_x*w/logical_w,pressed_y*h/logical_h,camera_x,camera_y,camera_z,low,high,w,h);
            if(distance>=0&&distance<nearest){nearest=distance;selected_npc=object.at("id");}
        }
        if(!selected_npc.empty()){
            pointer_consumed=true;const auto request=std::to_string(SDL_GetTicksNS())+"-"+std::to_string(++sequence)+"-npc-click";
            send({{"type","interact"},{"request",request},{"object",selected_npc}});
        }else if(!selected.empty()){pointer_consumed=true;send({{"type","enter"},{"route",selected}});}
    }
    if(!dialogue_active&&self!=characters.end()&&self->second.travel_route<0&&!pointer_consumed&&(mouse_buttons&SDL_BUTTON_LMASK)){
        if(logical_w>0&&logical_h>0){
            auto point=renderer.pointer_ground(current_scene,mouse_x*w/logical_w,mouse_y*h/logical_h,
                                                camera_x,camera_y,camera_z,self->second.y,w,h);
            const float dx=point[0]-self->second.x,dz=point[1]-self->second.z;
            const float length=std::hypot(dx,dz);
            if(length>.22f){const float speed=std::min(1.f,(length-.22f)/.8f);x+=dx/length*speed;z+=dz/length*speed;}
        }
    }
    if(!(mouse_buttons&SDL_BUTTON_LMASK))pointer_consumed=false;
    if(dialogue_active){x=z=0;run=false;}
    if(connected&&time-last_send>=50){send({{"type","move"},{"seq",++sequence},{"x",std::clamp(x,-1.f,1.f)},{"z",std::clamp(z,-1.f,1.f)},{"run",run}});last_send=time;}
    if(loading_scene>=0){loading_frame();return;}
    renderer.draw(w,h,current_scene,camera_x,camera_y,camera_z,render,static_cast<float>(time/1000),self_id);SDL_GL_SwapWindow(window);
}
int main(int,char**){if(!SDL_Init(SDL_INIT_VIDEO|SDL_INIT_AUDIO))return 1;SDL_SetHint(SDL_HINT_EMSCRIPTEN_KEYBOARD_ELEMENT,"#canvas");SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK,SDL_GL_CONTEXT_PROFILE_ES);SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION,3);SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION,0);SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER,1);SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE,24);
    window=SDL_CreateWindow("Tongari Boushi Online",1280,720,SDL_WINDOW_OPENGL|SDL_WINDOW_RESIZABLE|SDL_WINDOW_HIGH_PIXEL_DENSITY);if(!window)return 2;context=SDL_GL_CreateContext(window);if(!context||!renderer.init())return 3;
    try{std::ifstream input("assets/world/connected_routes.json");route_asset=Json::parse(input);}catch(...){return 4;}
    try{std::ifstream input("assets/world/dorm_exterior_routes.json");exterior_routes=tbo::stage_dorm_exterior_routes(Json::parse(input));for(const auto& route:exterior_routes.at("routes"))route_asset["routes"].push_back(route);}catch(...){return 4;}
    try{std::ifstream input("assets/world/school_routes.json");const auto school=tbo::stage_school_routes(Json::parse(input));for(const auto& route:school.at("routes"))route_asset["routes"].push_back(route);}catch(...){return 4;}
    try{std::ifstream input("assets/world/town_routes.json");const auto town=tbo::stage_town_routes(Json::parse(input));for(const auto& route:town.at("routes"))route_asset["routes"].push_back(route);}catch(...){return 4;}
    try{std::ifstream input("assets/world/npcs.json");const auto registry=Json::parse(input);
        for(const auto& actor:registry.at("actors")){std::ifstream model(actor.at("model").get<std::string>());auto asset=Json::parse(model);asset["instance_heading"]=actor.value("heading",0.f);npc_assets.emplace(actor.at("id").get<std::string>(),std::move(asset));}
    }catch(...){return 4;}
    try{
        const auto read=[](const std::string& path){std::ifstream f(path);return Json::parse(f);};
        if(!local_world.load_collision(read("assets/scenes/gateway_hall/collision.json")))return 5;
        for(const auto& [scene,path]:{std::pair{22,"assets/scenes/pc_room_00/collision.json"},std::pair{20,"assets/scenes/ryo_garden/collision.json"},std::pair{tbo::exterior_scene,"assets/scenes/dorm_exterior/collision.json"}})
            if(!local_world.load_scene_collision(scene,read(path)))return 5;
        if(!local_world.load_routes(read("assets/world/connected_routes.json")))return 5;
        if(!local_world.load_routes(exterior_routes,true))return 5;
        for(const std::string group:{"school","town"}){
            const auto catalogue=read("assets/world/"+group+"_scenes.json");
            for(const auto& row:catalogue.at("scenes"))
                if(!local_world.load_scene_collision(row.at("id"),read(row.at("collision").get<std::string>())))return 5;
            auto group_routes=read("assets/world/"+group+"_routes.json");if(group=="school")group_routes=tbo::stage_school_routes(std::move(group_routes));else if(group=="town")group_routes=tbo::stage_town_routes(std::move(group_routes));
            if(!local_world.load_routes(group_routes,true))return 5;
        }
        if(!local_world.load_residents(read("assets/world/residents.json"))){notify("error","Invalid resident routes");return 5;}
        const auto registry=read("assets/world/npcs.json");
        for(const auto& npc:registry.at("actors")){
            if(npc.value("ambient_only",false))continue;
            auto pos=npc.at("position").get<std::array<float,3>>();float range=3;
            if(npc.contains("dialogue"))range=read(npc.at("dialogue").get<std::string>()).at("range_fx12").get<float>()/4096.f;
            local_world.objects.push_back({npc.at("id"),"npc","",{pos[0],pos[2]},0,npc.at("scene"),pos[1],range});
        }
        const auto pickups=read("assets/world/field_pickups.json");
        for(const auto& item:pickups.at("objects")){
            auto pos=item.at("position").get<std::array<float,3>>();
            local_world.objects.push_back({item.at("id"),"pickup","",{pos[0],pos[2]},0,item.at("scene"),pos[1],item.at("range")});
        }
    }catch(const std::exception& e){notify("error",e.what());return 5;}
    SDL_GL_SetSwapInterval(1);notify("ready","{}");emscripten_set_main_loop(frame,0,1);return 0;}
