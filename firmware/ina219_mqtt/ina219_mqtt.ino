/*
  ESP32 + INA219 -> MQTT (gerçek 12 V DC fan, profil: dc-fan-01 / source=device)

  Mesaj formatı measurement_schema.py ve mqtt/subscriber.py ile uyumludur:
    {"device_id":"dc-fan-01","voltage":11.83,"current":0.118,"power":1.40,
     "measured_at":"2026-12-08T12:00:00.123+00:00",
     "measurement_id":"<uuid4>","source":"device"}
  Birimler: voltage V, current A, power W (INA219 güç register'ı; V*I ile hesaplanmaz).

  Arduino IDE:
    Kart: "ESP32 Dev Module"
    Kütüphaneler: "Adafruit INA219", "PubSubClient" (Nick O'Leary)
    Seri Monitör: 115200 baud

  Wi-Fi bilgilerini ve MQTT topic'ini arduino_secrets.h dosyasına yaz
  (örnek: arduino_secrets.example.h). O dosyayı git'e gönderme.
*/
#include <WiFi.h>
#include <PubSubClient.h>
#include <Wire.h>
#include <Adafruit_INA219.h>
#include <time.h>
#include <sys/time.h>
#include "arduino_secrets.h"   // WIFI_SSID, WIFI_PASSWORD, SECRET_MQTT_TOPIC

// ---- mqtt/mqtt.env ile aynı olmalı ----
const char* MQTT_BROKER = "test.mosquitto.org";
const int   MQTT_PORT   = 1883;
const char* DEVICE_ID   = "dc-fan-01";
const char* MQTT_TOPIC  = SECRET_MQTT_TOPIC;  // herkese açık broker: tahmin edilemez bir topic kullan

// ---- donanım / zamanlama ----
const int SDA_PIN = 21;
const int SCL_PIN = 22;
const unsigned long SAMPLE_MS  = 100;   // 100 ms'de bir örnek
const int           SAMPLES    = 10;    // 10 örnek ortalaması -> saniyede 1 mesaj

Adafruit_INA219 ina219;
WiFiClient net;
PubSubClient mqtt(net);
String clientId;

float sumV = 0, sumI = 0, sumP = 0;
int nSamples = 0;
unsigned long lastSample = 0;

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;
  Serial.printf("Wi-Fi baglaniyor: %s", WIFI_SSID);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 20000) {
    delay(500);
    Serial.print(".");
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("Wi-Fi OK, IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("Wi-Fi baglanamadi (SSID/sifre? 2.4 GHz ag mi?). Tekrar denenecek.");
  }
}

void syncTime() {
  configTime(0, 0, "pool.ntp.org", "time.google.com");
  Serial.print("Saat esitleniyor (NTP)");
  time_t now = 0;
  unsigned long t0 = millis();
  while (now < 1700000000 && millis() - t0 < 20000) {
    delay(500);
    Serial.print(".");
    time(&now);
  }
  Serial.println(now >= 1700000000 ? " OK" : " BASARISIZ (mesaj gonderilmeyecek)");
}

bool timeValid() {
  time_t now;
  time(&now);
  return now >= 1700000000;
}

void connectMqtt() {
  if (mqtt.connected()) return;
  Serial.printf("MQTT baglaniyor: %s:%d ... ", MQTT_BROKER, MQTT_PORT);
  if (mqtt.connect(clientId.c_str())) {
    Serial.println("OK");
  } else {
    Serial.printf("HATA (state=%d)\n", mqtt.state());
  }
}

String isoNowUtc() {
  struct timeval tv;
  gettimeofday(&tv, nullptr);
  struct tm t;
  gmtime_r(&tv.tv_sec, &t);
  char buf[40];
  snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03ld+00:00",
           t.tm_year + 1900, t.tm_mon + 1, t.tm_mday,
           t.tm_hour, t.tm_min, t.tm_sec, (long)(tv.tv_usec / 1000));
  return String(buf);
}

String uuid4() {
  uint8_t b[16];
  for (int i = 0; i < 16; i += 4) {
    uint32_t r = esp_random();
    memcpy(&b[i], &r, 4);
  }
  b[6] = (b[6] & 0x0F) | 0x40;  // sürüm 4
  b[8] = (b[8] & 0x3F) | 0x80;  // RFC 4122 varyantı
  char s[37];
  snprintf(s, sizeof(s),
           "%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x",
           b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7],
           b[8], b[9], b[10], b[11], b[12], b[13], b[14], b[15]);
  return String(s);
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println();
  Serial.println("=== INA219 -> MQTT (dc-fan-01) ===");

  Wire.begin(SDA_PIN, SCL_PIN);
  if (!ina219.begin()) {
    Serial.println("INA219 bulunamadi! Baglantilari kontrol et. Kod duruyor.");
    while (true) delay(1000);
  }
  ina219.setCalibration_32V_1A();
  Serial.println("INA219 hazir");

  WiFi.mode(WIFI_STA);
  uint8_t mac[6];
  WiFi.macAddress(mac);
  char id[40];
  snprintf(id, sizeof(id), "dc-fan-01-%02x%02x%02x", mac[3], mac[4], mac[5]);
  clientId = id;

  connectWiFi();
  if (WiFi.status() == WL_CONNECTED) syncTime();

  mqtt.setServer(MQTT_BROKER, MQTT_PORT);
  mqtt.setBufferSize(512);
  connectMqtt();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    connectWiFi();
    if (WiFi.status() == WL_CONNECTED && !timeValid()) syncTime();
  }
  if (WiFi.status() == WL_CONNECTED && !mqtt.connected()) {
    static unsigned long lastTry = 0;
    if (millis() - lastTry > 3000) { lastTry = millis(); connectMqtt(); }
  }
  mqtt.loop();

  if (millis() - lastSample < SAMPLE_MS) return;
  lastSample = millis();

  sumV += ina219.getBusVoltage_V();
  sumI += ina219.getCurrent_mA();
  sumP += ina219.getPower_mW();
  nSamples++;
  if (nSamples < SAMPLES) return;

  float voltage = sumV / nSamples;
  float current = (sumI / nSamples) / 1000.0;   // A
  float power   = (sumP / nSamples) / 1000.0;   // W
  sumV = sumI = sumP = 0;
  nSamples = 0;

  // Şema negatif değer kabul etmez; sıfır civarındaki sensör ofsetini kırp.
  if (voltage < 0) voltage = 0;
  if (current < 0) current = 0;
  if (power   < 0) power   = 0;

  if (!timeValid()) {
    Serial.println("Saat gecersiz, mesaj atlandi.");
    return;
  }

  char payload[320];
  snprintf(payload, sizeof(payload),
           "{\"device_id\":\"%s\",\"voltage\":%.4f,\"current\":%.5f,\"power\":%.4f,"
           "\"measured_at\":\"%s\",\"measurement_id\":\"%s\",\"source\":\"device\"}",
           DEVICE_ID, voltage, current, power,
           isoNowUtc().c_str(), uuid4().c_str());

  bool ok = mqtt.connected() && mqtt.publish(MQTT_TOPIC, payload, false);
  Serial.printf("%s %.2f V  %.1f mA  %.3f W\n", ok ? "GONDERILDI" : "GONDERILEMEDI",
                voltage, current * 1000.0, power);
}
