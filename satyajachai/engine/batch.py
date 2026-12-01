"""অনেক ফাইল একসাথে টেস্ট:
    python -m engine.batch testset
testset\\real\\*  আর  testset\\fake\\*  — ফল: testset\\batch_results.csv + স্ক্রিনে সারাংশ।"""
import argparse
import csv
import os
import sys

from . import Analyzer
from .media import SUPPORTED, kind_of

sys.stdout.reconfigure(encoding="utf-8")
ap = argparse.ArgumentParser()
ap.add_argument("folder")
ap.add_argument("--model", default="models/satyajachai_audio_random")
a = ap.parse_args()

files = [(lab, os.path.join(a.folder, lab, f))
         for lab in ("real", "fake") if os.path.isdir(os.path.join(a.folder, lab))
         for f in sorted(os.listdir(os.path.join(a.folder, lab)))
         if os.path.splitext(f)[1].lower() in SUPPORTED]
if not files:
    sys.exit("real/ বা fake/ ফোল্ডারে কোনো সাপোর্টেড ফাইল পাওয়া যায়নি")

an, rows = Analyzer(a.model), []
for i, (lab, p) in enumerate(files, 1):
    try:
        r = an.analyze(p)
        sc = lambda k: (r[k] or {}).get("score")
        pred = "fake" if r["verdict"] in ("fake", "suspicious") else "real" if r["verdict"] == "real" else "unknown"
        row = {"file": os.path.basename(p), "type": kind_of(p), "label": lab, "pred": pred,
               "verdict_bn": r["verdict_bn"], "overall": r["overall_score"],
               "audio": sc("audio"), "video": sc("video"), "sec": r["elapsed_sec"], "error": ""}
    except Exception as e:
        row = {"file": os.path.basename(p), "type": kind_of(p), "label": lab, "pred": "error", "error": str(e)}
    rows.append(row)
    ok = "✔" if row["pred"] == lab else "✘"
    print(f"[{i}/{len(files)}] {ok} {row['file']}  আসল={lab}  মডেল={row['pred']}  স্কোর={row.get('overall')}")

out = os.path.join(a.folder, "batch_results.csv")
with open(out, "w", newline="", encoding="utf-8-sig") as f:      # utf-8-sig: Excel-এ বাংলা ঠিক দেখায়
    w = csv.DictWriter(f, fieldnames=["file", "type", "label", "pred", "verdict_bn", "overall",
                                      "audio", "video", "sec", "error"])
    w.writeheader(); w.writerows(rows)

print("\n===== সারাংশ (সন্দেহজনক = fake ধরা হয়েছে) =====")
for t in ("audio", "video"):
    rs = [r for r in rows if r["type"] == t and r["pred"] in ("real", "fake")]
    if not rs:
        continue
    acc = sum(r["pred"] == r["label"] for r in rs) / len(rs)
    tp = sum(r["pred"] == "fake" and r["label"] == "fake" for r in rs)
    fp = sum(r["pred"] == "fake" and r["label"] == "real" for r in rs)
    fn = sum(r["pred"] == "real" and r["label"] == "fake" for r in rs)
    print(f"{'অডিও' if t == 'audio' else 'ভিডিও'}: {len(rs)}টা ফাইল · accuracy {acc:.1%} · "
          f"fake ধরা পড়েছে {tp}/{tp + fn} · আসলকে ভুলে fake বলেছে {fp}")
print("CSV:", out)
