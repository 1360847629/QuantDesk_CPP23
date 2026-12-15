FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi==0.116.1 uvicorn==0.35.0 prometheus-client==0.22.1 duckdb==1.4.3
COPY service.py .
USER 65534
HEALTHCHECK --interval=10s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
CMD ["uvicorn","service:api","--host","0.0.0.0"]
