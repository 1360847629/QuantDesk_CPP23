// Standalone deterministic producer; uses the same worker as the dashboard.
#include "quote_engine.cpp"
#include <iostream>
int main() {
    constexpr unsigned n=500000;
    for(unsigned i=0;i<10000;++i) update_quote(0,100,102,3,1,0);
    reset_feed();
    auto start=Clock::now();
    for(unsigned i=0;i<n;++i)
        if(!update_quote(i%30,100+i,102+i,3,1,i)) return 1;
    queue.drain();
    double elapsed=std::chrono::duration<double>(Clock::now()-start).count();
    double p[4];
    if(samples!=n || processing_us(p)!=capacity) return 2;
    for(unsigned i=0;i<30;++i) {
        double q[3];
        if(!read_quote(i,q) || q[0]!=2 || q[1]!=0.5 ||
           q[2]!=101.5+n-1-(n-1-i)%30) return 3;
    }
    std::cout<<n<<" synthetic quotes, "<<n/elapsed<<" quotes/s, last "<<capacity
             <<" enqueue-to-calculation us p50/p90/p99/p99.9";
    for(double x:p) std::cout<<" "<<x;
    std::cout<<"\n";
#ifdef QD_PROFILE
    std::cout<<"Instrumented means (ns): before worker "<<double(before_worker_ns)/n
             <<", worker including timing "<<double(worker_ns)/n
             <<", full queue retries "<<retries<<std::endl;
#endif
}
