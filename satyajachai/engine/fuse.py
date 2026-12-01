"""টাইমলাইন → সারাংশ, সন্দেহজনক অংশ, আর বাংলা রায়।"""
import json
import os

import numpy as np

# (সন্দেহজনক, ডিপফেক) থ্রেশহোল্ড, মাধ্যম অনুযায়ী আলাদা।
# মুখের মডেল (DFDC) আসল কম্প্রেসড ভিডিওতেও ০.৩–০.৪ দেয়, তাই তার থ্রেশহোল্ড উঁচু।
# এগুলো অস্থায়ী — নিজেদের real/fake ভিডিওতে batch টেস্ট করে ঠিক করতে হবে।
TH = {"audio": (0.3, 0.5), "video": (0.5, 0.7)}
# নিজেদের ডেটায় ক্যালিব্রেট করা থ্রেশহোল্ড (python -m engine.calibrate বানায়) থাকলে সেটাই চলবে
TH_FILE = os.environ.get("SATYAJACHAI_THRESHOLDS") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "thresholds.json")
CALIBRATED = {}
if os.path.isfile(TH_FILE):
    try:
        CALIBRATED = {k: tuple(v) for k, v in json.load(open(TH_FILE, encoding="utf-8")).items()
                      if k in ("audio", "video")}
        TH.update(CALIBRATED)
    except Exception as e:
        print("⚠ thresholds.json পড়া যায়নি:", e)
SUSP_T, FAKE_T = TH["audio"]
RANK = {"unknown": -1, "real": 0, "suspicious": 1, "fake": 2}

VERDICT_BN = {"fake": "সম্ভবত ডিপফেক", "suspicious": "সন্দেহজনক", "real": "সম্ভবত আসল",
              "unknown": "যাচাই করা যায়নি"}


def verdict_of(score, kind="audio", th=None):
    if score is None:
        return "unknown"
    susp, fake = th or TH[kind]
    return "fake" if score >= fake else "suspicious" if score >= susp else "real"


def worst(verdicts):
    return max(verdicts, key=RANK.get) if verdicts else "unknown"


def confident_strategy(p, t=0.8):
    """DFDC বিজয়ী সমাধানের ভিডিও-স্তরের গড় (selimsef kernel_utils.py)।"""
    p = np.asarray(p); n = len(p); fakes = int((p > t).sum())
    if fakes > n // 2.5 and fakes > 11:
        return float(p[p > t].mean())
    if (p < 0.2).sum() > 0.9 * n:
        return float(p[p < 0.2].mean())
    return float(p.mean())


def segments(timeline, thr=FAKE_T):
    """পরপর fake উইন্ডোগুলো জুড়ে [{start, end, max_score}]।"""
    segs = []
    for r in timeline:
        s = r.get("fake_score")
        if s is None or s < thr:
            continue
        if segs and r["start"] <= segs[-1]["end"]:
            segs[-1]["end"] = max(segs[-1]["end"], r["end"])
            segs[-1]["max_score"] = max(segs[-1]["max_score"], s)
        else:
            segs.append({"start": r["start"], "end": r["end"], "max_score": s})
    return segs


def summarize(timeline, kind="audio", th=None):
    th = list(th or TH[kind])
    s = np.array([r["fake_score"] for r in timeline if r.get("fake_score") is not None])
    if s.size == 0:
        return {"score": None, "verdict": "unknown", "verdict_bn": VERDICT_BN["unknown"],
                "fake_ratio": None, "segments": [], "timeline": timeline, "thresholds": th}
    if kind == "video":
        score = confident_strategy(s)
    else:   # গড় + ৯০তম পারসেন্টাইল: ছোট একটা fake অংশও যেন হারিয়ে না যায়
        score = float(0.5 * s.mean() + 0.5 * np.percentile(s, 90))
    v = verdict_of(score, kind, th)
    return {"score": round(score, 4), "verdict": v, "verdict_bn": VERDICT_BN[v],
            "fake_ratio": round(float((s >= th[1]).mean()), 4),
            "segments": segments(timeline, th[1]), "timeline": timeline, "thresholds": th}


def mmss(t):
    t = int(round(t))
    return f"{t // 60}:{t % 60:02d}"


def bangla_summary(audio, video):
    lines = []
    for name, part, what in (("অডিও", audio, "কণ্ঠ কৃত্রিম মনে হচ্ছে"),
                             ("ভিডিও", video, "মুখ কৃত্রিম মনে হচ্ছে")):
        if part is None:
            continue
        if part.get("score") is None:
            lines.append(f"{name}: {part.get('note') or part.get('verdict_bn', '—')}")
            continue
        extra = f" — {part['note']}" if part.get("note") else ""
        lines.append(f"{name}: {part['verdict_bn']} (স্কোর {part['score']:.2f}){extra}")
        for g in part["segments"][:10]:
            lines.append(f"  • {mmss(g['start'])}–{mmss(g['end'])} অংশে {what}")
    return "\n".join(lines)
