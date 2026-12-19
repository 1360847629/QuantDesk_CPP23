FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY simulator.py test_simulator.py worker.py ./
RUN python -m unittest -v
CMD ["python", "-u", "worker.py"]
