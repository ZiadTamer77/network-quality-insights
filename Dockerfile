FROM python:3.13.18-slim AS builder
WORKDIR /build
COPY requirements-api.txt .
RUN python -m venv /venv \
    && /venv/bin/pip install --no-cache-dir -r requirements-api.txt \
    && /venv/bin/pip uninstall -y pip \
    && find /venv -type d -name tests -prune -exec rm -rf {} +
FROM python:3.13.18-slim
ENV PATH="/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
RUN  pip uninstall -y pip \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin appuser
WORKDIR /app
COPY --from=builder /venv /venv
COPY app/ app/
USER 10001
EXPOSE 8000
ENTRYPOINT ["opentelemetry-instrument", "uvicorn", "app.main:app", "--host", "0.0.0.0"]     
CMD ["--port", "8000"]