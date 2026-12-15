set -eu
cd "$(dirname "$0")"
if [ ! -x stream ] || [ stream.cpp -nt stream ] || [ build_stream.sh -nt stream ]; then
  c++ -std=c++23 -O1 -pthread -Wall stream.cpp -lssl -lcrypto -o stream.tmp
  mv stream.tmp stream
fi
