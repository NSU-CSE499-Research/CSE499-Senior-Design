import csv
import os
import tempfile
import threading
import traceback

import numpy as np
from django.conf import settings
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from engine import Analyzer, fuse
from engine.hw import Signal
from engine.media import SUPPORTED

_analyzer = None
_signal = None
_load_lock = threading.Lock()
_run_lock = threading.Lock()      # একসাথে একটাই মডেল-কাজ (CPU/RAM বাঁচাতে)


def get_analyzer():
    global _analyzer, _signal
    with _load_lock:
        if _analyzer is None:
            _analyzer = Analyzer(str(settings.AUDIO_MODEL_DIR), settings.VIDEO_MODEL_ID,
                                 video_backend=settings.VIDEO_BACKEND, dfdc_weights=str(settings.DFDC_WEIGHTS),
                                 sbi_weights=str(settings.SBI_WEIGHTS))
            _signal = Signal(settings.SERIAL_PORT)
    return _analyzer


def _json(data, status=200):
    return JsonResponse(data, status=status, json_dumps_params={"ensure_ascii": False})


# ---------- পেজ ----------
def index(request):
    return render(request, "detector/index.html",
                  {"max_mb": settings.MAX_UPLOAD_MB, "exts": ", ".join(sorted(SUPPORTED)), "page": "index"})


def live(request):
    return render(request, "detector/live.html", {"page": "live"})


PRIOR = {"model": "Samu et al. (আগের পেপার)", "acc": 0.7917, "auc": 0.8848, "eer": 0.2226}


def results(request):
    rows, seen = [], set()
    d = settings.RESULTS_DIR
    if os.path.isdir(d):
        for fn in sorted(os.listdir(d)):
            if fn.startswith("table_") and fn.endswith(".csv"):
                with open(os.path.join(d, fn), encoding="utf-8") as f:
                    for r in csv.DictReader(f):
                        key = (r["model"], r["condition"], r["split"])
                        if key in seen:
                            continue                      # একই সারি একাধিকবার থাকলে একবার
                        seen.add(key)
                        rows.append({k: (float(v) if k in ("acc", "auc", "eer") else v) for k, v in r.items()})
    imgs = sorted(f for f in os.listdir(d) if f.endswith(".png")) if os.path.isdir(d) else []
    return render(request, "detector/results.html",
                  {"rows": rows, "prior": PRIOR, "imgs": imgs, "page": "results"})


def result_img(request, name):
    p = os.path.join(settings.RESULTS_DIR, os.path.basename(name))
    if not (name.endswith(".png") and os.path.isfile(p)):
        raise Http404
    return FileResponse(open(p, "rb"), content_type="image/png")


# ---------- API ----------
def health(request):
    return _json({"ok": True, "audio_model": os.path.isdir(settings.AUDIO_MODEL_DIR),
                  "hardware": bool(_signal and _signal.connected)})


@csrf_exempt
def warmup(request):
    """লাইভ পেজ খুললেই মডেল দুটো লোড করে রাখা, যাতে প্রথম স্কোরে দেরি না হয়।"""
    a = get_analyzer()
    with _run_lock:
        a.audio, a.video
    return _json({"ok": True, "hardware": _signal.connected, "video_model": a.video.name,
                  "video_trusted": a.video.trusted, "face_detector": a.video.det.kind,
                  "th": {"audio": list(fuse.TH["audio"]), "video": list(a.video_th)}})


@csrf_exempt          # ডেমোর জন্য; পরে API key যোগ হবে
@require_POST
def analyze(request):
    f = request.FILES.get("file")
    if not f:
        return _json({"error": "একটা অডিও বা ভিডিও ফাইল দিন"}, 400)
    if f.size > settings.MAX_UPLOAD_MB * 1024 * 1024:
        return _json({"error": f"ফাইল {settings.MAX_UPLOAD_MB} MB-এর বেশি"}, 413)
    ext = os.path.splitext(f.name)[1].lower()
    if ext not in SUPPORTED:
        return _json({"error": f"সাপোর্টেড নয়: {ext}"}, 400)

    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, "input" + ext)
        with open(p, "wb") as out:
            for ch in f.chunks():
                out.write(ch)
        try:
            a = get_analyzer()
            with _run_lock:
                result = a.analyze(p, name=f.name)
            _signal.send(result["verdict"], force=True)
        except Exception as e:
            traceback.print_exc()
            return _json({"error": f"বিশ্লেষণে সমস্যা: {e}"}, 500)
    return _json(result)


def _busy():
    return _json({"busy": True})


@csrf_exempt
@require_POST
def live_audio(request):
    """বডি: 16kHz mono float32 (little-endian) — শেষ ~৪ সেকেন্ড।"""
    x = np.frombuffer(request.body, dtype="<f4")
    a = get_analyzer()
    if not _run_lock.acquire(timeout=0.2):
        return _busy()
    try:
        s = a.audio.score_chunk(x)
    finally:
        _run_lock.release()
    v = fuse.verdict_of(s)
    if s is not None:
        _signal.send(v)
    return _json({"fake_score": s, "verdict": v, "verdict_bn": fuse.VERDICT_BN[v]})


@csrf_exempt
@require_POST
def live_frame(request):
    """বডি: একটা JPEG ফ্রেম।"""
    import cv2
    fr = cv2.imdecode(np.frombuffer(request.body, np.uint8), cv2.IMREAD_COLOR)
    if fr is None:
        return _json({"error": "ছবি পড়া যায়নি"}, 400)
    a = get_analyzer()
    if not _run_lock.acquire(timeout=0.2):
        return _busy()
    try:
        s, face = a.video.score_frame(fr)
    finally:
        _run_lock.release()
    v = fuse.verdict_of(s, "video", a.video_th)
    return _json({"fake_score": s, "face": face, "verdict": v, "verdict_bn": fuse.VERDICT_BN[v]})
