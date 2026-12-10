# syntax=docker/dockerfile:1
# [ness-hub] NESS Suite — the trunk: TempMail, Burn, Pay, Storage, Wormhole,
# EmerSSH, Voice and the Console that shows every subsystem of this hub.
# Runs exactly as upstream does (python app.py); data lives in /data.
#
# Behind a TLS-intercepting proxy, pass its CA for the build only (it is not
# kept in any layer):  docker build --secret id=ca,src=/path/ca.crt .

FROM python:3.11-slim AS wheels
# bip_utils pulls ed25519-blake2b, which has no wheel and needs a compiler.
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev \
 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /req/requirements.txt
RUN --mount=type=secret,id=ca,required=false \
    set -e; [ -f /run/secrets/ca ] && export PIP_CERT=/run/secrets/ca; \
    pip wheel --no-cache-dir -w /wheels -r /req/requirements.txt

FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HTTP_HOST=0.0.0.0 \
    HTTP_PORT=46601 \
    SMTP_HOST=0.0.0.0 \
    SMTP_PORT=46602 \
    SMTP_FALLBACK_PORT=2526 \
    DB_PATH=/data/ness.sqlite \
    BURN_STORAGE_DIR=/data/burn \
    STORAGE_DIR=/data/storage \
    CONSOLE_STATE_PATH=/data/console_state.json \
    REDTEAM_OUT_DIR=/data/redteam \
    ENTROPY_STATUS_FILE=/run/nessentropy/status.json

WORKDIR /app
COPY requirements.txt /app/requirements.txt
RUN --mount=type=bind,from=wheels,source=/wheels,target=/wheels \
    pip install --no-cache-dir --no-index --find-links=/wheels -r /app/requirements.txt

COPY . /app
RUN groupadd -g 6200 ness && useradd -u 6200 -g ness -d /data -M -s /usr/sbin/nologin ness \
 && install -d -o ness -g ness -m 0750 /data \
 && python -m compileall -q /app >/dev/null \
 && chmod -R a+rX /app

USER ness
EXPOSE 46601/tcp 46602/tcp
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import urllib.request,sys; r=urllib.request.urlopen('http://127.0.0.1:%s/console' % __import__('os').environ.get('HTTP_PORT', '46601'), timeout=4); sys.exit(0 if r.status == 200 else 1)"]
CMD ["python", "app.py"]
