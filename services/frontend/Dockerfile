# Docker image of frontend (Student Notes microservices)
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
# a normal (non-root) user to run the service
RUN useradd --system --uid 10001 appuser

# 1) dependencies first, so this layer is cached between builds
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 2) application code
COPY app.py wsgi.py ./
COPY templates/ templates/
# 3) version label, passed by Jenkins: --build-arg APP_VERSION=v12
ARG APP_VERSION=dev
ENV APP_VERSION=$APP_VERSION

USER appuser

EXPOSE 5000
# 1 process with 4 threads (keeps Prometheus metrics in one process)
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "--access-logfile", "-", "wsgi:app"]
