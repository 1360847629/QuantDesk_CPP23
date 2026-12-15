#include "research.hpp"
#include <iomanip>
#include <sstream>

namespace {
std::string output;
const char* serialize(const quantdesk::Metrics& values){
    std::ostringstream os;
    os<<'{'<<std::setprecision(17);
    bool comma=false;
    for(const auto& [key,n]:values){
        if(!std::isfinite(n)) throw std::invalid_argument("Nonfinite result");
        if(comma) os<<',';
        os<<std::quoted(key)<<':'<<n;
        comma=true;
    }
    os<<'}';
    output=os.str();
    return output.c_str();
}
}

extern "C" const char* analytics(int mode,double a,double b,double c,double d,
                                 double e,double f,double g,const char* samples){
    try {
        if(mode==0) return serialize(quantdesk::fixed(a,b,static_cast<int>(c)));
        if(mode==1) return serialize(quantdesk::european(a,b,c,d,e,f!=0,g));
        std::istringstream stream(samples);
        std::vector<double> losses;
        for(double x;stream>>x;) losses.push_back(x);
        if(!stream.eof()) throw std::invalid_argument("Invalid loss");
        auto risk=quantdesk::historical_risk(std::move(losses),a);
        return serialize({{"var",risk.var},{"es",risk.expected_shortfall}});
    }catch(const std::invalid_argument& error){
        output=std::string("{\"error\":\"")+error.what()+"\"}";
        return output.c_str();
    }catch(...){return "{\"error\":\"Pricing failed\"}";}
}
