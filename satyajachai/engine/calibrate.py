"""নিজেদের ভিডিও/অডিও দিয়ে থ্রেশহোল্ড ঠিক করা।
ধাপ ১: python -m engine.batch testset      (testset\\real\\…, testset\\fake\\…)
ধাপ ২: python -m engine.calibrate testset  → প্রতিটা মাধ্যমের AUC, EER, সেরা থ্রেশহোল্ড + thresholds.json
তারপর সার্ভার রিস্টার্ট করলে নতুন থ্রেশহোল্ড চলবে। মুছে দিলে ডিফল্টে ফেরে।"""
import csv
import json
import os
import sys

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
folder = sys.argv[1] if len(sys.argv) > 1 else "testset"
rows = list(csv.DictReader(open(os.path.join(folder, "batch_results.csv"), encoding="utf-8-sig")))


def auc(y, s):
    pos, neg = s[y == 1], s[y == 0]
    return float(((pos[:, None] > neg[None]).sum() + 0.5 * (pos[:, None] == neg[None]).sum()) / (len(pos) * len(neg)))


def eer(y, s):
    gap, val = 2.0, 0.5
    for t in np.unique(s):
        far = ((s >= t) & (y == 0)).sum() / (y == 0).sum()
        frr = ((s < t) & (y == 1)).sum() / (y == 1).sum()
        if abs(far - frr) < gap:
            gap, val = abs(far - frr), (far + frr) / 2
    return float(val)


out = {}
for kind, name in (("audio", "কণ্ঠ"), ("video", "মুখ")):
    # কণ্ঠ ক্যালিব্রেট হয় শুধু অডিও ফাইল থেকে, মুখ শুধু ভিডিও থেকে
    # (face-swap ভিডিওর কণ্ঠ আসল, তাই সেটা কণ্ঠের লেবেল হিসেবে ভুল)
    pts = [(1 if r["label"] == "fake" else 0, float(r[kind])) for r in rows
           if r.get("type") == kind and r.get(kind) not in (None, "", "None")]
    y = np.array([p[0] for p in pts]); s = np.array([p[1] for p in pts])
    if len(pts) == 0 or y.min() == y.max():
        print(f"{name}: real আর fake দুটোই লাগবে — বাদ")
        continue
    if min((y == 0).sum(), (y == 1).sum()) < 5:
        print(f"⚠ {name}: প্রতি শ্রেণিতে অন্তত ৫টা ফাইল দিন — ফল অস্থির হবে")
    # সেরা থ্রেশহোল্ড = balanced accuracy সর্বোচ্চ
    cands = np.unique(np.concatenate([s, [0.5]]))
    bal = [(((s >= t) & (y == 1)).sum() / (y == 1).sum() + ((s < t) & (y == 0)).sum() / (y == 0).sum()) / 2
           for t in cands]
    t = float(cands[int(np.argmax(bal))])
    t = min(max(t, 0.02), 0.98)
    susp = round(max(0.01, t * 0.6), 3)
    a, e = auc(y, s), eer(y, s)
    print(f"{name}: {len(pts)}টা ফাইল · AUC {a:.3f} · EER {e:.1%} · সেরা থ্রেশহোল্ড {t:.3f} "
          f"(balanced acc {max(bal):.1%}) · real গড় {s[y == 0].mean():.2f}, fake গড় {s[y == 1].mean():.2f}")
    if a < 0.6:
        print(f"  ⚠ {name}-এর AUC খুব কম: এই মডেল এই ধরনের fake চেনে না — থ্রেশহোল্ড বদলে লাভ নেই, "
              "অন্য মডেল/ফাইন-টিউন লাগবে। এই মাধ্যম ডিফল্টে থাকল।")
        continue
    out[kind] = [susp, round(t, 3)]

if out:
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "thresholds.json")
    json.dump(out, open(p, "w", encoding="utf-8"), indent=1)
    print("লেখা হলো:", p, out, "\nসার্ভার রিস্টার্ট করুন।")
