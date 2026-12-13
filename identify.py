from pathlib import Path

import numpy as np
import torch
import librosa
from speechbrain.inference.speaker import EncoderClassifier
from speechbrain.utils.fetching import LocalStrategy

BASE_DIR = Path(__file__).resolve().parent
PEOPLE_DIR = BASE_DIR / "people"
MODEL_DIR = Path.home() / ".cache" / "ecapa_speaker_model"

SR = 16000
THRESHOLD = 0.30          # below this similarity -> "Unknown" (tune on your data)
MIN_SEGMENT_SEC = 1.0     # shorter segments give unreliable voiceprints


def load_embedder():
    return EncoderClassifier.from_hparams(
        source="speechbrain/spkrec-ecapa-voxceleb",
        savedir=str(MODEL_DIR),
        run_opts={"device": "cpu"},
        local_strategy=LocalStrategy.COPY,    # Windows: avoid symlink problems
    )


def embed(classifier, audio):
    """audio: 1D float32 numpy array at 16 kHz -> normalized 192-d vector."""
    signal = torch.from_numpy(audio).float().unsqueeze(0)    # shape (1, samples)
    with torch.no_grad():
        emb = classifier.encode_batch(signal)
    emb = emb.squeeze().cpu().numpy()
    return emb / np.linalg.norm(emb)


def build_voiceprints(classifier, people_dir=PEOPLE_DIR):
    voiceprints = {}
    for person_dir in sorted(people_dir.iterdir()):
        if not person_dir.is_dir():
            continue
        embs = []
        for wav in sorted(person_dir.glob("*.wav")):
            audio, _ = librosa.load(wav, sr=SR, mono=True)
            audio, _ = librosa.effects.trim(audio, top_db=30)
            if len(audio) < MIN_SEGMENT_SEC * SR:
                print(f"Skipped (too short): {wav.name}")
                continue
            embs.append(embed(classifier, audio))
        if embs:
            vp = np.mean(embs, axis=0)
            voiceprints[person_dir.name] = vp / np.linalg.norm(vp)
            print(f"Voiceprint for {person_dir.name}: {len(embs)} clip(s)")
    return voiceprints


def identify(emb, voiceprints, threshold=THRESHOLD):
    scores = {name: float(np.dot(emb, vp)) for name, vp in voiceprints.items()}
    best = max(scores, key=scores.get)
    if scores[best] < threshold:
        return "Unknown", scores[best]
    return best, scores[best]


if __name__ == "__main__":
    # Sanity test: how similar is each enrolled clip to each person's voiceprint?
    clf = load_embedder()
    vps = build_voiceprints(clf)
    names = list(vps)
    print("\nSimilarity of each clip to each voiceprint:")
    print(f"{'clip':<22}" + "".join(f"{n:>10}" for n in names))
    for wav in sorted(PEOPLE_DIR.rglob("*.wav")):
        audio, _ = librosa.load(wav, sr=SR, mono=True)
        e = embed(clf, audio)
        print(f"{wav.name:<22}" + "".join(f"{float(np.dot(e, vps[n])):>10.2f}" for n in names))