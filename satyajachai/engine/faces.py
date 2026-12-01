"""মুখ শনাক্তকরণ: YuNet (OpenCV, নির্ভুল) → না পেলে Haar → না পেলে ফ্রেমের মাঝখান।"""
import cv2

YUNET_REPO, YUNET_FILE = "opencv/face_detection_yunet", "face_detection_yunet_2023mar.onnx"


class FaceDetector:
    def __init__(self):
        self.kind, self.yn, self.haar = "center", None, None
        try:
            from huggingface_hub import hf_hub_download
            path = hf_hub_download(YUNET_REPO, YUNET_FILE)          # ~২৩০ KB, প্রথমবার নামবে
            self.yn = cv2.FaceDetectorYN.create(path, "", (320, 320), 0.8, 0.3, 50)
            self.kind = "YuNet"
        except Exception as e:
            print("⚠ YuNet লোড হয়নি, Haar ব্যবহার হবে:", e)
            try:
                h = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
                if not h.empty():
                    self.haar, self.kind = h, "Haar"
            except Exception:
                pass
        print("মুখ শনাক্তকারী:", self.kind)

    def box(self, frame):
        """BGR ফ্রেম → সবচেয়ে বড় মুখের (x, y, w, h), না পেলে None।"""
        H, W = frame.shape[:2]
        if self.yn is not None:
            self.yn.setInputSize((W, H))
            _, faces = self.yn.detect(frame)
            if faces is None or len(faces) == 0:
                return None
            x, y, w, h = max(faces, key=lambda f: f[2] * f[3])[:4]
            return int(x), int(y), int(w), int(h)
        if self.haar is not None:
            g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = self.haar.detectMultiScale(g, 1.1, 5, minSize=(60, 60))
            return tuple(int(v) for v in max(faces, key=lambda f: f[2] * f[3])) if len(faces) else None
        k = min(H, W)
        return (W - k) // 2, (H - k) // 2, k, k

    def crop(self, frame, margin):
        """মুখ কেটে RGB numpy ছবি দেয় (চারপাশে margin × মুখের মাপ জায়গা রেখে)।"""
        b = self.box(frame)
        if b is None:
            return None
        x, y, w, h = b
        H, W = frame.shape[:2]
        px, py = int(w * margin), int(h * margin)
        c = frame[max(0, y - py):min(H, y + h + py), max(0, x - px):min(W, x + w + px)]
        return cv2.cvtColor(c, cv2.COLOR_BGR2RGB) if c.size else None
