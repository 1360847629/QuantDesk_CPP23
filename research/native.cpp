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
    py::class_<quantdesk::Matcher>(m,"Matcher")
        .def(py::init<>())
        .def("limit",[](quantdesk::Matcher& book,bool buy,long id,long ticks,long lots){
            py::list out;
            for(auto fill:book.limit(buy,{id,ticks,lots}))
                out.append(py::make_tuple(fill.maker,fill.taker,fill.cents,fill.units));
            return out;
        });
}
