"""Headless web adapter for the existing Librosa VAD procedure."""
import os
os.environ.setdefault("MPLBACKEND", "Agg")

from pathlib import Path
import uuid

import librosa
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import soundfile as sf

SR = 16000
TOP_DB = 30
MIN_PAUSE = 0.5
MIN_SPEECH = 0.3


def merge_intervals(intervals, sr=SR, min_pause=MIN_PAUSE, min_speech=MIN_SPEECH):
    merged = []
    for start, end in intervals:
        if merged and (start - merged[-1][1]) / sr < min_pause:
            merged[-1][1] = end
        else:
            merged.append([start, end])
    return [(s, e) for s, e in merged if (e - s) / sr >= min_speech]


def process_vad(audio_path: Path, output_root: Path):
    y, sr = librosa.load(str(audio_path), sr=SR, mono=True)
    if not len(y):
        raise ValueError("The audio file is empty.")
    raw = librosa.effects.split(y, top_db=TOP_DB)
    intervals = merge_intervals(raw.tolist(), sr)
    output_root.mkdir(parents=True, exist_ok=True)
    while True:
        output_stem = f"{audio_path.stem}_{uuid.uuid4().hex}"
        segment_dir = output_root / output_stem
        plot_path = output_root / f"{output_stem}_vad.png"
        try:
            segment_dir.mkdir()
        except FileExistsError:
            continue
        try:
            with plot_path.open("xb"):
                pass
        except FileExistsError:
            segment_dir.rmdir()
            continue
        break
    t = np.arange(len(y)) / sr
    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(t, y, linewidth=0.5)
    for start, end in intervals:
        ax.axvspan(start / sr, end / sr, color="green", alpha=0.3)
    ax.set(xlabel="Time (s)", ylabel="Amplitude",
           title=f"{audio_path.name}: detected speech segments (top_db={TOP_DB})")
    fig.tight_layout()
    fig.savefig(plot_path, dpi=150)
    plt.close(fig)

    segments = []
    for i, (start, end) in enumerate(intervals, start=1):
        name = f"segment_{i:02d}.wav"
        sf.write(segment_dir / name, y[start:end], sr)
        segments.append({"index": i, "start": start / sr, "end": end / sr,
                         "duration": (end - start) / sr, "file": name})
    return {"duration": len(y) / sr, "speech_duration": sum(e-s for s, e in intervals) / sr,
            "segments": segments, "plot": plot_path.name, "segment_directory": segment_dir.name}
