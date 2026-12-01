"""সত্যযাচাই ইঞ্জিন: Analyzer(audio_model_dir).analyze(path) → রিপোর্ট dict (JSON-যোগ্য)।
রিপোর্টে 'pipeline' অংশে প্রতিটা ধাপের আসল তথ্য ও সময় থাকে (UI-র "ভেতরে কী হচ্ছে" প্যানেলের জন্য)।"""
import datetime as dt
import hashlib
import os
import tempfile
import time
import uuid

from . import fuse, media


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class Analyzer:
    def __init__(self, audio_model_dir, video_model_id=None, device=None,
                 video_backend="sbi", dfdc_weights=None, sbi_weights=None):
        media.check_ffmpeg()
        self.audio_model_dir = audio_model_dir
        self.video_model_id = video_model_id
        self.video_backend = video_backend
        self.dfdc_weights = dfdc_weights or os.path.join(
            os.path.dirname(os.path.abspath(audio_model_dir)), "dfdc",
            "final_999_DeepFakeClassifier_tf_efficientnet_b7_ns_0_23")
        self.sbi_weights = sbi_weights or os.path.join(
            os.path.dirname(os.path.abspath(audio_model_dir)), "sbi", "FFc23.tar")
        self.device = device
        self._audio = self._video = None

    @property
    def audio(self):
        if self._audio is None:
            from .audio import AudioEngine
            self._audio = AudioEngine(self.audio_model_dir, self.device)
        return self._audio

    @property
    def video(self):
        if self._video is None:
            from .video import load_video_engine
            self._video = load_video_engine(self.video_backend, self.dfdc_weights,
                                            self.video_model_id, self.device, self.sbi_weights)
        return self._video

    @property
    def video_th(self):
        """ক্যালিব্রেট করা থাকলে সেটা, নইলে ইঞ্জিনের নিজস্ব থ্রেশহোল্ড।"""
        return fuse.CALIBRATED.get("video") or self.video.th

    def analyze(self, path, name=None):
        from .audio import envelope, read_wav
        t0 = time.time()
        steps = []

        def step(title, detail, t):
            steps.append({"title": title, "detail": detail, "ms": int((time.time() - t) * 1000)})

        t = time.time()
        kind = media.kind_of(path)
        info = media.probe(path)
        digest = sha256(path)
        step("ফাইল পরীক্ষা", f"{'ভিডিও' if kind == 'video' else 'অডিও'} · {info['duration']:.1f} সেকেন্ড · "
             f"SHA-256 {digest[:12]}…", t)

        audio_part = video_part = None
        wave = []
        if info["has_audio"]:
            with tempfile.TemporaryDirectory() as td:
                t = time.time()
                x = read_wav(media.to_wav16k(path, os.path.join(td, "a.wav")))
                wave = envelope(x)
                step("অডিও আলাদা করা", "ffmpeg → 16 kHz, mono", t)
            t = time.time()
            tl = self.audio.analyze_array(x)
            for r in tl:
                r["end"] = min(r["end"], info["duration"] or r["end"])
            n = sum(r["fake_score"] is not None for r in tl)
            step("কণ্ঠ বিশ্লেষণ", f"{len(tl)}টা ৪-সেকেন্ডের টুকরো (২ সে. পরপর), {n}টায় কথা · "
                 f"XLS-R ({self.audio.params} প্যারামিটার, BanglaFake-এ ফাইন-টিউন)", t)
            audio_part = fuse.summarize(tl, "audio")
        elif kind == "audio":
            audio_part = {"note": "অডিও স্ট্রিম পাওয়া যায়নি", "score": None}

        video_extras = None
        if kind == "video":
            t = time.time()
            tl, video_extras = self.video.analyze(
                path, every_sec=1.0 if info["duration"] <= 20 else None)   # ছোট ভিডিওতে বেশি ফ্রেম
            for r in tl:
                r["end"] = min(r["end"], info["duration"] or r["end"])
            step("মুখ বিশ্লেষণ", f"{video_extras['frames']}টা ফ্রেম (প্রতি {video_extras['every_sec']:g} সেকেন্ডে ১টা), "
                 f"{video_extras['faces']}টায় মুখ ({self.video.det.kind}) · {self.video.name} ({self.video.params} প্যারামিটার) · "
                 f"{len(video_extras['heatmaps'])}টা হিটম্যাপ", t)
            video_part = fuse.summarize(tl, "video", self.video_th)
            if video_part["score"] is None:
                video_part["note"] = "কোনো ফ্রেমে মুখ পাওয়া যায়নি"

        t = time.time()
        a_s = audio_part.get("score") if audio_part else None
        v_s = video_part.get("score") if video_part else None
        if video_part is not None and not self.video.trusted:
            video_part["experimental"] = True
            if v_s is not None:
                video_part["note"] = "পরীক্ষামূলক মডেল — চূড়ান্ত রায়ে ধরা হয়নি"
        use_video = video_part is not None and (self.video.trusted or a_s is None)
        scores = [s for s in (a_s, v_s if use_video else None) if s is not None]
        overall = max(scores) if scores else None
        v = fuse.worst([p["verdict"] for p in (audio_part, use_video and video_part)
                        if p and p.get("score") is not None])
        rule = "কণ্ঠ ও মুখের মধ্যে বেশি সন্দেহজনকটা" if use_video and a_s is not None else \
               "শুধু মুখ" if use_video else "শুধু কণ্ঠ (মুখের মডেল পরীক্ষামূলক)" if video_part else "কণ্ঠ"
        step("সিদ্ধান্ত", f"রায়ের ভিত্তি: {rule} · থ্রেশহোল্ড কণ্ঠ {fuse.TH['audio'][0]}/{fuse.TH['audio'][1]}"
             + (f", মুখ {vt[0]}/{vt[1]}" if (vt := (self.video_th if video_part else None)) else "")
             + (" (ক্যালিব্রেটেড)" if fuse.CALIBRATED else ""), t)

        return {
            "report_id": "SJ-" + uuid.uuid4().hex[:8].upper(),
            "created": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
            "file": name or os.path.basename(path),
            "sha256": digest,
            "type": kind,
            "duration": round(info["duration"], 2),
            "verdict": v,
            "verdict_bn": fuse.VERDICT_BN[v],
            "overall_score": None if overall is None else round(overall, 4),
            "audio": audio_part,
            "video": video_part,
            "summary_bn": fuse.bangla_summary(audio_part, video_part),
            "pipeline": {"steps": steps, "waveform": wave,
                         "thumbs": (video_extras or {}).get("thumbs", []),
                         "heatmaps": (video_extras or {}).get("heatmaps", [])},
            "models": {"audio": "satyajachai-xlsr300m (BanglaFake fine-tuned)",
                       "video": (self._video.model_id if self._video else None)},
            "elapsed_sec": round(time.time() - t0, 2),
        }
