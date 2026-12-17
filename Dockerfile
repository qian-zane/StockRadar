FROM python:3.13-slim
WORKDIR /app
RUN useradd --uid 10001 --create-home radar && mkdir data && chown radar data && python -c "import zoneinfo; zoneinfo.ZoneInfo('America/New_York')"
COPY radar.py engine.py sources.py probe.py popular.txt dashboard.html style.css app.js ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 BIND=0.0.0.0
USER radar
EXPOSE 8765
HEALTHCHECK --interval=10s --timeout=4s --retries=4 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/health',timeout=3)"
CMD ["python","radar.py"]
