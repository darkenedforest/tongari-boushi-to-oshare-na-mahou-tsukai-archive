#pragma once
#include <chrono>
#include <string>
#include <unordered_map>
#include <algorithm>
namespace tbo {
class AuthLimiter {
public:
    using Clock=std::chrono::steady_clock;
    explicit AuthLimiter(std::size_t capacity=4096,std::chrono::seconds retention=std::chrono::seconds(300))
        :capacity_(capacity),retention_(retention){}
    bool allow(const std::string& address,Clock::time_point now=Clock::now()){
        if(now-last_prune_>=std::chrono::seconds(60)){prune(now);last_prune_=now;}
        auto it=entries_.find(address);
        if(it==entries_.end()){
            if(entries_.size()>=capacity_)prune(now);
            if(entries_.size()>=capacity_)return false;
            it=entries_.emplace(address,Entry{12,now,now}).first;
        }
        auto& e=it->second;e.tokens=std::min(12.0,e.tokens+std::chrono::duration<double>(now-e.refill).count());e.refill=now;e.seen=now;
        if(e.tokens<1)return false;--e.tokens;return true;
    }
    std::size_t size()const{return entries_.size();}
private:
    struct Entry{double tokens;Clock::time_point refill,seen;};
    std::unordered_map<std::string,Entry> entries_;
    std::size_t capacity_;std::chrono::seconds retention_;Clock::time_point last_prune_{};
    void prune(Clock::time_point now){for(auto it=entries_.begin();it!=entries_.end();)if(now-it->second.seen>=retention_)it=entries_.erase(it);else++it;}
};
}
