from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = "dev-only-change-me"          # প্রোডাকশনে env থেকে নেবেন
DEBUG = True
ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = ["django.contrib.staticfiles", "detector"]
MIDDLEWARE = ["django.middleware.common.CommonMiddleware"]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates",
              "DIRS": [], "APP_DIRS": True, "OPTIONS": {}}]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
STATIC_URL = "static/"
USE_TZ = True

# সত্যযাচাই
AUDIO_MODEL_DIR = BASE_DIR / "models" / "satyajachai_audio_random"
VIDEO_BACKEND = "sbi"          # "sbi" (ডিফল্ট, অচেনা face-swap-এ ভালো) | "dfdc" | "ensemble" (দুটোর গড়, ধীর) | "vit"
SBI_WEIGHTS = BASE_DIR / "models" / "sbi" / "FFc23.tar"
DFDC_WEIGHTS = BASE_DIR / "models" / "dfdc" / "final_999_DeepFakeClassifier_tf_efficientnet_b7_ns_0_23"
VIDEO_MODEL_ID = None          # ViT ব্যবহার করলে HF মডেল আইডি; None = ডিফল্ট
MAX_UPLOAD_MB = 200
RESULTS_DIR = BASE_DIR / "results"     # Kaggle-এর results ফোল্ডার এখানে কপি করুন (ড্যাশবোর্ডের জন্য)
SERIAL_PORT = None                     # কল গার্ড হার্ডওয়্যার: যেমন "COM5" (Device Manager → Ports দেখুন)
