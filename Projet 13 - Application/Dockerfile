FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PARKING_DB_PATH=/data/parking.sqlite3
WORKDIR /app

# Cette image sert l'API et Parkform. L'interface Streamlit reste facultative.
COPY requirements.txt .
RUN sed -E '/^(streamlit|plotly)==/d' requirements.txt > /tmp/requirements-api.txt \
    && python -m pip install --disable-pip-version-check --no-cache-dir -r /tmp/requirements-api.txt \
    && python -m pip check

RUN groupadd --gid 10001 parkform \
    && useradd --uid 10001 --gid parkform --create-home parkform \
    && install -d -o parkform -g parkform /data
COPY . .
USER 10001:10001

EXPOSE 8517
HEALTHCHECK --interval=20s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8517/sante', timeout=3).read()"]

CMD ["python", "-c", "import os, sys, uvicorn; os.environ.get('P13_API_KEY', '').strip() or sys.exit('P13_API_KEY obligatoire'); uvicorn.run('studio_api:app', host='0.0.0.0', port=8517, proxy_headers=False)"]
