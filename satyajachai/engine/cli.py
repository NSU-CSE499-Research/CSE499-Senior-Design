"""টেস্ট: python -m engine.cli <ফাইল> [--model models/satyajachai_audio_random]"""
import argparse
import json
import sys

from . import Analyzer

sys.stdout.reconfigure(encoding="utf-8")   # Windows কনসোলে বাংলা দেখাতে

ap = argparse.ArgumentParser()
ap.add_argument("path")
ap.add_argument("--model", default="models/satyajachai_audio_random")
ap.add_argument("--full", action="store_true", help="পুরো টাইমলাইনও দেখাও")
a = ap.parse_args()

r = Analyzer(a.model).analyze(a.path)
if not a.full:
    r["pipeline"] = r["pipeline"]["steps"]          # ছবিগুলো (base64) বাদ
    for k in ("audio", "video"):
        if r.get(k):
            r[k] = {x: y for x, y in r[k].items() if x != "timeline"}
print(json.dumps(r, ensure_ascii=False, indent=2))
