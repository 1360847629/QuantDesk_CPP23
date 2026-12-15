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
}
