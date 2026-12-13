FROM python:3.11-slim-bookworm
ARG APP_UID=1000
ARG APP_GID=1000
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MPLBACKEND=Agg HOME=/home/app HF_HOME=/home/app/.cache/huggingface XDG_CACHE_HOME=/home/app/.cache
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libsndfile1 libportaudio2 portaudio19-dev gcc g++ \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --gid ${APP_GID} app && useradd --uid ${APP_UID} --gid app --create-home --shell /usr/sbin/nologin app \
 && mkdir -p /app/recordings /app/transcripts /app/vad_output /app/people /home/app/.cache \
 && chown -R app:app /app /home/app
WORKDIR /app
COPY requirements-web.txt ./requirements-web.txt
RUN python -m pip install --no-cache-dir --upgrade pip==24.3.1 \
 && python -m pip install --no-cache-dir torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cpu \
 && python -m pip install --no-cache-dir -r requirements-web.txt
COPY --chown=app:app app.py transcribe.py identify.py vad_web.py ./
COPY --chown=app:app static/ ./static/
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30m --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
