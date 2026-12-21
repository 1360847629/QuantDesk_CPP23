#include "book.hpp"
#include <thread>
#include <chrono>
#include <vector>
#include <algorithm>
#include <iostream>
#include <cstdint>
using Clock=std::chrono::steady_clock;
struct Message{std::uint64_t id;Clock::time_point sent;};
int main(){
    constexpr std::size_t N=100000;
    Spsc<Message,4096> q;
    std::vector<double> latency;latency.reserve(N);
    std::atomic<bool> ready{false};
    bool valid=true;
    auto start=Clock::now();
    std::thread consumer([&]{
        ready.store(true,std::memory_order_release);
        for(std::size_t i=0;i<N;++i){
            Message m{};
            while(!q.pop(m))std::this_thread::yield();
            auto now=Clock::now();
            if(m.id!=i)valid=false;
            latency.push_back(std::chrono::duration<double,std::nano>(now-m.sent).count());
        }
    });
    while(!ready.load(std::memory_order_acquire))std::this_thread::yield();
    start=Clock::now();
    for(std::size_t i=0;i<N;++i){
        Message m{i,Clock::now()};
        while(!q.push(m))std::this_thread::yield();
    }
    consumer.join();
    double seconds=std::chrono::duration<double>(Clock::now()-start).count();
    if(!valid)return 1;
    std::sort(latency.begin(),latency.end());
    std::cout<<"Inter-thread transfer latency ns (includes queue wait and scheduling)\n";
    for(double p:{.5,.95,.99,.999})std::cout<<p<<" "<<latency[static_cast<std::size_t>(p*(N-1))]<<"\n";
    std::cout<<"inter-thread messages/sec "<<N/seconds<<"\n";
}
