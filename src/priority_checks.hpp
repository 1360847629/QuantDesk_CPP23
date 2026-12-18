#pragma once
#include "matching.hpp"
// Executed before timing. Better price, then FIFO within a price.
inline void verify_priority(){
    quantdesk::Matcher book;
    auto check=[](bool ok){if(!ok) throw std::runtime_error("Matching regression");};
    book.limit(false,{1,101,10});
    book.limit(false,{2,100,6});
    book.limit(false,{3,100,4});
    book.amend(2,100,5);
    auto f=book.market(true,4,7);
    check(f.size()==2 && f[0].maker==2 && f[0].units==5 &&
          f[1].maker==3 && f[1].units==2 && book.remaining(3)==2);
    book.limit(false,{5,100,3});
    book.amend(3,100,8);
    check(book.limit(true,{6,100,12},"FOK").empty() && book.remaining(5)==3);
    f=book.limit(true,{7,100,12},"IOC");
    check(f.size()==2 && f[0].maker==5 && f[1].maker==3 &&
          !book.remaining(7) && book.cancel(1)==10);
    book.limit(true,{8,99,1});
    book.limit(true,{9,100,2});
    f=book.market(false,10,3);
    check(f.size()==2 && f[0].maker==9 && f[1].maker==8);
}
