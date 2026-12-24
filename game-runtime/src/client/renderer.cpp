#include "renderer.hpp"
#include "tbo/protocol.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstring>
#include <fstream>
#include <iostream>
#include <iterator>
#include <map>
#include <unordered_set>

namespace tbo {
namespace {
using V=std::array<float,3>;
using M=std::array<float,16>;
constexpr float pi=3.14159265358979323846f;
V sub(V a,V b){return {a[0]-b[0],a[1]-b[1],a[2]-b[2]};}
V cross(V a,V b){return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};}
float dot(V a,V b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
V unit(V a){float n=std::sqrt(dot(a,a));return n>0?V{a[0]/n,a[1]/n,a[2]/n}:V{0,1,0};}
M multiply(M a,M b){M r{};for(int c=0;c<4;++c)for(int row=0;row<4;++row)for(int k=0;k<4;++k)r[c*4+row]+=a[k*4+row]*b[c*4+k];return r;}
M view(V eye,V target){auto z=unit(sub(eye,target)),x=unit(cross({0,1,0},z)),y=cross(z,x);return {x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-dot(x,eye),-dot(y,eye),-dot(z,eye),1};}
M placement(float x,float y,float z,float heading){float c=std::cos(heading),s=std::sin(heading);return {c,0,-s,0,0,1,0,0,s,0,c,0,x,y,z,1};}
GLuint shader(GLenum kind,const char* code){GLuint value=glCreateShader(kind);glShaderSource(value,1,&code,nullptr);glCompileShader(value);GLint ok=0;glGetShaderiv(value,GL_COMPILE_STATUS,&ok);if(!ok){char log[2048]{};glGetShaderInfoLog(value,sizeof(log),nullptr,log);std::cerr<<log<<'\n';glDeleteShader(value);return 0;}return value;}
std::vector<unsigned char> bytes(const std::string& path){std::ifstream input(path,std::ios::binary);if(!input)throw std::runtime_error("Missing game asset: "+path);return {std::istreambuf_iterator<char>(input),std::istreambuf_iterator<char>()};}
GLenum wrapping(int value){return value==0?GL_CLAMP_TO_EDGE:value==3?GL_MIRRORED_REPEAT:GL_REPEAT;}
struct CameraProfile {V eye,forward;float focal;};
CameraProfile camera_profile(int scene,float cx,float cy,float cz,bool interior=false){
    if(scene==exterior_scene){
        // The native G4 dorm exterior capture uses a steep overhead view. Keep that established framing relative to the player across the lower terrain; the G3 low-elevation view hid the route behind foreground objects. This is a preview adaptation, not a traced G4 controller.
        float y=35645.f/4096.f;
        // Curved terrain can leave the viewport at wide angles. Keep the original
        // ground rather than inventing fill meshes; an overhead eye offset adapts
        // it to this viewport while retaining the player near the center.
        float z=2.f-.5f*std::clamp(cy/3.f,0.f,1.f);
        float pitch=-70.f*pi/180;
        // The 400x240 G4 capture frames the player at roughly one quarter of
        // screen height. Adapt the single browser viewport to retain that scale.
        float half_fov=18.f*pi/180;
        // The original lower-screen view crops the tall developed plot on a
        // wide single viewport. Smoothly frame its upper structure and player
        // together near this observed plot; projection and picking share this.
        float frame=std::clamp((12.f-std::hypot(cx-34.f,cz-44.f))/4.f,0.f,1.f);
        frame*=std::clamp((cz-40.5f)/3.f,0.f,1.f)*std::clamp(1.f-cy/.75f,0.f,1.f);
        frame=frame*frame*(3.f-2.f*frame);
        pitch+=(-25.f*pi/180-pitch)*frame;
        half_fov+=(35.f*pi/180-half_fov)*frame;
        // G4 mall has a tall, frontal glass entrance. Blend to the native-like
        // approach framing only on the elevated plaza, not the lower street.
        float plaza=std::clamp((cx-63.f)/5.f,0.f,1.f)*std::clamp((19.f-cz)/6.f,0.f,1.f)*std::clamp((cy-2.5f)/.5f,0.f,1.f);
        plaza=plaza*plaza*(3.f-2.f*plaza);
        y+=(2.2f-y)*plaza;z+=(8.f-z)*plaza;pitch+=(-25.f*pi/180-pitch)*plaza;half_fov+=(15.f*pi/180-half_fov)*plaza;
        return {{cx,cy+y,cz+z},{0,std::sin(pitch),-std::cos(pitch)},1/std::tan(half_fov)};
    }
    if(scene==1001){
        // Native G4 mall entrance camera: 25 degree vertical FOV, near-horizontal
        // viewing direction. Track the player into the concourse without the
        // dorm camera climbing through the mall's upper floors.
        return {{cx,cy+1.5f,cz+8.f},unit({0,-.04f,-1.f}),1/std::tan(12.5f*pi/180)};
    }
    if(scene==1002){
        // Observed G4 store normal camera before the clerk dialogue.
        return {{5.f,4.925f,14.66f},unit({0,-.5284975f,-.8489347f}),1/std::tan(pi/12)};
    }
    if(scene==61){
        // Normal post-office controller from retained original arrival/exit
        // states. The generic dorm-room view looks over the counter beam.
        // Center X for this viewport; native dialogue zoom remains separate.
        // Evidence: Checks/Post_Office_Camera_Source.json.
        return {{cx,cy+21574.f/4096,cz+36041.f/4096},
                unit({0,-1734.f,-3711.f}),1/std::tan(pi/12)};
    }
    if(scene==62){
        // Normal bank controller from retained original arrival/exit states.
        // Browser X centering remains; native dialogue zoom is separate.
        // Evidence: Checks/Bank_Camera_Source.json.
        return {{cx,cy+17572.f/4096,cz+38056.f/4096},
                unit({0,-1309.f,-3881.f}),1/std::tan(pi/12)};
    }
    if(scene==55){
        // Normal clothing-shop controller from retained original states.
        // Browser X centering remains; native dialogue framing is separate.
        // Evidence: Checks/Clothing_Camera_Source.json.
        return {{cx,cy+23978.f/4096,cz+38054.f/4096},
                unit({0,-1958.f,-3597.f}),1/std::tan(pi/12)};
    }
    if(scene==52&&cy<3.f){
        // Original lower-screen normal controller on the entry floor.
        // Upper floor and staged lift views retain their existing profiles.
        // Evidence: Checks/Department_Entry_Camera_Source.json.
        return {{cx,cy+18514.f/4096,cz+36520.f/4096},
                unit({0,-1480.f,-3819.f}),1/std::tan(pi/12)};
    }
    if(scene==45){
        // Normal wall/carpet department controller from retained states.
        // Evidence: Checks/Department_Wall_Camera_Source.json.
        return {{cx,cy+24510.f/4096,cz+41529.f/4096},
                unit({0,-1757.f,-3700.f}),1/std::tan(pi/12)};
    }
    if(scene==46){
        // Settled arrival pose of the original upper-right department.
        // The small post-movement offset variation remains in the evidence.
        // Evidence: Checks/Department_Goods_Camera_Source.json.
        return {{cx,cy+22716.f/4096,cz+49534.f/4096},
                unit({0,-1480.f,-3819.f}),1/std::tan(pi/12)};
    }
    if(scene==22||scene==24||interior){
        // Preserved original room state: lower controller eye/reference
        // offset (y,z)=(31130,35226)/4096, forward=(0,-2579,-3182).
        // Center X for the browser viewport; use the source 15-degree half-FOV.
        // Evidence: Checks/Dorm_Connections_Camera_Source_Observation.json.
        V eye{cx,cy+31130.f/4096,cz+35226.f/4096};
        V forward=unit({0,-2579.f,-3182.f});
        if(scene==6||scene==42){
            // Preview adaptation: school upper walls end at y15; apartment
            // ceiling at y8. Follow the stair player below those surfaces.
            const float blend=scene==6?std::clamp(cy-6.5f,0.f,1.f):std::clamp(cy/.6f,0.f,1.f);
            const float ceiling=scene==6?14.5f:7.5f;
            eye[1]+=(std::min(eye[1],ceiling)-eye[1])*blend;
            const V aim=unit({0,cy+1.2f-eye[1],-35226.f/4096});
            for(int axis=0;axis<3;++axis)forward[axis]+=(aim[axis]-forward[axis])*blend;
            forward=unit(forward);
        }
        return {eye,forward,1/std::tan(pi/12)};
    }
    if(scene==20){
        // Selected stable garden controller after the source arrival settles.
        return {{cx,cy+25752.f/4096,cz+(107542.f-63488.f)/4096},
                unit({0,24035.f-25752.f,103823.f-107542.f}),1/std::tan(pi/12)};
    }
    return {{cx-.681640625f,cy+5.14697265625f,cz+8.218017578125f},
            unit({0,-.41357421875f,-.910400390625f}),1/std::tan(pi/12)};
}
V curve_point(V p,float eye_z){
    constexpr float radius=83148.f/4096,offset=0x28cc/4096.f;
    const float angle=(eye_z+offset-p[2])*pi/64;
    return {p[0],(radius+p[1])*std::cos(angle)-radius,eye_z+offset-(radius+p[1])*std::sin(angle)};
}
V curve_object(V p,V origin,float eye_z){
    const auto base=curve_point(origin,eye_z);auto local=sub(p,origin);const float c=std::cos(-32*pi/180),s=std::sin(-32*pi/180);
    return {base[0]+local[0],base[1]+c*local[1]-s*local[2],base[2]+s*local[1]+c*local[2]};
}
bool obstructs(V eye,V target,V low,V high){
    const auto ray=sub(target,eye);float near=0,far=.96f;
    for(int axis=0;axis<3;++axis){
        if(std::abs(ray[axis])<1e-6f){if(eye[axis]<low[axis]||eye[axis]>high[axis])return false;continue;}
        float a=(low[axis]-eye[axis])/ray[axis],b=(high[axis]-eye[axis])/ray[axis];
        if(a>b)std::swap(a,b);near=std::max(near,a);far=std::min(far,b);if(near>far)return false;
    }
    return far>=0;
}
V screen_ray(const CameraProfile& profile,float x,float y,int width,int height){
    const auto right=unit(cross(profile.forward,{0,1,0})),up=cross(right,profile.forward);
    const float horizontal=(2*x/width-1)*(static_cast<float>(width)/height)/profile.focal;
    const float vertical=(1-2*y/height)/profile.focal;
    return {profile.forward[0]+right[0]*horizontal+up[0]*vertical,
            profile.forward[1]+right[1]*horizontal+up[1]*vertical,
            profile.forward[2]+right[2]*horizontal+up[2]*vertical};
}
}

bool Renderer::load_asset(const std::string& path,std::vector<Draw>& destination,ActorIdle* idle,ActorIdle* walk){
    Json asset=Json::parse(bytes(path));
    auto geometry=bytes(asset.at("geometry").at("path").get<std::string>());
    const bool player_motion=asset.contains("motion");
    const bool npc_motion=idle&&asset.contains("npc_idle");
    const bool animated=player_motion||npc_motion;
    if(player_motion){
        const auto& motion=asset.at("motion");
        auto packed=bytes(motion.at("path").get<std::string>());
        motion_vertex_count_=motion.at("vertex_count").get<std::size_t>();
        motion_components_per_vertex_=motion.value("components_per_vertex",std::size_t{3});
        if(motion_components_per_vertex_!=3&&motion_components_per_vertex_!=6)throw std::runtime_error("Invalid motion sample components");
        const auto stride=motion_vertex_count_*motion_components_per_vertex_*sizeof(float);
        if(!motion_vertex_count_||stride!=motion.at("sample_stride_bytes").get<std::size_t>()||packed.size()%sizeof(float))throw std::runtime_error("Invalid original player motion extent");
        motion_positions_.resize(packed.size()/sizeof(float));
        std::memcpy(motion_positions_.data(),packed.data(),packed.size());
        transition_seconds_=motion.at("transition_seconds").get<float>();
        if(!(transition_seconds_>0.f&&transition_seconds_<1.f))throw std::runtime_error("Invalid player motion blend interval");
        for(auto it=motion.at("clips").begin();it!=motion.at("clips").end();++it){
            const auto& row=it.value();MotionClip clip;
            clip.offset_floats=row.at("offset_bytes").get<std::size_t>()/sizeof(float);
            clip.sample_count=row.at("sample_count").get<int>();
            clip.loop_samples=row.at("loop_samples").get<int>();
            clip.samples_per_second=row.at("new_runtime_samples_per_second").get<float>();
            if(row.at("offset_bytes").get<std::size_t>()%sizeof(float)||clip.sample_count<2||clip.loop_samples!=clip.sample_count-1||!(clip.samples_per_second>0.f)||
               clip.offset_floats+static_cast<std::size_t>(clip.sample_count)*motion_vertex_count_*motion_components_per_vertex_>motion_positions_.size())throw std::runtime_error("Invalid original player clip bounds");
            motion_clips_[it.key()]=clip;
        }
        if(!motion_clips_.count("idle")||!motion_clips_.count("walk")||!motion_clips_.count("run"))throw std::runtime_error("Selected original gait clips missing");
    }
    auto actor_motion=[&](const char* key,ActorIdle* clip){
        const auto& motion=asset.at(key);const auto packed=bytes(motion.at("path").get<std::string>());
        clip->vertex_count=motion.at("vertex_count").get<std::size_t>();clip->sample_count=motion.at("sample_count").get<int>();clip->rate=motion.at("samples_per_second").get<float>();
        const auto stride=clip->vertex_count*6*sizeof(float);
        if(!clip->vertex_count||clip->sample_count<2||!(clip->rate>0.f)||stride!=motion.at("sample_stride_bytes").get<std::size_t>()||packed.size()!=stride*static_cast<std::size_t>(clip->sample_count))throw std::runtime_error("Invalid original NPC motion sample extent");
        clip->samples.resize(packed.size()/sizeof(float));std::memcpy(clip->samples.data(),packed.data(),packed.size());
    };
    if(npc_motion){actor_motion("npc_idle",idle);if(walk&&asset.contains("npc_walk")){actor_motion("npc_walk",walk);if(walk->vertex_count!=idle->vertex_count)throw std::runtime_error("NPC gait vertex mismatch");}}
    for(auto it=asset.at("textures").begin();it!=asset.at("textures").end();++it){
        const auto& t=it.value();auto filename=t.at("path").get<std::string>();
        if(textures_.count(filename))continue;
        auto pixels=bytes(filename);int width=t.at("width"),height=t.at("height");
        if(width<=0||height<=0||pixels.size()!=static_cast<std::size_t>(width)*height*4)throw std::runtime_error("Invalid texture: "+filename);
        GLuint texture=0;glGenTextures(1,&texture);glBindTexture(GL_TEXTURE_2D,texture);
        glPixelStorei(GL_UNPACK_ALIGNMENT,1);
        glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,width,height,0,GL_RGBA,GL_UNSIGNED_BYTE,pixels.data());
        int level=1;
        if(t.contains("mips"))for(const auto& mip:t.at("mips")){
            auto data=bytes(mip.at("path"));int mw=mip.at("width"),mh=mip.at("height");
            if(data.size()!=static_cast<std::size_t>(mw)*mh*4)throw std::runtime_error("Invalid texture mip");
            glTexImage2D(GL_TEXTURE_2D,level++,GL_RGBA8,mw,mh,0,GL_RGBA,GL_UNSIGNED_BYTE,data.data());
        }
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAX_LEVEL,level-1);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,level>1?GL_LINEAR_MIPMAP_LINEAR:GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
        textures_[filename]=texture;
    }
    std::size_t motion_offset=0;std::map<V,int> instances;
    for(const auto& source:asset.at("draws")){
        std::size_t vo=source.at("vertex_offset"),vc=source.at("vertex_count"),io=source.at("index_offset"),ic=source.at("index_count");
        const std::size_t stride=source.value("vertex_stride",9);
        if((stride!=9&&stride!=14)||!vc||!ic||vo+vc*stride*sizeof(float)>geometry.size()||io+ic*sizeof(std::uint32_t)>geometry.size())throw std::runtime_error("Invalid source draw range");
        Draw draw;draw.count=static_cast<GLsizei>(ic);draw.motion_vertex_offset=motion_offset;
        draw.interaction_id=source.value("interaction_id","");draw.source_tint=source.value("source_tint",false);draw.source_unlit=source.value("source_unlit",false);draw.pastry_door=source.value("pastry_door",false);
        if(source.contains("camera_cutaway_above"))draw.camera_cutaway_above=source.at("camera_cutaway_above").get<std::array<float,2>>();
        if(source.contains("camera_cutaway_z_below"))draw.camera_cutaway_z_below=source.at("camera_cutaway_z_below").get<std::array<float,2>>();
        draw.field_curve=source.value("field_curve",0);if(source.contains("origin"))draw.origin=source.at("origin").get<V>();
        if(source.value("model",std::string())=="school_door"&&draw.field_curve==1){const auto mesh=source.value("mesh",std::string());draw.school_door_leaf=mesh=="door_l"?0:mesh=="door_r"?1:-1;}
        draw.magic_door=source.value("model",std::string())=="shop_magic"&&source.value("mesh",std::string())=="door_05"&&draw.origin==V{61.5f,3.f,5.5f};
        if(source.value("model",std::string())=="shop_bank"&&source.value("mesh",std::string())=="door05")draw.bank_post_door=0;
        if(source.value("model",std::string())=="shop_post"&&source.value("mesh",std::string())=="door08_09")draw.bank_post_door=1;
        if(source.value("model",std::string())=="shopping_mall_out"){const auto mesh=source.value("mesh",std::string());draw.mall_door_leaf=mesh=="L_1"?0:mesh=="R_1"?1:-1;}
        draw.dorm_door=source.value("model",std::string())=="ryo00"&&source.value("mesh",std::string())=="door_11"&&draw.origin==V{76.5f,3.f,41.5f};
        draw.dorm_glow=source.value("model",std::string())=="ryo00"&&source.value("mesh",std::string())=="yami_oku_obj_00"&&source.value("material",std::string())=="mat_win"&&draw.origin==V{76.5f,3.f,41.5f};
        if(draw.field_curve==2){
            auto [it,added]=instances.emplace(draw.origin,static_cast<int>(field_instances_.size()));
            if(added){FieldInstance instance;instance.origin=draw.origin;field_instances_.push_back(instance);}
            draw.field_instance=it->second;
        }
        if(animated&&(npc_motion||motion_components_per_vertex_==6)&&stride!=14)throw std::runtime_error("Animated normals require a G4 vertex layout");
        draw.vertex_stride=stride;
        if(source.contains("opening_motion")){
            const auto& motion=source.at("opening_motion");auto raw=bytes(motion.at("path").get<std::string>());
            if(animated||motion.at("vertex_count")!=vc||motion.at("sample_count")!=301||
               motion.at("samples_per_second")!=60||raw.size()!=301*vc*3*sizeof(float))throw std::runtime_error("Invalid original room motion extent");
            draw.opening_positions.resize(raw.size()/sizeof(float));std::memcpy(draw.opening_positions.data(),raw.data(),raw.size());
        }
        if(animated||!draw.opening_positions.empty()){draw.vertices.resize(vc*stride);std::memcpy(draw.vertices.data(),geometry.data()+vo,vc*stride*sizeof(float));if(animated)motion_offset+=vc;}
        for(std::size_t i=0;i<vc;++i){
            float xyz[3];std::memcpy(xyz,geometry.data()+vo+i*stride*sizeof(float),sizeof(xyz));
            for(int axis=0;axis<3;++axis)draw.center[axis]+=xyz[axis]/static_cast<float>(vc);
            if(draw.field_instance>=0){auto& instance=field_instances_[draw.field_instance];
                for(int axis=0;axis<3;++axis){instance.low[axis]=std::min(instance.low[axis],xyz[axis]);instance.high[axis]=std::max(instance.high[axis],xyz[axis]);}}
        }
        for(std::size_t i=0;i<vc;++i){float xyz[3];std::memcpy(xyz,geometry.data()+vo+i*stride*sizeof(float),sizeof(xyz));draw.radius=std::max(draw.radius,std::hypot(xyz[0]-draw.center[0],xyz[2]-draw.center[2]));}
        draw.wrap_u=wrapping(source.value("wrap_u",2));draw.wrap_v=wrapping(source.value("wrap_v",2));
        draw.blend=source.value("blend",false);draw.cull=source.value("cull",std::string())=="BackFace";
        draw.coplanar_decal=source.value("coplanar_decal",false);
        draw.contact_shadow=source.value("contact_shadow",false);
        draw.sky_background=source.value("sky_background",false);
        const auto& alpha=source.at("alpha_test_raw");draw.alpha_cutoff=!alpha.empty()&&(alpha[0].get<int>()&1)?0.5f:0.f;
        auto texture_name=source.at("texture").get<std::string>();
        draw.texture=textures_.at(asset.at("textures").at(texture_name).at("path").get<std::string>());
        if(source.contains("opening_closed_face"))draw.opening_closed_face=textures_.at(asset.at("textures").at(source.at("opening_closed_face").get<std::string>()).at("path").get<std::string>());
        draw.layered=source.value("layered",false);
        if(draw.layered){if(stride!=14)throw std::runtime_error("Missing G4 UV and normals");draw.texture2=textures_.at(asset.at("textures").at(source.at("texture2").get<std::string>()).at("path").get<std::string>());}
        glGenVertexArrays(1,&draw.vao);glBindVertexArray(draw.vao);
        glGenBuffers(1,&draw.vertex_buffer);glBindBuffer(GL_ARRAY_BUFFER,draw.vertex_buffer);
        glBufferData(GL_ARRAY_BUFFER,static_cast<GLsizeiptr>(vc*stride*sizeof(float)),geometry.data()+vo,(animated||!draw.opening_positions.empty())?GL_DYNAMIC_DRAW:GL_STATIC_DRAW);
        glGenBuffers(1,&draw.index_buffer);glBindBuffer(GL_ELEMENT_ARRAY_BUFFER,draw.index_buffer);
        glBufferData(GL_ELEMENT_ARRAY_BUFFER,static_cast<GLsizeiptr>(ic*sizeof(std::uint32_t)),geometry.data()+io,GL_STATIC_DRAW);
        glVertexAttribPointer(0,3,GL_FLOAT,GL_FALSE,stride*sizeof(float),nullptr);glEnableVertexAttribArray(0);
        glVertexAttribPointer(1,2,GL_FLOAT,GL_FALSE,stride*sizeof(float),reinterpret_cast<void*>(3*sizeof(float)));glEnableVertexAttribArray(1);
        glVertexAttribPointer(2,4,GL_FLOAT,GL_FALSE,stride*sizeof(float),reinterpret_cast<void*>(5*sizeof(float)));glEnableVertexAttribArray(2);
        if(stride==14){glVertexAttribPointer(3,2,GL_FLOAT,GL_FALSE,stride*sizeof(float),reinterpret_cast<void*>(9*sizeof(float)));glEnableVertexAttribArray(3);glVertexAttribPointer(4,3,GL_FLOAT,GL_FALSE,stride*sizeof(float),reinterpret_cast<void*>(11*sizeof(float)));glEnableVertexAttribArray(4);}
        destination.push_back(draw);
    }
    if(animated&&motion_offset!=(npc_motion?idle->vertex_count:motion_vertex_count_))throw std::runtime_error("Original player motion/mesh vertex count differs");
    return !destination.empty();
}

std::vector<float> Renderer::sample_pose(const MotionClip& clip,float phase) const{
    const auto first=static_cast<int>(std::floor(phase));
    const auto next=first+1;
    const float weight=phase-first;
    const auto stride=motion_vertex_count_*motion_components_per_vertex_;
    std::vector<float> pose(stride);
    for(std::size_t i=0;i<stride;++i){
        const auto a=motion_positions_[clip.offset_floats+static_cast<std::size_t>(first)*stride+i];
        const auto b=motion_positions_[clip.offset_floats+static_cast<std::size_t>(next)*stride+i];
        pose[i]=a+(b-a)*weight;
    }
    return pose;
}

void Renderer::animate_player(const RenderCharacter& character,double time){
    if(motion_positions_.empty())return;
    const char* desired=character.gait>=2?"run":character.gait==1?"walk":"idle";
    auto& state=animations_[character.id];
    if(state.last_time<0){state.last_time=time;state.pose=sample_pose(motion_clips_.at("idle"),0.f);state.from_pose=state.pose;state.blend_time=transition_seconds_;}
    const float dt=std::clamp(static_cast<float>(time-state.last_time),0.f,.05f);
    state.last_time=time;
    if(state.clip!=desired){state.from_pose=state.pose;state.clip=desired;state.phase=0.f;state.blend_time=0.f;}
    const auto& clip=motion_clips_.at(state.clip);
    state.phase=std::fmod(state.phase+dt*clip.samples_per_second,static_cast<float>(clip.loop_samples));
    auto target=sample_pose(clip,state.phase);
    state.blend_time=std::min(transition_seconds_,state.blend_time+dt);
    if(state.blend_time<transition_seconds_){
        const float weight=state.blend_time/transition_seconds_;
        for(std::size_t i=0;i<target.size();++i)target[i]=state.from_pose[i]+(target[i]-state.from_pose[i])*weight;
    }
    state.pose=std::move(target);
    for(auto& draw:player_draws_){
        for(std::size_t vertex=0;vertex<draw.vertices.size()/draw.vertex_stride;++vertex){
            const auto source=(draw.motion_vertex_offset+vertex)*motion_components_per_vertex_;
            for(int axis=0;axis<3;++axis){
                draw.vertices[vertex*draw.vertex_stride+axis]=state.pose[source+axis];
                if(motion_components_per_vertex_==6)draw.vertices[vertex*draw.vertex_stride+11+axis]=state.pose[source+3+axis];
            }
        }
        glBindBuffer(GL_ARRAY_BUFFER,draw.vertex_buffer);
        glBufferSubData(GL_ARRAY_BUFFER,0,static_cast<GLsizeiptr>(draw.vertices.size()*sizeof(float)),draw.vertices.data());
    }
}

void Renderer::animate_actor(SceneActor& actor,double time){
    const auto& motion=actor.gait&&!actor.walk.samples.empty()?actor.walk:actor.idle;
    if(motion.samples.empty())return;
    const auto loop=static_cast<float>(motion.sample_count-1);
    float phase=std::fmod(static_cast<float>(time)*motion.rate+actor.position[0]*.29f+actor.position[2]*.17f,loop);
    if(phase<0.f)phase+=loop;
    const auto first=static_cast<std::size_t>(std::floor(phase));
    const float weight=phase-static_cast<float>(first);
    const auto stride=motion.vertex_count*6;
    for(auto& draw:actor.draws){
        for(std::size_t vertex=0;vertex<draw.vertices.size()/draw.vertex_stride;++vertex){
            const auto offset=(draw.motion_vertex_offset+vertex)*6;
            for(std::size_t axis=0;axis<3;++axis){
                for(std::size_t component=0;component<2;++component){
                    const auto at=offset+axis+3*component;
                    const auto value=motion.samples[first*stride+at]*(1.f-weight)+motion.samples[(first+1)*stride+at]*weight;
                    draw.vertices[vertex*draw.vertex_stride+(component?11:0)+axis]=value;
                }
            }
        }
        glBindBuffer(GL_ARRAY_BUFFER,draw.vertex_buffer);
        glBufferSubData(GL_ARRAY_BUFFER,0,static_cast<GLsizeiptr>(draw.vertices.size()*sizeof(float)),draw.vertices.data());
    }
}
bool Renderer::init(){
    try{
        const char* vs=R"(#version 300 es
precision highp float;precision highp int;
layout(location=0) in vec3 position;layout(location=1) in vec2 uv;layout(location=2) in vec4 color;layout(location=3) in vec2 uv2;layout(location=4) in vec3 normal;
uniform mat4 mvp;uniform mat4 model_matrix;uniform int field_mode;uniform float field_eye_z;uniform vec3 field_origin;
out vec2 texcoord;out vec2 secondary_uv;out vec3 surface_normal;out vec4 tint;out float source_height;out float logical_z;
vec3 curve(vec3 p){float r=83148.0/4096.0;float center=field_eye_z+10444.0/4096.0;float a=(center-p.z)*3.141592653589793/64.0;return vec3(p.x,(r+p.y)*cos(a)-r,center-(r+p.y)*sin(a));}
void main(){vec3 p=position;if(field_mode!=0)p=(model_matrix*vec4(p,1.0)).xyz;source_height=p.y;logical_z=p.z;
if(field_mode==1)p=curve(p);else if(field_mode==2){vec3 d=p-field_origin;float a=-32.0*3.141592653589793/180.0;p=curve(field_origin)+vec3(d.x,cos(a)*d.y-sin(a)*d.z,sin(a)*d.y+cos(a)*d.z);}
texcoord=uv;secondary_uv=uv2;surface_normal=mat3(model_matrix)*normal;tint=color;gl_Position=mvp*vec4(p,1.0);})";
        const char* fs=R"(#version 300 es
precision highp float;precision highp int;in vec2 texcoord;in vec2 secondary_uv;in vec3 surface_normal;in vec4 tint;in float source_height;in float logical_z;
uniform sampler2D source_texture;uniform sampler2D secondary_texture;uniform int layered;uniform float alpha_cutoff;uniform float floor_low;uniform float floor_high;uniform float fade;uniform float instance_opacity;uniform int character_draw;uniform int source_unlit;uniform int field_mode;uniform float field_eye_z;out vec4 result;
void main(){if(source_height<floor_low||source_height>floor_high)discard;if(field_mode!=0&&(logical_z<field_eye_z-36.0||logical_z>field_eye_z+12.0))discard;
vec4 texel=texture(source_texture,texcoord);if(layered!=0){vec4 skin=texture(secondary_texture,secondary_uv);texel=vec4(mix(skin.rgb,texel.rgb,texel.a),min(1.,skin.a+texel.a));float light=max(0.,dot(normalize(surface_normal),normalize(vec3(-.45,.8,.8))));if(source_unlit==0)texel.rgb*=.46+.62*light;}vec3 rgb=character_draw!=0?texel.rgb*tint.rgb:texel.rgb;result=vec4(rgb*(1.0-fade),texel.a*tint.a);if(result.a<alpha_cutoff)discard;result.a*=instance_opacity;if(field_mode!=0&&result.a<.002)discard;})";
        GLuint vertex=shader(GL_VERTEX_SHADER,vs),fragment=shader(GL_FRAGMENT_SHADER,fs);if(!vertex||!fragment)return false;
        program_=glCreateProgram();glAttachShader(program_,vertex);glAttachShader(program_,fragment);glLinkProgram(program_);glDeleteShader(vertex);glDeleteShader(fragment);
        GLint ok=0;glGetProgramiv(program_,GL_LINK_STATUS,&ok);if(!ok)return false;
        mvp_=glGetUniformLocation(program_,"mvp");texture_=glGetUniformLocation(program_,"source_texture");texture2_=glGetUniformLocation(program_,"secondary_texture");layered_uniform_=glGetUniformLocation(program_,"layered");alpha_cutoff_=glGetUniformLocation(program_,"alpha_cutoff");
        floor_low_=glGetUniformLocation(program_,"floor_low");floor_high_=glGetUniformLocation(program_,"floor_high");
        model_uniform_=glGetUniformLocation(program_,"model_matrix");field_mode_=glGetUniformLocation(program_,"field_mode");
        field_eye_z_=glGetUniformLocation(program_,"field_eye_z");field_origin_=glGetUniformLocation(program_,"field_origin");
        opacity_uniform_=glGetUniformLocation(program_,"instance_opacity");
        character_draw_=glGetUniformLocation(program_,"character_draw");source_unlit_=glGetUniformLocation(program_,"source_unlit");
        fade_uniform_=glGetUniformLocation(program_,"fade");
        glEnable(GL_DEPTH_TEST);glDepthFunc(GL_LESS);
        if(!field_surface_.load(Json::parse(bytes("assets/scenes/dorm_exterior/collision.json")).at("terrain")))return false;
        const auto door_source=Json::parse(bytes("assets/scenes/dorm_exterior/door_motion.json"));
        dorm_door_motion_=door_source.at("matrices").get<std::vector<M>>();
        if(dorm_door_motion_.size()!=101)throw std::runtime_error("Invalid native dorm door motion");
        const auto magic_source=Json::parse(bytes("assets/scenes/dorm_exterior/magic_door_motion.json"));
        magic_door_motion_=magic_source.at("matrices").get<std::vector<M>>();
        if(magic_door_motion_.size()!=149)throw std::runtime_error("Invalid native magic-shop door motion");
        const auto civic=Json::parse(bytes("assets/scenes/dorm_exterior/bank_post_door_motion.json"));
        for(int i=0;i<2;++i){bank_post_door_motion_[i]=civic.at("doors").at(i).at("matrices").get<std::vector<M>>();if(bank_post_door_motion_[i].size()!=101)throw std::runtime_error("Invalid native civic door motion");}
        if(std::ifstream("assets/scenes/dorm_exterior/mall_door_motion.json")){
            const auto mall=Json::parse(bytes("assets/scenes/dorm_exterior/mall_door_motion.json"));
            for(int i=0;i<2;++i){mall_door_motion_[i]=mall.at("leaves").at(i==0?"L_1":"R_1").at("matrices").get<std::vector<M>>();if(mall_door_motion_[i].size()!=211)throw std::runtime_error("Invalid native mall door motion");}
        }
        if(std::ifstream("assets/scenes/shopping_mall/pastry_door_motion.json")){
            const auto source=Json::parse(bytes("assets/scenes/shopping_mall/pastry_door_motion.json"));pastry_door_motion_=source.at("samples").get<std::vector<M>>();if(pastry_door_motion_.size()!=62)throw std::runtime_error("Invalid native pastry door motion");
        }
        const auto school_source=Json::parse(bytes("assets/scenes/dorm_exterior/school_door_motion.json"));
        for(int leaf=0;leaf<2;++leaf){school_door_motion_[leaf]=school_source.at("leaves").at(leaf==0?"door_l":"door_r").at("matrices").get<std::vector<M>>();if(school_door_motion_[leaf].size()!=101)throw std::runtime_error("Invalid native school door motion");}
        for(const auto* path:{"assets/world/school_scenes.json","assets/world/town_scenes.json"}){
            const auto catalogue=Json::parse(bytes(path));
            for(const auto& row:catalogue.at("scenes")){
                const int id=row.at("id");indoor_bounds_[id]=row.value("camera_bounds",row.at("bounds")).get<std::array<float,4>>();
                if(row.contains("camera_regions"))indoor_camera_regions_[id]=row.at("camera_regions").get<std::vector<std::array<float,4>>>();
                indoor_assets_[id]=row.at("asset").get<std::string>();
            }
        }
        for(const auto* path:{"assets/world/npcs.json","assets/world/residents.json"}){
            const auto actors=Json::parse(bytes(path));const bool resident=std::string(path).ends_with("residents.json");
            for(const auto& source:actors.at("actors")){
                SceneActor actor;actor.id=source.at("id");actor.scene=source.at("scene");actor.position=actor.target=source.at("position").get<V>();actor.heading=actor.target_heading=source.value("heading",0.f);actor.resident=resident;actor.active=!resident;
                actor.model=source.at("model").get<std::string>();
                scene_actors_.push_back(std::move(actor));
            }
        }
        return load_asset("assets/characters/player/player.json",player_draws_)&&
               load_asset("assets/characters/shadow/shadow.json",shadow_draws_)&&load_scene(14);
    }catch(const std::exception& e){std::cerr<<"Original-world renderer: "<<e.what()<<'\n';return false;}
}

// Load verified decoded scene bytes only when that scene becomes reachable.
// Geometry, textures and actor clips must exist before play resumes.
bool Renderer::load_scene(int scene){
    if(scene_loaded(scene))return true;
    try{
        if(scene==14){if(!load_asset("assets/scenes/gateway_hall/scene.json",world_draws_))return false;}
        else if(scene==22||scene==24){if(room_draws_.empty()&&!load_asset("assets/scenes/pc_room_00/scene.json",room_draws_))return false;}
        else if(scene==20){if(!load_asset("assets/scenes/ryo_garden/scene.json",garden_draws_))return false;}
        else if(scene==exterior_scene){
            if(!load_asset("assets/scenes/dorm_exterior/scene.json",field_draws_)||
               !load_asset("assets/scenes/dorm_exterior/sky/sky.json",sky_draws_))return false;
        }else{
            auto it=indoor_assets_.find(scene);
            if(it==indoor_assets_.end()||!load_asset(it->second,indoor_draws_[scene]))return false;
        }
        for(auto& actor:scene_actors_)if(actor.scene==scene&&actor.draws.empty())
            if(!load_asset(actor.model,actor.draws,&actor.idle,actor.resident?&actor.walk:nullptr))return false;
        loaded_scenes_.insert(scene);return true;
    }catch(const std::exception& e){std::cerr<<"Scene load: "<<e.what()<<'\n';return false;}
}

bool Renderer::set_singing_audience(bool enabled){
    constexpr auto id="singing-source-resident";
    for(auto& actor:scene_actors_)if(actor.id==id){actor.active=enabled;return true;}
    if(!enabled)return true;
    try{
        const auto source=Json::parse(bytes("assets/singing/source.json")).at("audience");
        SceneActor actor;actor.id=id;actor.scene=8;actor.model=source.at("path");
        actor.position=actor.target=source.at("position").get<V>();actor.heading=actor.target_heading=source.at("heading");
        if(!load_asset(actor.model,actor.draws,&actor.idle,nullptr))return false;
        scene_actors_.push_back(std::move(actor));return true;
    }catch(const std::exception& e){std::cerr<<"Singing source resident: "<<e.what()<<'\n';return false;}
}

void Renderer::set_residents(const Json& poses){
    for(auto& actor:scene_actors_)if(actor.resident){
        const auto it=std::find_if(poses.begin(),poses.end(),[&](const Json& row){return row.at("id")==actor.id;});
        const bool was=actor.active;actor.active=it!=poses.end();if(!actor.active)continue;
        actor.target={it->at("x"),it->at("y"),it->at("z")};actor.target_heading=it->at("heading");actor.gait=it->at("gait");
        if(!was){actor.position=actor.target;actor.heading=actor.target_heading;}
    }
}

bool Renderer::load_opening(){
    if(!opening_camera_.empty())return true;
    try{
        const auto table=Json::parse(bytes("assets/scenes/opening_room/camera.json"));
        auto camera=table.at("mvp_matrices").get<std::vector<M>>();
        if(camera.size()!=301||table.at("sample_count")!=301||table.at("samples_per_second")!=60||table.at("aspect")!=Json::array({5,3}))return false;
        for(const auto& sample:camera)for(float v:sample)if(!std::isfinite(v))return false;
        const auto source=Json::parse(bytes("assets/scenes/opening_room/sol.json"));
        auto blink=source.at("opening_blink_frames").get<std::vector<std::array<int,2>>>();
        int end=0;for(const auto& span:blink){if(span[0]<end||span[1]<=span[0])return false;end=span[1];}
        SceneActor sol;sol.id="opening.sol";sol.scene=opening_scene_;
        std::vector<Draw> room;
        if(!load_asset("assets/scenes/opening_room/room.json",room)||
           !load_asset("assets/scenes/opening_room/sol.json",sol.draws,&sol.idle))return false;
        if(sol.idle.sample_count!=61||sol.idle.rate!=60||sol.idle.vertex_count!=946)return false;
        indoor_draws_[opening_scene_]=std::move(room);scene_actors_.push_back(std::move(sol));
        opening_camera_=std::move(camera);opening_blinks_=std::move(blink);return true;
    }catch(const std::exception& e){std::cerr<<"Original opening assets: "<<e.what()<<'\n';return false;}
}
void Renderer::draw_opening(int width,int height,float elapsed){
    if(opening_camera_.empty()||!std::isfinite(elapsed))return;
    opening_elapsed_=std::max(0.f,elapsed);transition_view(false,{},{0,0,-1},0);
    const auto sample=static_cast<std::size_t>(std::fmod(opening_elapsed_*60.f,300.f));
    for(auto& d:indoor_draws_.at(opening_scene_))if(!d.opening_positions.empty()){
        const auto count=d.vertices.size()/d.vertex_stride;
        for(std::size_t i=0;i<count;++i)for(std::size_t k=0;k<3;++k)
            d.vertices[i*d.vertex_stride+k]=d.opening_positions[(sample*count+i)*3+k];
        glBindBuffer(GL_ARRAY_BUFFER,d.vertex_buffer);
        glBufferSubData(GL_ARRAY_BUFFER,0,static_cast<GLsizeiptr>(d.vertices.size()*sizeof(float)),d.vertices.data());
    }
    draw(width,height,opening_scene_,9.f,2.f,9.f,{},opening_elapsed_);
}
void Renderer::transition_view(bool enabled,V eye,V forward,float fade){
    camera_override_=enabled;override_eye_=eye;override_forward_=unit(forward);fade_=std::clamp(fade,0.f,1.f);
}
std::optional<V> Renderer::interior_camera_target(int scene,float x,float y,float z,float aspect) const {
    const auto it=indoor_bounds_.find(scene);if(it==indoor_bounds_.end())return {};
    if(scene==1001)return V{x,y,z};
    auto b=it->second;
    if(auto regions=indoor_camera_regions_.find(scene);regions!=indoor_camera_regions_.end())
        for(const auto& region:regions->second)if(x>=region[0]-.2f&&x<=region[1]+.2f&&z>=region[2]-.2f&&z<=region[3]+.2f){b=region;break;}
    const float span=std::min((b[1]-b[0])/2,4.8f*aspect/(16.f/9.f));
    const float front=std::min(3.3f,(b[3]-b[2])/3),back=std::min(2.f,(b[3]-b[2])/3);
    V target{std::clamp(x,b[0]+span,b[1]-span),y,std::clamp(z,b[2]+back,b[3]-front)};
    if(scene==6||scene==42){
        const float blend=scene==6?std::clamp(y-6.5f,0.f,1.f):std::clamp(y/.6f,0.f,1.f);
        target[0]+=(x-target[0])*blend;target[2]+=(z-target[2])*blend;
    }
    return target;
}

float Renderer::pointer_box(int scene,float sx,float sy,float cx,float cy,float cz,V low,V high,int width,int height,V origin,bool surface_curve) const{
    if(width<=0||height<=0)return -1;
    const auto profile=camera_override_?CameraProfile{override_eye_,override_forward_,1/std::tan(pi/12)}:camera_profile(scene,cx,cy,cz,indoor_draws_.count(scene)!=0);
    if(scene==exterior_scene){
        V lo{1e9f,1e9f,1e9f},hi{-1e9f,-1e9f,-1e9f};
        for(int i=0;i<8;++i){const V point{i&1?high[0]:low[0],i&2?high[1]:low[1],i&4?high[2]:low[2]};const auto p=surface_curve?curve_point(point,profile.eye[2]):curve_object(point,origin,profile.eye[2]);
            for(int a=0;a<3;++a){lo[a]=std::min(lo[a],p[a]);hi[a]=std::max(hi[a],p[a]);}}
        low=lo;high=hi;
    }
    const auto ray=screen_ray(profile,sx,sy,width,height);
    float near=0,far=140;
    for(int axis=0;axis<3;++axis){
        if(std::abs(ray[axis])<1e-6f){if(profile.eye[axis]<low[axis]||profile.eye[axis]>high[axis])return -1;continue;}
        float a=(low[axis]-profile.eye[axis])/ray[axis],b=(high[axis]-profile.eye[axis])/ray[axis];
        if(a>b)std::swap(a,b);near=std::max(near,a);far=std::min(far,b);if(near>far)return -1;
    }
    return near;
}

std::array<float,2> Renderer::pointer_ground(int scene,float screen_x,float screen_y,float cx,float cy,
                                             float cz,float ground_y,int width,int height) const{
    if(width<=0||height<=0)return {cx,cz};
    // Cast through the same fixed source-camera view used by draw(). The pointer
    // is an input target on the actor's floor, not a client-side position update.
    const auto profile=camera_override_?CameraProfile{override_eye_,override_forward_,1/std::tan(pi/12)}:camera_profile(scene,cx,cy,cz,indoor_draws_.count(scene)!=0);
    V eye=profile.eye;
    const auto ray=screen_ray(profile,screen_x,screen_y,width,height);
    if(scene==exterior_scene){
        constexpr float radius=83148.f/4096,offset=0x28cc/4096.f;
        float y=ground_y,x=cx,z=cz;
        for(int i=0;i<5;++i){
            const float oy=eye[1]+radius,oz=-offset,r=radius+y;
            const float a=ray[1]*ray[1]+ray[2]*ray[2],b=2*(oy*ray[1]+oz*ray[2]),c=oy*oy+oz*oz-r*r;
            const float d=b*b-4*a*c;if(a<1e-6f)return {cx,cz};
            float t=d>=0?(-b-std::sqrt(d))/(2*a):-b/(2*a);if(t<=0)return {cx,cz};
            const float py=eye[1]+ray[1]*t,pz=eye[2]+ray[2]*t;
            const float angle=std::atan2(eye[2]+offset-pz,py+radius);
            x=std::clamp(eye[0]+ray[0]*t,field_surface_.bounds[0],field_surface_.bounds[1]);
            z=std::clamp(eye[2]+offset-angle*64/pi,field_surface_.bounds[2],field_surface_.bounds[3]);
            y=field_surface_.height(x,z);
        }return {x,z};
    }
    if(ray[1]>=-.001f)return {cx,cz};
    const float distance=(ground_y-eye[1])/ray[1];
    if(distance<=0)return {cx,cz};
    return {eye[0]+ray[0]*distance,eye[2]+ray[2]*distance};
}

void Renderer::draw(int width,int height,int scene,float cx,float cy,float cz,const std::vector<RenderCharacter>& characters,float time,const std::string& self){
    if(width<=0||height<=0)return;
    const bool opening=scene==opening_scene_;
    if(opening){
        const int view_w=std::min(width,height*5/3),view_h=std::min(height,width*3/5);
        glViewport((width-view_w)/2,(height-view_h)/2,view_w,view_h);
        glClearColor(0,0,0,1);
    }else glViewport(0,0,width,height);
    if(opening){}else if(scene==1002)glClearColor(0,0,0,1);else if(scene==1001)glClearColor(.20f*(1-fade_),.32f*(1-fade_),.49f*(1-fade_),1);else if(scene==exterior_scene)glClearColor(.025f*(1-fade_),.035f*(1-fade_),.12f*(1-fade_),1);else glClearColor(.16f*(1-fade_),.155f*(1-fade_),.17f*(1-fade_),1);
    glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
    // Source eye/forward from the selected G3 field follow capture at actor (15,0,8).
    const auto profile=camera_override_?CameraProfile{override_eye_,override_forward_,1/std::tan(pi/12)}:camera_profile(scene,cx,cy,cz,indoor_draws_.count(scene)!=0);
    V eye=profile.eye;
    V target{eye[0]+profile.forward[0],eye[1]+profile.forward[1],eye[2]+profile.forward[2]};
    const float aspect=static_cast<float>(width)/height,near=scene==exterior_scene?1.f:.05f,far=140.f,f=profile.focal;
    M projection{f/aspect,0,0,0,0,f,0,0,0,0,(far+near)/(near-far),-1,0,0,2*far*near/(near-far),0};
    const auto camera=opening?opening_camera_.at(static_cast<std::size_t>(std::clamp(opening_elapsed_*60.f,0.f,300.f))):multiply(projection,view(eye,target));
    const RenderCharacter* focus=nullptr;for(const auto& c:characters)if(c.id==self&&c.scene==scene){focus=&c;break;}
    if(scene==exterior_scene&&focus){
        const V origin{focus->x,focus->y,focus->z};
        const std::array<V,5> targets{{curve_object({focus->x,focus->y+.3f,focus->z},origin,eye[2]),
            curve_object({focus->x,focus->y+1.3f,focus->z},origin,eye[2]),curve_object({focus->x,focus->y+2.5f,focus->z},origin,eye[2]),
            curve_object({focus->x-.65f,focus->y+1.3f,focus->z},origin,eye[2]),curve_object({focus->x+.65f,focus->y+1.3f,focus->z},origin,eye[2])}};
        const float mix=1-std::exp(-std::clamp(time-field_time_,0.f,.1f)/.08f);
        for(auto& instance:field_instances_){
            bool blocked=false;
            // Only foreground instances can obscure the actor. Keep background
            // buildings and side lamps intact instead of removing a whole row.
            if(instance.origin[2]>focus->z+.25f){
                V lo{1e9f,1e9f,1e9f},hi{-1e9f,-1e9f,-1e9f};
                for(int i=0;i<8;++i){const auto p=curve_object({i&1?instance.high[0]:instance.low[0],i&2?instance.high[1]:instance.low[1],i&4?instance.high[2]:instance.low[2]},instance.origin,eye[2]);
                    for(int a=0;a<3;++a){lo[a]=std::min(lo[a],p[a]);hi[a]=std::max(hi[a],p[a]);}}
                for(const auto& point:targets)blocked=blocked||obstructs(eye,point,lo,hi);
            }
            const float desired=blocked?0.f:1.f;
            instance.opacity=last_scene_!=scene?desired:instance.opacity+(desired-instance.opacity)*mix;
        }
        field_time_=time;
    }
    last_scene_=scene;
    glUseProgram(program_);glUniform1i(texture_,0);glUniform1i(texture2_,1);glUniform1f(fade_uniform_,fade_);glActiveTexture(GL_TEXTURE0);
    auto submit=[&](const Draw& draw,const M& transform,bool environment){
        if(environment&&!draw.interaction_id.empty()&&removed_objects_.count(draw.interaction_id))return;
        const int curve=scene==exterior_scene&&!draw.sky_background?(environment?draw.field_curve:draw.contact_shadow?1:2):0;
        float opacity=curve&&environment&&draw.field_instance>=0?field_instances_[draw.field_instance].opacity:1.f;
        if(environment&&focus){
            const auto& cutaway=draw.camera_cutaway_above;
            opacity*=std::clamp((cutaway[1]-focus->y)/std::max(.01f,cutaway[1]-cutaway[0]),0.f,1.f);
            const auto& front=draw.camera_cutaway_z_below;
            opacity*=std::clamp((focus->z-front[0])/std::max(.01f,front[1]-front[0]),0.f,1.f);
        }
        // The native illuminated backing is inside the door, not a piece of its closed surface.
        if(draw.dorm_glow&&(dorm_door_frame_<.5f||dorm_door_frame_>=49.5f))return;
        if(opacity<.002f)return;
        if(environment&&scene==exterior_scene&&(std::abs(draw.center[0]-cx)>std::max(12.f,aspect*8)+draw.radius||draw.center[2]<eye[2]-38-draw.radius||draw.center[2]>eye[2]+12+draw.radius))return;
        glUniform1i(field_mode_,curve);glUniform1f(field_eye_z_,eye[2]);
        glUniform1f(opacity_uniform_,opacity);
        const V origin=environment?draw.origin:V{transform[12],transform[13],transform[14]};glUniform3fv(field_origin_,1,origin.data());
        auto model_transform=transform;
        if(draw.dorm_door&&curve==2){const float sample=std::clamp(dorm_door_frame_*2.f,0.f,100.f);const auto first=static_cast<std::size_t>(sample),next=std::min(first+1,dorm_door_motion_.size()-1);const float t=sample-first;for(int i=0;i<16;++i)model_transform[i]=dorm_door_motion_[first][i]+(dorm_door_motion_[next][i]-dorm_door_motion_[first][i])*t;}
        if(draw.magic_door&&curve==2){const float sample=std::clamp(magic_door_frame_*2.f,0.f,148.f);const auto first=static_cast<std::size_t>(sample),next=std::min(first+1,magic_door_motion_.size()-1);const float t=sample-first;for(int i=0;i<16;++i)model_transform[i]=magic_door_motion_[first][i]+(magic_door_motion_[next][i]-magic_door_motion_[first][i])*t;}
        if(draw.bank_post_door>=0&&draw.bank_post_door==bank_post_door_id_&&curve==2){const auto& samples=bank_post_door_motion_[draw.bank_post_door];const float sample=std::clamp(bank_post_door_frame_*2.f,0.f,100.f);const auto first=static_cast<std::size_t>(sample),next=std::min(first+1,samples.size()-1);const float t=sample-first;for(int i=0;i<16;++i)model_transform[i]=samples[first][i]+(samples[next][i]-samples[first][i])*t;}
        if(draw.mall_door_leaf>=0&&curve==2&&!mall_door_motion_[draw.mall_door_leaf].empty()){
            const auto& motion=mall_door_motion_[draw.mall_door_leaf];const float sample=std::clamp(mall_door_frame_*2.f,0.f,210.f);const auto first=static_cast<std::size_t>(sample),next=std::min(first+1,motion.size()-1);const float t=sample-first;for(int i=0;i<16;++i)model_transform[i]=motion[first][i]+(motion[next][i]-motion[first][i])*t;
        }
        if(draw.pastry_door&&scene==1001&&!pastry_door_motion_.empty()){
            const float sample=std::clamp(pastry_door_frame_,0.f,61.f);const auto first=static_cast<std::size_t>(sample),next=std::min(first+1,pastry_door_motion_.size()-1);const float t=sample-first;for(int i=0;i<16;++i)model_transform[i]=pastry_door_motion_[first][i]+(pastry_door_motion_[next][i]-pastry_door_motion_[first][i])*t;
        }
        if(draw.school_door_leaf>=0&&curve==1){const auto& motion=school_door_motion_.at(draw.school_door_leaf);const float sample=std::clamp(school_door_frame_*2.f,0.f,100.f);const auto first=static_cast<std::size_t>(sample),next=std::min(first+1,motion.size()-1);const float t=sample-first;for(int i=0;i<16;++i)model_transform[i]=motion[first][i]+(motion[next][i]-motion[first][i])*t;}
        glUniformMatrix4fv(model_uniform_,1,GL_FALSE,model_transform.data());
        if(draw.blend||opacity<.999f){glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);glDepthMask(GL_FALSE);}else{glDisable(GL_BLEND);glDepthMask(GL_TRUE);}
        // Keep the source-colored backing behind the actor without carving the actor at its flat plane.
        if(draw.dorm_glow||draw.sky_background)glDepthMask(GL_FALSE);
        if(draw.cull){glEnable(GL_CULL_FACE);glCullFace(GL_BACK);}else glDisable(GL_CULL_FACE);
        glUniform1i(layered_uniform_,draw.layered?1:0);glUniform1i(source_unlit_,draw.source_unlit?1:0);
        if(draw.layered){glActiveTexture(GL_TEXTURE1);glBindTexture(GL_TEXTURE_2D,draw.texture2);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,draw.wrap_u);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,draw.wrap_v);}
        const auto blink_frame=static_cast<int>(opening_elapsed_*60.f);
        const bool blink=opening&&draw.opening_closed_face&&std::any_of(opening_blinks_.begin(),opening_blinks_.end(),[blink_frame](const auto& s){return blink_frame>=s[0]&&blink_frame<s[1];});
        glActiveTexture(GL_TEXTURE0);glBindTexture(GL_TEXTURE_2D,blink?draw.opening_closed_face:draw.texture);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,draw.wrap_u);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,draw.wrap_v);
        float low=-100.f,high=100.f;
        if(environment&&scene==14&&cy<1.f)high=5.5f;
        if(environment&&scene==14&&cy>5.f)low=5.5f;
        glUniform1f(floor_low_,low);glUniform1f(floor_high_,high);
        glUniform1i(character_draw_,environment&&!draw.source_tint?0:1);
        glUniform1f(alpha_cutoff_,draw.alpha_cutoff);auto mvp=curve?camera:multiply(camera,model_transform);glUniformMatrix4fv(mvp_,1,GL_FALSE,mvp.data());
        if(draw.coplanar_decal){glEnable(GL_POLYGON_OFFSET_FILL);glPolygonOffset(-1.f,-1.f);}
        glBindVertexArray(draw.vao);glDrawElements(GL_TRIANGLES,draw.count,GL_UNSIGNED_INT,nullptr);
        if(draw.coplanar_decal)glDisable(GL_POLYGON_OFFSET_FILL);
    };
    // Original hemisphere at the camera, beyond the curved town. No depth writes.
    // Its sky mask is colored from the selected source environment profile.
    if(scene==exterior_scene){
        M sky=placement(eye[0],eye[1],eye[2],0.f);sky[0]=sky[5]=sky[10]=80.f;
        glDisable(GL_DEPTH_TEST);
        for(const auto& draw:sky_draws_)submit(draw,sky,false);
        glDepthMask(GL_TRUE);glEnable(GL_DEPTH_TEST);
    }
    const M identity=placement(0,0,0,0);
    const auto& scene_draws=indoor_draws_.count(scene)?indoor_draws_.at(scene):(scene==22||scene==24)?room_draws_:scene==20?garden_draws_:scene==exterior_scene?field_draws_:world_draws_;
    auto translucent_draw=[&](const Draw& draw){return draw.blend||(focus&&focus->z<draw.camera_cutaway_z_below[1])||(scene==exterior_scene&&draw.field_instance>=0&&field_instances_[draw.field_instance].opacity<.999f);};
    for(const auto& draw:scene_draws)if(!translucent_draw(draw))submit(draw,identity,true);
    std::vector<const Draw*> translucent;
    for(const auto& draw:scene_draws)if(translucent_draw(draw))translucent.push_back(&draw);
    if(!opening)std::sort(translucent.begin(),translucent.end(),[eye](const Draw* a,const Draw* b){
        auto distance=[eye](const Draw* draw){V delta{draw->center[0]-eye[0],draw->center[1]-eye[1],draw->center[2]-eye[2]};return dot(delta,delta);};
        return distance(a)>distance(b);
    });
    if(scene!=exterior_scene)for(const auto* draw:translucent)submit(*draw,identity,true);
    const float resident_mix=last_resident_time_<0.f?1.f:std::clamp((time-last_resident_time_)*16.f,0.f,1.f);last_resident_time_=time;
    for(auto& actor:scene_actors_)if(actor.resident&&actor.active){for(int i=0;i<3;++i)actor.position[i]+=(actor.target[i]-actor.position[i])*resident_mix;const float angle=std::atan2(std::sin(actor.target_heading-actor.heading),std::cos(actor.target_heading-actor.heading));actor.heading+=angle*resident_mix;}
    // Render the original common ground decal before character bodies. Outdoors
    // it follows the curved floor, never the rigid standing-object transform.
    auto shadow_at=[&](V p){
        if(scene==exterior_scene){
            const float h=field_surface_.height(p[0],p[2]);if(std::abs(h-p[1])>.25f)return;p[1]=h;
            // Native shopping overlays are up to y=3.04146 while collision is
            // y=3. The source 1x1 shadow chord must clear the sampled surface.
            // Preserve original shadow artwork/shape; only lift its draw over
            // the five curved paving blocks, never change actor or collision.
            if(std::abs(h-3.f)<.03f&&p[0]>=51.5f&&p[0]<=84.5f&&p[2]>=-4.5f&&p[2]<=28.5f)p[1]+=0.05f;
        }
        const M transform=placement(p[0],p[1],p[2],0.f);
        for(const auto& draw:shadow_draws_)submit(draw,transform,false);
    };
    for(const auto& actor:scene_actors_)if(!opening&&actor.active&&actor.scene==scene&&(scene!=14||std::abs(cy-actor.position[1])<3.f))shadow_at(actor.position);
    for(const auto& character:characters)if(character.scene==scene)shadow_at({character.x,character.y,character.z});
    for(auto& actor:scene_actors_){
        if(!actor.active||actor.scene!=scene||(scene==14&&std::abs(cy-actor.position[1])>=3.f))continue;
        animate_actor(actor,time);
        const auto transform=placement(actor.position[0],actor.position[1],actor.position[2],actor.heading);
        for(const auto& draw:actor.draws)if(!draw.blend)submit(draw,transform,false);
        for(const auto& draw:actor.draws)if(draw.blend)submit(draw,transform,false);
    }
    std::unordered_set<std::string> visible;
    for(const auto& character:characters){
        if(character.scene!=scene)continue;
        visible.insert(character.id);
        animate_player(character,time);
        auto transform=placement(character.x,character.y,character.z,character.heading);
        for(const auto& draw:player_draws_)if(!draw.blend)submit(draw,transform,false);
        for(const auto& draw:player_draws_)if(draw.blend)submit(draw,transform,false);
    }
    for(auto it=animations_.begin();it!=animations_.end();){if(!visible.count(it->first))it=animations_.erase(it);else ++it;}
    if(scene==exterior_scene)for(const auto* draw:translucent)submit(*draw,identity,true);
    glDepthMask(GL_TRUE);glDisable(GL_BLEND);
}
}
