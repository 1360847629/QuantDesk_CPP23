#include <iostream>
#include <map>
#include <string>
#include <cmath>
#include <cstdint>
#include <iomanip>
#include <tuple>
#include <chrono>
int main(){
    using Key=std::tuple<std::string,std::string,std::string>;
    std::map<Key,std::int64_t> last;
    std::string venue,symbol,kind;
    std::int64_t ts;
    double bid,ask;
    // Normalized quote input: venue symbol kind timestamp_ms bid ask.
    while(std::cin>>venue>>symbol>>kind>>ts>>bid>>ask){
        auto now=std::chrono::duration_cast<std::chrono::milliseconds>(
            std::chrono::system_clock::now().time_since_epoch()).count();
        Key key{venue,symbol,kind};
        if(kind!="L1" || !std::isfinite(bid)||!std::isfinite(ask)||
           bid<=0||ask<bid||ts<now-120000||ts>now+2000||ts<=last[key]) continue;
        last[key]=ts;
        std::cout<<std::setprecision(12)<<venue<<" "<<symbol<<" "<<ts<<" "
                 <<bid<<" "<<ask<<" "<<(bid+ask)/2<<" "
                 <<(ask-bid)/((bid+ask)/2)*10000<<std::endl;
    }
}
