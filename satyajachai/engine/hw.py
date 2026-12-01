"""হার্ডওয়্যার "কল গার্ড": USB সিরিয়ালে Arduino/ESP32-কে রায় পাঠানো।
G=সবুজ, Y=হলুদ, R=লাল+বিপ, O=বন্ধ। পোর্ট না থাকলে চুপচাপ কিছু করে না।"""
import threading

try:
    import serial
except ImportError:
    serial = None

CODE = {"real": b"G", "suspicious": b"Y", "fake": b"R", "unknown": b"O"}


class Signal:
    def __init__(self, port=None, baud=115200):
        self.port, self.ser, self.last = port, None, None
        self.lock = threading.Lock()
        if port and serial:
            try:
                self.ser = serial.Serial(port, baud, timeout=1)
                print(f"✔ কল গার্ড যুক্ত: {port}")
            except Exception as e:
                print(f"⚠ কল গার্ড ({port}) খোলা যায়নি: {e}")

    @property
    def connected(self):
        return self.ser is not None

    def send(self, verdict, force=False):
        if not self.ser or (verdict == self.last and not force):
            return
        with self.lock:
            try:
                self.ser.write(CODE.get(verdict, b"O"))
                self.last = verdict
            except Exception as e:
                print("⚠ কল গার্ডে পাঠানো যায়নি:", e)
