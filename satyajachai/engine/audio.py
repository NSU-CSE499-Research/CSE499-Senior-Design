"""আমাদের ট্রেন করা XLS-R মডেল দিয়ে অডিও বিশ্লেষণ।
ট্রেনিংয়ের মতোই: 16kHz mono, 4s উইন্ডো, প্রতি ক্লিপে zero-mean/unit-var normalize।"""
import numpy as np
import soundfile as sf
import torch
from transformers import Wav2Vec2ForSequenceClassification

SR = 16000
WIN = 4.0


def read_wav(path):
    x, sr = sf.read(path, dtype="float32", always_2d=False)
    if x.ndim > 1:
        x = x.mean(axis=1)
    assert sr == SR, f"16kHz দরকার, পাওয়া গেছে {sr}"
    return x


def is_silent(seg, thr=0.005):
    return float(np.sqrt(np.mean(seg ** 2))) < thr


class AudioEngine:
    params = "৩০ কোটি"          # XLS-R 300M

    def __init__(self, model_dir, device=None):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model = Wav2Vec2ForSequenceClassification.from_pretrained(model_dir).to(self.device).eval()
        labels = {int(i): str(l).lower() for i, l in self.model.config.id2label.items()}
        self.fake_idx = next((i for i, l in labels.items() if "fake" in l), 1)

    def _score(self, segs):
        x = torch.from_numpy(np.stack(segs)).float().to(self.device)
        x = (x - x.mean(1, keepdim=True)) / torch.sqrt(x.var(1, keepdim=True) + 1e-7)
        with torch.inference_mode():
            logits = self.model(x).logits
        return torch.softmax(logits.float(), -1)[:, self.fake_idx].cpu().numpy()

    def score_chunk(self, x):
        """লাইভ মাইকের জন্য: একটা টুকরো (16kHz float32) → fake_score বা None (নীরব হলে)।"""
        x = np.asarray(x, dtype=np.float32)
        if len(x) < SR // 2 or is_silent(x):
            return None
        W = int(WIN * SR)
        if len(x) < W:
            x = np.tile(x, int(np.ceil(W / len(x))))[:W]
        return round(float(self._score([x[-W:]])[0]), 4)

    def analyze_array(self, x, win=WIN, hop=2.0, batch=8):
        """রিটার্ন: [{start, end, fake_score}] — নীরব উইন্ডোতে None।"""
        W, H = int(win * SR), int(hop * SR)
        if len(x) == 0:
            return []
        if len(x) < W:
            x = np.tile(x, int(np.ceil(W / len(x))))[:W]
        starts = list(range(0, len(x) - W + 1, H))
        if starts[-1] + W < len(x):
            starts.append(len(x) - W)
        out, todo = [], []
        for s in starts:
            seg = x[s:s + W]
            row = {"start": round(s / SR, 2), "end": round((s + W) / SR, 2), "fake_score": None}
            out.append(row)
            if not is_silent(seg):
                todo.append((row, seg))
        for i in range(0, len(todo), batch):
            chunk = todo[i:i + batch]
            for (row, _), sc in zip(chunk, self._score([s for _, s in chunk])):
                row["fake_score"] = round(float(sc), 4)
        return out

    def analyze(self, wav_path, **kw):
        return self.analyze_array(read_wav(wav_path), **kw)


def envelope(x, n=400):
    """ওয়েভফর্ম আঁকার জন্য n টা পিক মান।"""
    if len(x) == 0:
        return []
    k = int(np.ceil(len(x) / n))
    pad = np.pad(np.abs(x), (0, k * n - len(x)))
    e = pad.reshape(n, k).max(1)
    return [round(float(v), 3) for v in e / (e.max() + 1e-8)]
