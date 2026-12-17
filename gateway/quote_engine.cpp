// One serialized producer (Python feed lock), one native analytics worker.
// Snapshot readers hold the producer lock and drain before reading.
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <thread>

namespace {
using Clock = std::chrono::steady_clock;
using Index = std::uint64_t;
static_assert(std::atomic<Index>::is_always_lock_free);
struct Tick {
    unsigned slot;
    double bid,ask,bs,as,age;
    Clock::time_point sent;
};
struct Quote { double spread, imbalance, microprice; };
constexpr unsigned capacity=4096;
std::array<Quote,30> quotes{};
std::array<double,capacity> ages{}, processing{};
Index samples{};
#ifdef QD_PROFILE
Index retries{}, worker_ns{}, before_worker_ns{};
#endif
struct Queue {
    std::array<Tick,capacity> data{};
    alignas(64) std::atomic<Index> head{};
    alignas(64) std::atomic<Index> tail{};
    bool push(Tick tick) {
        auto h=head.load(std::memory_order_relaxed);
        if(h-tail.load(std::memory_order_acquire)==capacity) return false;
        data[h%capacity]=tick;
        head.store(h+1,std::memory_order_release);
        head.notify_one();
        return true;
    }
    void drain() {
        auto end=head.load();
        while(tail.load(std::memory_order_acquire)!=end) std::this_thread::yield();
    }
    void run() {
        for(Index t=0;;++t) {
            head.wait(t,std::memory_order_acquire);
            auto x=data[t%capacity];
            if(x.slot==quotes.size()) return;
#ifdef QD_PROFILE
            auto begin=Clock::now();
#endif
            double w=x.bs/(x.bs+x.as);
            quotes[x.slot]={x.ask-x.bid,2*w-1,x.bid+(x.ask-x.bid)*w};
            ages[samples%capacity]=x.age;
            processing[samples++%capacity]=std::chrono::duration<double,std::micro>(Clock::now()-x.sent).count();
#ifdef QD_PROFILE
            worker_ns+=std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-begin).count();
            before_worker_ns+=std::chrono::duration_cast<std::chrono::nanoseconds>(begin-x.sent).count();
#endif
            tail.store(t+1,std::memory_order_release);
        }
    }
    std::thread worker{[this]{run();}};
    ~Queue() {
        drain();
        Tick stop{};
        stop.slot=quotes.size();
        push(stop);
        worker.join();
    }
} queue;
unsigned stats(const std::array<double,capacity>& values,double* out) {
    queue.drain();
    auto sorted=values;
    auto n=std::min<Index>(samples,capacity);
    if(!n || !out) return 0;
    std::sort(sorted.begin(),sorted.begin()+n);
    for(int p:{500,900,990,999}) *out++=sorted[(p*n+999)/1000-1];
    return n;
}
}
extern "C" void reset_feed() {
    queue.drain();
    samples=0;
#ifdef QD_PROFILE
    retries=worker_ns=before_worker_ns=0;
#endif
    quotes.fill({});
}
extern "C" bool update_quote(unsigned slot,double bid,double ask,double bs,double as,double ms) {
    if(slot>=quotes.size() || !std::isfinite(bid+ask+bs+as+ms) ||
       bid<=0 || ask<bid || bs<=0 || as<=0) return false;
    Tick x{slot,bid,ask,bs,as,ms,Clock::now()};
    while(!queue.push(x)) {
#ifdef QD_PROFILE
        ++retries;
#endif
        std::this_thread::yield();
    }
    return true;
}
extern "C" bool read_quote(unsigned slot,double* out) {
    if(slot>=quotes.size() || !out) return false;
    queue.drain();
    auto q=quotes[slot];
    out[0]=q.spread; out[1]=q.imbalance; out[2]=q.microprice;
    return q.microprice>0;
}
extern "C" unsigned percentiles(double* out) {return stats(ages,out);}
extern "C" unsigned processing_us(double* out) {return stats(processing,out);}

#ifdef __linux__
#include <pthread.h>
#include <sched.h>
// Pin this library's worker only. The rest of the process remains schedulable.
extern "C" int pin_worker(int cpu) {
    cpu_set_t allowed;
    if(cpu<0 || cpu>=CPU_SETSIZE || sched_getaffinity(0,sizeof allowed,&allowed) ||
       !CPU_ISSET(cpu,&allowed)) return 0;
    cpu_set_t chosen;
    CPU_ZERO(&chosen);
    CPU_SET(cpu,&chosen);
    return pthread_setaffinity_np(queue.worker.native_handle(),sizeof chosen,&chosen)==0;
}
#endif
