#include "../src/research.hpp"
#include <chrono>
#include <iostream>
int main(){
    using clock=std::chrono::steady_clock;
    std::vector<double> ns;
    ns.reserve(100000);
    double sum=0;
    auto start=clock::now();
    for(int i=0;i<100000;i++){
        auto a=clock::now();
        sum+=quantdesk::option_price(95+i%10,100,1,.05,.2,true);
        ns.push_back(std::chrono::duration<double,std::nano>(clock::now()-a).count());
    }
    double seconds=std::chrono::duration<double>(clock::now()-start).count();
    std::sort(ns.begin(),ns.end());
    std::cout<<"p50 ns "<<ns[50000]<<" p99 ns "<<ns[99000]
             <<" calls/s "<<ns.size()/seconds<<" checksum "<<sum<<'\n';
}
