"""ভিডিও (মুখ) ইঞ্জিন — সব face-swap ডিটেক্টর, একই ইন্টারফেস:
  • SBIEngine   — Self-Blended Images (CVPR 2022, Shiohara & Yamasaki), EfficientNet-B4, FF++ c23-এ ট্রেন।
                  অচেনা face-swap-এ ভালো (Celeb-DF AUC ≈ ৯৩%)। লাইসেন্স: শুধু গবেষণা। ডিফল্ট।
  • DFDCEngine  — DFDC প্রতিযোগিতার ১ম স্থান (Selim Seferbekov, MIT), EfficientNet-B7।
  • Ensemble    — দুটোর গড় (ধীর, কিন্তু স্থির)।
  • ViTEngine   — পুরনো HF ছবি-ক্লাসিফায়ার, শুধু শেষ ভরসা (পরীক্ষামূলক)।
প্রতিটা ইঞ্জিনের নিজস্ব থ্রেশহোল্ড (th) আছে; thresholds.json থাকলে সেটা প্রাধান্য পায় (engine.calibrate)।"""
import base64
import os
import re

import cv2
import numpy as np
import torch

from .faces import FaceDetector

VIDEO_MODEL_ID = "prithivMLmods/Deep-Fake-Detector-v2-Model"
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def to_b64(img_bgr, size=None, q=80):
    if size:
        img_bgr = cv2.resize(img_bgr, (size, size))
    ok, buf = cv2.imencode(".jpg", img_bgr, [cv2.IMWRITE_JPEG_QUALITY, q])
    return "data:image/jpeg;base64," + base64.b64encode(buf).decode()


def rgb_b64(rgb, size=96):
    return to_b64(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), size)


def sample_frames(path, every_sec=1.0, max_frames=60, max_side=1280):
    """রিটার্ন: [(t_sec, BGR ফ্রেম)] — বড় ফ্রেম ছোট করে রাখা হয় (RAM বাঁচাতে)।"""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise RuntimeError("ভিডিও খোলা যায়নি")
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    step = max(1, int(round(fps * every_sec)))
    out, idx = [], 0
    while len(out) < max_frames:
        if not cap.grab():
            break
        if idx % step == 0:
            ok, fr = cap.retrieve()
            if ok:
                s = max_side / max(fr.shape[:2])
                if s < 1:
                    fr = cv2.resize(fr, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
                out.append((idx / fps, fr))
        idx += 1
    cap.release()
    return out


class _Base:
    mean, std = MEAN, STD
    trusted = False                          # True হলে চূড়ান্ত রায়ে ভিডিও স্কোরও ধরা হয়
    th = (0.5, 0.7)                          # (সন্দেহজনক, ডিপফেক)
    margin, every_sec, max_frames, batch = 0.25, 1.0, 60, 8

    def tensor(self, faces):                 # RGB list → model input
        raise NotImplementedError

    def logits_to_fake(self, out):           # model output → fake prob tensor
        raise NotImplementedError

    def score_faces(self, faces):
        with torch.inference_mode():
            return self.logits_to_fake(self.model(self.tensor(faces))).float().cpu().numpy()

    def score_frames(self, frames):
        """BGR ফ্রেম list → (স্কোর list, মুখের ছবি list); মুখ না থাকলে None।"""
        crops = [self.det.crop(f, self.margin) for f in frames]
        scores = [None] * len(frames)
        idx = [i for i, c in enumerate(crops) if c is not None]
        for k in range(0, len(idx), self.batch):
            part = idx[k:k + self.batch]
            for i, s in zip(part, self.score_faces([crops[i] for i in part])):
                scores[i] = round(float(s), 4)
        return scores, crops

    def score_frame(self, frame_bgr):
        """লাইভ ক্যামেরা: একটা ফ্রেম → (fake_score বা None, মুখ পাওয়া গেছে কিনা)।"""
        s, _ = self.score_frames([frame_bgr])
        return s[0], s[0] is not None

    def heatmap(self, face):
        """Saliency: fake স্কোরের gradient কোন পিক্সেলে বেশি → লাল।"""
        x = self.tensor([face]).clone().requires_grad_(True)
        with torch.enable_grad():
            self.logits_to_fake(self.model(x))[0].backward()
        self.model.zero_grad(set_to_none=True)
        g = x.grad[0].abs().amax(0).cpu().numpy()
        g = cv2.GaussianBlur(g, (0, 0), 6)
        g = (g - g.min()) / (g.max() - g.min() + 1e-8)
        heat = cv2.applyColorMap((g * 255).astype(np.uint8), cv2.COLORMAP_JET)
        x0 = self.tensor([face])[0].permute(1, 2, 0).cpu().numpy() * self.std + self.mean
        base = cv2.cvtColor((np.clip(x0, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2BGR)
        return to_b64(cv2.addWeighted(base, 0.55, heat, 0.45, 0))

    def analyze(self, path, n_heat=3, n_thumbs=8, every_sec=None):
        every_sec = every_sec or self.every_sec
        items = sample_frames(path, every_sec, self.max_frames)
        scores, crops = self.score_frames([f for _, f in items])
        out = [{"start": round(t, 2), "end": round(t + every_sec, 2),
                "fake_score": s, "face": s is not None} for (t, _), s in zip(items, scores)]
        todo = [(r, c) for r, c in zip(out, crops) if r["fake_score"] is not None]
        top = sorted(todo, key=lambda rc: -rc[0]["fake_score"])[:n_heat]
        step = max(1, len(todo) // n_thumbs)
        return out, {
            "frames": len(items), "faces": len(todo), "every_sec": every_sec,
            "thumbs": [{"t": r["start"], "score": r["fake_score"], "img": rgb_b64(c)}
                       for r, c in todo[::step][:n_thumbs]],
            "heatmaps": [{"t": r["start"], "score": r["fake_score"], "img": self.heatmap(c)} for r, c in top],
        }


def _load_ckpt(path, model, key=None):
    if not os.path.isfile(path):
        raise FileNotFoundError(f"ওয়েট পাওয়া যায়নি: {path}")
    ck = torch.load(path, map_location="cpu", weights_only=False)        # বিশ্বস্ত উৎস
    sd = ck.get(key, ck) if key else ck.get("state_dict", ck)
    sd = {re.sub(r"^module\.", "", k): v for k, v in sd.items()}
    missing, _ = model.load_state_dict(sd, strict=False)
    missing = [k for k in missing if "num_batches_tracked" not in k]
    if missing:
        raise RuntimeError(f"ওয়েট মেলেনি ({len(missing)}টা key নেই), যেমন: {missing[:3]}")
    return model


# ---------------- SBI (Self-Blended Images) ----------------
class _SBIDetector(torch.nn.Module):
    """mapooon/SelfBlendedImages-এর src/model.py-র গঠন: self.net = EfficientNet-B4, ২ ক্লাস।"""

    def __init__(self):
        super().__init__()
        from efficientnet_pytorch import EfficientNet
        self.net = EfficientNet.from_name("efficientnet-b4", num_classes=2)

    def forward(self, x):
        return self.net(x)


class SBIEngine(_Base):
    name = "SBI EfficientNet-B4 (CVPR 2022, FF++ c23)"
    params = "১.৮ কোটি"
    mean = np.zeros(3, np.float32)
    std = np.ones(3, np.float32)               # SBI ইনপুট শুধু /255, কোনো mean/std নয়
    size, margin, every_sec, max_frames, batch = 380, 1 / 8, 1.0, 60, 8
    trusted, th = True, (0.5, 0.7)

    def __init__(self, weights_path, device=None):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model_id = self.name
        self.model = _load_ckpt(weights_path, _SBIDetector(), key="model").to(self.device).eval()
        self.det = FaceDetector()

    def tensor(self, faces):
        x = np.stack([cv2.resize(f, (self.size, self.size), interpolation=cv2.INTER_LINEAR) for f in faces])
        x = x.astype(np.float32).transpose(0, 3, 1, 2) / 255.
        return torch.from_numpy(np.ascontiguousarray(x)).to(self.device)

    def logits_to_fake(self, out):
        return torch.softmax(out.float(), -1)[:, 1]


# ---------------- DFDC বিজয়ী মডেল ----------------
class _DeepFakeClassifier(torch.nn.Module):
    """selimsef/dfdc_deepfake_challenge-এর training/zoo/classifiers.py-র গঠন।"""

    def __init__(self):
        super().__init__()
        import timm
        self.encoder = timm.create_model("tf_efficientnet_b7", pretrained=False, drop_path_rate=0.2)
        self.avg_pool = torch.nn.AdaptiveAvgPool2d((1, 1))
        self.dropout = torch.nn.Dropout(0.0)
        self.fc = torch.nn.Linear(2560, 1)

    def forward(self, x):
        x = self.encoder.forward_features(x)
        return self.fc(self.dropout(self.avg_pool(x).flatten(1)))


class DFDCEngine(_Base):
    name = "DFDC-1st EfficientNet-B7 (selimsef, MIT)"
    params = "৬.৪ কোটি"
    size, margin, every_sec, max_frames, batch = 380, 1 / 3, 2.0, 60, 4
    trusted, th = True, (0.5, 0.7)

    def __init__(self, weights_path, device=None):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model_id = self.name
        self.model = _load_ckpt(weights_path, _DeepFakeClassifier()).to(self.device).eval()
        self.det = FaceDetector()

    def tensor(self, faces):
        out = []
        for rgb in faces:
            h, w = rgb.shape[:2]
            s = self.size / max(h, w)
            r = cv2.resize(rgb, (max(1, int(w * s)), max(1, int(h * s))),
                           interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
            pad = np.zeros((self.size, self.size, 3), np.uint8)
            y0, x0 = (self.size - r.shape[0]) // 2, (self.size - r.shape[1]) // 2
            pad[y0:y0 + r.shape[0], x0:x0 + r.shape[1]] = r
            out.append((pad.astype(np.float32) / 255. - MEAN) / STD)
        x = np.stack(out).transpose(0, 3, 1, 2)
        return torch.from_numpy(np.ascontiguousarray(x)).to(self.device)

    def logits_to_fake(self, out):
        return torch.sigmoid(out[:, 0])


# ---------------- Ensemble ----------------
class EnsembleEngine(_Base):
    """একাধিক মডেলের গড়। থাম্বনেইল আর হিটম্যাপ প্রথম মডেল থেকে।"""
    trusted = True

    def __init__(self, engines):
        self.engines = engines
        for e in engines[1:]:
            e.det = engines[0].det           # একটাই মুখ শনাক্তকারী
        self.name = " + ".join(e.name.split(" (")[0] for e in engines) + " (গড়)"
        self.model_id = self.name
        self.params = " + ".join(e.params for e in engines)
        self.det = engines[0].det
        self.every_sec = min(e.every_sec for e in engines)
        self.th = engines[0].th

    def score_frames(self, frames):
        res = [e.score_frames(frames) for e in self.engines]
        scores = []
        for i in range(len(frames)):
            v = [r[0][i] for r in res if r[0][i] is not None]
            scores.append(round(float(np.mean(v)), 4) if v else None)
        return scores, res[0][1]

    def heatmap(self, face):
        return self.engines[0].heatmap(face)


# ---------------- পুরনো ViT ----------------
class ViTEngine(_Base):
    params = "৮.৬ কোটি"
    mean = std = np.array([0.5, 0.5, 0.5], np.float32)

    def __init__(self, model_id=VIDEO_MODEL_ID, device=None):
        from transformers import AutoImageProcessor, AutoModelForImageClassification
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.model_id = self.name = model_id
        self.proc = AutoImageProcessor.from_pretrained(model_id)
        hf = AutoModelForImageClassification.from_pretrained(model_id).to(self.device).eval()
        labels = {int(i): str(l).lower() for i, l in hf.config.id2label.items()}
        fi = next((i for i, l in labels.items() if "fake" in l), 1)
        self.model = lambda x: torch.softmax(hf(pixel_values=x).logits.float(), -1)[:, fi]
        self.model.zero_grad = hf.zero_grad
        self.det = FaceDetector()

    def tensor(self, faces):
        return self.proc(images=list(faces), return_tensors="pt")["pixel_values"].to(self.device)

    def logits_to_fake(self, out):
        return out


def load_video_engine(backend="sbi", dfdc_weights=None, vit_id=None, device=None, sbi_weights=None):
    """backend: "sbi" | "dfdc" | "ensemble" | "vit"। যেটা লোড হয় না সেটা বাদ দিয়ে বাকিগুলো চেষ্টা করে।"""
    loaded, errors = {}, {}
    want = ["sbi", "dfdc"] if backend == "ensemble" else [backend] + [b for b in ("sbi", "dfdc") if b != backend]
    for b in want:
        if b == "vit":
            continue
        try:
            loaded[b] = SBIEngine(sbi_weights, device) if b == "sbi" else DFDCEngine(dfdc_weights, device)
        except Exception as e:
            errors[b] = e
            print(f"⚠ {b.upper()} মডেল লোড হয়নি: {e}")
        if backend != "ensemble" and loaded:
            break
    if backend == "ensemble" and len(loaded) == 2:
        return EnsembleEngine([loaded["sbi"], loaded["dfdc"]])
    if loaded:
        return next(iter(loaded.values()))
    print("⚠ কোনো face-swap মডেল নেই → পুরনো ViT (পরীক্ষামূলক)")
    return ViTEngine(vit_id or VIDEO_MODEL_ID, device)
