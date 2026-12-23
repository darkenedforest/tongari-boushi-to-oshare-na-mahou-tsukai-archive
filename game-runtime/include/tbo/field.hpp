#pragma once
#include "protocol.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <vector>

namespace tbo {
inline constexpr int exterior_scene=1000;
struct FieldSurface {
    struct Region {std::array<float,4> rect{};int kind{};};
    struct Tile {float elevation{};std::vector<Region> regions;};
    int width{},depth{};float tile_size{4};
    std::array<float,4> bounds{4,84,4,100};
    std::vector<Tile> tiles;
    using HeightTriangle=std::array<std::array<float,3>,3>;
    std::vector<HeightTriangle> height_triangles;
    bool load(const Json& data){
        width=data.at("width");depth=data.at("height");tile_size=data.at("tile_size");bounds=data.at("bounds").get<std::array<float,4>>();
        if(width<=0||depth<=0||tile_size<=0||data.at("cells").size()!=static_cast<std::size_t>(width)*depth)return false;
        tiles.clear();for(const auto& row:data.at("cells")){
            Tile t;t.elevation=row.at("height");
            for(const auto& r:row.at("attributes"))t.regions.push_back({r.at("rect").get<std::array<float,4>>(),r.at("kind")});
            tiles.push_back(std::move(t));
        }
        height_triangles.clear();
        const auto patches=data.value("height_triangles",Json::array());
        for(const auto& row:patches){
            auto t=row.get<HeightTriangle>();
            for(const auto& p:t)for(float v:p)if(!std::isfinite(v))return false;
            const float area=(t[1][2]-t[2][2])*(t[0][0]-t[2][0])+(t[2][0]-t[1][0])*(t[0][2]-t[2][2]);
            if(std::abs(area)<.000001f)return false;
            height_triangles.push_back(t);
        }
        return true;
    }
    float height(float x,float z) const {
        const int tx=static_cast<int>(std::floor(x/tile_size)),tz=static_cast<int>(std::floor(z/tile_size));
        if(tx<0||tz<0||tx>=width||tz>=depth)return 0;
        const auto& t=tiles[tx+tz*width];const float lx=x-(tx*tile_size+tile_size/2),lz=z-(tz*tile_size+tile_size);
        float base=t.elevation;
        for(const auto& r:t.regions)if(r.kind==20&&lx>=r.rect[0]&&lx<r.rect[2]&&lz>=r.rect[1]&&lz<r.rect[3]){
            base=std::clamp(3*(r.rect[3]-lz)/(r.rect[3]-r.rect[1]),0.f,3.f);break;
        }
        float result=base;
        // Explicit G4 surface adaptations retain the G3 terrain and stair data.
        // Only nearby raised surfaces are admitted, never roofs or other levels.
        for(const auto& tri:height_triangles){
            const auto& a=tri[0];const auto& b=tri[1];const auto& c=tri[2];
            const float den=(b[2]-c[2])*(a[0]-c[0])+(c[0]-b[0])*(a[2]-c[2]);
            const float u=((b[2]-c[2])*(x-c[0])+(c[0]-b[0])*(z-c[2]))/den;
            const float v=((c[2]-a[2])*(x-c[0])+(a[0]-c[0])*(z-c[2]))/den;
            if(u<-.00001f||v<-.00001f||u+v>1.00001f)continue;
            const float y=u*a[1]+v*b[1]+(1-u-v)*c[1];
            if(y>=base&&y<=base+.75f)result=std::max(result,y);
        }
        return result;
    }
    bool near_stairs(float x,float z,float margin=.7f) const {
        const int cx=static_cast<int>(std::floor(x/tile_size)),cz=static_cast<int>(std::floor(z/tile_size));
        for(int tz=std::max(0,cz-1);tz<=std::min(depth-1,cz+1);++tz)for(int tx=std::max(0,cx-1);tx<=std::min(width-1,cx+1);++tx)
            for(const auto& r:tiles[tx+tz*width].regions)if(r.kind==20){
                const float lx=x-(tx*tile_size+tile_size/2),lz=z-(tz*tile_size+tile_size);
                if(lx>=r.rect[0]-margin&&lx<=r.rect[2]+margin&&lz>=r.rect[1]-margin&&lz<=r.rect[3]+margin)return true;
            }
        return false;
    }
};
}
