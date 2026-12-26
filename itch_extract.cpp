// Narrow TotalView-ITCH 5.0 historical adapter: AAPL, one session, local inputs only.
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <map>
#include <stdexcept>
#include <string>
#include <unordered_map>
using I=std::uint64_t;
I get(const unsigned char* p,int n){I v=0;while(n--)v=(v<<8)|*p++;return v;}
struct Order {int side; I price, size;};
int main(int argc,char**argv){
  try{
    if(argc!=2) throw std::runtime_error("usage: itch_extract END_ET_SECONDS");
    I end=std::stoull(argv[1])*1000000000ULL;
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    unsigned char b[512], len[2];
    int locate=-1;
    I last=0, rows=0, max_ts=0;
    std::unordered_map<I,Order> orders;
    std::map<I,I> levels[2];
    const auto adjust=[&](const Order& o,I n,bool add){
      auto& m=levels[o.side==1];
      if(add)m[o.price]+=n;
      else { auto it=m.find(o.price);if(it==m.end()||it->second<n)throw std::runtime_error("depth underflow");if(!(it->second-=n))m.erase(it); }
    };
    const auto bust=[](const char*s){throw std::runtime_error(s);};
    auto emit=[&](I ts,int type,I id,I qty,I p,int s){
      if(ts<last)bust("AAPL event order reversed");
      last=ts;++rows;
      std::cout<<ts<<','<<type<<','<<id<<','<<qty<<','<<p<<','<<s;
      auto ask=levels[0].begin();
      auto bid=levels[1].rbegin();
      for(int j=0;j<10;j++){
        if(ask==levels[0].end())std::cout<<",9999999999,0";
        else{std::cout<<','<<ask->first<<','<<ask->second;++ask;}
        if(bid==levels[1].rend())std::cout<<",-9999999999,0";
        else{std::cout<<','<<bid->first<<','<<bid->second;++bid;}
      }
      std::cout<<'\n';
    };
    bool complete=false;
    while(std::cin.read(reinterpret_cast<char*>(len),2)){
      auto n=get(len,2);
      if(n<11||n>sizeof b||!std::cin.read(reinterpret_cast<char*>(b),n))bust("truncated/malformed message");
      char t=b[0];
      I ts=get(b+5,6); max_ts=std::max(max_ts,ts);
      int code=get(b+1,2);
      if(t=='R' && n==39 && std::string(reinterpret_cast<char*>(b+11),8)=="AAPL    ")locate=code;
      if(ts>=end && locate>=0){complete=true;break;}
      if(code!=locate)continue;
      int expected=t=='A'?36:t=='F'?40:t=='E'?31:t=='C'?36:t=='X'?23:t=='D'?19:t=='U'?35:t=='H'?25:0;
      if(!expected)continue;
      if(n!=static_cast<I>(expected))bust("unexpected message length");
      if(t=='H'){
        if(b[19]!='T' && b[19]!='H' && b[19]!='P' && b[19]!='Q')bust("invalid stock trading state");
        emit(ts,7,0,0,b[19]=='T'?1:0,0);
      }else if(t=='A'||t=='F'){
        if(b[19]!='B'&&b[19]!='S')bust("invalid side");
        I id=get(b+11,8);
        Order o{b[19]=='B'?1:-1,get(b+32,4),get(b+20,4)};
        if(!o.size||!orders.emplace(id,o).second)bust("duplicate or zero order");
        adjust(o,o.size,true);
        emit(ts,1,id,o.size,o.price,o.side);
      }else{
        I id=get(b+11,8);
        auto it=orders.find(id);
        if(it==orders.end())bust("missing resting order");
        Order o=it->second;
        I qty=t=='D'||t=='U'?o.size:get(b+19,4);
        if(!qty||qty>o.size)bust("invalid order reduction");
        // ITCH 5.0 C messages still reduce the displayed order at its
        // resting price. N means the print is represented in a later bulk
        // trade; do not model it as a continuous-session fill or flow signal.
        if(t=='C' && b[31]!='Y' && b[31]!='N')bust("invalid printable flag");
        int event=(t=='E'||(t=='C'&&b[31]=='Y'))?4:(t=='X'||t=='C')?2:3;
        adjust(o,qty,false);
        if(qty==o.size)orders.erase(it);else it->second.size-=qty;
        emit(ts,event,id,qty,o.price,o.side);
        if(t=='U'){
          I replacement=get(b+19,8);
          Order fresh{o.side,get(b+31,4),get(b+27,4)};
          if(!fresh.size||!orders.emplace(replacement,fresh).second)bust("invalid replacement");
          adjust(fresh,fresh.size,true);
          emit(ts,1,replacement,fresh.size,fresh.price,fresh.side);
        }
      }
    }
    std::cerr<<"rows="<<rows<<" locate="<<locate<<" coverage_et_s="<<max_ts/1000000000ULL<<"\n";
    if(!complete||locate<0||!rows)bust("input did not cover the requested window");
  }catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}
}
