#include "tbo/dialogue.hpp"
#include <array>
#include <algorithm>

namespace tbo {
bool DialogueProgram::load(const Json& content,const Json& talk,const Json& service){
    try{
        const Json services=service.is_null()?Json::array():service.is_array()?service:Json::array({service});
        if(!bounded_string(content.at("source_unit"),1,128)||!bounded_string(content.at("actor_id"),1,64)||!content.at("speaker").is_string())return false;
        if(content.at("schema")==2){
            if(!talk.is_null()||!services.empty()||content.at("flow")!="linear"||content.at("on_complete")!="return_control"||!content.at("pages").is_array()||content.at("pages").empty())return false;
            for(const auto& page:content.at("pages"))if(!page.at("ja").is_string()||page.at("ja").get<std::string>().empty())return false;
            content_=content;talk_=Json();services_=Json::array();linear_=true;sessions_.clear();return true;
        }
        if(content.at("schema")!=1||content.at("messages").size()!=4)return false;
        const auto& choices=content.at("messages")[2];
        if(!choices.at("rows_ja").is_array()||choices.at("rows_ja").empty()||!choices.at("selected_supported_row").is_number_integer())return false;
        const int quit_row=choices.at("selected_supported_row");
        if(quit_row<0||static_cast<std::size_t>(quit_row)>=choices.at("rows_ja").size())return false;
        for(const auto& label:choices.at("rows_ja"))if(!label.is_string()||label.get<std::string>().empty())return false;
        const std::array<std::string,4> ids{"greeting","question","choices","farewell"};
        for(std::size_t i=0;i<ids.size();++i)if(content.at("messages")[i].at("id")!=ids[i])return false;
        for(int i:{0,1,3})if(!content.at("messages")[i].at("ja").is_string())return false;
        if(!content.at("speaker").is_string())return false;
        if(!talk.is_null()){
            if(talk.at("schema")!=1||talk.at("source_unit")!=content.at("source_unit")||talk.at("actor_id")!=content.at("actor_id")||
               !talk.at("menu_row").is_number_integer()||talk.at("action")!="talk"||talk.at("on_complete")!="return_control"||!talk.at("pages").is_array()||talk.at("pages").empty())return false;
            const int talk_row=talk.at("menu_row");if(talk_row<0||static_cast<std::size_t>(talk_row)>=choices.at("rows_ja").size()||talk_row==quit_row)return false;
            for(const auto& page:talk.at("pages"))if(!page.at("ja").is_string()||page.at("ja").get<std::string>().empty())return false;
        }
        for(std::size_t i=0;i<services.size();++i){
            const auto& route=services[i];
            if(route.at("schema")!=1||route.at("source_unit")!=content.at("source_unit")||route.at("actor_id")!=content.at("actor_id")||
               !route.at("menu_row").is_number_integer()||!bounded_string(route.at("notice_id"),1,128))return false;
            const bool choices_flow=route.at("action")=="timetable"&&route.at("flow")=="read_only_choices";
            const bool pages_flow=route.at("action")=="lessons"&&route.at("flow")=="read_only_pages";
            const bool sale_flow=route.at("action")=="sell"&&route.at("flow")=="single_item_sale";
            const bool choice_sale=route.at("action")=="sell"&&route.at("flow")=="item_choice_sale";
            const bool purchase_flow=route.at("action")=="purchase"&&route.at("flow")=="single_item_purchase";
            const bool record_flow=((route.at("action")=="attendance"||route.at("action")=="sell")&&route.at("flow")=="read_only_record")||sale_flow||purchase_flow||choice_sale;
            const bool graph_flow=route.at("action")=="request"&&route.at("flow")=="read_only_graph";
            if(!choices_flow&&!pages_flow&&!record_flow&&!graph_flow)return false;
            if(graph_flow){
                const auto& nodes=route.at("nodes");if(!nodes.is_array()||nodes.empty()||("request_"+std::to_string(nodes.size()-1)).size()>16)return false;
                const auto target_ok=[&](const Json& value){if(!value.is_number_integer())return false;if(value.is_number_unsigned())return value.get<std::uint64_t>()<nodes.size();const auto v=value.get<std::int64_t>();return v==-1||(v>=0&&static_cast<std::uint64_t>(v)<nodes.size());};
                for(const auto& node:nodes){
                    if(!node.at("ja").is_string()||node.at("ja").get<std::string>().empty()||(node.contains("title_ja")&&!bounded_string(node.at("title_ja"),1,128)))return false;
                    if(node.at("kind")=="page"){if(!target_ok(node.at("next")))return false;}
                    else if(node.at("kind")=="menu"){
                        const auto& rows=node.at("choices");if(!rows.is_array()||rows.empty()||!node.at("cancel_row").is_number_integer())return false;
                        const int cancel=node.at("cancel_row");if(cancel<0||static_cast<std::size_t>(cancel)>=rows.size()||rows[cancel].at("target").is_null())return false;
                        for(const auto& row:rows)if(!row.at("label_ja").is_string()||row.at("label_ja").get<std::string>().empty()||(!row.at("target").is_null()&&!target_ok(row.at("target")))||(row.contains("label_key")&&!bounded_string(row.at("label_key"),1,128)))return false;
                    }else return false;
                }
            }else{
            if(!route.at("pages").is_array()||route.at("pages").empty())return false;
            if(choices_flow){
                if(route.at("on_close")!="return_control"||!route.at("rows_ja").is_array()||route.at("rows_ja").empty())return false;
                for(const auto& label:route.at("rows_ja"))if(!label.is_string()||label.get<std::string>().empty())return false;
            }else if(pages_flow){if(route.at("on_complete")!="return_control")return false;}
            else{
                if(purchase_flow){if(route.at("on_close")!="return_control")return false;}else{
                if(route.at("on_close")!="closing_pages"||!route.at("closing_pages").is_array()||route.at("closing_pages").empty())return false;
                for(const auto& page:route.at("closing_pages"))if(!page.at("ja").is_string()||page.at("ja").get<std::string>().empty())return false;}
                const auto& record=route.at("record");if(!exact_keys(record,{"kind","title_ja"})||record.at("kind")!=(purchase_flow?"purchase_offer":route.at("action")=="sell"?"sale_draft":"attendance")||!bounded_string(record.at("title_ja"),1,128))return false;
            }
            for(const auto& page:route.at("pages"))if(!page.at("ja").is_string()||page.at("ja").get<std::string>().empty())return false;
            }
            if(sale_flow||purchase_flow||choice_sale){
                const auto items=choice_sale?route.at("sale_items"):Json::array({route.at(purchase_flow?"purchase_item":"sale_item")});
                if(!items.is_array()||items.empty())return false;
                std::set<std::string> choice_ids,item_keys;
                for(auto item:items){
                    if(choice_sale){if(!bounded_string(item.at("choice"),1,8)||!bounded_string(item.at("operation_reason"),1,64))return false;const auto choice=item.at("choice").get<std::string>();if(!std::all_of(choice.begin(),choice.end(),[](char c){return c>='0'&&c<='9';})||!choice_ids.insert(choice).second)return false;item.erase("choice");item.erase("operation_reason");}
                    if(!exact_keys(item,{"key","label_ja","unit_price","quantity"})||!bounded_string(item.at("key"),1,64)||!bounded_string(item.at("label_ja"),1,128)||!item.at("unit_price").is_number_integer()||!finite_number(item.at("unit_price"),1,1000000000)||!item.at("quantity").is_number_integer()||item.at("quantity")!=1||!item_keys.insert(item.at("key").get<std::string>()).second)return false;
                }
                if(!route.at("success_pages").is_array()||route.at("success_pages").empty())return false;
                for(const auto& page:route.at("success_pages"))if(!page.at("ja").is_string()||page.at("ja").get<std::string>().empty())return false;
            }
            const int row=route.at("menu_row");
            if(row<0||static_cast<std::size_t>(row)>=choices.at("rows_ja").size()||row==quit_row||(!talk.is_null()&&row==talk.at("menu_row").get<int>()))return false;
            for(std::size_t previous=0;previous<i;++previous)if(services[previous].at("menu_row")==row||services[previous].at("action")==route.at("action"))return false;
        }
        content_=content;talk_=talk;services_=services;linear_=false;sessions_.clear();return true;
    }catch(...){return false;}
}

std::string DialogueProgram::phase_name(const Session& session) const{
    const int phase=session.phase;
    if(session.service>=0){
        const auto& route=services_.at(session.service);
        if(route.at("flow")=="read_only_graph")return "request_"+std::to_string(phase);
        const int count=static_cast<int>(route.at("pages").size());
        if(route.at("flow")=="read_only_record"||route.at("flow")=="single_item_sale"||route.at("flow")=="single_item_purchase"||route.at("flow")=="item_choice_sale"){
            if(phase==count&&route.at("flow")=="item_choice_sale"&&session.sale_choice>=0)return "sell_"+route.at("sale_items").at(session.sale_choice).at("choice").get<std::string>();
            if(phase==count)return route.at("action")=="purchase"?"purchase_view":route.at("action")=="sell"?"sell_view":"attendance_view";
            if(phase>count)return std::string(route.at("action")=="purchase"?"purchase_done_":route.at("action")=="sell"?(session.exchange_succeeded?"sell_done_":"sell_end_"):"attend_end_")+std::to_string(phase-count-1);
        }
        return route.at("action").get<std::string>()+"_"+(route.at("flow")=="read_only_choices"&&phase==count?"menu":std::to_string(phase));
    }
    if(linear_)return phase>=0?"greeting_"+std::to_string(phase):"closed";
    if(phase>=5)return "talk_"+std::to_string(phase-5);
    const std::array<const char*,5> names{"greeting","question","menu","farewell","closed"};
    return names.at(static_cast<std::size_t>(phase));
}
Json DialogueProgram::reply(const std::string& request,const Session& session) const{
    const int phase=session.phase;
    Json result={{"type","dialogue"},{"id",content_.at("id")},{"object",content_.at("actor_id")},
                 {"request",request},{"speaker",content_.at("speaker")},
                 {"active",phase_active(session)}};
    result["phase"]=phase_name(session);
    result["choices"]=Json::array();
    if(session.service>=0){
        const auto& route=services_.at(session.service);
        if(route.at("flow")=="read_only_graph"){
            const auto& node=route.at("nodes").at(phase);const bool menu=node.at("kind")=="menu";
            result["text"]=node.at("ja");result["is_menu"]=menu;result["notice_id"]=route.at("notice_id");if(node.contains("title_ja"))result["title_ja"]=node.at("title_ja");
            if(menu){
                const auto& rows=node.at("choices");for(std::size_t i=0;i<rows.size();++i){Json choice{{"row",i},{"label",rows[i].at("label_ja")},{"available",false}};if(rows[i].contains("label_key"))choice["label_key"]=rows[i].at("label_key");if(!rows[i].at("target").is_null())choice["action"]="pick_"+std::to_string(i);result["choices"].push_back(std::move(choice));}
                result["cancel_action"]="pick_"+std::to_string(node.at("cancel_row").get<int>());
            }
            return result;
        }
        const bool choices_flow=route.at("flow")=="read_only_choices",record_flow=route.at("flow")=="read_only_record"||route.at("flow")=="single_item_sale"||route.at("flow")=="single_item_purchase"||route.at("flow")=="item_choice_sale";
        const int count=static_cast<int>(route.at("pages").size());const bool record_view=record_flow&&phase==count;
        const bool menu=(choices_flow&&phase==count)||record_view;
        if(record_view){result["text"]="";result["record"]=route.at("record");}
        else if(record_flow&&phase>count){result["text"]=route.at(session.exchange_succeeded?"success_pages":"closing_pages").at(phase-count-1).at("ja");if(session.exchange_succeeded)result[route.at("action")=="purchase"?"purchase_receipt":"sale_receipt"]=session.exchange_receipt;}
        else result["text"]=route.at("pages").at(menu?phase-1:phase).at("ja");
        result["is_menu"]=menu;result["notice_id"]=route.at("notice_id");if(choices_flow||record_view)result["close_action"]="close_service";
        if(menu&&choices_flow){const auto& labels=route.at("rows_ja");for(std::size_t i=0;i<labels.size();++i)result["choices"].push_back({{"row",i},{"label",labels[i]},{"available",false}});}
        return result;
    }
    if(linear_){result["text"]=phase>=0?content_.at("pages").at(phase).at("ja"):Json("");return result;}
    if(phase==0)result["text"]=content_.at("messages")[0].at("ja");
    else if(phase==1||phase==2)result["text"]=content_.at("messages")[1].at("ja");
    else if(phase==3)result["text"]=content_.at("messages")[3].at("ja");
    else if(phase>=5)result["text"]=talk_.at("pages").at(phase-5).at("ja");
    else result["text"]="";
    if(phase==2){
        const auto& labels=content_.at("messages")[2].at("rows_ja");
        const int quit_row=content_.at("messages")[2].at("selected_supported_row");
        for(std::size_t index=0;index<labels.size();++index){
            // Keep the original Quit-only flag compatible with cached clients.
            // Updated clients use the explicit supported action when present.
            Json choice{{"row",index},{"label",labels[index]},{"available",index==static_cast<std::size_t>(quit_row)}};
            if(index==static_cast<std::size_t>(quit_row))choice["action"]="quit";
            else if(!talk_.is_null()&&index==talk_.at("menu_row").get<std::size_t>())choice["action"]="talk";
            else for(const auto& route:services_)if(index==route.at("menu_row").get<std::size_t>()){choice["action"]=route.at("action");break;}
            result["choices"].push_back(std::move(choice));
        }
    }
    return result;
}

Json DialogueProgram::begin(const std::string& actor,const std::string& request){
    auto current=sessions_.find(actor);
    if(current!=sessions_.end()&&phase_active(current->second))return reply(request,current->second);
    auto& session=sessions_[actor];
    if(session.last_request==request&&!session.last_reply.is_null())return session.last_reply;
    session.phase=0;session.service=-1;session.sale_choice=-1;session.exchange_succeeded=false;session.exchange_receipt=Json();session.last_request=request;session.last_reply=reply(request,session);return session.last_reply;
}

Json DialogueProgram::advance(const std::string& actor,const std::string& request,const std::string& action,const std::string& phase){
    auto it=sessions_.find(actor);
    if(it==sessions_.end())return {{"type","error"},{"code","dialogue_not_active"},{"request",request}};
    auto& session=it->second;
    if(session.last_request==request)return session.last_reply;
    if(phase!=phase_name(session))return reply(request,session);
    if(session.service>=0){
        const auto& route=services_.at(session.service);
        if(route.at("flow")=="read_only_graph"){
            const auto& node=route.at("nodes").at(session.phase);int next=-2;
            if(node.at("kind")=="page"&&action=="next")next=node.at("next").get<int>();
            else if(node.at("kind")=="menu"){const auto& rows=node.at("choices");for(std::size_t i=0;i<rows.size();++i)if(action=="pick_"+std::to_string(i)&&!rows[i].at("target").is_null()){next=rows[i].at("target").get<int>();break;}}
            if(next< -1)return {{"type","error"},{"code","unsupported_dialogue_route"},{"request",request}};
            if(next==-1){session.service=-1;session.phase=4;}else session.phase=next;
            session.last_request=request;session.last_reply=reply(request,session);return session.last_reply;
        }
        const bool choices_flow=route.at("flow")=="read_only_choices",record_flow=route.at("flow")=="read_only_record"||route.at("flow")=="single_item_sale"||route.at("flow")=="single_item_purchase"||route.at("flow")=="item_choice_sale";
        const int count=static_cast<int>(route.at("pages").size());
        if(route.at("flow")=="item_choice_sale"&&session.phase==count){
            const auto& options=route.at("sale_items");
            for(std::size_t i=0;i<options.size();++i)if(action=="choose_"+options[i].at("choice").get<std::string>()){
                session.sale_choice=static_cast<int>(i);session.last_request=request;session.last_reply=reply(request,session);return session.last_reply;
            }
        }
        if(action=="close_service"&&(choices_flow||(route.at("flow")=="single_item_purchase"&&session.phase==count))){session.service=-1;session.phase=4;}
        else if(record_flow&&action=="close_service"&&session.phase==count)++session.phase;
        else if(record_flow&&action=="next"&&session.phase>count){
            if(static_cast<std::size_t>(session.phase-count)==route.at(session.exchange_succeeded?"success_pages":"closing_pages").size()){session.service=-1;session.phase=4;}
            else ++session.phase;
        }
        else if(action=="next"&&session.phase<count){
            if(!choices_flow&&!record_flow&&session.phase+1==count){session.service=-1;session.phase=4;}
            else ++session.phase;
        }
        else return {{"type","error"},{"code","unsupported_dialogue_route"},{"request",request}};
        session.last_request=request;session.last_reply=reply(request,session);return session.last_reply;
    }
    if(linear_){
        if(action!="next"||session.phase<0)return {{"type","error"},{"code","unsupported_dialogue_route"},{"request",request}};
        session.phase=static_cast<std::size_t>(session.phase+1)<content_.at("pages").size()?session.phase+1:-1;
        session.last_request=request;session.last_reply=reply(request,session);return session.last_reply;
    }
    int next=-1;
    if(action=="next"&&(session.phase==0||session.phase==1||session.phase==3))next=session.phase+1;
    else if(action=="quit"&&session.phase==2)next=3;
    else if(action=="talk"&&session.phase==2&&!talk_.is_null())next=5;
    else if(session.phase==2){for(std::size_t i=0;i<services_.size();++i)if(services_[i].at("action")==action){session.service=static_cast<int>(i);next=0;break;}}
    else if(action=="next"&&session.phase>=5)next=static_cast<std::size_t>(session.phase-4)<talk_.at("pages").size()?session.phase+1:4;
    if(next<0)return {{"type","error"},{"code","unsupported_dialogue_route"},{"request",request}};
    session.phase=next;session.last_request=request;session.last_reply=reply(request,session);return session.last_reply;
}

Json DialogueProgram::item_offer(const std::string& actor) const{
    const auto it=sessions_.find(actor);if(it==sessions_.end()||it->second.service<0)return Json();
    const auto& route=services_.at(it->second.service);
    if((route.at("flow")!="single_item_sale"&&route.at("flow")!="single_item_purchase"&&route.at("flow")!="item_choice_sale")||it->second.phase!=static_cast<int>(route.at("pages").size()))return Json();
    if(route.at("flow")=="item_choice_sale")return it->second.sale_choice>=0?route.at("sale_items").at(it->second.sale_choice):Json();
    return route.at(route.at("action")=="purchase"?"purchase_item":"sale_item");
}

Json DialogueProgram::sale_options(const std::string& actor) const{
    const auto it=sessions_.find(actor);if(it==sessions_.end()||it->second.service<0)return Json::array();
    const auto& route=services_.at(it->second.service);
    return route.at("flow")=="item_choice_sale"&&it->second.phase==static_cast<int>(route.at("pages").size())?route.at("sale_items"):Json::array();
}

Json DialogueProgram::selection_candidate(const std::string& actor,const std::string& action,const std::string& phase) const{
    const auto it=sessions_.find(actor);if(it==sessions_.end()||phase!=phase_name(it->second))return Json();
    for(const auto& item:sale_options(actor))if(action=="choose_"+item.at("choice").get<std::string>())return item;
    return Json();
}

Json DialogueProgram::refresh_sale_offer(const std::string& actor,const std::string& request,const std::vector<std::string>& owned){
    const auto options=sale_options(actor);if(options.empty())return Json();auto& session=sessions_.at(actor);
    if(session.sale_choice<0){
        int only=-1,count=0;for(std::size_t i=0;i<options.size();++i)if(std::find(owned.begin(),owned.end(),options[i].at("key").get<std::string>())!=owned.end()){only=static_cast<int>(i);++count;}
        if(count==1)session.sale_choice=only;
    }
    auto result=reply(request,session);if(session.last_request==request)session.last_reply=result;return result;
}

bool DialogueProgram::confirmation_pending(const std::string& actor,const std::string& request,const std::string& action,const std::string& phase) const{
    const auto it=sessions_.find(actor);
    if(it==sessions_.end()||it->second.last_request==request||phase!=phase_name(it->second)||item_offer(actor).is_null())return false;
    return action==(services_.at(it->second.service).at("action")=="purchase"?"confirm_purchase":"confirm_sale");
}

Json DialogueProgram::replay_sale(const std::string& actor,const std::string& request,const Json& receipt){
    const auto options=sale_options(actor);
    for(std::size_t i=0;i<options.size();++i)if(options[i].at("key")==receipt.at("item")){
        // A recovered receipt must not replace a newer selection or advance its dialogue.
        auto result=reply(request,sessions_.at(actor));result["historical_sale_receipt"]=receipt;return result;
    }
    return {{"type","error"},{"code","unsupported_dialogue_route"},{"request",request}};
}

Json DialogueProgram::complete_exchange(const std::string& actor,const std::string& request,const std::string& action,const std::string& phase,const Json& receipt){
    if(!confirmation_pending(actor,request,action,phase))return advance(actor,request,action,phase);
    auto& session=sessions_.at(actor);session.exchange_succeeded=true;session.exchange_receipt=receipt;++session.phase;
    session.last_request=request;session.last_reply=reply(request,session);return session.last_reply;
}

bool DialogueProgram::active(const std::string& actor) const{
    auto it=sessions_.find(actor);
    return it!=sessions_.end()&&phase_active(it->second);
}

void DialogueProgram::leave(const std::string& actor){sessions_.erase(actor);}
}
