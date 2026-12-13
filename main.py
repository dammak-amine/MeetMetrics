import sys

import librosa

from transcribe import (load_model as load_asr, transcribe_file, format_time,
                        latest_recording, resolve_path, TRANSCRIPTS_DIR)
from identify import (load_embedder, build_voiceprints, embed, identify,
                      SR, MIN_SEGMENT_SEC)

path = resolve_path(sys.argv[1]) if len(sys.argv) > 1 else latest_recording()
print("File:", path)

audio, _ = librosa.load(path, sr=SR, mono=True)

print("Transcribing...")
asr = load_asr()
segments, info = transcribe_file(asr, path)

print("Loading speaker model and voiceprints...")
embedder = load_embedder()
voiceprints = build_voiceprints(embedder)

file_lines = []
for seg in segments:
    s, e = int(seg["start"] * SR), int(seg["end"] * SR)
    piece = audio[s:e]

    if len(piece) < MIN_SEGMENT_SEC * SR:
        name, score = "?", 0.0                      # too short to identify
    else:
        name, score = identify(embed(embedder, piece), voiceprints)

    stamp = format_time(seg["start"])
    print(f"[{stamp}] {name} ({score:.2f}): {seg['text']}")
    file_lines.append(f"[{stamp}] {name}: {seg['text']}")

TRANSCRIPTS_DIR.mkdir(exist_ok=True)
out = TRANSCRIPTS_DIR / f"{path.stem}_named.txt"
out.write_text("\n".join(file_lines), encoding="utf-8")
print("\nSaved to", out)