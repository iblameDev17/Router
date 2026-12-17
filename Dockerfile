FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    ORDER_ROUTING_DB_PATH=/app/state/routing.db ORDER_ROUTING_DATA_DIR=/app/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY order_routing ./order_routing
COPY data ./data
RUN useradd --system --uid 10001 app && mkdir -p /app/state && chown -R app /app/state
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s CMD \
  python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"
CMD ["uvicorn", "order_routing.main:app", "--host", "0.0.0.0", "--port", "8000"]
