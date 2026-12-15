FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir fastapi==0.116.1 uvicorn==0.35.0 httpx==0.28.1 && mkdir /state && chown 65534 /state
COPY service.py .
USER 65534
CMD ["uvicorn","service:api","--host","0.0.0.0"]
