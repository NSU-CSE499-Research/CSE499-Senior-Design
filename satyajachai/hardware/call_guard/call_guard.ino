// সত্যযাচাই "কল গার্ড" — Arduino Uno/Nano বা ESP32
// USB সিরিয়ালে অক্ষর আসে: G=আসল(সবুজ) Y=সন্দেহজনক(হলুদ) R=ডিপফেক(লাল+বিপ) O=বন্ধ
// সংযোগ: প্রতিটা LED-এর লম্বা পা → 220Ω রেজিস্টর → পিন; ছোট পা → GND। বাজারের + → পিন 8, − → GND।
// ESP32 হলে পিন বদলান (যেমন G=25, Y=26, R=27, BUZ=14)।

const int PIN_G = 10, PIN_Y = 11, PIN_R = 12, PIN_BUZ = 8;

void setLeds(bool g, bool y, bool r) {
  digitalWrite(PIN_G, g); digitalWrite(PIN_Y, y); digitalWrite(PIN_R, r);
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_G, OUTPUT); pinMode(PIN_Y, OUTPUT); pinMode(PIN_R, OUTPUT); pinMode(PIN_BUZ, OUTPUT);
  // চালু হলে একবার তিনটা বাতি জ্বলে-নেভে (টেস্ট)
  setLeds(1, 0, 0); delay(200); setLeds(0, 1, 0); delay(200); setLeds(0, 0, 1); delay(200); setLeds(0, 0, 0);
}

void loop() {
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == 'G') { setLeds(1, 0, 0); }
  else if (c == 'Y') { setLeds(0, 1, 0); tone(PIN_BUZ, 1500, 120); }
  else if (c == 'R') {
    setLeds(0, 0, 1);
    for (int i = 0; i < 3; i++) { tone(PIN_BUZ, 2500, 180); delay(260); }
  }
  else if (c == 'O') { setLeds(0, 0, 0); }
}
