"""ffmpeg দিয়ে যেকোনো অডিও/ভিডিও থেকে 16kHz mono wav বের করা।"""
import json
import os
import shutil
import subprocess

AUDIO_EXT = {".wav", ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".amr", ".wma"}
VIDEO_EXT = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".3gp", ".m4v"}
SUPPORTED = AUDIO_EXT | VIDEO_EXT


def check_ffmpeg():
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("ffmpeg/ffprobe পাওয়া যায়নি। ffmpeg ইনস্টল করে PATH-এ রাখুন।")


def kind_of(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    raise ValueError(f"এই ফাইল টাইপ সাপোর্টেড নয়: {ext}")


def probe(path):
    """duration (সেকেন্ড) আর অডিও স্ট্রিম আছে কিনা।"""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
         "-of", "json", path],
        capture_output=True, text=True, check=True).stdout
    info = json.loads(out)
    types = {s.get("codec_type") for s in info.get("streams", [])}
    dur = float(info.get("format", {}).get("duration") or 0.0)
    return {"duration": dur, "has_audio": "audio" in types, "has_video": "video" in types}


def to_wav16k(src, dst):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src,
                    "-vn", "-ac", "1", "-ar", "16000", dst], check=True)
    return dst
