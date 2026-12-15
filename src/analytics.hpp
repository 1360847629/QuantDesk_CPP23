#pragma once
#include <algorithm>
#include <cmath>
#include <numeric>
#include <stdexcept>
#include <vector>
namespace quantdesk {
inline double normal_cdf(double x){return 0.5*std::erfc(-x/std::sqrt(2.0));}
inline double option_price(double s,double k,double t,double r,double vol,bool call){
 if(!(s>0&&k>0&&t>0&&vol>0&&std::isfinite(s)&&std::isfinite(k)&&std::isfinite(t)&&std::isfinite(r)&&std::isfinite(vol))) throw std::invalid_argument("invalid option inputs");
 double d1=(std::log(s/k)+(r+vol*vol/2)*t)/(vol*std::sqrt(t)),d2=d1-vol*std::sqrt(t);
 return call?s*normal_cdf(d1)-k*std::exp(-r*t)*normal_cdf(d2):k*std::exp(-r*t)*normal_cdf(-d2)-s*normal_cdf(-d1);
}
inline double bond_price(double face,double coupon,double yield,int years,int frequency=2){
 if(!(face>0&&coupon>=0&&years>0&&years<=100&&frequency>0&&frequency<=365&&yield/frequency>-1&&std::isfinite(face)&&std::isfinite(coupon)&&std::isfinite(yield))) throw std::invalid_argument("invalid bond inputs");
 double pv=0; int n=years*frequency;
 for(int i=1;i<=n;++i) pv+=(face*coupon/frequency+(i==n?face:0))/std::pow(1+yield/frequency,i);
 return pv;
}
struct HistoricalRisk {double var;double expected_shortfall;};
inline HistoricalRisk historical_risk(std::vector<double> losses,double confidence){
 if(losses.empty()||!(confidence>0&&confidence<1)) throw std::invalid_argument("invalid risk inputs");
 for(double x:losses) if(!std::isfinite(x)) throw std::invalid_argument("nonfinite loss");
 std::sort(losses.begin(),losses.end(),std::greater<double>());
 double tail=(1-confidence)*losses.size(), sum=0;
 auto n=static_cast<std::size_t>(std::ceil(tail));
 for(std::size_t i=0;i<n;++i) sum+=losses[i]*std::min(1.0,tail-i);
 return {losses[n-1],sum/tail};
}
}
