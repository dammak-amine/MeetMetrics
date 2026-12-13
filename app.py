"""FastAPI web adapter for the existing local audio application."""
import os
os.environ.setdefault("MPLBACKEND", "Agg")

import asyncio
import re
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from transcribe import BASE_DIR, TRANSCRIPTS_DIR, format_time, load_model, transcribe_file
from identify import PEOPLE_DIR, SR, MIN_SEGMENT_SEC, load_embedder, build_voiceprints, embed, identify
from vad_web import process_vad

RECORDINGS_DIR = BASE_DIR / "recordings"
VAD_DIR = BASE_DIR / "vad_output"
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "200"))
MAX_DURATION_SECONDS = int(os.getenv("MAX_AUDIO_SECONDS", "7200"))
ALLOWED_EXTENSIONS = {".wav", ".flac", ".ogg"}
SPEAKER_RE = re.compile(r"^[\w -]{1,64}$", re.UNICODE)
if MAX_UPLOAD_MB < 1 or MAX_DURATION_SECONDS < 1:
    raise RuntimeError("MAX_UPLOAD_MB and MAX_AUDIO_SECONDS must be positive integers.")
MODEL_LOCK = threading.Lock()
ASR = None
EMBEDDER = None
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="audio-job")
jobs = {}
jobs_lock = threading.Lock()
app = FastAPI(title="Audio Workbench", version="1.0")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.get("/")
def index():
    return FileResponse(BASE_DIR / "static" / "index.html")


def _asr():
    global ASR
    with MODEL_LOCK:
        if ASR is None:
            ASR = load_model()
    return ASR


def _speaker_model():
    global EMBEDDER
    with MODEL_LOCK:
        if EMBEDDER is None:
            EMBEDDER = load_embedder()
    return EMBEDDER


def _validated_audio(path: Path):
    try:
        info = sf.info(str(path))
    except Exception as exc:
        raise HTTPException(415, "Unsupported or invalid audio content. Upload WAV, FLAC, or OGG audio.") from exc
    expected_format = {".wav": "WAV", ".flac": "FLAC", ".ogg": "OGG"}.get(path.suffix.lower())
    if info.format != expected_format:
        raise HTTPException(415, "Audio extension does not match the file format.")
    if (info.frames <= 0 or info.samplerate < 8000 or info.samplerate > 192000
            or info.channels < 1 or info.channels > 2):
        raise HTTPException(415, "Audio must have a supported sample rate and one or two channels.")
    if not np.isfinite(info.duration) or info.duration > MAX_DURATION_SECONDS:
        raise HTTPException(413, f"Audio must be non-empty and no longer than {MAX_DURATION_SECONDS} seconds.")
    decoded_frames = 0
    try:
        with sf.SoundFile(str(path)) as audio:
            while True:
                block = audio.read(65536, dtype="float32", always_2d=True)
                if not len(block):
                    break
                decoded_frames += len(block)
                if not np.isfinite(block).all():
                    raise HTTPException(415, "Audio contains invalid sample values.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(415, "Audio content could not be fully decoded.") from exc
    if decoded_frames != info.frames:
        raise HTTPException(415, "Audio file is incomplete or malformed.")
    return info


async def _save_upload(upload: UploadFile, target_dir: Path):
    ext = Path(upload.filename or "").suffix.lower()
    target_dir.mkdir(parents=True, exist_ok=True)
    name = f"web_{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:12]}{ext}"
    path = target_dir / name
    size = 0
    try:
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(415, "Supported formats: WAV, FLAC, OGG.")
        with path.open("xb") as out:
            while chunk := await upload.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_MB * 1024 * 1024:
                    raise HTTPException(413, f"Maximum upload size is {MAX_UPLOAD_MB} MB.")
                out.write(chunk)
        info = await asyncio.to_thread(_validated_audio, path)
        return path, info
    except Exception:
        path.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()


def _run_job(job_id, audio_path, operations):
    with jobs_lock:
        jobs[job_id]["status"] = "running"
    try:
        result = {"recording": audio_path.name, "operations": {}}
        if "transcription" in operations or "identification" in operations:
            segments, info = transcribe_file(_asr(), audio_path)
            op = {"language": getattr(info, "language", None),
                  "language_probability": getattr(info, "language_probability", None),
                  "duration": getattr(info, "duration", None), "segments": segments}
            if "identification" in operations:
                encoder = _speaker_model()
                voiceprints = build_voiceprints(encoder)
                audio, _ = librosa.load(str(audio_path), sr=SR, mono=True)
                for seg in segments:
                    piece = audio[int(seg["start"] * SR):int(seg["end"] * SR)]
                    if len(piece) < MIN_SEGMENT_SEC * SR or not voiceprints:
                        seg["speaker"], seg["score"] = "Unknown", 0.0
                    else:
                        seg["speaker"], seg["score"] = identify(embed(encoder, piece), voiceprints)
            result["operations"]["transcription"] = op
            if "identification" in operations:
                result["operations"]["identification"] = {"segments": segments}
                TRANSCRIPTS_DIR.mkdir(exist_ok=True)
                suffix = "_named" if "identification" in operations else ""
                rows = []
                for seg in segments:
                    if "identification" in operations:
                        rows.append(f"[{format_time(seg['start'])}] {seg.get('speaker', 'Unknown')}: {seg['text']}")
                    else:
                        rows.append(f"[{format_time(seg['start'])} -> {format_time(seg['end'])}] {seg['text']}")
                base = TRANSCRIPTS_DIR / f"{audio_path.stem}{suffix}.txt"
                out = base
                while True:
                    try:
                        with out.open("x", encoding="utf-8") as transcript:
                            transcript.write("\n".join(rows))
                        break
                    except FileExistsError:
                        out = TRANSCRIPTS_DIR / f"{base.stem}_{uuid.uuid4().hex}.txt"
                result["operations"]["transcription"]["transcript_file"] = out.name
        if "vad" in operations:
            result["operations"]["vad"] = process_vad(audio_path, VAD_DIR)
        with jobs_lock:
            jobs[job_id].update(status="completed", result=result)
    except Exception as exc:
        with jobs_lock:
            jobs[job_id].update(status="failed", error=str(exc) or type(exc).__name__)


class JobRequest(BaseModel):
    recording_id: str
    operations: list[str] = ["transcription", "identification", "vad"]


@app.get("/api/health")
def health():
    return {"status": "ok", "max_upload_mb": MAX_UPLOAD_MB,
            "max_audio_seconds": MAX_DURATION_SECONDS,
            "features": ["recording", "upload", "transcription", "identification", "vad", "enrollment"]}


@app.get("/api/dashboard")
def dashboard():
    RECORDINGS_DIR.mkdir(exist_ok=True)
    TRANSCRIPTS_DIR.mkdir(exist_ok=True)
    PEOPLE_DIR.mkdir(exist_ok=True)
    people = sorted(p.name for p in PEOPLE_DIR.iterdir() if p.is_dir() and any(p.glob("*.wav")))
    return {"status": "ok", "speaker_count": len(people), "speakers": people,
            "recordings": sorted((p.name for p in RECORDINGS_DIR.iterdir()
                                  if p.is_file() and p.suffix.lower() in ALLOWED_EXTENSIONS), reverse=True)[:8],
            "transcripts": sorted((p.name for p in TRANSCRIPTS_DIR.glob("*.txt")), reverse=True)[:8]}


@app.post("/api/audio/upload")
async def upload_audio(file: UploadFile = File(...)):
    path, info = await _save_upload(file, RECORDINGS_DIR)
    return {"recording_id": path.name, "size_bytes": path.stat().st_size, "duration": info.duration}


@app.post("/api/jobs")
def create_job(req: JobRequest):
    if not req.recording_id or Path(req.recording_id).name != req.recording_id:
        raise HTTPException(400, "Invalid recording identifier.")
    path = RECORDINGS_DIR / req.recording_id
    recording_root = RECORDINGS_DIR.resolve()
    if (not path.is_file() or path.suffix.lower() not in ALLOWED_EXTENSIONS
            or recording_root not in path.resolve().parents):
        raise HTTPException(404, "Recording not found.")
    allowed = {"transcription", "identification", "vad"}
    if not req.operations or set(req.operations) - allowed:
        raise HTTPException(400, "Select transcription, identification, and/or vad.")
    job_id = uuid.uuid4().hex
    with jobs_lock:
        jobs[job_id] = {"id": job_id, "status": "queued"}
    executor.submit(_run_job, job_id, path, set(req.operations))
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    with jobs_lock:
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "Job not found.")
        return dict(job)


@app.get("/api/speakers")
def list_speakers():
    PEOPLE_DIR.mkdir(exist_ok=True)
    return {"speakers": [{"name": p.name, "sample_count": len(list(p.glob("*.wav")))}
                          for p in sorted(PEOPLE_DIR.iterdir()) if p.is_dir() and any(p.glob("*.wav"))]}


@app.post("/api/speakers/enroll")
async def enroll_speaker(name: str = Form(...), files: list[UploadFile] = File(...)):
    name = name.strip()
    if not SPEAKER_RE.fullmatch(name) or name in {".", ".."}:
        raise HTTPException(400, "Use 1–64 letters, numbers, spaces, underscores, or hyphens for the speaker name.")
    if not files:
        raise HTTPException(400, "Upload at least one audio sample.")
    if any(Path(upload.filename or "").suffix.lower() != ".wav" for upload in files):
        raise HTTPException(415, "Enrollment samples must be WAV files.")
    people_root = PEOPLE_DIR.resolve()
    folder = people_root / name
    if people_root not in folder.resolve().parents:
        raise HTTPException(400, "Invalid speaker directory.")
    folder.mkdir(parents=True, exist_ok=True)
    saved = []
    try:
        for upload in files:
            sample, _ = await _save_upload(upload, folder)
            saved.append(sample.name)
    except Exception:
        # Keep already validated samples: enrollment is additive and never removes user data.
        raise
    return {"speaker": name, "saved_samples": saved}


@app.get("/api/files/{kind}/{filename}")
def get_file(kind: str, filename: str):
    directories = {"recordings": RECORDINGS_DIR, "transcripts": TRANSCRIPTS_DIR,
                   "vad": VAD_DIR}
    if kind not in directories or Path(filename).name != filename:
        raise HTTPException(404, "File not found.")
    root = directories[kind].resolve()
    path = (root / filename).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(404, "File not found.")
    if kind == "recordings" and path.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise HTTPException(404, "File not found.")
    if kind == "transcripts" and path.suffix.lower() != ".txt":
        raise HTTPException(404, "File not found.")
    if kind == "vad" and path.suffix.lower() != ".png":
        raise HTTPException(404, "File not found.")
    return FileResponse(path)


@app.get("/api/vad-segments/{segment_directory}/{filename}")
def get_vad_segment(segment_directory: str, filename: str):
    if Path(segment_directory).name != segment_directory or not re.fullmatch(r"[\w-]+", segment_directory) or Path(filename).name != filename or not re.fullmatch(r"segment_\d+\.wav", filename):
        raise HTTPException(404, "File not found.")
    root = (VAD_DIR / segment_directory).resolve()
    path = (root / filename).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(404, "File not found.")
    return FileResponse(path, media_type="audio/wav")
