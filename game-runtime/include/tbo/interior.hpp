#pragma once
#include "protocol.hpp"
#include <array>
#include <algorithm>
#include <optional>
#include <vector>

namespace tbo {
struct InteriorSurface {
    using Point=std::array<float,3>;
    using Triangle=std::array<Point,3>;
    std::array<float,4> bounds{};
    std::vector<Triangle> floors;
    bool load(const Json& data){
        bounds=data.at("bounds").get<std::array<float,4>>();
        floors=data.at("floor_triangles").get<std::vector<Triangle>>();
        return !floors.empty()&&bounds[0]<bounds[1]&&bounds[2]<bounds[3];
    }
    std::optional<float> height(float x,float z,float previous) const {
        std::optional<float> best;
        for(const auto& t:floors){const auto& a=t[0];const auto& b=t[1];const auto& c=t[2];
            const float d=(b[2]-c[2])*(a[0]-c[0])+(c[0]-b[0])*(a[2]-c[2]);
            if(std::abs(d)<1e-7f)continue;
            const float u=((b[2]-c[2])*(x-c[0])+(c[0]-b[0])*(z-c[2]))/d;
            const float v=((c[2]-a[2])*(x-c[0])+(a[0]-c[0])*(z-c[2]))/d;
            if(u<-.0001f||v<-.0001f||u+v>1.0001f)continue;
            const float y=u*a[1]+v*b[1]+(1-u-v)*c[1];
            if(y>previous+.5f||y<previous-.65f)continue;
            if(!best||y>*best)best=y;
        }return best;
    }
    bool near_step(float x,float z,float y) const {
        for(const auto& t:floors){
            const float h=(t[0][1]+t[1][1]+t[2][1])/3;
            if(std::abs(h-y)<.05f||std::abs(h-y)>.6f)continue;
            const float x0=std::min({t[0][0],t[1][0],t[2][0]}),x1=std::max({t[0][0],t[1][0],t[2][0]});
            const float z0=std::min({t[0][2],t[1][2],t[2][2]}),z1=std::max({t[0][2],t[1][2],t[2][2]});
            if(x>=x0-.7f&&x<=x1+.7f&&z>=z0-.7f&&z<=z1+.7f)return true;
        }return false;
    }
};
}
