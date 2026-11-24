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

## Yapay Zekâ Çalışmaları

Önceki 5 V DC simülasyonunda eşik tabanlı tespit ile Isolation Forest birlikte denenmiştir. Bu deneyler `analysis` klasöründe bulunmaktadır.

**DC modelinin sonuçları AC sistem için geçerli kabul edilmez.** AC modunda mevcut DC dedektörünün analiz okuması ve alarm kaydetmesi engellenmiştir.

AC için planlanan çalışma:

1. Normal AC simülasyon verisi oluşturmak
2. Normal verilerle ayrı bir model eğitmek
3. Eğitimden ayrı verilerle karar eşiğini belirlemek
4. Modelin görmediği senaryolarda tespit ve yanlış alarm sonuçlarını ölçmek
5. Gerçek donanım verisi geldiğinde yeniden eğitim ve değerlendirme yapmak

AC modeli henüz eğitilmediği için panel ayarlarında `ai_ready: false` görülmesi normaldir. Sentetik veride alınacak sonuçlar, gerçek cihaz başarısı olarak sunulmayacaktır.

## Testler

```powershell
& .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Testler; API davranışını, ölçüm doğrulamasını, AC/DC ayrımını ve yayıncı kontrollerini kapsar. Otomatik testlerde gerçek Supabase veya MQTT bağlantısı kullanılmaz.

AC simülasyonu ayrıca MQTT → API → Supabase → panel akışı üzerinden elle doğrulanmıştır.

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
├── analysis/                # Mevcut DC analiz deneyleri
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
- Subscriber kuyruğu bellektedir; başarısız HTTP kayıtları için kalıcı tekrar mekanizması henüz yoktur.
- Gerçek 230 V ölçümü ve donanım bağlantısı henüz doğrulanmamıştır.

## Takım Çalışması

Her geliştirici kendi yerel ayar dosyalarını oluşturmalıdır. Gizli anahtarlar depoda veya pull request içinde paylaşılmamalıdır.

Değişiklikler ayrı branch üzerinde geliştirilip test edildikten sonra pull request ile birleştirilmelidir.

## Sonraki Aşamalar

- AC simülasyonu için anomali tespiti modeli
- Gerçek ölçüm donanımının seçimi ve entegrasyonu
- Gerçek verilerle model değerlendirmesi
- Bağlantı kopmalarına karşı kalıcı veri kuyruğu
- Gerçek kullanım için erişim kontrolü ve bağlantı güvenliği
