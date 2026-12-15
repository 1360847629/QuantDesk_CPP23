#pragma once
#include <string>
#include <algorithm>
#include <chrono>
#include <list>
#include <unordered_map>
#include <limits>
#include <string_view>
#include <future>
#include <map>
#include <stdexcept>
#include <vector>

namespace quantdesk {
struct Order { long id, cents, units; };
struct Fill { long maker, taker, cents, units; };
class Matcher {
    using Queue=std::list<Order>;
    std::map<long,Queue,std::greater<long>> bids;
    std::map<long,Queue> asks;
    struct Entry { bool buy; Queue::iterator it; };
    std::unordered_map<long,Entry> active;
    long last=0;

    template<class Book>
    static bool enough(const Book& book,bool buy,long price,long needed){
        for(const auto& [tick,queue]:book){
            if(buy?tick>price:tick<price) break;
            for(const auto& o:queue){
                if(o.units>=needed) return true;
                needed-=o.units;
            }
        }
        return false;
    }
    template<class Side,class Contra>
    std::vector<Fill> cross(bool buy,Order o,Side& own,Contra& other,bool rest){
        std::vector<Fill> out;
        while(o.units && !other.empty()){
            auto level=other.begin();
            if(buy ? level->first>o.cents : level->first<o.cents) break;
            auto& q=level->second;
            auto& front=q.front();
            long n=std::min(o.units,front.units);
            out.push_back({front.id,o.id,front.cents,n});
            front.units-=n;
            o.units-=n;
            if(!front.units){
                active.erase(front.id);
                q.pop_front();
            }
            if(q.empty()) other.erase(level);
        }
        if(o.units && rest){
            auto& q=own[o.cents];
            q.push_back(o);
            active.emplace(o.id,Entry{buy,std::prev(q.end())});
        }
        return out;
    }
    std::vector<Fill> place(bool buy,Order o,bool rest){
        return buy?cross(true,o,bids,asks,rest):cross(false,o,asks,bids,rest);
    }
public:
    Matcher()=default;
    Matcher(const Matcher&)=delete;
    Matcher& operator=(const Matcher&)=delete;
    long remaining(long id) const{
        auto pos=active.find(id);
        return pos==active.end()?0:pos->second.it->units;
    }
    long cancel(long id){
        auto pos=active.find(id);
        if(pos==active.end()) throw std::invalid_argument("Unknown resting order");
        auto [buy,it]=pos->second;
        auto [oid,tick,units]=*it;
        auto remove=[&](auto& book){
            auto level=book.find(tick);
            level->second.erase(it);
            if(level->second.empty()) book.erase(level);
        };
        if(buy) remove(bids); else remove(asks);
        active.erase(pos);
        return units;
    }
    std::vector<Fill> amend(long id,long ticks,long lots){
        if(!remaining(id)||ticks<=0||lots<=0) throw std::invalid_argument("Invalid amendment");
        auto [buy,it]=active.at(id);
        if(ticks==it->cents && lots<=it->units){
            it->units=lots;
            return {};
        }
        cancel(id);
        return place(buy,{id,ticks,lots},true);
    }
    std::vector<Fill> limit(bool buy,Order o,std::string_view tif="GTC"){
        if(o.id<=last||o.cents<=0||o.units<=0)
            throw std::invalid_argument("Use increasing IDs and positive integer ticks and lots");
        if(tif!="GTC"&&tif!="IOC"&&tif!="FOK"&&tif!="POST")
            throw std::invalid_argument("Unknown time in force");
        const bool marketable=buy?(!asks.empty()&&asks.begin()->first<=o.cents)
                                 :(!bids.empty()&&bids.begin()->first>=o.cents);
        if(tif=="POST"&&marketable) throw std::invalid_argument("Post-only would cross");
        last=o.id;
        if(tif=="FOK"&&!(buy?enough(asks,true,o.cents,o.units):enough(bids,false,o.cents,o.units)))
            return {};
        return place(buy,o,tif=="GTC"||tif=="POST");
    }
    std::vector<Fill> market(bool buy,long id,long lots){
        return limit(buy,{id,buy?std::numeric_limits<long>::max():1,lots},"IOC");
    }
};
// Each worker owns one independent book. Time every paired insert and cross.
inline std::map<std::string,double> measure(){
    using clock=std::chrono::steady_clock;
    constexpr int pairs=50000;
    auto worker=[]{
        Matcher book;
        std::vector<double> samples;
        samples.reserve(pairs);
        for(long i=1;i<=pairs;++i){
            auto t=clock::now();
            book.limit(false,{2*i,10000+i%11,10});
            auto fills=book.limit(true,{2*i+1,10010,10});
            samples.push_back(std::chrono::duration<double,std::nano>(clock::now()-t).count());
            if(fills.size()!=1 || fills[0].units!=10) throw std::logic_error("incorrect match");
        }
        return samples;
    };
    auto t=clock::now();
    auto pending=std::async(std::launch::async,worker);
    auto a=worker(), b=pending.get();
    double elapsed=std::chrono::duration<double>(clock::now()-t).count();
    a.insert(a.end(),b.begin(),b.end());
    std::sort(a.begin(),a.end());
    return {{"Orders/s",4*pairs/elapsed},{"Pair p50 ns",a[50000]},
            {"Pair p99 ns",a[99000]},{"Pair p99.9 ns",a[99900]}};
}
}
