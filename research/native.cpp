#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include "../src/research.hpp"
namespace py=pybind11;
PYBIND11_MODULE(qd,m){
    m.def("fixed",&quantdesk::fixed);
    m.def("european",&quantdesk::european,py::call_guard<py::gil_scoped_release>());
    m.def("risk",[](std::vector<double> x,double c){
        auto [v,e]=quantdesk::historical_risk(x,c);
        return py::make_tuple(v,e);
    });
}
