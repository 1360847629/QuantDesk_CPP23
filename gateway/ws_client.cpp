// Single-owner WebSocket transport. libcurl performs TLS, framing and automatic pong.
#include <curl/curl.h>
#include <poll.h>
#include <chrono>
#include <string>
#include <memory>
#include <cstring>
#include <array>
#include <cerrno>
using namespace std::chrono;
using Timer=steady_clock;
struct Channel {
    CURL* handle=curl_easy_init();
    curl_socket_t fd=CURL_SOCKET_BAD;
    std::string partial;
    Timer::time_point last=Timer::now(),ping=last;
    ~Channel(){ if(handle) curl_easy_cleanup(handle); }
    int wait(short events,Timer::time_point end){
        pollfd p{fd,events,0};
        for(;;){
            auto left=ceil<milliseconds>(end-Timer::now()).count();
            if(left<=0) return 0;
            int r=poll(&p,1,static_cast<int>(left));
            if(r<0 && errno==EINTR) continue;
            return r>0 && !(p.revents&events) ? -1 : r;
        }
    }
    bool send(const char* s,size_t n,unsigned flags){
        auto end=Timer::now()+seconds(3);
        for(;;){
            size_t wrote=0;
            auto rc=curl_ws_send(handle,s,n,&wrote,0,flags);
            if(rc==CURLE_OK) return wrote==n;
            if(rc!=CURLE_AGAIN || wrote || wait(POLLOUT,end)!=1) return false;
        }
    }
};
extern "C" Channel* qd_open(const char* url) noexcept try {
    static const auto init=curl_global_init(CURL_GLOBAL_DEFAULT);
    if(init!=CURLE_OK) return nullptr;
    std::string address(url);
    if(address!="wss://stream.data.alpaca.markets/v2/iex" &&
       !address.starts_with("ws://127.0.0.1:")) return nullptr;
    auto c=std::make_unique<Channel>();
    auto h=c->handle;
    if(!h || curl_easy_setopt(h,CURLOPT_URL,url) ||
       curl_easy_setopt(h,CURLOPT_CONNECT_ONLY,2L) ||
       curl_easy_setopt(h,CURLOPT_TIMEOUT_MS,10000L) ||
       curl_easy_setopt(h,CURLOPT_NOSIGNAL,1L) ||
       curl_easy_setopt(h,CURLOPT_TCP_NODELAY,1L) ||
       curl_easy_perform(h) || curl_easy_getinfo(h,CURLINFO_ACTIVESOCKET,&c->fd)) return nullptr;
    return c.release();
} catch(...){ return nullptr; }
extern "C" void qd_close(Channel* c){delete c;}
extern "C" bool qd_send(Channel* c,const char* s,size_t n){
    return c->send(s,n,CURLWS_TEXT);
}
extern "C" int qd_recv(Channel* c,char* out,size_t cap,int ms) noexcept try {
    std::array<char,16384> buf;
    auto end=Timer::now()+milliseconds(ms);
    while(Timer::now()<end){
        auto now=Timer::now();
        if(now-c->last>seconds(45)) return -1;
        if(now-c->ping>seconds(15)){
            if(!c->send("qd",2,CURLWS_PING)) return -1;
            c->ping=now;
        }
        size_t n=0;
        const curl_ws_frame* meta=nullptr;
        auto rc=curl_ws_recv(c->handle,buf.data(),buf.size(),&n,&meta);
        if(rc==CURLE_AGAIN){
            int r=c->wait(POLLIN,end);
            if(r!=1) return r;
            continue;
        }
        if(rc!=CURLE_OK || !meta || (meta->flags&CURLWS_CLOSE)) return -1;
        c->last=Timer::now();
        if(meta->flags&(CURLWS_PING|CURLWS_PONG)) continue;
        if(n+c->partial.size()>cap) return -1;
        c->partial.append(buf.data(),n);
        if(meta->bytesleft || (meta->flags&CURLWS_CONT)) continue;
        auto size=c->partial.size();
        std::memcpy(out,c->partial.data(),size);
        c->partial.clear();
        return size ? static_cast<int>(size) : -1;
    }
    return 0;
} catch(...){ return -1; }
