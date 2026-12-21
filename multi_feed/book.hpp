#pragma once
#include <map>
#include <cmath>
#include <functional>
#include <stdexcept>
#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
template<class T, std::size_t N> class Spsc {
    static_assert(N>1);
    std::array<T,N> data{};
    alignas(64) std::atomic<std::size_t> head{0};
    alignas(64) std::atomic<std::size_t> tail{0};
public:
    bool push(const T& v){auto h=head.load(std::memory_order_relaxed);auto n=(h+1)%N;
        if(n==tail.load(std::memory_order_acquire))return false;
        data[h]=v;head.store(n,std::memory_order_release);return true;}
    bool pop(T& v){auto t=tail.load(std::memory_order_relaxed);
        if(t==head.load(std::memory_order_acquire))return false;
        v=data[t];tail.store((t+1)%N,std::memory_order_release);return true;}
};
struct Book {
    std::map<double,double,std::greater<double>> bids;
    std::map<double,double> asks;
    bool ready=false;
    std::uint64_t sequence=0;
    void reset(){bids.clear();asks.clear();ready=false;sequence=0;}
    void level(bool buy,double p,double q){
        if(!std::isfinite(p)||!std::isfinite(q)||p<=0||q<0){reset();throw std::runtime_error("invalid level");}
        auto apply=[&](auto& side){if(q==0)side.erase(p);else side[p]=q;};
        if(buy)apply(bids);else apply(asks);
    }
    bool valid()const{return ready&&!bids.empty()&&!asks.empty()&&bids.begin()->first<asks.begin()->first;}
    bool advance(std::uint64_t first,std::uint64_t last){
        if(!ready||first>last||first>sequence+1){reset();return false;}
        if(last<=sequence)return false;
        sequence=last;return true;
    }
};
