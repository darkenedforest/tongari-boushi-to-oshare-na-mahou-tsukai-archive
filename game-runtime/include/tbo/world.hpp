#pragma once
#include "protocol.hpp"
#include "field.hpp"
#include "interior.hpp"
#include <array>
#include <optional>
#include <unordered_map>
#include <vector>

namespace tbo {
struct Character {
    std::string id, name;
    Vec2 position{15,8}, input{}, velocity{};
    float elevation{}, heading{};
    bool running{};
    bool dialogue_locked{};
    int stair_phase{-1};
    bool stair_descending{};
    std::uint64_t sequence{}, last_input_tick{};
    int appearance{};
    int scene{14};
    int travel_route{-1}, travel_stage{-1}, travel_gait{};
    float travel_time{};
    std::array<float,3> travel_start{}, save_checkpoint{};
    int save_scene{14};
    bool traveling() const { return travel_route>=0; }
    int gait() const { return traveling()?travel_gait:(stair_phase>=0||std::hypot(velocity.x,velocity.z)>.1f?(running?2:1):0); }
};
struct WorldObject {
    std::string id, kind, message;
    Vec2 position;
    std::uint64_t version{};
    int scene{14};
    float elevation{}, interaction_range{3};
};
struct CollisionEdge { Vec2 a,b;int group{};int mask{};float min_y{-1e6f},max_y{1e6f}; };
class World {
public:
    std::unordered_map<std::string,Character> characters;
    std::vector<WorldObject> objects;
    std::uint64_t tick{};
    bool load_collision(const Json& source);
    bool load_scene_collision(int scene, const Json& source);
    bool load_routes(const Json& source,bool append=false);
    bool load_residents(const Json& source);
    bool enter_route(const std::string& id, const std::string& route_id);
    bool join(Character character);
    void leave(const std::string& id);
    bool move(const std::string& id, std::uint64_t sequence, Vec2 direction, bool run=false);
    void step();
    const WorldObject* interactable(const std::string& id, const std::string& object) const;
    std::vector<const Character*> visible(const std::string& id) const;
    Json snapshot(const std::string& id, bool baseline) const;
    std::size_t collision_edges() const {return edges_.size();}
private:
    struct TravelPoint {float time{};std::array<float,3> position{};};
    struct TravelStage {int scene{},gait{};float duration{};bool dynamic_start{};std::optional<float> heading;std::vector<TravelPoint> points;};
    struct Route {std::string id, mode;int from{},to{};float min_x{},max_x{},min_z{},max_z{},min_y{},max_y{};Vec2 spawn;float spawn_y{};
        std::array<float,3> checkpoint{};std::vector<TravelStage> stages;};
    std::vector<CollisionEdge> edges_;
    std::unordered_map<int,std::vector<CollisionEdge>> scene_edges_;
    struct Circle {Vec2 center;float radius;};
    std::vector<Circle> field_circles_;
    FieldSurface field_;
    std::unordered_map<int,InteriorSurface> interiors_;
    std::vector<Route> routes_;
    struct Resident {std::string id,name;int scene{};Vec2 position{};float elevation{},heading{},speed{},wait_seconds{},wait{};int gait{};std::size_t next{1};std::vector<Vec2> path;std::vector<float> waypoint_waits;};
    std::vector<Resident> residents_;
    void step_residents();
    Vec2 resident_contact(const Character& c,Vec2 candidate) const;
    float collision_radius_{2458.f/4096};
    std::unordered_map<std::int64_t,std::vector<const Character*>> cells_;
    Vec2 resolve_contact(int scene,Vec2 from,Vec2 candidate,float elevation=0) const;
    void apply_route(Character& character,const Route& route);
    void start_stage(Character& character,const Route& route,int stage);
    void step_travel(Character& character);
    void rebuild_cells();
    static std::int64_t cell_key(int x, int z);
};
}
