set -eu
python -m pip install 'pybind11>=2.12' 'fastapi>=0.115,<1' 'pydantic>=2,<3' uvicorn grpcio-tools openpyxl numpy 'websockets>=14'
c++ -O3 -std=c++23 -pthread -shared -fPIC $(python -m pybind11 --includes) native.cpp -o qd$(python -c 'import sysconfig; print(sysconfig.get_config_var("EXT_SUFFIX"))')
c++ -O3 -std=c++23 -pthread bench.cpp -o bench
python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. lab.proto

if [ -f /usr/include/boost/beast.hpp ] && [ -f /usr/include/nlohmann/json.hpp ]; then
  bash build_stream.sh
fi
