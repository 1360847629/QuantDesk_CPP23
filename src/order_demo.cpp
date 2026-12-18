#include "matching.hpp"
#include <memory>
#include <sstream>

namespace {
std::unique_ptr<quantdesk::Matcher> book=std::make_unique<quantdesk::Matcher>();
std::string result;
}

// All state belongs to this browser tab. Never sends orders externally.
extern "C" const char* submit_order(int action,int buy,int id,int price,int qty){
    try{
        if(action==8){
            // Fresh one-price queue for a single historical bar. id carries size ahead.
            if(id<0 || id>100000000 || price<=0 || qty<=0 || qty>100000000)
                throw std::invalid_argument("Invalid queue scenario");
            quantdesk::Matcher local;
            if(id) local.limit(buy,{1,price,id});
            local.limit(buy,{2,price,qty});
            local.market(!buy,3,qty);
            result=std::to_string(qty-local.remaining(2));
        }else if(action==7){
            book=std::make_unique<quantdesk::Matcher>();
            result="Book cleared";
        }else{
            std::vector<quantdesk::Fill> fills;
            std::ostringstream out;
            if(action>=0 && action<4){
                constexpr const char* kinds[]={"GTC","IOC","FOK","POST"};
                fills=book->limit(buy,{id,price,qty},kinds[action]);
            }else if(action==4) fills=book->market(buy,id,qty);
            else if(action==5) fills=book->amend(id,price,qty);
            else if(action==6) out<<"Canceled "<<book->cancel(id)<<" lots. ";
            else throw std::invalid_argument("Unknown action");
            long total=0;
            for(auto f:fills){
                total+=f.units;
                out<<"Maker #"<<f.maker<<" · "<<f.units<<" @ "<<f.cents<<" ticks. ";
            }
            if(action!=6){
                const long rest=book->remaining(id);
                out<<"Filled "<<total<<", resting "<<rest<<", unfilled canceled "<<qty-total-rest;
            }
            result=out.str();
        }
    }catch(const std::exception& e){
        result=std::string("Rejected: ")+e.what();
    }
    return result.c_str();
}
