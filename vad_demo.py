import sys
from pathlib import Path
import soundfile as sf
import numpy as np
import librosa
import matplotlib.pyplot as plt

BASE_DIR = Path(__file__).resolve().parent
RECORDINGS_DIR = BASE_DIR / "recordings"
PEOPLE_DIR = BASE_DIR / "people"
OUTPUT_DIR = BASE_DIR / "vad_output"

SR = 16000
TOP_DB = 30          # silence threshold, in dB below the loudest point
MIN_PAUSE = 0.5      # pauses shorter than this (s) don't split a segment
MIN_SPEECH = 0.3     # segments shorter than this (s) are dropped


def latest_recording(folder=RECORDINGS_DIR):
    files = list(folder.glob("*.wav"))
    if not files:
        raise SystemExit(f"No WAV file in '{folder}'. Record one or pass a file name.")
    return max(files, key=lambda f: f.stat().st_mtime)   # most recently modified


def resolve_path(arg):
    """Accept a full path, a path relative to the project, or just a file name."""
    p = Path(arg)
    if p.exists():
        return p
    for base in (BASE_DIR, RECORDINGS_DIR):
        if (base / arg).exists():
            return base / arg
    matches = list(PEOPLE_DIR.rglob(arg))                 # search inside people/
    if matches:
        return matches[0]
    raise SystemExit(f"File not found: {arg}")


def merge_intervals(intervals, sr, min_pause=MIN_PAUSE, min_speech=MIN_SPEECH):
    merged = []
    for start, end in intervals:
        if merged and (start - merged[-1][1]) / sr < min_pause:
            merged[-1][1] = end              # small pause: extend previous segment
        else:
            merged.append([start, end])      # real pause: start a new segment
    return [(s, e) for s, e in merged if (e - s) / sr >= min_speech]


path = resolve_path(sys.argv[1]) if len(sys.argv) > 1 else latest_recording()
print("File:", path)

y, sr = librosa.load(path, sr=SR, mono=True)
if len(y) == 0:
    raise SystemExit("The file is empty.")
duration = len(y) / sr
print(f"Duration: {duration:.1f} s")

raw = librosa.effects.split(y, top_db=TOP_DB)
segments = merge_intervals(raw.tolist(), sr)
print(f"Raw intervals: {len(raw)} | After merging: {len(segments)}")

for i, (s, e) in enumerate(segments, start=1):
    print(f"Segment {i}: {s / sr:6.2f} s -> {e / sr:6.2f} s  ({(e - s) / sr:.2f} s)")

speech_time = sum(e - s for s, e in segments) / sr
print(f"Speech: {speech_time:.1f} s of {duration:.1f} s ({100 * speech_time / duration:.0f}%)")

t = np.arange(len(y)) / sr
plt.figure(figsize=(12, 4))
plt.plot(t, y, linewidth=0.5)
for s, e in segments:
    plt.axvspan(s / sr, e / sr, color="green", alpha=0.3)
plt.xlabel("Time (s)")
plt.ylabel("Amplitude")
plt.title(f"{path.name}: detected speech segments (top_db={TOP_DB})")
plt.tight_layout()

OUTPUT_DIR.mkdir(exist_ok=True)
fig_path = OUTPUT_DIR / f"{path.stem}_vad.png"
plt.savefig(fig_path, dpi=150)
print("Plot saved to", fig_path)

#el code li louta bch y9os w ysajal  el tasjil bch ywalli des sequences continues mta3 speech kol wa7da fi wav file
seg_dir = OUTPUT_DIR / path.stem
seg_dir.mkdir(parents=True, exist_ok=True)

for i, (s, e) in enumerate(segments, start=1):
    piece = y[s:e]                                   # cut this part of the audio
    sf.write(seg_dir / f"segment_{i:02d}.wav", piece, sr)

print(f"{len(segments)} segments saved in", seg_dir)
plt.show()