FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY brefin ./brefin
COPY manifest ./manifest

RUN useradd --create-home --shell /usr/sbin/nologin brefin && mkdir -p /data && chown brefin:brefin /data
USER brefin

EXPOSE 8799
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8799/health')"

CMD ["python3", "-m", "brefin.cli", "--host", "0.0.0.0", "--port", "8799"]
