// TLS-verified native WebSocket transport; raw messages emitted for adapter validation.
#include <boost/asio.hpp>
#include <boost/asio/ssl.hpp>
#include <boost/beast.hpp>
#include <boost/beast/ssl.hpp>
#include <boost/beast/websocket/ssl.hpp>
#include <openssl/ssl.h>
#include <iostream>
#include <thread>
#include <chrono>
#include <algorithm>
#include <cstdlib>
#include <boost/property_tree/json_parser.hpp>
#include <sstream>
namespace net=boost::asio;
namespace ssl=net::ssl;
namespace beast=boost::beast;
namespace ws=beast::websocket;
using tcp=net::ip::tcp;
int main(int argc,char**argv){
    if(argc!=2)return 2;
    std::string venue=argv[1],host,path,sub;
    if(venue=="coinbase"){host="ws-feed.exchange.coinbase.com";path="/";sub=R"({"type":"subscribe","product_ids":["BTC-USD","ETH-USD"],"channels":["level2_batch","heartbeat"]})";}
    else if(venue=="kraken"){host="ws.kraken.com";path="/v2";sub=R"({"method":"subscribe","params":{"channel":"book","symbol":["BTC/USD","ETH/USD"],"depth":10}})";}
    else if(venue=="binanceus"){host="stream.binance.us";path="/ws";sub=R"({"method":"SUBSCRIBE","params":["btcusdt@depth@100ms","ethusdt@depth@100ms"],"id":1})";}
    else if(venue=="alpaca"){host="stream.data.alpaca.markets";path="/v2/iex";sub=R"({"action":"subscribe","quotes":["AAPL","NVDA","MSFT","TSLA","AMZN","AMD"]})";}
    else return 2;
    if(venue=="alpaca"&&(!std::getenv("APCA_API_KEY_ID")||!std::getenv("APCA_API_SECRET_KEY")))return 3;
    int delay=1;
    for(;;){
        try{
            net::io_context io;ssl::context ctx(ssl::context::tls_client);
            ctx.set_default_verify_paths();ctx.set_verify_mode(ssl::verify_peer);
            ws::stream<beast::ssl_stream<beast::tcp_stream>> socket(io,ctx);
            if(!SSL_set_tlsext_host_name(socket.next_layer().native_handle(),host.c_str()))throw std::runtime_error("SNI");
            socket.next_layer().set_verify_callback(ssl::host_name_verification(host));
            tcp::resolver resolver(io);
            beast::get_lowest_layer(socket).expires_after(std::chrono::seconds(15));
            beast::get_lowest_layer(socket).connect(resolver.resolve(host,"443"));
            socket.next_layer().handshake(ssl::stream_base::client);
            beast::get_lowest_layer(socket).expires_never();
            socket.set_option(ws::stream_base::timeout::suggested(beast::role_type::client));
            socket.read_message_max(8*1024*1024);
            socket.handshake(host,path);
            if(venue=="alpaca"){
                auto receive=[&](){beast::flat_buffer b;socket.read(b);std::istringstream in(beast::buffers_to_string(b.data()));boost::property_tree::ptree tree;boost::property_tree::read_json(in,tree);return tree;};
                auto expect=[&](const char* expected){auto tree=receive();for(const auto& item:tree)if(item.second.get<std::string>("T","")=="success"&&item.second.get<std::string>("msg","")==expected)return;throw std::runtime_error("Alpaca handshake rejected");};
                expect("connected");
                boost::property_tree::ptree auth;auth.put("action","auth");auth.put("key",std::getenv("APCA_API_KEY_ID"));auth.put("secret",std::getenv("APCA_API_SECRET_KEY"));
                std::ostringstream out;boost::property_tree::write_json(out,auth,false);socket.write(net::buffer(out.str()));expect("authenticated");
            }
            socket.write(net::buffer(sub));
            std::cout<<"RESET "<<venue<<std::endl;
            for(;;){beast::flat_buffer b;socket.read(b);std::cout<<venue<<" "<<beast::buffers_to_string(b.data())<<std::endl;delay=1;}
        }catch(const std::exception&e){std::cerr<<venue<<" disconnected: "<<e.what()<<std::endl;
            std::cout<<"RESET "<<venue<<std::endl;std::this_thread::sleep_for(std::chrono::seconds(delay));delay=std::min(30,delay*2);}
    }
}
