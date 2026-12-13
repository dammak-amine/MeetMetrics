#lcode hedha bch yrecordi lmeet kemel (te55ter wa9tech tebda w wa9tech t9oss)
import queue
from datetime import datetime
from pathlib import Path

import numpy as np
import sounddevice as sd
import soundfile as sf

SR = 16000
CHANNELS = 1
def record_until_enter(sr=SR):
    q = queue.Queue()

    def callback(indata, frames, time, status):
        if status:
            print(status)
        q.put(indata.copy())

    input("Press Enter to START recording...")
    with sd.InputStream(samplerate=sr, channels=CHANNELS,
                        dtype="float32", callback=callback):
        print("Recording... press Enter to STOP.")
        input()

    chunks = []
    while not q.empty():
        chunks.append(q.get())
    if not chunks:
        return np.zeros(0, dtype="float32")
    return np.concatenate(chunks, axis=0).flatten()


def save_recording(audio, folder="recordings", sr=SR):
    out_dir = Path(folder)
    out_dir.mkdir(parents=True, exist_ok=True)
    name = datetime.now().strftime("meeting_%Y%m%d_%H%M%S.wav")
    path = out_dir / name
    sf.write(path, audio, sr)
    return path


if __name__ == "__main__":
    audio = record_until_enter()
    print(f"Recorded {len(audio) / SR:.1f} seconds")
    if len(audio) > 0:
        print("Saved to", save_recording(audio))