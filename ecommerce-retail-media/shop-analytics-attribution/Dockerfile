FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV PYTHONPATH=/app/src MPLBACKEND=Agg DBT_SEND_ANONYMOUS_USAGE_STATS=false
CMD ["sh", "-c", "python -m pytest -q && python -m shop_analytics.pipeline"]
