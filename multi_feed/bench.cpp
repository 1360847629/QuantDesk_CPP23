#include "book.hpp"
#include <chrono>
#include <iostream>
#include <vector>
#include <algorithm>
#include <cassert>
int main(){
    Book b;b.ready=true;b.sequence=10;b.level(true,100,2);b.level(false,101,3);assert(b.valid());
    assert(b.advance(11,12));assert(!b.advance(14,15));assert(!b.ready);
    Spsc<int,4> q;int x;assert(q.push(1));assert(q.push(2));assert(q.push(3));assert(!q.push(4));assert(q.pop(x)&&x==1);
    using C=std::chrono::steady_clock;std::vector<double> ns;ns.reserve(100000);
    Spsc<int,1024> ring;auto start=C::now();
    for(int i=0;i<100000;++i){auto t=C::now();if(!ring.push(i)||!ring.pop(x)||x!=i)return 1;ns.push_back(std::chrono::duration<double,std::nano>(C::now()-t).count());}
    auto elapsed=std::chrono::duration<double>(C::now()-start).count();std::sort(ns.begin(),ns.end());
    std::cout<<"local same-thread queue roundtrip ns; throughput includes measurement overhead\n";
    for(double p:{.5,.95,.99,.999})std::cout<<p<<" "<<ns[static_cast<std::size_t>(p*(ns.size()-1))]<<"\n";
    std::cout<<"iterations/sec "<<ns.size()/elapsed<<"\n";
}
