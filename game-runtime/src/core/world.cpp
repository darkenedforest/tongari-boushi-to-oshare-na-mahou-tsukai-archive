#include "tbo/world.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <stdexcept>

namespace tbo {
namespace {
constexpr Vec2 spawn{15,8};
struct StairGoal{float x,y,z;};
// Four observed G3 event goals from the selected dormitory ascent.
constexpr std::array<StairGoal,4> ascent_goals{{
    {70048.f/4096,2,18848.f/4096},
    {52448.f/4096,4,3680.f/4096},
    {44256.f/4096,6,3264.f/4096},
    {44256.f/4096,6,13696.f/4096}
}};
// G3 ev0254.ofs entry84 has separate downward goals, not reversed ascent.
constexpr std::array<StairGoal,4> descent_goals{{
    {53248.f/4096,4,2464.f/4096},
    {70464.f/4096,2,20064.f/4096},
    {78656.f/4096,0,19648.f/4096},
    {78656.f/4096,0,27840.f/4096}
}};
float length(Vec2 v){return std::sqrt(v.x*v.x+v.z*v.z);}
}

std::int64_t World::cell_key(int x,int z){return static_cast<std::int64_t>((static_cast<std::uint64_t>(static_cast<std::uint32_t>(x))<<32)|static_cast<std::uint32_t>(z));}

bool World::load_collision(const Json& source){
    if(source.value("schema",0)!=1||!source.contains("edges")||!source["edges"].is_array())return false;
    std::vector<CollisionEdge> selected;
    for(const auto& row:source["edges"]){
        auto a=row.at("a"),b=row.at("b");
        if(!a.is_array()||a.size()!=2||!b.is_array()||b.size()!=2)return false;
        CollisionEdge edge{{a[0].get<float>(),a[1].get<float>()},{b[0].get<float>(),b[1].get<float>()},row.at("group").get<int>()};
        if(!std::isfinite(edge.a.x)||!std::isfinite(edge.a.z)||!std::isfinite(edge.b.x)||!std::isfinite(edge.b.z))return false;
        selected.push_back(edge);
    }
    float radius=source.value("radius",0.f);
    if(selected.size()!=43||!std::isfinite(radius)||radius<=0||radius>2)return false;
    edges_=std::move(selected);collision_radius_=radius;return true;
}

bool World::load_scene_collision(int scene,const Json& source){
    const bool interior=source.contains("floor_triangles");
    if((scene!=22&&scene!=20&&scene!=exterior_scene&&!interior)||source.value("schema",0)!=1||source.value("scene",0)!=scene||
       !source.contains("edges")||!source["edges"].is_array())return false;
    std::vector<CollisionEdge> selected;
    for(const auto& row:source["edges"]){
        auto a=row.at("a"),b=row.at("b");
        if(!a.is_array()||a.size()!=2||!b.is_array()||b.size()!=2)return false;
        CollisionEdge edge{{a[0].get<float>(),a[1].get<float>()},{b[0].get<float>(),b[1].get<float>()},row.at("group").get<int>()};
        if(!std::isfinite(edge.a.x)||!std::isfinite(edge.a.z)||!std::isfinite(edge.b.x)||!std::isfinite(edge.b.z))return false;
        edge.mask=row.value("mask",0);if(row.contains("level")){const auto level=row.at("level");if(!level.is_array()||level.size()!=2)return false;edge.min_y=level[0];edge.max_y=level[1];if(!std::isfinite(edge.min_y)||!std::isfinite(edge.max_y)||edge.min_y>edge.max_y)return false;}selected.push_back(edge);
    }
    if((scene!=exterior_scene&&!interior&&selected.size()!=10)||selected.empty()||!std::isfinite(source.value("radius",0.f))||
       std::abs(source.value("radius",0.f)-collision_radius_)>.001f)return false;
    scene_edges_[scene]=std::move(selected);
    // Qualified room24 uses the identical source base contour as room22.
    if(scene==22)scene_edges_[24]=scene_edges_[22];
    if(interior&&!interiors_[scene].load(source))return false;
    if(scene==exterior_scene){
        if(!field_.load(source.at("terrain")))return false;
        field_circles_.clear();for(const auto& row:source.at("circles")){
            Circle circle{{row["center"][0],row["center"][1]},row["radius"]};
            if(!std::isfinite(circle.center.x)||!std::isfinite(circle.center.z)||!std::isfinite(circle.radius)||circle.radius<=0)return false;
            field_circles_.push_back(circle);
        }
    }
    return true;
}

bool World::load_routes(const Json& source,bool append){
    if(source.value("schema",0)!=1||!source.contains("routes")||!source["routes"].is_array())return false;
    std::vector<Route> selected;
    for(const auto& row:source["routes"]){
        const auto rect=row.at("rect"),level=row.at("level"),spawn=row.at("spawn");
        if(!rect.is_array()||rect.size()!=4||!level.is_array()||level.size()!=2||!spawn.is_array()||spawn.size()!=3)return false;
        Route route{row.at("id").get<std::string>(),row.at("mode").get<std::string>(),
            row.at("from").get<int>(),row.at("to").get<int>(),rect[0].get<float>(),rect[1].get<float>(),
            rect[2].get<float>(),rect[3].get<float>(),level[0].get<float>(),level[1].get<float>(),
            {spawn[0].get<float>(),spawn[2].get<float>()},spawn[1].get<float>(),{}, {}};
        if(route.id.empty()||(route.mode!="interact"&&route.mode!="walk_up"&&route.mode!="walk_down"&&route.mode!="walk_left"&&route.mode!="walk_right")||
           route.min_x>=route.max_x||route.min_z>=route.max_z||route.min_y>route.max_y||
           (route.from!=14&&route.from!=22&&route.from!=24&&route.from!=20&&route.from!=exterior_scene&&!interiors_.count(route.from))||
           (route.to!=14&&route.to!=22&&route.to!=24&&route.to!=20&&route.to!=exterior_scene&&!interiors_.count(route.to)))return false;
        for(float v:{route.min_x,route.max_x,route.min_z,route.max_z,route.min_y,route.max_y,route.spawn.x,route.spawn.z,route.spawn_y})
            if(!std::isfinite(v))return false;
        if(row.contains("stages")){
            route.checkpoint=row.at("checkpoint_before").get<std::array<float,3>>();
            for(const auto& stage:row.at("stages")){
                TravelStage parsed;parsed.scene=stage.at("scene");parsed.gait=stage.at("gait");parsed.duration=stage.at("duration");
                parsed.dynamic_start=stage.value("dynamic_start",false);
                if(stage.contains("heading")){parsed.heading=stage.at("heading").get<float>();if(!std::isfinite(*parsed.heading))return false;}
                if((parsed.scene!=route.from&&parsed.scene!=route.to)||!std::isfinite(parsed.duration)||parsed.duration<=0||parsed.duration>10||parsed.gait<0||parsed.gait>1)return false;
                for(const auto& point:stage.at("points")){
                    if(!point.is_array()||point.size()!=4)return false;
                    TravelPoint p{point[0],{point[1],point[2],point[3]}};
                    if(!std::isfinite(p.time)||p.time<0||p.time>parsed.duration||(!parsed.points.empty()&&p.time<=parsed.points.back().time))return false;
                    for(float v:p.position)if(!std::isfinite(v))return false;
                    parsed.points.push_back(p);
                }
                if(parsed.points.empty()||parsed.points.front().time!=0)return false;
                route.stages.push_back(std::move(parsed));
            }
            if(route.stages.empty()||route.stages.front().scene!=route.from||route.stages.back().scene!=route.to)return false;
            for(float v:route.checkpoint)if(!std::isfinite(v))return false;
        }
        selected.push_back(std::move(route));
    }
    if(selected.empty())return false;
    if(append)routes_.insert(routes_.end(),selected.begin(),selected.end());else routes_=std::move(selected);return true;
}

void World::apply_route(Character& c,const Route& route){
    c.input={};c.velocity={};c.running=false;c.stair_phase=-1;c.stair_descending=false;
    if(!route.stages.empty()){
        c.travel_route=static_cast<int>(&route-routes_.data());
        c.save_scene=c.scene;c.save_checkpoint=route.checkpoint;
        start_stage(c,route,0);return;
    }
    c.scene=route.to;c.position=route.spawn;c.elevation=route.spawn_y;
}

void World::start_stage(Character& c,const Route& route,int index){
    const auto& stage=route.stages.at(index);
    c.travel_stage=index;c.travel_time=0;c.travel_gait=stage.gait;
    c.travel_start={c.position.x,c.elevation,c.position.z};
    if(c.scene!=stage.scene){
        c.scene=stage.scene;
        c.save_scene=route.to;c.save_checkpoint={route.spawn.x,route.spawn_y,route.spawn.z};
    }
    if(!stage.dynamic_start){const auto& p=stage.points.front().position;c.position={p[0],p[2]};c.elevation=p[1];}
}

void World::step_travel(Character& c){
    const auto& route=routes_.at(c.travel_route);const auto& stage=route.stages.at(c.travel_stage);
    c.input={};c.velocity={};c.running=false;
    c.travel_time=std::min(c.travel_time+tick_seconds,stage.duration);
    const auto right=std::upper_bound(stage.points.begin(),stage.points.end(),c.travel_time,
        [](float time,const TravelPoint& point){return time<point.time;});
    const auto& a=right==stage.points.begin()?stage.points.front():*(right-1);
    const auto& b=right==stage.points.end()?a:*right;
    const float portion=b.time>a.time?std::clamp((c.travel_time-a.time)/(b.time-a.time),0.f,1.f):0;
    std::array<float,3> p{};
    for(int axis=0;axis<3;++axis){
        p[axis]=a.position[axis]+(b.position[axis]-a.position[axis])*portion;
        if(stage.dynamic_start)p[axis]+=(c.travel_start[axis]-stage.points.front().position[axis])*(1-c.travel_time/stage.duration);
    }
    const float dx=p[0]-c.position.x,dz=p[2]-c.position.z;
    if(stage.heading)c.heading=*stage.heading;
    else if(std::hypot(dx,dz)>.0001f)c.heading=std::atan2(dx,dz);
    c.position={p[0],p[2]};c.elevation=p[1];
    if(c.travel_time>=stage.duration){
        if(c.travel_stage+1<static_cast<int>(route.stages.size()))start_stage(c,route,c.travel_stage+1);
        else{c.scene=route.to;c.position=route.spawn;c.elevation=route.spawn_y;c.travel_route=-1;c.travel_stage=-1;c.travel_time=0;c.travel_gait=0;}
    }
}

bool World::enter_route(const std::string& id,const std::string& route_id){
    auto it=characters.find(id);if(it==characters.end())return false;
    auto& c=it->second;
    if(c.traveling()||c.stair_phase>=0||c.dialogue_locked)return false;
    for(const auto& route:routes_){
        if(route.id!=route_id||route.mode!="interact"||route.from!=c.scene||
           c.elevation<route.min_y||c.elevation>route.max_y)continue;
        const float dx=std::max({route.min_x-c.position.x,0.f,c.position.x-route.max_x});
        const float dz=std::max({route.min_z-c.position.z,0.f,c.position.z-route.max_z});
        if(dx*dx+dz*dz>2.25f)continue;
        apply_route(c,route);rebuild_cells();return true;
    }
    return false;
}

bool World::join(Character character){
    character.dialogue_locked=false;
    if(!std::isfinite(character.position.x)||!std::isfinite(character.position.z)||!std::isfinite(character.elevation))return false;
    if(character.scene!=14&&character.scene!=22&&character.scene!=24&&character.scene!=20&&character.scene!=exterior_scene&&!interiors_.count(character.scene)){character.scene=14;character.position=spawn;character.elevation=0;}
    // Migrate the rejected technical courtyard's default/out-of-hall positions.
    if(character.scene==14){
        if(character.position.x<1||character.position.x>29||character.position.z<.5f||character.position.z>11){character.position=spawn;character.elevation=0;}
        character.position.x=std::clamp(character.position.x,1.f,29.f);
        character.position.z=std::clamp(character.position.z,.5f,11.f);
        character.elevation=std::clamp(character.elevation,0.f,6.f);
        if(character.elevation>0&&character.elevation<6)character.stair_phase=character.elevation<2?0:character.elevation<4?1:2;
    }else if(character.scene==22||character.scene==24){
        character.position.x=std::clamp(character.position.x,1.1f,8.9f);
        character.position.z=std::clamp(character.position.z,1.1f,14.2f);
        character.elevation=0;
    }else if(interiors_.count(character.scene)){
        const auto& surface=interiors_.at(character.scene);character.position.x=std::clamp(character.position.x,surface.bounds[0],surface.bounds[1]);
        character.position.z=std::clamp(character.position.z,surface.bounds[2],surface.bounds[3]);
        if(auto y=surface.height(character.position.x,character.position.z,character.elevation))character.elevation=*y;
    }else if(character.scene==exterior_scene){
        character.position.x=std::clamp(character.position.x,field_.bounds[0],field_.bounds[1]-.001f);
        character.position.z=std::clamp(character.position.z,field_.bounds[2],field_.bounds[3]-.001f);
        character.elevation=field_.height(character.position.x,character.position.z);
    }else{
        character.position.x=std::clamp(character.position.x,1.9f,11.1f);
        character.position.z=std::clamp(character.position.z,1.7f,17.3f);
        character.elevation=0;
    }
    const auto id=character.id;bool inserted=characters.emplace(id,std::move(character)).second;
    rebuild_cells();return inserted;
}
void World::leave(const std::string& id){characters.erase(id);rebuild_cells();}

bool World::move(const std::string& id,std::uint64_t sequence,Vec2 direction,bool run){
    auto it=characters.find(id);
    if(it==characters.end()||sequence<=it->second.sequence||!std::isfinite(direction.x)||!std::isfinite(direction.z))return false;
    float magnitude=length(direction);if(magnitude>1){direction.x/=magnitude;direction.z/=magnitude;}
    const bool locked=it->second.traveling()||it->second.dialogue_locked;
    it->second.input=locked?Vec2{}:direction;it->second.running=locked?false:run;
    it->second.sequence=sequence;it->second.last_input_tick=tick;return true;
}

Vec2 World::resolve_contact(int scene,Vec2 from,Vec2 candidate,float elevation) const{
    // Selected source contours/radius are exact. This continuous circle/segment
    // solver is a new-system contact implementation, pending full source modes.
    const auto extra=scene_edges_.find(scene);
    const auto& edges=scene==14?edges_:(extra!=scene_edges_.end()?extra->second:edges_);
    const auto surface=interiors_.find(scene);
    // Authored floor triangles keep the WIP school stairs traversable without
    // executing the original event program. Full contact modes remain separate.
    const bool on_steps=surface!=interiors_.end()&&(elevation>.1f||surface->second.near_step(candidate.x,candidate.z,elevation));
    for(int pass=0;pass<2;++pass)for(const auto& edge:edges){
        if((scene!=1001&&on_steps)||elevation<edge.min_y||elevation>edge.max_y)continue;
        if(scene==exterior_scene&&edge.mask==2&&field_.near_stairs(candidate.x,candidate.z))continue;
        Vec2 ab{edge.b.x-edge.a.x,edge.b.z-edge.a.z};float span=ab.x*ab.x+ab.z*ab.z;
        if(span<1e-8f)continue;
        float along=std::clamp(((candidate.x-edge.a.x)*ab.x+(candidate.z-edge.a.z)*ab.z)/span,0.f,1.f);
        Vec2 nearest{edge.a.x+ab.x*along,edge.a.z+ab.z*along};
        Vec2 delta{candidate.x-nearest.x,candidate.z-nearest.z};float distance=length(delta);
        if(distance>=collision_radius_)continue;
        if(distance<1e-5f){
            delta={from.x-nearest.x,from.z-nearest.z};distance=length(delta);
            if(distance<1e-5f){delta={-ab.z,ab.x};distance=length(delta);}
        }
        candidate.x=nearest.x+delta.x/distance*collision_radius_;
        candidate.z=nearest.z+delta.z/distance*collision_radius_;
    }
    if(scene==exterior_scene)for(const auto& circle:field_circles_){
        Vec2 d{candidate.x-circle.center.x,candidate.z-circle.center.z};float n=length(d);
        if(n>=circle.radius)continue;
        if(n<1e-5f){d={from.x-circle.center.x,from.z-circle.center.z};n=length(d);if(n<1e-5f){d={0,1};n=1;}}
        candidate={circle.center.x+d.x/n*(circle.radius+16.f/4096),circle.center.z+d.z/n*(circle.radius+16.f/4096)};
    }
    return candidate;
}

bool World::load_residents(const Json& source){
    std::vector<Resident> loaded;
    for(const auto& row:source.at("actors")){
        Resident r;r.id=row.at("id");r.name=row.at("name");r.scene=row.at("scene");
        const auto p=row.at("position").get<std::array<float,3>>();r.position={p[0],p[2]};r.elevation=p[1];
        r.heading=row.at("heading");r.speed=row.at("speed");r.wait_seconds=row.at("wait_seconds");
        if((r.scene!=exterior_scene&&!interiors_.count(r.scene))||r.id.empty()||r.name.empty()||!(r.speed>0&&r.speed<=4.1f)||!(r.wait_seconds>=0&&r.wait_seconds<=10))return false;
        for(const auto& q:row.at("route")){auto pt=q.get<std::array<float,2>>();r.path.push_back({pt[0],pt[1]});}
        if(r.path.size()<2||r.path.size()>20||distance2(r.position,r.path.front())>.0001f)return false;
        r.waypoint_waits=row.value("waypoint_waits",std::vector<float>(r.path.size(),r.wait_seconds));
        if(r.waypoint_waits.size()!=r.path.size()||std::any_of(r.waypoint_waits.begin(),r.waypoint_waits.end(),[](float v){return !std::isfinite(v)||v<0||v>10;}))return false;
        // Validate every short segment against real field/interior height and collision, not a drawn path.
        for(std::size_t i=0;i<r.path.size();++i){const auto a=r.path[i],b=r.path[(i+1)%r.path.size()];
            const auto n=static_cast<int>(std::ceil(std::sqrt(distance2(a,b))/.1f));if(n<1||n>2000)return false;
            for(int j=0;j<=n;++j){float f=static_cast<float>(j)/n;Vec2 q{a.x+(b.x-a.x)*f,a.z+(b.z-a.z)*f};
                if(!std::isfinite(q.x)||!std::isfinite(q.z)||distance2(q,resolve_contact(r.scene,q,q,r.elevation))>.0001f)return false;
                if(r.scene==exterior_scene){if(q.x<field_.bounds[0]||q.x>=field_.bounds[1]||q.z<field_.bounds[2]||q.z>=field_.bounds[3]||std::abs(field_.height(q.x,q.z)-r.elevation)>.05f)return false;}
                else{const auto& floor=interiors_.at(r.scene);const auto h=floor.height(q.x,q.z,r.elevation);if(!h||std::abs(*h-r.elevation)>.05f||q.x<floor.bounds[0]||q.x>floor.bounds[1]||q.z<floor.bounds[2]||q.z>floor.bounds[3])return false;}
            }
        }
        if(std::any_of(loaded.begin(),loaded.end(),[&](const Resident& other){return other.id==r.id;}))return false;
        loaded.push_back(std::move(r));
    }
    residents_=std::move(loaded);return true;
}
void World::step_residents(){
    for(auto& r:residents_){
        r.gait=0;if(r.wait>0){r.wait=std::max(0.f,r.wait-tick_seconds);continue;}
        const auto goal=r.path[r.next];Vec2 delta{goal.x-r.position.x,goal.z-r.position.z};const float d=length(delta);
        if(d<.001f){r.wait=r.waypoint_waits[r.next];r.next=(r.next+1)%r.path.size();continue;}
        float step=std::min(d,r.speed*tick_seconds);Vec2 next{r.position.x+delta.x/d*step,r.position.z+delta.z/d*step};
        auto blocked=[&](Vec2 other,float y,int scene){return scene==r.scene&&std::abs(y-r.elevation)<.5f&&distance2(next,other)<.81f&&distance2(next,other)<distance2(r.position,other);};
        bool stop=false;for(const auto& [id,c]:characters)if(!c.traveling()&&blocked(c.position,c.elevation,c.scene))stop=true;
        for(const auto& other:residents_)if(other.id!=r.id&&blocked(other.position,other.elevation,other.scene))stop=true;
        if(stop||distance2(next,resolve_contact(r.scene,r.position,next,r.elevation))>.0001f)continue;
        r.heading=std::atan2(delta.x,delta.z);r.position=next;r.gait=1;
    }
}
Vec2 World::resident_contact(const Character& c,Vec2 candidate) const{
    auto same_level=[&](const Resident& r){return r.scene==c.scene&&std::abs(r.elevation-c.elevation)<.5f;};
    bool changed=false;
    for(const auto& r:residents_){
        if(!same_level(r)||distance2(candidate,r.position)>=.81f||distance2(candidate,r.position)>=distance2(c.position,r.position))continue;
        Vec2 d{candidate.x-r.position.x,candidate.z-r.position.z};float n=length(d);
        if(n<1e-5f){d={c.position.x-r.position.x,c.position.z-r.position.z};n=length(d);}
        if(n<1e-5f)return c.position;
        candidate={r.position.x+d.x/n*.901f,r.position.z+d.z/n*.901f};changed=true;
    }
    if(changed)candidate=resolve_contact(c.scene,c.position,candidate,c.elevation);
    for(const auto& r:residents_)if(same_level(r)&&distance2(candidate,r.position)<.81f&&distance2(candidate,r.position)<distance2(c.position,r.position))return c.position;
    return candidate;
}
void World::step(){
    ++tick;step_residents();
    for(auto& [id,c]:characters){
        if(c.dialogue_locked){c.input={};c.velocity={};c.running=false;continue;}
        if(c.traveling()){step_travel(c);continue;}
        if(tick-c.last_input_tick>5)c.input={};
        if(c.stair_phase>=0){
            const auto& goals=c.stair_descending?descent_goals:ascent_goals;
            const auto& goal=goals[static_cast<std::size_t>(c.stair_phase)];
            Vec2 delta{goal.x-c.position.x,goal.z-c.position.z};float horizontal=length(delta),dy=goal.y-c.elevation;
            float remaining=std::sqrt(horizontal*horizontal+dy*dy),step=2.4f*tick_seconds;
            if(remaining<=step){c.position={goal.x,goal.z};c.elevation=goal.y;++c.stair_phase;if(c.stair_phase==static_cast<int>(goals.size()))c.stair_phase=-1;}
            else{float portion=step/remaining;c.position.x+=delta.x*portion;c.position.z+=delta.z*portion;c.elevation+=dy*portion;}
            if(horizontal>0.001f)c.heading=std::atan2(delta.x,delta.z);
            c.velocity={};continue;
        }
        float magnitude=length(c.input);
        if(magnitude>0.001f){
            // Selected RIGHT/B hold distances over30 original ~60Hz frames are
            // 6880/8662 FX12 units. At this 20Hz server step and .35 ramp,
            // these targets reproduce approximately that half-second travel.
            float speed=c.running?5.2f:4.1f;
            Vec2 target{c.input.x*speed,c.input.z*speed};
            c.velocity.x+=(target.x-c.velocity.x)*.35f;
            c.velocity.z+=(target.z-c.velocity.z)*.35f;
            c.heading=std::atan2(c.input.x,c.input.z);
        }else{
            c.velocity.x*=11.f/16;c.velocity.z*=11.f/16;
            if(length(c.velocity)<.015f)c.velocity={};
        }
        Vec2 proposed{c.position.x+c.velocity.x*tick_seconds,c.position.z+c.velocity.z*tick_seconds};
        // The original selected ascent starts at approximately (19.1,0,5.1)
        // after moving right and then up. The source event owns the four goals.
        if(c.scene==14&&c.elevation<.01f&&c.input.z<-.1f&&proposed.x>18.1f&&proposed.x<20.1f&&c.position.z>=5.1f&&proposed.z<6.1f){
            c.position=proposed;c.stair_phase=0;c.stair_descending=false;c.velocity={};continue;
        }
        // Upper landing return: source ev0254 entry84 begins after the player
        // approaches the separate top alignment near (11,6,1.1).
        if(c.scene==14&&c.elevation>5.99f&&c.input.z<-.1f&&proposed.x>10.f&&proposed.x<12.5f&&c.position.z>=1.7f&&proposed.z<1.7f){
            c.position=proposed;c.stair_phase=0;c.stair_descending=true;c.velocity={};continue;
        }
        bool changed_scene=false;
        for(const auto& route:routes_){
            if(route.from!=c.scene||route.mode=="interact"||c.elevation<route.min_y||c.elevation>route.max_y||
               proposed.x<route.min_x||proposed.x>route.max_x||proposed.z<route.min_z||proposed.z>route.max_z||
               (route.mode=="walk_up"&&c.input.z>=-.1f)||
               (route.mode=="walk_down"&&c.input.z<=.1f)||
               (route.mode=="walk_left"&&c.input.x>=-.1f)||
               (route.mode=="walk_right"&&c.input.x<=.1f))continue;
            apply_route(c,route);changed_scene=true;break;
        }
        if(changed_scene)continue;
        proposed=resolve_contact(c.scene,c.position,proposed,c.elevation);
        const auto before_resident=proposed;
        proposed=resident_contact(c,proposed);
        if(distance2(before_resident,proposed)>.000001f)
            c.velocity={(proposed.x-c.position.x)/tick_seconds,(proposed.z-c.position.z)/tick_seconds};
        if(c.scene==14){c.position.x=std::clamp(proposed.x,1.f,29.f);c.position.z=std::clamp(proposed.z,.5f,11.f);}
        else if(c.scene==22||c.scene==24){c.position.x=std::clamp(proposed.x,1.1f,8.9f);c.position.z=std::clamp(proposed.z,1.1f,14.2f);}
        else if(interiors_.count(c.scene)){
            const auto& surface=interiors_.at(c.scene);proposed.x=std::clamp(proposed.x,surface.bounds[0],surface.bounds[1]);proposed.z=std::clamp(proposed.z,surface.bounds[2],surface.bounds[3]);
            if(auto y=surface.height(proposed.x,proposed.z,c.elevation)){c.position=proposed;c.elevation=*y;}else c.velocity={};
        }else if(c.scene==exterior_scene){
            c.position.x=std::clamp(proposed.x,field_.bounds[0],field_.bounds[1]-.001f);
            c.position.z=std::clamp(proposed.z,field_.bounds[2],field_.bounds[3]-.001f);
            c.elevation=field_.height(c.position.x,c.position.z);
        }else{c.position.x=std::clamp(proposed.x,1.9f,11.1f);c.position.z=std::clamp(proposed.z,1.7f,17.3f);}
    }
    rebuild_cells();
}

void World::rebuild_cells(){
    cells_.clear();for(const auto& [id,c]:characters)
        cells_[cell_key(static_cast<int>(std::floor(c.position.x/spatial_cell_size)),static_cast<int>(std::floor(c.position.z/spatial_cell_size)))].push_back(&c);
}
const WorldObject* World::interactable(const std::string& id,const std::string& object) const{
    auto actor=characters.find(id);if(actor==characters.end())return nullptr;
    const auto& c=actor->second;if(c.traveling()||c.stair_phase>=0)return nullptr;
    for(const auto& candidate:objects)if(candidate.id==object&&candidate.scene==c.scene&&
        std::abs(candidate.elevation-c.elevation)<.5f&&distance2(c.position,candidate.position)<=candidate.interaction_range*candidate.interaction_range)return &candidate;
    return nullptr;
}
std::vector<const Character*> World::visible(const std::string& id) const{
    auto actor=characters.find(id);if(actor==characters.end())return {};
    const auto p=actor->second.position;std::vector<const Character*> out;
    int minx=static_cast<int>(std::floor((p.x-view_radius)/spatial_cell_size)),maxx=static_cast<int>(std::floor((p.x+view_radius)/spatial_cell_size));
    int minz=static_cast<int>(std::floor((p.z-view_radius)/spatial_cell_size)),maxz=static_cast<int>(std::floor((p.z+view_radius)/spatial_cell_size));
    for(int x=minx;x<=maxx;++x)for(int z=minz;z<=maxz;++z){auto cell=cells_.find(cell_key(x,z));if(cell==cells_.end())continue;
        for(auto c:cell->second)if(c->id!=id&&c->scene==actor->second.scene&&distance2(c->position,p)<=view_radius*view_radius)out.push_back(c);}
    std::sort(out.begin(),out.end(),[p](auto a,auto b){float da=distance2(a->position,p),db=distance2(b->position,p);return da==db?a->id<b->id:da<db;});
    if(out.size()>=max_visible_detail)out.resize(max_visible_detail-1);
    out.insert(out.begin(),&actor->second);
    return out;
}
Json World::snapshot(const std::string& id,bool baseline) const{
    Json entities=Json::array();for(auto c:visible(id)){int gait=c->gait();entities.push_back({{"id",c->id},{"name",c->name},{"scene",c->scene},
        {"x",std::round(c->position.x*100)/100},{"y",std::round(c->elevation*100)/100},
        {"z",std::round(c->position.z*100)/100},{"heading",c->heading},{"style",c->appearance},{"gait",gait},
        {"travel",{c->travel_route,c->travel_stage,c->travel_time}}});}
    Json props=Json::array();for(const auto& o:objects)props.push_back({{"id",o.id},{"kind",o.kind},
        {"x",o.position.x},{"y",o.elevation},{"z",o.position.z},{"scene",o.scene},{"version",o.version}});
    const auto actor=characters.find(id);const int scene=actor==characters.end()?14:actor->second.scene;
    Json residents=Json::array();for(const auto& r:residents_)if(r.scene==scene)residents.push_back({{"id",r.id},{"name",r.name},{"scene",r.scene},{"x",r.position.x},{"y",r.elevation},{"z",r.position.z},{"heading",r.heading},{"gait",r.gait}});
    return {{"type",baseline?"baseline":"snapshot"},{"protocol",protocol_version},{"tick",tick},{"self",id},{"scene",scene},
        {"characters",entities},{"objects",props},{"residents",residents},{"online",characters.size()},{"content","dorm-exterior-wip-1"}};
}
}
