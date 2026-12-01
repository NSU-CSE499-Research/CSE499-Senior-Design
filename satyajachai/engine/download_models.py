"""মুখের মডেলের ওয়েট নামানো: python -m engine.download_models [sbi|dfdc|all]
SBI: Google Drive (gdown), ~৭৫ MB · DFDC: GitHub release, ~২৫৫ MB"""
import os
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models")

SBI_ID = "1X0-NYT8KPursLZZdxduRQju6E52hauV0"          # FF++ c23 (mapooon/SelfBlendedImages README)
DFDC_URL = ("https://github.com/selimsef/dfdc_deepfake_challenge/releases/download/0.0.1/"
            "final_999_DeepFakeClassifier_tf_efficientnet_b7_ns_0_23")


def get_sbi():
    out = os.path.join(ROOT, "sbi", "FFc23.tar")
    if os.path.isfile(out):
        return print("SBI আগে থেকেই আছে ✔", out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    import gdown
    gdown.download(id=SBI_ID, output=out, quiet=False)
    print("SBI ✔" if os.path.isfile(out) else "SBI ✘ — নিচের লিংক ব্রাউজারে খুলে নামিয়ে এই নামে রাখুন:\n"
          f"https://drive.google.com/file/d/{SBI_ID}/view\n→ {out}")


def get_dfdc():
    out = os.path.join(ROOT, "dfdc", DFDC_URL.rsplit("/", 1)[1])
    if os.path.isfile(out):
        return print("DFDC আগে থেকেই আছে ✔", out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    print("DFDC নামছে (~২৫৫ MB)…")
    urllib.request.urlretrieve(DFDC_URL, out)
    print("DFDC ✔", out)


which = sys.argv[1] if len(sys.argv) > 1 else "sbi"
if which in ("sbi", "all"):
    get_sbi()
if which in ("dfdc", "all"):
    get_dfdc()
