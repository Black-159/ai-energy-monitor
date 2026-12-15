# Akıllı Enerji İzleme Sistemi (ESP32 + INA219 + MQTT + FastAPI)

Bir yükün gerilim, akım ve gücünü kendi kurduğum ölçüm devresiyle izleyen; ölçümleri MQTT ve FastAPI üzerinden veritabanına kaydedip web panelinde gösteren ve olağan dışı akım değişimlerinde Telegram'dan alarm gönderen IoT projesi.

> **English summary:** An AI-assisted smart energy monitoring system. An ESP32 reads voltage, current and power from an INA219 sensor on a 12 V DC fan and publishes one reading per second over MQTT. A Python service stores the readings in Supabase through FastAPI, a web dashboard shows them live, and Telegram sends alerts. A current-band rule raises the alerts; an Isolation Forest model runs beside it on the dashboard. On 19 labelled brake and stop events the rule detected 18 with no false alarms, and the model detected 19 with 3 false alarms. Completed course project, December 2026.

İlk fiziksel demo bir **12 V DC fan**dır. Fan frenlendiğinde ya da durdurulduğunda sistem akım değişimini algılar, panelde alarm gösterir ve Telegram bildirimi gönderir. Daha önce yapılan **230 V AC simülasyonu** ve yapay zekâ model deneyleri de depoda duruyor (bkz. [AC simülasyonu](#ac-simülasyonu-ve-yapay-zekâ-deneyleri)).

## Sunum ve kayıtlı deney

Gerçek fan profilinde panelin üst kısmında son 20 ölçümün akım grafiği yer alır. Yeşil alan etkin alarm bandını, kırmızı noktalar dedektörün alarmı doğruladığı ölçümleri gösterir. Kural kapalıyken sadece akım çizilir. Kayıt aralığı seçimi alttaki güç geçmişine ve CSV indirmeye uygulanır.

**Deneysel AI analizi** aynı fanın ölçümlerini Isolation Forest ile değerlendirir. Panel, son ölçüm zamanını `/api/dc-fan/ai?until=...` adresine gönderir. Mor çizgi anomali skorunu, kesikli çizgi modelle kaydedilen eşiği gösterir. Skor olasılık değildir. Tek eşik aşımı “Şüpheli”, art arda iki aşım “Anomali” olarak gösterilir. AI, alarm kaydı oluşturmaz ve Telegram mesajı göndermez.

Model ilk açılışta veya 1,8 saniyeyi aşan veri boşluğundan sonra en az 63 ardışık ölçüm bekler. Panel, `runtime/models/dc_fan_iforest.joblib` bulunamazsa modelin kullanılamadığını gösterir. Yerel modeli yeniden üretmek için 13 Aralık ölçümlerine ve iki oturumun `runtime/fan-experiments` kayıtlarına erişim gerekir. `python -m analysis.dc_fan_ml --degerlendir` modeli ve [karşılaştırma raporunu](docs/dc_fan_ml_report.md) yeniden yazar. Yalnızca kendi eğittiğiniz güvenilir model dosyasını kullanın.

**Yük eğilimi** akım kuralı etkin olan gerçek fanda küçük değişimleri incelemeye yarayan deneysel bir panel göstergesidir. Önceki 120 ölçümün medyanlarına göre son 5 ölçümün tamamında akım yüksekse, ortalama akım en az 5 mA ve ortalama güç en az 0,05 W artmışsa panel yükselişi gösterir. Panel son 20 ölçüm içinde biten pencerelerden akım artışı en yüksek olanı gösterir. İlk yüklemede en fazla 100 kayıt okunur. 1,8 saniyeden uzun kesintiler birikimi sıfırlar. Bu işaret doğal dalgalanmalarda da çıkabilir. AI kararını, akım alarmını ve Telegram'ı etkilemez.

Panelde **8 Aralık deneyini oynat** düğmesi [kayıtlı deneyi](http://127.0.0.1:8000/fan-deneyi) açar. Genel görünümü 10× hızda izleyebilir veya beş olaydan birini seçip 1× hızda oynatabilirsin. Turuncu alanlar deneyde işaretlenen zaman aralıklarını gösterir. Olay adları deney etiketlerinden gelir. Dedektör beşinde de yüksek akım algıladı.

Sunumdan önce internet, API ve donanım olmadan açılabilen tek dosyalık bir kopya oluşturabilirsin.

```powershell
& .\.venv\Scripts\python.exe -m analysis.fan_demo
Start-Process .\runtime\DC-Fan-Sunum.html
```

Demo arşivdeki ölçümlere göre bandı ve alarm anlarını yeniden hesaplar. Canlı kuralı değiştirmez, veritabanına kayıt yapmaz ve Telegram bildirimi göndermez.

## Sonuçlar

İki test oturumunda 19 etiketli olay (12 fren, 7 tam durdurma) ve olaylar arasındaki 3.378 normal ölçüm üzerinde iki dedektör aynı veriyle karşılaştırıldı.

| Dedektör | Yakalanan olay | Yanlış alarm | En uzun gecikme |
|---|---|---|---|
| Akım bandı kuralı (89,1–122,1 mA, bant dışında en az 0,75 sn) | 18 / 19 | 0 | 5,6 sn |
| Isolation Forest (gölge mod, sadece panelde) | 19 / 19 | 3 | 3,6 sn |

- Kuralın kaçırdığı olay, tepesi 121,7 mA'de kalan hafif bir frendi (sınırın 0,44 mA altında).
- Model, akımın sabit sınırı geçip geçmediğine değil, fanın son 2 dakikalık normalinden ne kadar saptığına bakar. Bu yüzden hafif frenleri daha erken görür, ama arada yanlış alarm verir. Bildirimleri bu nedenle kural gönderir.
- Bunlar tek bir fan üzerinde prototip sonuçlarıdır; 19 olay kesin bir karşılaştırma için azdır. Modelin özellikleri ilk oturumun sonuçlarına bakılarak seçildiği için o oturum tam bağımsız bir test değildir.
- İlk oturumda subscriber çöktü; kayıp ölçümler ESP32 seri logundan geri kazanıldı (veritabanındaki 1.357 ölçüm seri logla birebir eşleşti).

Ayrıntılar: [kural doğrulaması](docs/dc_fan_anomaly_report.md) · [Isolation Forest karşılaştırması](docs/dc_fan_ml_report.md)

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

Firmware: [`firmware/ina219_mqtt`](firmware/ina219_mqtt/ina219_mqtt.ino) (Arduino IDE, "ESP32 Dev Module", Adafruit INA219 ve PubSubClient kütüphaneleri). Wi-Fi bilgileri ve MQTT topic'i Git'e eklenmeyen `arduino_secrets.h` dosyasında tutulur. [`arduino_secrets.example.h`](firmware/ina219_mqtt/arduino_secrets.example.h) dosyasını bu adla kopyalayıp kendi değerlerinizi yazın. Herkese açık broker kullanıldığı için topic'e tahmin edilemez bir kimlik koyun:

```powershell
python -c "import secrets; print(secrets.token_hex(16))"
```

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
MQTT_TOPIC=akilli-enerji/<rastgele-id>/dc-fan-01/measurements
DEVICE_ID=dc-fan-01
EXPECTED_SOURCE=device
API_URL=http://127.0.0.1:8000/api/veri-ekle
```

- `MONITOR_DEVICE_ID` ile `DEVICE_ID` aynı olmalıdır. `arduino_secrets.h` içindeki `SECRET_MQTT_TOPIC` de `MQTT_TOPIC` ile birebir aynı olmalıdır.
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

Akım alarmı bildirimleri için doğrulanmış fan kuralının (`analysis/dc_fan_rule.json`) bulunması gerekir. Mesajlar başlangıç akımını, gücü, kural bandını ve Türkiye saatini gösterir. Bitiş mesajında alarm süresi, ölçüm geri geldiğinde ise iki kayıt arasındaki süre yer alır.

### Deney ve alarm doğrulaması

Serbest deney için sistem çalışırken ikinci bir PowerShell açın.

```powershell
.\deney.ps1
```

Bu kısayol `python -m analysis.run_experiment --serbest` komutunu çalıştırır.

Etkin fan kuralıyla doğrudan başlayabilirsiniz. Fren için `f`, durdurma için `d` yazıp Enter'a basın. Olay bittiğinde tekrar Enter'a basın. Aynı gün daha önce gerçekleştirdiğiniz bir olayı `f 15:42:10 6` biçiminde girebilirsiniz (başlangıç TSİ, süre saniye). Her kayıt otomatik saklanır. `q` ile oturumu bitirip raporu alın. Kayıtları tekrar değerlendirmek için `--session` ile kaydedilen `session.json` dosyasını verin.

Serbest mod olay sayısını ve sırasını sınırlamaz. Önceden belirlenen akım bandını kullanır ve değiştirmez. Normal kontrol süresi olmadığı için yanlış alarm oranı hesaplanmaz. Kayıt boşluğu olan olaylar raporda ayrıca gösterilir.

Canlı deney (sistem çalışırken ayrı bir terminalde):

```powershell
& .\.venv\Scripts\python.exe -m analysis.run_experiment
```

Araç 30 dakikalık normal çalışmayı zamanlar, üç fren ve iki durdurmanın başlangıcını Enter ile kaydeder. Oturum ve rapor `runtime/fan-experiments` altına yazılır. Kılavuzlu araç canlı kuralı değiştirmez. Kuralı oluşturmak için `analysis.validate_dc_fan` gerçek deneyin saatleriyle, `--measurements` verilmeden başarıyla çalıştırılmalıdır.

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
- `.env`, `mqtt.env` ve `arduino_secrets.h` Git'e eklenmez. Supabase anahtarı, Telegram token'ı, Wi-Fi şifresi ve MQTT topic'i yalnızca bu dosyalarda durur.
- Kuyruk, QoS1 mesajını yerel diske yazdıktan sonra onaylar. Disk arızası, QoS0 veya broker oturumunun silinmesi durumunda kayıpsızlık garantisi yoktur.
- Fan alarm kuralı ve model tek bir fan üzerinde, iki test oturumuyla doğrulandı.
- Gerçek 230 V AC ölçümü yapılmamıştır.

## Yazar

Ali Alperen Çakır, Çukurova Üniversitesi Elektrik-Elektronik Mühendisliği, IoT dersi projesi (Aralık 2026).

## Lisans

[MIT](LICENSE)
