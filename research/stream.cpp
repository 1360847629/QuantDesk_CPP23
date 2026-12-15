// Read-only Coinbase feed. A fresh process owns each websocket session.
#include <boost/asio/ssl.hpp>
#include <boost/beast/core.hpp>
#include <boost/beast/ssl.hpp>
#include <boost/beast/websocket.hpp>
#include <nlohmann/json.hpp>
#include <chrono>
#include <cmath>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>

namespace net=boost::asio;
namespace beast=boost::beast;
using json=nlohmann::json;
using namespace std::chrono_literals;
using Levels=std::map<double,double>;

struct Depth {
    Levels bids,asks;
    bool ready=false;
    static void set(Levels& book,const json& row,int i){
        double p=std::stod(row.at(i).get<std::string>());
        double q=std::stod(row.at(i+1).get<std::string>());
        if(!std::isfinite(p)||!std::isfinite(q)||p<=0||q<0)
            throw std::runtime_error("invalid level");
        if(q==0) book.erase(p);
        else book[p]=q;
    }
    void apply(const json& m){
        if(m.at("type")=="snapshot"){
            bids.clear(); asks.clear();
            for(auto& r:m.at("bids")) set(bids,r,0);
            for(auto& r:m.at("asks")) set(asks,r,0);
            ready=true;
        }else{
            if(!ready) throw std::runtime_error("missing snapshot");
            for(auto& r:m.at("changes")){
                if(r.at(0)!="buy"&&r.at(0)!="sell") throw std::runtime_error("unknown side");
                set(r.at(0)=="buy"?bids:asks,r,1);
            }
        }
        if(bids.empty()||asks.empty()||bids.rbegin()->first>=asks.begin()->first)
            throw std::runtime_error("invalid book");
    }
    json top() const {
        json rows=json::array();
        auto a=asks.begin();
        auto b=bids.rbegin();
        while(rows.size()<20 && b!=bids.rend() && a!=asks.end()){
            rows.push_back({b->first,b->second,a->first,a->second});
            ++a; ++b;
        }
        return rows;
    }
};

int main(int argc,char** argv) try {
    if(argc<2) return 2;
    const std::string asset=argv[1];
    if(asset!="BTC"&&asset!="ETH") return 2;
    const std::string product=asset+"-USD",host="ws-feed.exchange.coinbase.com";
    net::io_context io;
    net::ssl::context tls(net::ssl::context::tls_client);
    tls.set_default_verify_paths();
    tls.set_verify_mode(net::ssl::verify_peer);
    using tcp=net::ip::tcp;
    beast::websocket::stream<beast::ssl_stream<beast::tcp_stream>> ws(io,tls);
    if(!SSL_set_tlsext_host_name(ws.next_layer().native_handle(),host.c_str()))
        throw std::runtime_error("TLS SNI");
    ws.next_layer().set_verify_callback(net::ssl::host_name_verification(host));
    tcp::resolver resolver(io);
    beast::get_lowest_layer(ws).connect(resolver.resolve(host,"443"));
    ws.next_layer().handshake(net::ssl::stream_base::client);
    ws.read_message_max(16*1024*1024);
    ws.handshake(host,"/");
    const auto subscribe=json{{"type","subscribe"},{"product_ids",{product}},
                              {"channels",{"level2_batch"}}}.dump();
    ws.write(net::buffer(subscribe));
    Depth book;
    long deltas=0;
    auto last=std::chrono::steady_clock::now();
    while(true){
        beast::flat_buffer buf;
        ws.read(buf);
        auto m=json::parse(beast::buffers_to_string(buf.data()));
        const auto type=m.at("type").get<std::string>();
        if(type=="error") throw std::runtime_error(m.value("message","exchange error"));
        if(m.value("product_id","")!=product || (type!="snapshot" && type!="l2update")) continue;
        book.apply(m);
        if(type=="l2update") ++deltas;
        auto current=std::chrono::steady_clock::now();
        if(deltas && (current-last>=250ms || argc>2)){
            auto ts=std::chrono::duration_cast<std::chrono::milliseconds>(
                std::chrono::system_clock::now().time_since_epoch()).count();
            std::cout<<json{{"product",product},{"updates",deltas},{"received",ts},
                {"time",m.value("time","")},{"rows",book.top()}}.dump()<<std::endl;
            if(argc>2) return 0;
            last=current;
        }
    }
}catch(const std::exception& e){
    std::cerr<<e.what()<<'\n';return 1;
}
