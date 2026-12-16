// Fixed storage, single writer. Caller serializes readers with the same lock.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>

namespace {
struct Quote {
    double spread, imbalance, microprice;
};
std::array<Quote,12> quotes{};
std::array<double,4096> ages{};
std::uint64_t samples{};
}
extern "C" void reset_feed() {
    samples=0;
    quotes.fill({});
}
extern "C" bool update_quote(unsigned slot,double bid,double ask,double bs,double as,double ms) {
    if (slot>=quotes.size() || !std::isfinite(bid+ask+bs+as+ms) ||
        bid<=0 || ask<bid || bs<=0 || as<=0) return false;
    const double weight=bs/(bs+as);
    quotes[slot]={ask-bid,2*weight-1,bid+(ask-bid)*weight};
    ages[samples++ % ages.size()]=ms;
    return true;
}
extern "C" bool read_quote(unsigned slot,double* out) {
    if(slot>=quotes.size() || !out) return false;
    auto q=quotes[slot];
    out[0]=q.spread; out[1]=q.imbalance; out[2]=q.microprice;
    return q.microprice>0;
}
extern "C" unsigned percentiles(double* out) {
    auto sorted=ages;
    auto n=std::min<std::uint64_t>(samples,sorted.size());
    if(!n || !out) return 0;
    std::sort(sorted.begin(),sorted.begin()+n);
    for(int p:{500,900,990,999}) *out++=sorted[(p*n+999)/1000-1];
    return n;
}
