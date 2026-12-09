# Akıllı Enerji İzleme Sistemi (ESP32 + INA219 + MQTT + FastAPI)

Bir yükün gerilim, akım ve gücünü kendi kurduğum ölçüm devresiyle izleyen; ölçümleri MQTT ve FastAPI üzerinden veritabanına kaydedip web panelinde gösteren ve olağan dışı akım değişimlerinde Telegram'dan alarm gönderen IoT projesi.

İlk fiziksel demo bir **12 V DC fan**dır. Fan frenlendiğinde ya da durdurulduğunda sistem akım değişimini algılar, panelde alarm gösterir ve Telegram bildirimi gönderir. Daha önce yapılan **230 V AC simülasyonu** ve yapay zekâ model deneyleri de depoda duruyor (bkz. [AC simülasyonu](#ac-simülasyonu-ve-yapay-zekâ-deneyleri)).

<!-- Demo videosu / GIF buraya gelecek -->

## Sonuç: DC fan anomali doğrulaması (8 Aralık 2026)

| | |
|---|---|
| Normal çalışma | 30 dk, saniyede 1 ölçüm |
| Kalibrasyon | İlk 20 dk (1200 ölçüm) → normal akım 93,1–118,1 mA |
| Alarm bandı | 89,1–122,1 mA, bant dışında en az 0,75 sn |
| Olaylar | 3 fren + 2 durdurma |
| Sonuç | **5/5 olay yakalandı, normal aralıkta 0 yanlış alarm** |
| Algılama gecikmesi | 1,6–5,6 sn (ölçüm zamanına göre) |

Deney sırasında subscriber çöktüğü için yaklaşık 18 dakikalık bölüm veritabanına yazılamadı. ESP32 aynı ölçümleri seri porta da yazdığı için bu bölüm seri logdan geri kazanıldı. Veritabanındaki 1357 ölçüm seri logla birebir eşleşti. Doğrulama bu birleşik veriyle yapıldı, tamamen canlı veriyle tekrarlanacak. Ayrıntılar: [DC fan anomali raporu](docs/dc_fan_anomaly_report.md).

Gözlem: bu fanda tam durdurma akımı düşürmüyor, tersine yaklaşık 200 mA'e kadar yükseltiyor. Hafif frenlerde eşik payı dar, bu yüzden daha hafif bir fren kaçabilir.

## Sistem Mimarisi

```mermaid
flowchart TD
    Fan["12 V fan → INA219 → ESP32"] -->|"MQTT, 1 ölçüm/sn"| Broker["MQTT broker"]
    Broker --> Subscriber["MQTT subscriber + SQLite kuyruk"]
    Subscriber -->|"HTTP POST"| API["FastAPI"]
    API <--> DB["Supabase / PostgreSQL"]
    API --> Panel["Web paneli (Chart.js)"]
    API --> Worker["Telegram bildirim süreci"]
    Worker --> Telegram["Telegram"]
```

- **ESP32**, INA219'dan 100 ms'de bir örnek alır ve 10 örneğin ortalamasını saniyede bir JSON mesajı olarak MQTT'ye gönderir. Her mesajda UUID ve NTP ile eşitlenmiş UTC zaman damgası bulunur.
- **Subscriber**, gelen ölçümleri önce diskteki SQLite kuyruğuna yazar, sonra API'ye gönderir. Ağ hatası, 5xx veya 429 yanıtlarında ölçümleri sırasını koruyarak yeniden gönderir.
- **FastAPI**, ölçümleri Pydantic ile doğrular ve Supabase'e yazar. Aynı UUID ikinci kez gelirse kaydedilmez.
- **Alarm kuralı**, akımın kalibre edilmiş bandın dışında en az 0,75 sn kalmasına bakar. 1,8 sn'yi aşan ölçüm boşlukları sürekliliği böler.
- **Telegram süreci** alarm başlangıcı ve bitişi ile ölçümün kesilip geri gelmesi (15 sn) için bildirim gönderir.

Ayrıntılar: [mimari notu](docs/MIMARI.md).

## Donanım

| Parça | Görevi |
|---|---|
| ESP32 (USB-C geliştirme kartı) | Ölçüm okuma, Wi-Fi, MQTT |
| INA219 | Gerilim, akım ve güç ölçümü (I²C) |
| 12 V 0,15 A 50 mm fan (2 kablolu) | Ölçülen yük |
| 12 V 1 A adaptör + DC jak | Fan beslemesi |

Bağlantı:

| INA219 | Bağlantı |
|---|---|
| VCC / GND | ESP32 3V3 / GND |
| SDA / SCL | ESP32 GPIO 21 / GPIO 22 |
| VIN+ | Adaptör +12 V |
| VIN− | Fan + |
| — | Fan −, adaptör GND ve ESP32 GND ortak |

<!-- Bağlantı fotoğrafı veya şeması buraya gelebilir -->

Firmware: [`firmware/ina219_mqtt`](firmware/ina219_mqtt/ina219_mqtt.ino) (Arduino IDE, "ESP32 Dev Module", Adafruit INA219 ve PubSubClient kütüphaneleri). Wi-Fi bilgileri Git'e eklenmeyen `arduino_secrets.h` dosyasında tutulur.

## Özellikler

- ESP32'den MQTT üzerinden JSON ölçüm aktarımı
- Ölçüm doğrulama, UUID ile tekrar kayıt önleme
- Kesintiye dayanıklı kalıcı SQLite kuyruğu ve sıralı yeniden gönderim
- Web panelinde canlı ölçüm, güç geçmişi grafiği, bağlantı/kuyruk durumu
- Aktif alarm ve son 7 günün tamamlanan alarmları
- Seçili zaman aralığının ham ölçümlerini CSV olarak indirme
- Telegram alarm ve kesinti bildirimleri
- Kılavuzlu deney aracı ve kaydedilmiş veriyle cihazsız doğrulama
- GitHub Actions ile otomatik testler

## Kullanılan Teknolojiler

**Donanım:** ESP32, INA219, Arduino (C++)
**Backend:** Python 3.13, FastAPI, Pydantic, Uvicorn, Eclipse Paho MQTT, SQLite
**Veritabanı:** Supabase / PostgreSQL
**Arayüz:** HTML, CSS, JavaScript, Chart.js
**Analiz:** NumPy, scikit-learn
**Test / CI:** unittest, Node.js panel testi, GitHub Actions (PostgreSQL servisiyle SQL migration testi)

## Kurulum

Windows ve PowerShell'de geliştirilmiştir.

### 1. Projeyi indirin ve Python ortamını hazırlayın

```powershell
git clone https://github.com/Black-159/ai-energy-monitor.git
cd ai-energy-monitor
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Ayar dosyalarını oluşturun

Mevcut ayar dosyalarınız varsa üzerine yazmayın:

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path .\mqtt\mqtt.env)) { Copy-Item .\mqtt\mqtt.env.example .\mqtt\mqtt.env }
```

Gerçek 12 V fan profili için:

```text
# .env
SUPABASE_URL=https://YOUR-PROJECT.supabase.co
SUPABASE_KEY=YOUR-BACKEND-KEY
MONITOR_MODE=dc
MONITOR_DEVICE_ID=dc-fan-01
MONITOR_SOURCE=device
TELEGRAM_BOT_TOKEN=        # isteğe bağlı
TELEGRAM_CHAT_ID=          # isteğe bağlı

# mqtt/mqtt.env
MQTT_BROKER=test.mosquitto.org
MQTT_PORT=1883
MQTT_TOPIC=akilli-enerji/<benzersiz-ad>/dc-fan-01/measurements
DEVICE_ID=dc-fan-01
EXPECTED_SOURCE=device
API_URL=http://127.0.0.1:8000/api/veri-ekle
```

- `MONITOR_DEVICE_ID` ile `DEVICE_ID` aynı olmalıdır. Firmware'deki topic de `MQTT_TOPIC` ile aynı olmalıdır.
- Supabase anahtarı yalnızca backend `.env` dosyasında kalır.
- PowerShell'de önceden tanımlanmış ortam değişkenleri dosyadaki ayarların önüne geçer.

### 3. Veritabanını hazırlayın

Supabase SQL Editor'da `database/` altındaki dosyaları sırayla çalıştırın: `000_base.sql`, `001_ac_fields.sql`, `002_ac_simulation_events.sql`, `003_measurement_summary.sql`. Tablolar zaten varsa yalnızca eksik olan sonraki dosyaları çalıştırın.

## Çalıştırma

```powershell
.\start.ps1
```

Betik API'yi ve MQTT subscriber'ını birlikte açar. Telegram ayarları varsa bildirim sürecini de başlatır. Panel http://127.0.0.1:8000/ adresinde, API dokümantasyonu http://127.0.0.1:8000/docs adresindedir. Loglar `runtime/logs` altına yazılır, `Ctrl+C` hepsini kapatır.

Telegram bağlantısını denemek için (botla sohbeti önce `/start` ile başlatın):

```powershell
& .\.venv\Scripts\python.exe -m notify.telegram --test
```

Akım alarmı bildirimleri için doğrulanmış fan kuralının (`analysis/dc_fan_rule.json`) bulunması gerekir.

### Deney ve alarm doğrulaması

Canlı deney (sistem çalışırken ayrı bir terminalde):

```powershell
& .\.venv\Scripts\python.exe -m analysis.run_experiment
```

Araç 30 dakikalık normal çalışmayı zamanlar, üç fren ve iki durdurmanın başlangıcını Enter ile kaydeder. Oturum ve rapor `runtime/fan-experiments` altına yazılır. Canlı ölçümlerle başarılı doğrulama `analysis/dc_fan_rule.json` dosyasını üretir.

Kaydedilmiş deneyi cihaz olmadan tekrar doğrulamak için (bu kullanım canlı kuralı değiştirmez):

```powershell
& .\.venv\Scripts\python.exe -m analysis.validate_dc_fan `
  --normal 2026-12-08T15:51:00 2026-12-08T16:21:00 `
  --fren 2026-12-08T16:21:30 --fren 2026-12-08T16:22:10 --fren 2026-12-08T16:22:50 `
  --durdurma 2026-12-08T16:23:30 3 --durdurma 2026-12-08T16:24:10 3 `
  --measurements docs/dc_fan_deney_2026-12-08.json
```

Saatler Türkiye saatiyle girilir.

## AC Simülasyonu ve Yapay Zekâ Deneyleri

Donanım gelmeden önce sistem 230 V AC yük için sahte ölçümlerle geliştirildi. Bu profilde gerilim, akım, aktif güç, güç faktörü, enerji ve frekans izlenir.

- v1 Isolation Forest ile v2 EllipticEnvelope karşılaştırıldı. Son testte v2, 12 sentetik olayın tamamında tespit üretti. Ayrı altı saatlik sentetik normal kontrolde 1 yanlış alarm oluştu.
- MQTT → API → Supabase → dedektör → alarm kaydı → panel zinciri canlı demoyla doğrulandı.
- Bunlar sentetik veriyle yapılan testlerdir, gerçek AC cihaz doğruluğu anlamına gelmez. AC modeli gerçek fan verisine uygulanmaz. Fan alarmı yukarıdaki kalibre edilmiş akım bandı kuralıyla çalışır.

AC profilini denemek için `.env` içinde `MONITOR_MODE=ac`, `MONITOR_DEVICE_ID=ac-demo-01`, `MONITOR_SOURCE=simulator` ayarlayın, sistemi başlatın ve ayrı terminalde simülatörü çalıştırın:

```powershell
& .\.venv\Scripts\python.exe .\mqtt\publisher_ac.py --count 3 --interval 2
```

Modeli yerelde üretmek için `analysis\ac_simulation.py` çalıştırılır. Canlı AI analizi yalnızca `AC_SIMULATION_AI=true` ve simülatör profilinde açılır.

Raporlar: [AC model raporu](docs/ac_model_report.md) · [Donanım öncesi kurulum ve kopma testi](docs/PARCA_ONCESI_KURULUM.md)

## Testler

```powershell
& .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
node .\tests\dashboard_smoke.cjs
```

Testler API davranışını, ölçüm doğrulamasını, kuyruk ve yeniden gönderimi, fan alarm kuralını, deney aracını, CSV dışa aktarımını ve Telegram bildirimlerini kapsar. Canlı Supabase veya MQTT broker kullanmazlar. GitHub Actions her push'ta testleri çalıştırır ve SQL migration dosyalarını PostgreSQL 16 üzerinde dener.

Otomatik testler gerçek donanım doğrulamasının yerine geçmez.

## Proje Yapısı

```text
ai-energy-monitor/
├── main.py                 # FastAPI uygulaması
├── measurement_schema.py   # Ölçüm doğrulama modeli
├── settings.py             # Çalışma profili ayarları
├── start.ps1               # API + subscriber + Telegram başlatıcı
├── firmware/               # ESP32 + INA219 Arduino kodu
├── mqtt/                   # Subscriber, kuyruk, simülatörler, replay araçları
├── notify/                 # Telegram bildirimleri
├── analysis/               # Fan dedektörü, deney/doğrulama araçları, AC modelleri
├── dashboard/              # Web paneli
├── database/               # SQL migration dosyaları
├── docs/                   # Mimari, deney raporları, deney verisi
└── tests/                  # Otomatik testler
```

## Güvenlik ve Sınırlar

- Public MQTT broker (test.mosquitto.org) yalnızca deneme içindir. Benzersiz topic erişim kontrolü sağlamaz. Gerçek kullanım için özel broker, TLS ve kimlik doğrulama gerekir (MQTT istemcileri TLS ve kullanıcı adı/parolayı destekler).
- API kimlik doğrulaması içermez, doğrudan internete açılmamalıdır.
- `.env`, `mqtt.env` ve `arduino_secrets.h` Git'e eklenmez.
- Kuyruk, QoS1 mesajını yerel diske yazdıktan sonra onaylar. Disk arızası, QoS0 veya broker oturumunun silinmesi durumunda kayıpsızlık garantisi yoktur.
- Fan alarm kuralı tek bir deneyle kalibre edildi ve tamamen canlı veriyle tekrar doğrulanacak.
- Gerçek 230 V AC ölçümü yapılmamıştır.

## Sonraki Adımlar

- Temiz, tamamen canlı 30 dakikalık deneyle fan kuralını yeniden doğrulamak
- Median tabanlı alarm, alarm türleri ve otomatik yeniden başlatma
- Sıcaklık sensörü eklemek (değerlendiriliyor)
- Fan verisiyle eğitilip doğrulanmış bir yapay zekâ modeli
