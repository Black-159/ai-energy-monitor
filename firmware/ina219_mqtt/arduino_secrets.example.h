// Bu dosyayı arduino_secrets.h adıyla kopyala ve kendi değerlerini yaz.
// arduino_secrets.h git'e gönderilmez (.gitignore).
#define WIFI_SSID "WIFI-ADIN-2.4G"
#define WIFI_PASSWORD "WIFI-SIFREN"
// Herkese açık broker kullanıldığı için topic tahmin edilemez olmalı.
// Üretmek için: python -c "import secrets; print(secrets.token_hex(16))"
// mqtt/mqtt.env içindeki MQTT_TOPIC ile birebir aynı olmalı.
#define SECRET_MQTT_TOPIC "akilli-enerji/BURAYA-RASTGELE-ID/dc-fan-01/measurements"
