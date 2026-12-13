# Audio Workbench Web application

This web layer uses the existing `transcribe.py` and `identify.py` implementations and a headless adapter containing the same Librosa VAD interval logic. Original local scripts remain available. Browser microphone access is used for web recordings; Docker does not need a host microphone device.

## Run with Docker Compose

From this project directory:

```sh
APP_UID="$(id -u)" APP_GID="$(id -g)" docker compose up --build -d
```

Open **http://localhost:8000**. API documentation is at **http://localhost:8000/docs**. To change the port or limits, set `WEB_PORT`, `MAX_UPLOAD_MB`, or `MAX_AUDIO_SECONDS` in the shell or a local `.env` file. Defaults: port 8000, 200 MB, and two hours.

The first transcription or speaker-identification request downloads its model if not already cached. The container needs outbound internet access for that initial download. Model caches persist in the Compose `model_cache` volume. Inference uses CPU and a single queued worker to limit resource use.

The process runs as a non-root UID. Compose defaults to UID/GID 1000; set `APP_UID` and `APP_GID` to the owning host user's IDs so the bind-mounted data directories remain writable. Existing project directories are mounted directly and are not replaced by container copies.

## API

- `GET /api/health` — service and configured limits.
- `GET /api/dashboard` — speaker count and recent recordings/transcripts.
- `POST /api/audio/upload` — multipart field `file`; saves an audio recording and returns its `recording_id`.
- `POST /api/jobs` — JSON `{ "recording_id": "...", "operations": ["transcription", "identification", "vad"] }`; returns a job ID.
- `GET /api/jobs/{job_id}` — queued/running/completed/failed status and results.
- `GET /api/speakers` — enrolled speaker names and WAV sample counts.
- `POST /api/speakers/enroll` — multipart `name` and one or more WAV `files`; samples are additive.
- `GET /api/files/{recordings|transcripts|vad}/{filename}` — controlled access to recordings, transcript text, or VAD plots.
- `GET /api/vad-segments/{segment_directory}/{filename}` — generated VAD audio segment.

Only WAV, FLAC, and OGG audio are accepted for uploads; enrollment samples must be WAV. Browser microphone audio is encoded to WAV before upload. Private speaker samples are not exposed through HTTP.

## Data, stop, and backup

Stop with `docker compose down`; start again with `docker compose up -d`. Recordings, transcripts, VAD outputs, and speaker samples remain in the project folders. The model cache is a named Docker volume. Back up those four folders and the named `model_cache` volume. Find the exact volume name with `docker volume ls`; Compose project naming controls its prefix.
