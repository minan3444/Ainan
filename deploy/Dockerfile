# Believe AI sunucu / ajan imajı. Sürüm, requirements.lock içindeki playwright ile aynı olmalı.
# DENENMEDİ: bu bilgisayarda Docker ile henüz derlenmedi.
FROM mcr.microsoft.com/playwright/python:v1.50.0-jammy
WORKDIR /opt/tap
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock "psycopg[binary]"
COPY backend backend
COPY plugins plugins
COPY deploy/tap.linux.yaml config/tap.yaml
RUN mkdir -p data logs artifacts && chown -R pwuser:pwuser data logs artifacts
USER pwuser
ENV PYTHONPATH=/opt/tap/backend PYTHONUTF8=1
ENTRYPOINT ["python", "-m", "app.cli"]
