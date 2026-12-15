FROM mcr.microsoft.com/devcontainers/base:ubuntu-24.04
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    build-essential libboost-dev libssl-dev nlohmann-json3-dev python3-dev python3-venv ca-certificates curl git \
    && rm -rf /var/lib/apt/lists/*
