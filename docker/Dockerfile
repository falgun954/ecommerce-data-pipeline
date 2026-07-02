# Containerized pipeline image — run the ETL anywhere (ECS, K8s CronJob, CI).
#   docker build -f docker/Dockerfile -t ecommerce-pipeline .
#   docker run --rm -e DATABASE_URL=... ecommerce-pipeline

FROM python:3.11-slim

# non-root user: standard security hygiene
RUN useradd --create-home pipeline
WORKDIR /app

# layer caching: dependencies change less often than code
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ src/
COPY sql/ sql/

USER pipeline

# generate demo data then run the pipeline; override CMD in prod
CMD ["sh", "-c", "python src/ingestion/generate_data.py && python -m src.pipeline"]
