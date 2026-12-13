import sys
from pathlib import Path
import librosa
from faster_whisper import WhisperModel

BASE_DIR = Path(__file__).resolve().parent
RECORDINGS_DIR = BASE_DIR / "recordings"
PEOPLE_DIR = BASE_DIR / "people"
TRANSCRIPTS_DIR = BASE_DIR / "transcripts"

MODEL_SIZE = "base"      # "base" (fast) or "small" (more accurate)
LANGUAGE = None          # None = auto-detect, or "fr", "en", "ar"


def latest_recording(folder=RECORDINGS_DIR):
    files = list(folder.glob("*.wav"))
    if not files:
        raise SystemExit(f"No WAV file in '{folder}'.")
    return max(files, key=lambda f: f.stat().st_mtime)


def resolve_path(arg):
    p = Path(arg)
    if p.exists():
        return p
    for base in (BASE_DIR, RECORDINGS_DIR):
        if (base / arg).exists():
            return base / arg
    matches = list(PEOPLE_DIR.rglob(arg))
    if matches:
        return matches[0]
    raise SystemExit(f"File not found: {arg}")


def format_time(seconds):
    minutes, secs = divmod(int(seconds), 60)
    return f"{minutes:02d}:{secs:02d}"


def load_model(size=MODEL_SIZE):
    return WhisperModel(size, device="cpu", compute_type="int8")


def transcribe_file(model, path, language=LANGUAGE):
    audio, _ = librosa.load(str(path), sr=16000, mono=True)   # float32 array at 16 kHz
    segments, info = model.transcribe(
        audio,
        language=language,
        beam_size=5,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
    )
    results = []
    for seg in segments:
        results.append({
            "start": seg.start,
            "end": seg.end,
            "text": seg.text.strip(),
        })
    return results, info


if __name__ == "__main__":
    path = resolve_path(sys.argv[1]) if len(sys.argv) > 1 else latest_recording()
    print("File:", path)

    print(f"Loading model '{MODEL_SIZE}' (the first run downloads it)...")
    model = load_model()

    results, info = transcribe_file(model, path)
    print(f"Detected language: {info.language} ({info.language_probability:.0%})")
    print(f"Audio duration: {info.duration:.1f} s\n")

    lines = []
    for r in results:
        line = f"[{format_time(r['start'])} -> {format_time(r['end'])}] {r['text']}"
        print(line)
        lines.append(line)

    TRANSCRIPTS_DIR.mkdir(exist_ok=True)
    out_file = TRANSCRIPTS_DIR / f"{path.stem}.txt"
    out_file.write_text("\n".join(lines), encoding="utf-8")
    print("\nSaved to", out_file)