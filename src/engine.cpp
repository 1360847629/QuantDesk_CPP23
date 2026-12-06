#include <algorithm>
#include <chrono>
#include <cmath>
#include <deque>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

// A close-only, long/cash simulator: yesterday's signal fills at today's close.
// Business rules are independent of HTTP and browser code.
struct Sample { std::string date; double price, equity, benchmark, drawdown; };
struct Trade { std::string date, side; double price, units, fee; };
static std::string quote(const std::string& s) {
    std::string out="\"";
    for(unsigned char c:s) { if(c=='"'||c=='\\') {out+='\\';out+=c;} else if(c<32) throw std::runtime_error("Invalid text character"); else out+=c; }
    return out+'"';
}
// Pre-final implementations of C++23 may report a draft value above 202002L.
static constexpr int language_standard =
    __cplusplus > 202302L ? 26 : __cplusplus > 202002L ? 23 :
    __cplusplus >= 202002L ? 20 : 17;

int main(int argc, char** argv) {
 try {
    if(argc!=8 && argc!=9) throw std::runtime_error("Usage: engine CSV fast slow capital fee_bps slippage_bps periods_per_year [crossover|reversion|momentum]");
    const std::string strategy = argc == 9 ? argv[8] : "crossover";
    if (strategy != "crossover" && strategy != "reversion" && strategy != "momentum")
        throw std::runtime_error("Unknown strategy");
    int fast=std::stoi(argv[2]),slow=std::stoi(argv[3]);
    double capital=std::stod(argv[4]),fee=std::stod(argv[5])/10000,slip=std::stod(argv[6])/10000,ppy=std::stod(argv[7]);
    if(fast<1||slow<=fast||slow>100000||!std::isfinite(capital)||capital<=0||!std::isfinite(fee)||fee<0||fee>0.1||!std::isfinite(slip)||slip<0||slip>0.1||!std::isfinite(ppy)||ppy<=0||ppy>1e9) throw std::runtime_error("Invalid strategy or cost parameters");
    std::ifstream in(argv[1]); if(!in) throw std::runtime_error("Cannot open input CSV");
    std::string line; if(!std::getline(in,line)) throw std::runtime_error("Empty CSV");
    if(!line.empty()&&line.back()=='\r')line.pop_back();
    if(line!="date,close")throw std::runtime_error("CSV header must be date,close");
    auto start=std::chrono::steady_clock::now();
    std::deque<double> fq,sq;
    double fs=0,ss=0,cash=capital,units=0,peak=capital,maxdd=0,prev=capital,first=0,lastprice=0,mean=0,m2=0,fees=0;
    bool target=false; size_t count=0,exposed=0,trades=0,stride=1;
    std::string lastdate;
    std::vector<Sample> samples; std::deque<Trade> ledger;
    while(std::getline(in,line)) {
       if(!line.empty()&&line.back()=='\r')line.pop_back();
       if(line.empty())continue;
       auto comma=line.find(','); if(comma==std::string::npos||line.find(',',comma+1)!=std::string::npos)throw std::runtime_error("Expected two CSV fields");
       std::string date=line.substr(0,comma), val=line.substr(comma+1);size_t used=0;double price=std::stod(val,&used);
       if(date.empty()||date.size()>64||(!lastdate.empty()&&date<=lastdate)||used!=val.size()||!std::isfinite(price)||price<=0||price>1e12) throw std::runtime_error("Rows require ordered unique timestamps and finite positive prices");
       quote(date);
       if(count==0)first=price;
       // Execute the previous bar's target. New signals cannot trade on their input bar.
       if(target&&units==0) {
          double fill=price*(1+slip); units=cash/(fill*(1+fee)); double cost=units*fill*fee;
          cash=0;fees+=cost;++trades;ledger.push_back({date,"BUY",fill,units,cost});
       } else if(!target&&units>0) {
          double fill=price*(1-slip),cost=units*fill*fee; cash=units*fill-cost;
          fees+=cost;++trades;ledger.push_back({date,"SELL",fill,units,cost});units=0;
       }
       if(ledger.size()>200)ledger.pop_front();
       if(units>0)++exposed;
       double equity=cash+units*price;
       if(!std::isfinite(equity)||equity<=0)throw std::runtime_error("Equity overflow or insolvency");
       peak=std::max(peak,equity); double dd=(peak-equity)/peak;maxdd=std::max(maxdd,dd);
       if(count>0){double ret=equity/prev-1,n=static_cast<double>(count),delta=ret-mean;mean+=delta/n;m2+=delta*(ret-mean);}
       fq.push_back(price);fs+=price;if(fq.size()>static_cast<size_t>(fast)){fs-=fq.front();fq.pop_front();}
       sq.push_back(price);ss+=price;if(sq.size()>static_cast<size_t>(slow)){ss-=sq.front();sq.pop_front();}
       target = false;
       if (sq.size() == static_cast<size_t>(slow)) {
           const double fast_average = fs / fast;
           const double slow_average = ss / slow;
           if (strategy == "crossover") target = fast_average > slow_average;
           if (strategy == "reversion") {
               // Enter after a 2% dip below the slow mean; exit on recovery.
               target = units > 0 ? price < slow_average : price < 0.98 * slow_average;
           }
           if (strategy == "momentum") target = price > sq.front();
       }
       Sample sample{date,price,equity,capital*price/first,dd};
       if(count%stride==0)samples.push_back(sample);
       if(samples.size()>2000){std::vector<Sample> reduced;for(size_t i=0;i<samples.size();i+=2)reduced.push_back(samples[i]);samples.swap(reduced);stride*=2;}
       lastdate=date;lastprice=price;prev=equity;++count;
    }
    if(count<=static_cast<size_t>(slow))throw std::runtime_error("Need more rows than the slow window");
    if(samples.empty()||samples.back().date!=lastdate)samples.push_back({lastdate,lastprice,prev,capital*lastprice/first,(peak-prev)/peak});
    double sd=count>2?std::sqrt(m2/(count-2)):0;
    double elapsed=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
    std::cout<<std::setprecision(12)<<"{\"cpp_standard\":"<<language_standard<<",\"rows\":"<<count<<",\"seconds\":"<<elapsed<<",\"rows_per_second\":"<<count/std::max(elapsed,1e-9)
      <<",\"final_equity\":"<<prev<<",\"return_pct\":"<<(prev/capital-1)*100<<",\"benchmark_return_pct\":"<<(lastprice/first-1)*100
      <<",\"max_drawdown_pct\":"<<maxdd*100<<",\"sharpe\":"<<(sd>0?mean/sd*std::sqrt(ppy):0)<<",\"fees\":"<<fees
      <<",\"trades\":"<<trades<<",\"exposure_pct\":"<<100.*exposed/count<<",\"samples\":[";
    bool sep=false;for(auto& s:samples){if(sep)std::cout<<',';sep=true;std::cout<<"{\"date\":"<<quote(s.date)<<",\"price\":"<<s.price<<",\"equity\":"<<s.equity<<",\"benchmark\":"<<s.benchmark<<",\"drawdown\":"<<s.drawdown*100<<'}';}
    std::cout<<"],\"recent_trades\":[";sep=false;for(auto& t:ledger){if(sep)std::cout<<',';sep=true;std::cout<<"{\"date\":"<<quote(t.date)<<",\"side\":"<<quote(t.side)<<",\"price\":"<<t.price<<",\"units\":"<<t.units<<",\"fee\":"<<t.fee<<'}';}std::cout<<"]}\n";
 } catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
