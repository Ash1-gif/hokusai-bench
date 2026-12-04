FROM python:3.12-slim
WORKDIR /app
COPY live_server.py dashboard.html ./
ENV DATA_DIR=/data PORT=8000 PYTHONUNBUFFERED=1
# Runs as root inside the container: Coolify mounts /data owned by root, a separate user could not write there.
RUN mkdir -p /data
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["python", "live_server.py"]
