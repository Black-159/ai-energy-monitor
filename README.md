# Yapay Zekâ Destekli Akıllı Enerji İzleme Sistemi

230 V AC yüklerin gerilim, akım, aktif güç ve enerji tüketimini izlemek; tüketimdeki olağan dışı değişimleri yapay zekâ ile belirlemek amacıyla geliştirilen IoT projesidir.

Proje şu anda **AC simülasyonu aşamasındadır**. MQTT üzerinden gönderilen sahte ölçümler FastAPI aracılığıyla Supabase’e kaydedilir ve web panelinde gösterilir.

Gerçek ölçüm donanımı henüz bağlanmamıştır. Sistem şu aşamada priz açma/kapatma işlevi içermez.

## Sistemin Çalışması

```text
Ölçüm simülatörü
       │
       ▼
   MQTT Broker
       │
       ▼
  MQTT Subscriber
       │ HTTP POST
       ▼
   FastAPI API
       │
       ▼
    Supabase
       │
       ▼
   Web Paneli
```

Donanım aşamasında simülatörün yerini gerçek ölçüm cihazı alacaktır. Kullanılacak donanıma göre veri aktarım adaptörü hazırlanacaktır.

## Mevcut Özellikler

- MQTT üzerinden JSON ölçüm aktarımı
- Ölçümlerin doğrulanması ve Supabase’e kaydedilmesi
- Benzersiz ölçüm kimliğiyle tekrar kayıtların önlenmesi
- Cihaz ve veri kaynağına göre ölçüm filtreleme
- Web panelinde son ölçüm ve güç geçmişi grafiği
- Ölçüm zamanı ile sunucuya kayıt zamanının ayrı gösterilmesi
- Eski ölçümler için güncellik uyarısı
- AC ve eski DC deneylerinin birbirinden ayrılması
- Diskte kalıcı ölçüm kuyruğu ve gönderim sırasını koruyan HTTP tekrarları
- Panelde bağlantı, kuyruk ve aktif/tamamlanan alarm durumu
- Yalnız simülatörde açıkça etkinleştirilen canlı AC analizi

### İzlenen Değerler

| Alan | Açıklama | Birim |
|---|---|---|
| `voltage` | Gerilim | V |
| `current` | Akım | A |
| `power` | Aktif güç | W |
| `power_factor` | Güç faktörü | Birimsiz |
| `energy_wh` | Enerji sayacı | Wh |
| `frequency_hz` | Frekans | Hz |
| `measured_at` | Ölçümün üretildiği zaman | Saat dilimli tarih |
| `measurement_id` | Benzersiz ölçüm kimliği | UUID |
| `device_id` | Ölçümü üreten cihazın kimliği | Metin |
| `source` | Verinin kaynağı | `simulator` / `device` |

AC sistemlerde `V × I`, görünür gücü ifade eder. Aktif güç, güç faktörüne de bağlıdır. Gerçek cihazdan alınan aktif güç değeri doğrudan kullanılmalıdır.

Enerji sayacı cihaz veya simülasyon yeniden başladığında sıfırlanabilir; doğrudan günlük tüketim toplamı olarak yorumlanmamalıdır.

## Kullanılan Teknolojiler

- Python
- FastAPI ve Uvicorn
- Supabase / PostgreSQL
- Eclipse Paho MQTT
- HTML, CSS ve JavaScript
- Chart.js
- scikit-learn — anomali tespiti deneyleri

## Kurulum

### 1. Projeyi İndirin

```powershell
git clone https://github.com/Black-159/ai-energy-monitor.git
cd ai-energy-monitor
```

### 2. Python Ortamını Hazırlayın

Python 3.13 ile geliştirilmiştir.

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Komutlarda sanal ortamın Python’u doğrudan kullanıldığı için ortamı ayrıca etkinleştirmek gerekmez.

### 3. Yerel Ayarları Oluşturun

Mevcut ayar dosyalarınız varsa üzerlerine yazmayın.

```powershell
if (!(Test-Path .env)) {
    Copy-Item .env.example .env
}

if (!(Test-Path .\mqtt\mqtt.env)) {
    Copy-Item .\mqtt\mqtt.env.example .\mqtt\mqtt.env
}
```

Backend `.env` dosyasını kendi Supabase bağlantınızla düzenleyin:

```dotenv
SUPABASE_URL=https://YOUR-PROJECT.supabase.co
SUPABASE_KEY=YOUR-BACKEND-KEY

MONITOR_MODE=ac
MONITOR_DEVICE_ID=ac-demo-01
MONITOR_SOURCE=simulator
```

Supabase anahtarını yalnızca backend tarafında tutun.

`mqtt/mqtt.env` dosyasında broker, topic, cihaz ve API ayarlarını yapın. Örnek topic içindeki `CHANGE-ME` bölümünü kendinize ait benzersiz bir değerle değiştirin.

```dotenv
MQTT_BROKER=test.mosquitto.org
MQTT_PORT=1883
MQTT_TLS=false
MQTT_TOPIC=akilli-enerji/CHANGE-ME/ac-demo-01/measurements
DEVICE_ID=ac-demo-01
API_URL=http://127.0.0.1:8000/api/veri-ekle
```

`MONITOR_DEVICE_ID` ve `DEVICE_ID` değerleri aynı cihazı göstermelidir. Publisher ve subscriber aynı topic’i kullanmalıdır.

PowerShell’de önceden tanımlanmış ortam değişkenleri dosyadaki ayarların önüne geçebilir. Ayarları değiştirdikten sonra ilgili programları yeniden başlatın.

### 4. Veritabanını Hazırlayın

Supabase SQL Editor üzerinden:

- **Yeni ve boş veritabanında:** önce `database/000_base.sql`, ardından `database/001_ac_fields.sql` dosyasını çalıştırın.
- **Mevcut proje tabloları varsa:** yalnızca `database/001_ac_fields.sql` dosyasını çalıştırın.

AC geçişi, mevcut ölçüm tablosuna güç faktörü, enerji ve frekans sütunlarını ekler. Eski ölçümleri silmez veya AC ölçümü olarak dönüştürmez.

## Sistemi Çalıştırma

DC fan ölçümleri ESP32 ve INA219'dan MQTT'ye, oradan Python dinleyicisinin SQLite
kuyruğu ve FastAPI üzerinden Supabase'e gider. Panelde gerçek fan profili
`dc/dc-fan-01/device` olarak görünür. `CSV indir`, seçili kayıt aralığındaki ham
ölçümleri indirir. **Son kayıtlar** seçimi son 20 ölçümü verir.

Windows'ta proje klasöründe `.\start.ps1` komutuyla API ve MQTT dinleyicisini
birlikte açın. Panel [localhost:8000](http://127.0.0.1:8000/) adresindedir.
Çıktılar `runtime/logs` altında tutulur, `Ctrl+C` betiğin süreçlerini kapatır.

### Telegram kurulumu

Gerçek fan profili için bir bot oluşturun ve Telegram'da botla sohbeti
`/start` ile başlatın. Bot anahtarını ve sayısal sohbet kimliğini yalnızca
yerel `.env` dosyasındaki `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` alanlarına yazın.
`.\start.ps1` iki ayar da mevcutsa bildirim sürecini açar. Akım alarmı
bildirimleri için doğrulanmış yerel fan kuralının da mevcut olması gerekir.
Ölçüm 15 saniye kesildiğinde ve geri geldiğinde bildirim gönderilir.

```powershell
& .\.venv\Scripts\python.exe -m notify.telegram --test
```

Bu komut yapılandırılan sohbete bir test mesajı gönderir.

### DC fan deneyi

Canlı deney için sistemi başlattıktan sonra ayrı bir PowerShell'de:

```powershell
& .\.venv\Scripts\python.exe -m analysis.run_experiment
```

Araç güncel fan ölçümünü kontrol eder, 30 dakikalık normal çalışmayı zamanlar
ve üç fren ile iki durdurmanın başlangıç anlarını Enter ile kaydeder.
Oturum JSON'u ve doğrulama raporu `runtime/fan-experiments` altında oluşur.
Tamamlanmış oturumu tekrar doğrulamak için `--session <session.json>` kullanın.
Kılavuzlu deney rapor üretir. Alarm kuralını etkinleştirmek için aşağıdaki
doğrudan doğrulama komutunun canlı ölçüm seçeneği kullanılır.

Başlangıç ve olay saatlerini Türkiye saatiyle girin. Canlı ölçümlerle başarılı
doğrulama, yerel `analysis/dc_fan_rule.json` dosyasını üretir.
Kaydedilmiş deneyi cihaz olmadan yinelemek için araca `--measurements` ile
deney JSON'unu verin. Bu kullanım canlı kuralı etkinleştirmez.

```powershell
& .\.venv\Scripts\python.exe -m analysis.validate_dc_fan `
  --normal 2026-12-08T15:51:00 2026-12-08T16:21:00 `
  --fren 2026-12-08T16:21:30 --fren 2026-12-08T16:22:10 --fren 2026-12-08T16:22:50 `
  --durdurma 2026-12-08T16:23:30 3 --durdurma 2026-12-08T16:24:10 3 `
  --measurements docs/dc_fan_deney_2026-12-08.json
```

Süreçlerin ayrıntıları [mimari notunda](docs/MIMARI.md) yer alır.

### Süreçleri ayrı terminallerde çalıştırma

Aşağıdaki komutları proje klasöründe, üç ayrı terminalde çalıştırın.

### Terminal 1 — API

```powershell
& .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

- Web paneli: http://127.0.0.1:8000/
- API dokümantasyonu: http://127.0.0.1:8000/docs
- Aktif cihaz ayarı: http://127.0.0.1:8000/api/config

### Terminal 2 — MQTT Dinleyicisi

```powershell
& .\.venv\Scripts\python.exe .\mqtt\subscriber.py
```

`DİNLENİYOR` mesajı, topic aboneliğinin kurulduğunu gösterir.

### Terminal 3 — AC Simülatörü

```powershell
& .\.venv\Scripts\python.exe .\mqtt\publisher_ac.py --count 3 --interval 2
```

Bu komut iki saniye arayla üç sahte AC ölçümü gönderir.

Subscriber terminalinde `POST OK 200` görülmesi, API’nin kaydı başarılı olarak yanıtladığını gösterir. Son ölçümler web panelinde görüntülenebilir.

Programları durdurmak için ilgili terminalde `Ctrl+C` kullanın.

### Gerçek 12 V DC fan profili

ESP32 + INA219 ile ölçülen gerçek fan için `.env` ve `mqtt/mqtt.env` şöyle ayarlanır:

```text
# .env
MONITOR_MODE=dc
MONITOR_DEVICE_ID=dc-fan-01
MONITOR_SOURCE=device

# mqtt/mqtt.env
MQTT_TOPIC=energy/<benzersiz-ad>/dc-fan-01/measurements
DEVICE_ID=dc-fan-01
EXPECTED_SOURCE=device
```

Panel `12 V DC fan · Cihaz ölçümleri` gösterir. Bu profilde AI alarmı kapalıdır; model fan verisiyle eğitilip doğrulanana kadar analiz uçları 503 döner. `sim-dc-01` yalnızca 5 V simülasyon deneyi için ayrılmıştır. Cihaz mesajında `measured_at` (saat dilimli ISO), `measurement_id` (UUID) ve `source="device"` zorunludur; akım ve güç negatif olamaz.

## Yapay Zekâ Çalışmaları

Eski 5 V DC deneyleri `analysis` klasöründe korunur; bu model AC ölçümlerine uygulanmaz.

AC simülasyonunda v1 Isolation Forest ile karşılaştırılan v2 EllipticEnvelope modeli kullanılır. Aynı güç/güç faktörü pencere ortalamaları, normal eğitim ve ayrı normal kalibrasyonla değerlendirilir. Yeni son testte v2, 12 olayın tamamında tespit üretti; bu olay koşularında yeni yanlış alarm yoktu. Ayrı altı saatlik sentetik normal kontrolde 1 yanlış alarm oluştu. Bunlar gerçek cihaz doğruluğu veya yüzde 100 örnek başarısı anlamına gelmez.

[Değerlendirme raporu](docs/ac_model_report.md)

Modeli yerelde üretmek için:

```powershell
& .\.venv\Scripts\python.exe -B .\analysis\ac_simulation.py
```

Canlı analiz yalnızca `AC_SIMULATION_AI=true`, AC modu ve `ac-demo-01 / simulator` profiliyle açılır. Gerçek cihaz verisi bu modele alınmaz. Yeni alarm tablosu için `database/002_ac_simulation_events.sql` çalıştırılmalıdır.

[Canlı demo, kuyruk ve kopma testi kurulumu](docs/PARCA_ONCESI_KURULUM.md)

Canlı demoda 100 W güç olayı yaklaşık 5,4 saniyelik kural alarmıyla panelde doğrulandı. V1 ile aynı koşuda küçük sapma kaçmıştı. V2 ile 75 ölçümlük yeni canlı demoda 55,78 W başlangıçlı AI alarmı ve 100 W kural alarmı Supabase'e kaydedilerek doğrulandı. Bu, sentetik veriyle gerçek taşıma zinciri testidir; fiziksel cihaz hâlâ doğrulanmamıştır.

## Testler

```powershell
& .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Testler; API davranışını, ölçüm doğrulamasını, AC/DC ayrımını ve yayıncı kontrollerini kapsar. Otomatik testler canlı Supabase veya MQTT broker kullanmaz. Ayrı kesinti testi gerçek localhost HTTP sunucusunda bağlantı yokluğu, sıralı toparlanma ve kayıttan sonra yanıt kaybını sınar.

AC simülasyonu ayrıca MQTT → API → Supabase → dedektör → alarm kaydı → panel akışı üzerinden elle doğrulanmıştır.

51 Python testi ve sahte ekran/HTTP verisiyle çalışan panel JavaScript kontrolü geçmiştir:

```powershell
node .\tests\dashboard_smoke.cjs
```

Bu kontroller gerçek donanım doğrulamasının yerine geçmez.

## Proje Yapısı

```text
ai-energy-monitor/
├── main.py                  # FastAPI uygulaması
├── measurement_schema.py    # Ölçüm doğrulama modeli
├── settings.py              # Panel ve çalışma profili ayarları
├── requirements.txt
├── .env.example
├── dashboard/
│   └── index.html           # Ölçüm paneli
├── mqtt/
│   ├── config.py            # Ortak MQTT bağlantı ayarları
│   ├── subscriber.py        # MQTT → HTTP köprüsü
│   ├── publisher_ac.py      # AC ölçüm simülatörü
│   └── mqtt.env.example
├── database/
│   ├── 000_base.sql         # Boş veritabanı kurulumu
│   └── 001_ac_fields.sql    # AC alanlarının eklenmesi
├── analysis/                # AC eğitim/canlı analiz ve eski DC deneyleri
└── tests/                   # Otomatik testler
```

## Güvenlik ve Mevcut Sınırlar

- Public MQTT broker yalnızca sahte test verileri için kullanılmalıdır.
- Benzersiz topic, erişim kontrolü veya kimlik doğrulama sağlamaz.
- Gerçek tüketim verileri için özel broker, TLS ve topic erişim kuralları gerekir.
- MQTT istemcileri TLS ve kullanıcı adı/parola ayarlarını destekler.
- Mevcut API kimlik doğrulaması içermez; doğrudan internete açılmamalıdır.
- `.env`, `mqtt.env` ve gizli anahtarlar Git’e eklenmemelidir.
- MQTT broker onayı, verinin veritabanına kaydedildiğini garanti etmez.
- Subscriber ölçümleri `runtime/` altında SQLite kuyruğunda tutar; ağ/5xx/429 hatalarında gecikmeli ve sıralı tekrar yapar. Kalıcı 4xx hatalar silinmeden incelemeye ayrılır.
- QoS1 mesajı yerel disk kaydından sonra onaylanır. Disk arızası, QoS0 veya broker oturumunun silinmesi için kayıpsızlık garantisi yoktur.
- Aktif alarm panelde gösterilir; tamamlanınca veritabanına kaydedilir. Ölçüm boşluklarında kesinti sayacı artar.
- Gerçek 230 V ölçümü ve donanım bağlantısı henüz doğrulanmamıştır.

## Takım Çalışması

Her geliştirici kendi yerel ayar dosyalarını oluşturmalıdır. Gizli anahtarlar depoda veya pull request içinde paylaşılmamalıdır.

Değişiklikler ayrı branch üzerinde geliştirilip test edildikten sonra pull request ile birleştirilmelidir.

## Sonraki Aşamalar

- AC modelinin yanlış alarm ve kesintili tespit davranışını yeni verilerde iyileştirmek
- Gerçek ölçüm donanımının seçimi ve entegrasyonu
- Gerçek verilerle model değerlendirmesi
- Gerçek cihazla bağlantı kopması ve yeniden başlatma doğrulaması
- Gerçek kullanım için erişim kontrolü ve bağlantı güvenliği

Yerel çalışma dosyaları (`runtime/`), model çıktıları (`analysis/ac_artifacts/`) ve gizli ayarlar Git dışında tutulur.
