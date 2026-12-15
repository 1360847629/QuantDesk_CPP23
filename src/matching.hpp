#pragma once
#include <string>
#include <algorithm>
#include <chrono>
#include <deque>
#include <future>
#include <map>
#include <stdexcept>
#include <vector>

namespace quantdesk {
struct Order { long id, cents, units; };
struct Fill { long maker, taker, cents, units; };
class Matcher {
    std::map<long,std::deque<Order>,std::greater<long>> bids;
    std::map<long,std::deque<Order>> asks;
    long last=0;
    template<class Side, class Contra>
    static std::vector<Fill> cross(bool buy,Order order,Side& own,Contra& other){
        std::vector<Fill> out;
        while(order.units && !other.empty()){
            auto level=other.begin();
            if(buy ? level->first>order.cents : level->first<order.cents) break;
            auto& q=level->second;
            auto& front=q.front();
            long n=std::min(order.units,front.units);
            out.push_back({front.id,order.id,front.cents,n});
            front.units-=n;
            order.units-=n;
            if(!front.units) q.pop_front();
            if(q.empty()) other.erase(level);
        }
        if(order.units) own[order.cents].push_back(order);
        return out;
    }
public:
    std::vector<Fill> limit(bool buy,Order order){
        if(order.id<=last || order.cents<=0 || order.units<=0)
            throw std::invalid_argument("Use increasing IDs and positive integer ticks and lots");
        last=order.id;
        return buy?cross(true,order,bids,asks):cross(false,order,asks,bids);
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
