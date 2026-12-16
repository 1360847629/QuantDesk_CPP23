#include "event_ring.hpp"
#include <algorithm>
#include <cassert>
#include <chrono>
#include <iostream>
#include <thread>
#include <vector>

using Clock=std::chrono::steady_clock;
struct Event {std::size_t id; Clock::time_point sent;};
int main(){
    quantdesk::EventRing<unsigned,2> probe;
    unsigned x{};
    assert(!probe.pop(x) && probe.push(1) && probe.push(2) && !probe.push(3));
    assert(probe.pop(x) && x==1 && probe.push(3));
    assert(probe.pop(x) && x==2 && probe.pop(x) && x==3);
    quantdesk::EventRing<Event,256> q;
    constexpr std::size_t n=200000;
    std::vector<long long> ns(n);
    auto start=Clock::now();
    std::jthread producer([&]{
        for(std::size_t i=0;i<n;++i)
            while(!q.push({i,Clock::now()}))std::this_thread::yield();
    });
    for(std::size_t i=0;i<n;++i){
        Event e{};
        while(!q.pop(e))std::this_thread::yield();
        auto now=Clock::now();
        if(e.id!=i || now<e.sent)return 2;
        ns[i]=std::chrono::duration_cast<std::chrono::nanoseconds>(now-e.sent).count();
    }
    producer.join();
    auto seconds=std::chrono::duration<double>(Clock::now()-start).count();
    std::ranges::sort(ns);
    std::cout<<R"({"events":)"<<n<<R"(,"per_second":)"<<n/seconds
        <<R"(,"p50_ns":)"<<ns[n/2]<<R"(,"p99_ns":)"<<ns[n*99/100]<<"}\n";
}
