#include "../src/matching.hpp"
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include "../src/research.hpp"

namespace py = pybind11;

PYBIND11_MODULE(qd, m) {
    m.doc() = "QuantDesk C++23 analytics. Rates and volatility are decimals.";
    using Release = py::call_guard<py::gil_scoped_release>;
    m.def("fixed", &quantdesk::fixed, Release(),
          py::arg("coupon"), py::arg("yield_rate"), py::arg("years"));
    m.def("european", &quantdesk::european, Release(),
          py::arg("spot"), py::arg("strike"), py::arg("years"),
          py::arg("rate"), py::arg("volatility"), py::arg("call"), py::arg("premium"));
    m.def("risk", [](std::vector<double> losses, double confidence) {
        auto [var, es] = quantdesk::historical_risk(std::move(losses), confidence);
        return std::make_pair(var, es);
    }, Release(), py::arg("losses"), py::arg("confidence"));
    m.def("measure", &quantdesk::measure, Release());
    auto encode=[](const std::vector<quantdesk::Fill>& fills){
        py::list out;
        for(auto f:fills) out.append(py::make_tuple(f.maker,f.taker,f.cents,f.units));
        return out;
    };
    using Book=quantdesk::Matcher;
    py::class_<Book>(m,"Matcher")
        .def(py::init<>())
        .def("limit",[encode](Book& b,bool buy,long id,long ticks,long lots,std::string tif){
            return encode(b.limit(buy,{id,ticks,lots},tif));
        },py::arg("buy"),py::arg("id"),py::arg("ticks"),py::arg("lots"),py::arg("tif")="GTC")
        .def("market",[encode](Book& b,bool buy,long id,long lots){
            return encode(b.market(buy,id,lots));
        })
        .def("cancel",&Book::cancel)
        .def("remaining",&Book::remaining)
        .def("amend",[encode](Book& b,long id,long ticks,long lots){
            return encode(b.amend(id,ticks,lots));
        });
}
