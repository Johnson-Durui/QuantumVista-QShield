# Stage 1: Build React 18 + TypeScript Zero-Trust Security Console
FROM node:22-slim AS frontend-builder
WORKDIR /build/frontend
COPY frontend/package*.json ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# Stage 2: Build 7-Engine C++20 AVX2/OpenMP PQC Core + FastAPI Enterprise Server (v2.0)
FROM python:3.11-slim
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends g++ && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml LICENSE ./
COPY cpp_core ./cpp_core
COPY qshield ./qshield
COPY run_server.py ./
COPY --from=frontend-builder /build/web_dist ./web_dist
COPY examples ./examples

RUN python cpp_core/build_native.py && pip install --no-cache-dir -e ".[enterprise]" && mkdir -p /app/data

EXPOSE 8788

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8788/api/v1/health', timeout=3)" || exit 1

CMD ["python", "-m", "qshield", "serve", "--host", "0.0.0.0", "--port", "8788"]
