#pragma once
#include "protocol.hpp"
#include <string>
#include <unordered_map>
#include <vector>

namespace tbo {
class DialogueProgram {
    struct Session {
        int phase{};
        int service{-1};
        std::string last_request;
        Json last_reply;
        bool exchange_succeeded{};
        Json exchange_receipt;
        int sale_choice{-1};
    };
    Json content_,talk_,services_;
    bool linear_{};
    std::unordered_map<std::string,Session> sessions_;
    Json reply(const std::string& request,const Session& session) const;
    std::string phase_name(const Session& session) const;
    bool phase_active(const Session& session) const {return session.service>=0||(linear_?session.phase>=0:session.phase!=4);}
public:
    bool load(const Json& content,const Json& talk=Json(),const Json& service=Json());
    Json begin(const std::string& actor,const std::string& request);
    Json advance(const std::string& actor,const std::string& request,const std::string& action,const std::string& phase);
    Json item_offer(const std::string& actor) const;
    Json sale_options(const std::string& actor) const;
    Json selection_candidate(const std::string& actor,const std::string& action,const std::string& phase) const;
    Json refresh_sale_offer(const std::string& actor,const std::string& request,const std::vector<std::string>& owned);
    Json replay_sale(const std::string& actor,const std::string& request,const Json& receipt);
    bool confirmation_pending(const std::string& actor,const std::string& request,const std::string& action,const std::string& phase) const;
    Json complete_exchange(const std::string& actor,const std::string& request,const std::string& action,const std::string& phase,const Json& receipt);
    bool active(const std::string& actor) const;
    void leave(const std::string& actor);
};
}
