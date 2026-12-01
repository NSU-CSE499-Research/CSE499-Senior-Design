"""সব মডেল ঠিকমতো লোড হয় কিনা যাচাই: python -m engine.check"""
import sys

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, ".")
from config import settings as S  # noqa: E402
from engine import fuse  # noqa: E402
from engine.video import load_video_engine  # noqa: E402

for n, p in (("SBI", S.SBI_WEIGHTS), ("DFDC", S.DFDC_WEIGHTS)):
    print(f"১) {n} ওয়েট:", p, "→", "আছে ✔" if p.is_file() else "নেই ✘")
v = load_video_engine(S.VIDEO_BACKEND, str(S.DFDC_WEIGHTS), S.VIDEO_MODEL_ID, None, str(S.SBI_WEIGHTS))
th = fuse.CALIBRATED.get("video") or v.th
print("২) মুখের মডেল:", v.name, "| রায়ে ধরা হবে:", v.trusted, "| শনাক্তকারী:", v.det.kind, "| থ্রেশহোল্ড:", th)
face = (np.random.rand(200, 160, 3) * 255).astype(np.uint8)
print("৩) টেস্ট স্কোর (র‍্যান্ডম ছবি):", round(float(v.score_faces([face])[0]) if hasattr(v, "model")
                                            else v.engines[0].score_faces([face])[0], 4))

from engine.audio import AudioEngine  # noqa: E402
a = AudioEngine(str(S.AUDIO_MODEL_DIR))
print("৪) কণ্ঠের মডেল ✔ | থ্রেশহোল্ড:", fuse.TH["audio"], "| টেস্ট (নয়েজ):",
      a.score_chunk(np.random.randn(64000).astype(np.float32) * 0.1))
print("ক্যালিব্রেটেড থ্রেশহোল্ড:", fuse.CALIBRATED or "নেই (ডিফল্ট চলছে)")
print("সব ঠিক আছে ✔")
