FROM python:3.10-slim
# LightGBM and XGBoost need the OpenMP runtime
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY bundles bundles
COPY scripts scripts
COPY macro_updates macro_updates
COPY demo demo
# The economic data store lives in /data: mount a volume there, or analyst entries are lost with the container
RUN useradd --system app && mkdir /data && chown app /data
ENV DATA_DIR=/data PYTHONUNBUFFERED=1
USER app
EXPOSE 8000
HEALTHCHECK --start-period=60s CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8000/health', timeout=5)"
# One worker: the economic data refresh runs inside the process
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
