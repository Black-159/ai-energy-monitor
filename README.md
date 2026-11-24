# Yapay Zekâ Destekli Akıllı Enerji İzleme Sistemi

230 V AC yüklerin ölçümlerini toplamak, tüketim geçmişini göstermek ve olağan dışı davranışları incelemek için geliştirilen IoT projesi.

**Mevcut aşama:** sahte AC ölçümleriyle yerel geliştirme. Gerçek ölçüm donanımı henüz bağlanmadı. Sistem röle veya priz açma/kapatma işlevi içermez.

## Nasıl çalışır?

```text
AC simülatörü → MQTT broker → Subscriber → Kalıcı SQLite kuyruğu
                                                ↓
                                             FastAPI
                                                ↓
                                             Supabase
                                                ↓
                                             Web paneli

Supabase ölçümleri → Deneysel AC dedektörü → Tamamlanan simülasyon alarmları
```

Donanım seçildiğinde simülatör yerine cihazın ölçümlerini ortak JSON biçimine çeviren adaptör hazırlanacaktır.

## Özellikler

- Gerilim (V), akım (A), aktif güç (W), güç faktörü, enerji (Wh) ve frekans (Hz).
- Son ölçüm, güç geçmişi, kayıt aralığı filtresi ve güncellik uyarısı.
- Ölçüm zamanı ve sunucuya kayıt zamanının ayrı gösterilmesi.
- Diske yazılan ölçüm kuyruğu ve sırası korunan HTTP tekrarları.
- Aynı UUID ile gelen tekrarların kayıt içeriğiyle doğrulanması.
- Bağlantı, bekleyen/inceleme gereken kayıt ve analiz durumu göstergeleri.
- Yalnızca simülatörde, açıkça etkinleştirilen deneysel AC analizi.
- Eski 5 V DC deneylerinin ve alarmlarının AC'den ayrılması.

## Yapay zekâ durumu

Isolation Forest, normal 45–55 W **sentetik AC yükü** için eğitildi. Eğitim, normal eşik ayarı ve test koşuları ayrıdır. Kural + AI, üç senaryodaki 12 olayın her birinde en az bir tespit üretti; ayrıca 4 yeni yanlış alarm verdi. Olay boyunca tespit kesintili olabilir; bu sonuç yüzde 100 doğruluk anlamına gelmez.

[Model değerlendirme raporu](docs/ac_model_report.md)

Canlı AC analizi varsayılan olarak kapalıdır. `AC_SIMULATION_AI=true` yalnızca `ac-demo-01 / simulator / ac` profiline izin verir. **Gerçek cihaz verisi için bu model etkinleşmez.**

## Kullanılan teknolojiler

Python 3.13, FastAPI, Supabase/PostgreSQL, Paho MQTT, SQLite, scikit-learn, HTML/CSS/JavaScript ve Chart.js.

## Kurulum

```powershell
git clone https://github.com/Black-159/ai-energy-monitor.git
cd ai-energy-monitor
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path .\mqtt\mqtt.env)) { Copy-Item .\mqtt\mqtt.env.example .\mqtt\mqtt.env }
```

Backend `.env` dosyasına kendi Supabase URL ve yalnız sunucuda tutulan yetkili anahtarını ekle. AC başlangıç ayarları:

```dotenv
MONITOR_MODE=ac
MONITOR_DEVICE_ID=ac-demo-01
MONITOR_SOURCE=simulator
AC_SIMULATION_AI=false
```

`mqtt/mqtt.env` içinde broker/API adresi, `DEVICE_ID=ac-demo-01` ve benzersiz topic ayarlanır. Örnek topic'teki `CHANGE-ME` değiştirilmelidir. Publisher ve subscriber aynı topic'i kullanır. Ortam değişkenleri dosyadan önceliklidir. Gizli ayarları paylaşma veya Git'e ekleme.

### Veritabanı

- Boş yeni veritabanı: `database/000_base.sql`, ardından `001_ac_fields.sql`.
- Mevcut ölçüm tabloları: yalnızca `001_ac_fields.sql`.
- Deneysel AC alarmları: ayrıca `002_ac_simulation_events.sql`.

SQL dosyaları Supabase SQL Editor'da çalıştırılır. `000_base.sql` mevcut tabloları görünce işlemi durdurur. DC alarm tablosu AC alarm tablosundan ayrıdır.

## Çalıştırma

Proje kökünde ayrı terminaller aç:

```powershell
# API
& .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

```powershell
# MQTT köprüsü
& .\.venv\Scripts\python.exe .\mqtt\subscriber.py
```

```powershell
# Üç sahte AC ölçümü
& .\.venv\Scripts\python.exe .\mqtt\publisher_ac.py --count 3 --interval 2
```

Panel: http://127.0.0.1:8000/ · API dokümantasyonu: http://127.0.0.1:8000/docs

**Canlı simülasyon analizi, kuyruk inceleme ve bağlantı kopması testi:** [Adım adım kurulum](docs/PARCA_ONCESI_KURULUM.md).

## Ölçüm sözleşmesi

Zorunlu HTTP alanları: `device_id`, `voltage`, `current`, `power`.
MQTT ayrıca `measured_at` (saat dilimli ISO tarih), `measurement_id` (UUID) ve `source` (`simulator` / `device`) ister.
İsteğe bağlı AC alanları: `power_factor`, `energy_wh`, `frequency_hz`. AC analizi güç faktörü ve geçerli ölçüm kimliği/zamanı ister.

Sayısal alanlar gerçek JSON sayısı olmalıdır; metin sayılar, true, NaN/Infinity kabul edilmez. AC'de V×I görünür güçtür; aktif güç yerine otomatik kullanılmaz. Enerji sayacı cihaz/simülasyon yeniden başlayınca sıfırlanabilir.

## Kontroller

```powershell
& .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
node .\tests\dashboard_smoke.cjs
```

Otomatik testler gerçek Supabase'e yazmaz. Python testleri veri doğrulama, yeniden başlatma, tekrar gönderim, API ve analiz akışını; Node kontrolü panel JavaScript'ini sahte ekran ve HTTP verisiyle sınar. Görsel tarayıcı ve gerçek donanım doğrulamasının yerine geçmez.

## Güvenlik ve sınırlar

Public broker yalnızca sahte veri içindir. Benzersiz topic erişim yetkisi sağlamaz. Gerçek tüketim için özel broker, TLS, cihaz yetkileri ve uygun muhafaza/elektriksel kurulum gerekir. MQTT istemcileri TLS ve kullanıcı adı/parola ayarlarını destekler.

API kimlik doğrulaması içermez ve yalnızca yerelde çalıştırılmalıdır. İnternete açılmadan önce erişim kontrolü gerekir. Broker onayı Supabase kaydı değildir; kalıcı kuyruk ağ kesintilerine dayanımı artırır ancak disk arızası, QoS0 veya broker'ın sildiği oturumlar için kayıpsızlık garantisi vermez.

Aktif alarmlar panelde süreç durumundan gösterilir; veritabanına tamamlandıklarında yazılır. Ölçüm boşluğu aktif alarmı tamamlanmış gibi kaydetmez; kesinti sayacı artar. Ayrıntılar kurulum belgesindedir.

## Takım çalışması ve sonraki aşama

Her geliştirici kendi yerel ayar dosyalarını oluşturur. Özellikler ayrı branch ve pull request ile birleştirilir. `runtime/`, eğitim çıktıları, şifreler ve sanal ortam Git dışında tutulur.

Donanım seçimi, cihaz adaptörü, referansla gerçek ölçüm doğrulaması ve gerçek yük verisiyle bağımsız AI eğitimi sonraki aşamadır. Bu proje elektriksel koruma cihazı değildir.
