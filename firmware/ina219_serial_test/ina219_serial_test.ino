/*
  ESP32 + INA219 seri port testi (MQTT/Wi-Fi yok).
  Amaç: I2C bağlantısını, 12 V fanın gerilim/akım/güç değerlerini ve kalkış akımını görmek.

  Arduino IDE:
    Kart: "ESP32 Dev Module" (esp32 by Espressif paketi)
    Kütüphane: "Adafruit INA219" (Adafruit BusIO ile birlikte kurulur)
    Seri Monitör: 115200 baud

  Bağlantı:
    INA219 VCC -> ESP32 3V3   (5V değil)
    INA219 GND -> ESP32 GND
    INA219 SDA -> GPIO21
    INA219 SCL -> GPIO22
    Adaptör + -> INA219 VIN+ ; INA219 VIN- -> fan kırmızı
    Fan siyah  -> adaptör -   ; adaptör - ayrıca ESP32 GND'ye (ortak toprak)
*/
#include <Wire.h>
#include <Adafruit_INA219.h>

const int SDA_PIN = 21;
const int SCL_PIN = 22;
const uint8_t INA219_ADDR = 0x40;  // modülde A0/A1 köprüsü yoksa varsayılan
const unsigned long PRINT_MS = 500;

Adafruit_INA219 ina219(INA219_ADDR);
float peakCurrent_mA = 0;

void scanI2C() {
  Serial.println("I2C taraniyor...");
  int found = 0;
  for (uint8_t addr = 1; addr < 127; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.printf("  Cihaz bulundu: 0x%02X\n", addr);
      found++;
    }
  }
  if (found == 0) Serial.println("  Hic cihaz yok: VCC/GND/SDA/SCL kablolarini kontrol et.");
}

void setup() {
  Serial.begin(115200);
  delay(1000);
  Wire.begin(SDA_PIN, SCL_PIN);
  scanI2C();

  if (!ina219.begin()) {
    Serial.println("INA219 bulunamadi (0x40). Baglantiyi duzeltip ESP32'yi resetle.");
    while (true) delay(1000);
  }
  // 32 V / 1 A araligi: kalkis akimi 400 mA'i gecse de olcum tavana vurmaz.
  ina219.setCalibration_32V_1A();
  Serial.println("INA219 hazir. Sutunlar: bus_V | shunt_mV | load_V | akim_mA | guc_mW | tepe_mA");
}

unsigned long lastPrint = 0;

void loop() {
  // Kalkis akimini yakalamak icin akimi ~5 ms'de bir oku, ekrana 500 ms'de bir yaz.
  float sample_mA = ina219.getCurrent_mA();
  if (sample_mA > peakCurrent_mA) peakCurrent_mA = sample_mA;
  if (millis() - lastPrint < PRINT_MS) { delay(5); return; }
  lastPrint = millis();

  float bus_V = ina219.getBusVoltage_V();       // VIN- ile GND arasi = fan gerilimi
  float shunt_mV = ina219.getShuntVoltage_mV(); // sont uzerindeki dusum
  float current_mA = ina219.getCurrent_mA();    // ham deger: fan kapaliyken hafif negatif olabilir
  float power_mW = ina219.getPower_mW();        // cip icinde hesaplanan guc
  float load_V = bus_V + shunt_mV / 1000.0;     // adaptor tarafi gerilim

  Serial.printf("%6.3f V | %7.3f mV | %6.3f V | %8.2f mA | %8.1f mW | tepe %7.1f mA\n",
                bus_V, shunt_mV, load_V, current_mA, power_mW, peakCurrent_mA);
}
