#pragma once

#include <GLES3/gl3.h>
#include "tbo/field.hpp"
#include <array>
#include <cstddef>
#include <optional>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

namespace tbo {
struct RenderCharacter {
    std::string id;
    int scene{14};
    float x{}, y{}, z{};
    float target_x{}, target_y{}, target_z{};
    float heading{}, target_heading{};
    int style{};
    int gait{};
    int travel_route{-1},travel_stage{-1};
    float travel_time{},target_travel_time{};
};

class Renderer {
    struct Draw {
        std::string interaction_id;
        GLuint vao{}, vertex_buffer{}, index_buffer{}, texture{}, texture2{}, opening_closed_face{};
        GLsizei count{};
        GLenum wrap_u{GL_REPEAT}, wrap_v{GL_REPEAT};
        bool blend{}, cull{}, coplanar_decal{}, source_tint{}, source_unlit{}, layered{}, dorm_door{}, dorm_glow{}, contact_shadow{}, sky_background{};
        float alpha_cutoff{};
        std::array<float,2> camera_cutaway_above{10000,10001};
        std::array<float,2> camera_cutaway_z_below{-10001,-10000};
        std::array<float,3> center{};
        std::array<float,3> origin{};
        int field_curve{};
        int field_instance{-1};
        int school_door_leaf{-1};
        bool magic_door{};
        int bank_post_door{-1},mall_door_leaf{-1};
        bool pastry_door{};
        float radius{};
        std::size_t motion_vertex_offset{},vertex_stride{9};
        std::vector<float> vertices;
        std::vector<float> opening_positions;
    };
    struct MotionClip {
        std::size_t offset_floats{};
        int sample_count{}, loop_samples{};
        float samples_per_second{};
    };
    struct AnimationState {
        std::string clip{"idle"};
        float phase{}, blend_time{};
        double last_time{-1};
        std::vector<float> pose, from_pose;
    };
    struct FieldInstance {
        std::array<float,3> origin{},low{1e9f,1e9f,1e9f},high{-1e9f,-1e9f,-1e9f};
        float opacity{1};
    };
    GLuint program_{};
    GLint mvp_{}, texture_{}, texture2_{}, layered_uniform_{}, alpha_cutoff_{}, floor_low_{}, floor_high_{}, character_draw_{}, source_unlit_{}, fade_uniform_{};
    GLint model_uniform_{},field_mode_{},field_eye_z_{},field_origin_{},opacity_uniform_{};
    FieldSurface field_surface_;
    std::vector<FieldInstance> field_instances_;
    float field_time_{-1};
    int last_scene_{};
    bool camera_override_{};
    std::array<float,3> override_eye_{},override_forward_{};
    float fade_{};
    std::vector<std::array<float,16>> dorm_door_motion_;
    float dorm_door_frame_{};
    std::array<std::vector<std::array<float,16>>,2> school_door_motion_;
    float school_door_frame_{};
    std::vector<std::array<float,16>> magic_door_motion_;
    float magic_door_frame_{};
    std::array<std::vector<std::array<float,16>>,2> bank_post_door_motion_;
    int bank_post_door_id_{-1};float bank_post_door_frame_{};
    std::array<std::vector<std::array<float,16>>,2> mall_door_motion_;
    float mall_door_frame_{};
    std::vector<std::array<float,16>> pastry_door_motion_;float pastry_door_frame_{};
    static constexpr int opening_scene_=-100;
    std::vector<std::array<float,16>> opening_camera_;
    float opening_elapsed_{};
    std::vector<std::array<int,2>> opening_blinks_;
    std::vector<Draw> world_draws_, room_draws_, garden_draws_, field_draws_, player_draws_, shadow_draws_, sky_draws_;
    struct ActorIdle {std::vector<float> samples;std::size_t vertex_count{};int sample_count{};float rate{};};
    struct SceneActor {std::string id,model;int scene{};std::array<float,3> position{},target{};float heading{},target_heading{};std::vector<Draw> draws;ActorIdle idle,walk;bool resident{},active{true};int gait{};};
    std::vector<SceneActor> scene_actors_;
    float last_resident_time_{-1.f};
    std::unordered_map<int,std::vector<Draw>> indoor_draws_;
    std::unordered_map<int,std::string> indoor_assets_;
    std::unordered_set<int> loaded_scenes_;
    std::unordered_map<int,std::array<float,4>> indoor_bounds_;
    std::unordered_map<int,std::vector<std::array<float,4>>> indoor_camera_regions_;
    std::unordered_map<std::string,GLuint> textures_;
    std::unordered_set<std::string> removed_objects_;
    std::unordered_map<std::string,MotionClip> motion_clips_;
    std::unordered_map<std::string,AnimationState> animations_;
    std::vector<float> motion_positions_;
    std::size_t motion_vertex_count_{},motion_components_per_vertex_{3};
    float transition_seconds_{.15f};
    bool load_asset(const std::string& path,std::vector<Draw>& destination,ActorIdle* idle=nullptr,ActorIdle* walk=nullptr);
    std::vector<float> sample_pose(const MotionClip& clip,float phase) const;
    void animate_player(const RenderCharacter& character,double time);
    void animate_actor(SceneActor& actor,double time);
public:
    bool init();
    bool scene_loaded(int scene)const{return loaded_scenes_.count(scene)>0;}
    bool load_scene(int scene);
    bool load_opening();
    bool set_singing_audience(bool enabled);
    void draw_opening(int width,int height,float elapsed);
    void set_residents(const Json& poses);
    void set_removed_objects(const std::vector<std::string>& ids){removed_objects_.clear();removed_objects_.insert(ids.begin(),ids.end());}
    std::optional<std::array<float,3>> interior_camera_target(int scene,float x,float y,float z,float aspect) const;
    void set_dorm_door_frame(float frame){dorm_door_frame_=frame;}
    void set_school_door_frame(float frame){school_door_frame_=frame;}
    void set_magic_door_frame(float frame){magic_door_frame_=frame;}
    void set_pastry_door_frame(float frame){pastry_door_frame_=frame;}
    void set_mall_door_frame(float frame){mall_door_frame_=frame;}
    void set_bank_post_door(int id,float frame){bank_post_door_id_=id;bank_post_door_frame_=frame;}
    void transition_view(bool enabled,std::array<float,3> eye,std::array<float,3> forward,float fade);
    float pointer_box(int scene,float screen_x,float screen_y,float camera_x,float camera_y,float camera_z,
                      std::array<float,3> low,std::array<float,3> high,int width,int height,
                      std::array<float,3> origin={},bool surface_curve=false) const;
    std::array<float,2> pointer_ground(int scene,float screen_x,float screen_y,float camera_x,float camera_y,
                                       float camera_z,float ground_y,int width,int height) const;
    void draw(int width,int height,int scene,float camera_x,float camera_y,float camera_z,
              const std::vector<RenderCharacter>& characters,float time,const std::string& self={});
};
}
