#pragma once
#include <functional>
#include <future>
#include <random>
#include <map>
#include <string>
#include "analytics.hpp"

namespace quantdesk {
using Metrics = std::map<std::string,double>;

inline Metrics fixed(double coupon, double y, int years) {
    auto pv = [&](double rate){return bond_price(100,coupon,rate,years);};
    double p=pv(y), h=.0001, up=pv(y+h), down=pv(y-h);
    return {{"Price",p},{"Modified duration",(down-up)/(2*h*p)},
            {"Convexity",(up+down-2*p)/(p*h*h)},{"DV01",(down-up)/2},
            {"PnL +100bp",pv(y+.01)-p}};
}

inline Metrics european(double s,double k,double t,double r,double v,bool call,double quote) {
    auto price=[&](double sigma){return option_price(s,k,t,r,sigma,call);};
    double p=price(v), lo=.000001, hi=5;
    if(!(quote>price(lo)&&quote<price(hi))) throw std::invalid_argument("Premium outside IV bracket");
    for(int i=0;i<64;i++){
        double m=(lo+hi)/2;
        if(price(m)<quote) lo=m; else hi=m;
    }
    double a=sqrt(t), d=(log(s/k)+(r+v*v/2)*t)/(v*a), e=d-v*a;
    double sign=call?1:-1, pdf=exp(-d*d/2)/sqrt(2*std::acos(-1.0));
    double cash=sign*k*exp(-r*t)*normal_cdf(sign*e);
    constexpr int paths=25000;
    auto batch=[=](int seed){
        std::mt19937 rng(seed);
        std::normal_distribution<double> z;
        double sum=0;
        for(int i=0;i<paths;i++){
            double st=s*exp((r-v*v/2)*t+v*a*z(rng));
            sum+=std::max(sign*(st-k),0.);
        }
        return exp(-r*t)*sum/paths;
    };
    auto job=std::async(std::launch::async,batch,42);
    double other=batch(43);
    return {{"Black-Scholes",p},{"Monte Carlo",(other+job.get())/2},
            {"IV %",50*(lo+hi)},{"Delta",sign*normal_cdf(sign*d)},
            {"Gamma",pdf/(s*v*a)},{"Vega / pt",s*pdf*a/100},
            {"Theta / day",(-s*pdf*v/(2*a)-r*cash)/365},{"Rho / pt",cash*t/100}};
}
}
