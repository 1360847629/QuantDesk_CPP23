set -eu
python -m pip install 'pybind11>=2.12' fastapi uvicorn grpcio-tools openpyxl
c++ -O3 -std=c++23 -pthread -shared -fPIC $(python -m pybind11 --includes) native.cpp -o qd$(python3-config --extension-suffix)
c++ -O3 -std=c++23 -pthread bench.cpp -o bench
python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. lab.proto
