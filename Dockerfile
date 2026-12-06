FROM python:3.12-slim-trixie

RUN apt-get update && apt-get install -y --no-install-recommends g++ make \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY . .

RUN make build

EXPOSE 10000

CMD ["sh", "-c", "python3 server.py --port ${PORT:-10000}"]