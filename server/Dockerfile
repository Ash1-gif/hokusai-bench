FROM python:3.12-slim
WORKDIR /app
COPY live_server.py dashboard.html ./
ENV DATA_DIR=/data PORT=8000 PYTHONUNBUFFERED=1
RUN useradd -r -u 10001 live && mkdir -p /data && chown live /data
USER live
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["python", "live_server.py"]
