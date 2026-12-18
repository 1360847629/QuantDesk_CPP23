#include "priority_checks.hpp"
#include <cmath>
#include <iostream>
#include <iomanip>
#include <thread>
#include <array>

#include <barrier>
using Clock=std::chrono::steady_clock;
struct Bar {double open,high,low,close,volume;};
struct Result {std::vector<long> ns; double checksum=0;};
constexpr int count=100000;
template<class F> void measure(const char* name,int workers,F workload){
    Clock::time_point start;
    std::barrier gate(workers+1,[&]() noexcept {start=Clock::now();});
    std::vector<Result> results(workers);
    std::vector<std::jthread> threads;
    for(int w=0;w<workers;++w) threads.emplace_back([&,w]{
        auto& r=results[w];
        r.ns.reserve(count/workers);
        auto task=workload(w);
        for(int i=0;i<4000/workers;++i)r.checksum+=task(i);
        gate.arrive_and_wait();
        for(int i=4000/workers;i<(4000+count)/workers;++i){
            auto a=Clock::now();
            double value=task(i);
            auto b=Clock::now();
            r.checksum+=value;
            r.ns.push_back(std::chrono::duration_cast<std::chrono::nanoseconds>(b-a).count());
        }
    });

    gate.arrive_and_wait();
    threads.clear();
    double seconds=std::chrono::duration<double>(Clock::now()-start).count();
    std::vector<long> ns;
    double sum=0;
    for(auto& r:results){
        ns.insert(ns.end(),r.ns.begin(),r.ns.end());
        sum+=r.checksum;
    }
    if(!std::isfinite(sum)||sum<=0||ns.size()!=count)throw std::runtime_error("invalid run");
    std::ranges::sort(ns);
    std::cout<<std::setprecision(12)<<"{\"task\":\""<<name<<"\",\"threads\":"<<workers
        <<",\"rate\":"<<count/seconds<<",\"samples\":"<<count<<",\"ns\":[";
    for(int i:{49999,94999,98999,99899})std::cout<<(i==49999?"":",")<<ns[i];
    std::cout<<"]}";
}
int main(){
    verify_priority();
    std::vector<std::vector<Bar>> data(2);
    int index; Bar bar;
    while(std::cin>>index>>bar.open>>bar.high>>bar.low>>bar.close>>bar.volume){
        if(index<0||index>1||bar.volume<0||bar.low<=0||bar.high<std::max(bar.open,bar.close)
           ||bar.low>std::min(bar.open,bar.close))return 2;
        data[index].push_back(bar);
    }
    if(!std::cin.eof()||data[0].empty()||data[1].empty())return 2;
    std::cout<<"[";
    for(int workers:{1,2}){
        if(workers>1)std::cout<<",";
        measure("Bar replay",workers,[&](int w){
            struct State {double volume,pv,last,variance;};
            return [&,w,workers,state=std::array<State,2>{}](int step) mutable {
                int symbol=workers==1?step%2:w;
                int i=workers==1?step/2:step;
                auto& [vol,pv,last,variance]=state[symbol];
                const auto& bars=data[symbol];
                if(i%bars.size()==0)vol=pv=last=variance=0;
                auto b=bars[i%bars.size()];
                if(last>0)variance+=std::pow(std::log(b.close/last),2);
                last=b.close;
                vol+=b.volume;
                pv+=b.volume*(b.high+b.low+b.close)/3;
                return (vol?pv/vol:b.close)+variance;
            };
        });
        std::cout<<",";
        measure("Match pair",workers,[](int){
            return [book=quantdesk::Matcher{}](long i) mutable {
                book.limit(false,{2*i+1,10001,10});
                auto fills=book.limit(true,{2*i+2,10002,10});
                if(fills.size()!=1||fills[0].maker!=2*i+1||fills[0].units!=10||fills[0].cents!=10001)
                    throw std::runtime_error("bad fill");
                return double(fills[0].units);
            };
        });
    }
    std::cout<<"]\n";
}
