#include <iostream>
#include <vector>
#include <chrono>
#include <algorithm>
#include <utility>
int main(){
    std::vector<std::pair<int,int>> rows;
    int x,y;
    while(std::cin>>x>>y) rows.emplace_back(x,y);
    std::vector<double> times;
    double sum=0;
    for(int pass=0;pass<10;++pass){
        auto t=std::chrono::steady_clock::now();
        sum=0;
        for(auto [b,a]:rows) sum+=double(b-a)/(b+a);
        auto dt=std::chrono::duration<double>(std::chrono::steady_clock::now()-t);
        if(pass)times.push_back(dt.count());
        std::cout.precision(16);
        std::cout<<sum<<' ';
    }
    std::ranges::sort(times);
    std::cout<<times[4];
}
