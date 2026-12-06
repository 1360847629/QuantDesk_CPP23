CXX ?= g++
CXXFLAGS ?= -O3 -std=c++23 -Wall -Wextra -Wpedantic
build/engine: src/engine.cpp Makefile
	mkdir -p build
	$(CXX) $(CXXFLAGS) $< -o $@
build: build/engine
demo: build
	python3 scripts/generate.py
test: build
	python3 tests/test_engine.py
run: demo
	python3 server.py
.PHONY: build demo test run
