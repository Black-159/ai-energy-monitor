# Donanımdan önce yerel sistemi tamamlama

Bu sürüm ölçüm akışını ve deneysel AC simülasyon analizini hazırlar. Donanım seçimi yapılmadığı için fiziksel bağlantı ve cihaz adaptörü henüz doğrulanmış değildir. Gerçek cihazda AI kapalı kalır.

## Bir kere yapılacak hazırlık

1. Supabase SQL Editor'da `database/002_ac_simulation_events.sql` dosyasını çalıştır. Önceden 000 ve 001 tamamlandıysa onları tekrar çalıştırma. Yeni tablo RLS ile korunur; backend için yalnızca sunucuda tutulan yetkili anahtar gerekir. Anahtarı MQTT'ye veya Git'e koyma; izin hatasını çözmek için RLS'yi kapatma.
2. Modeli yerelde oluştur/güncelle:

```powershell
& .\.venv\Scripts\python.exe -B .\analysis\ac_simulation.py
```

3. Backend `.env` içinde `AC_SIMULATION_AI=true` ayarla. `MONITOR_MODE=ac`, `MONITOR_SOURCE=simulator`, `MONITOR_DEVICE_ID=ac-demo-01` kalmalı. Eski API ve subscriber süreçlerini Ctrl+C ile kapatıp yeniden başlat. Bu özellik yalnızca bu simülasyon profiline açılır; `source=device` ile etkinleşmez.

## Dört terminal

Proje klasöründe:

```powershell
# 1: API
& .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

```powershell
# 2: MQTT -> kalıcı kuyruk -> HTTP
& .\.venv\Scripts\python.exe .\mqtt\subscriber.py
```

```powershell
# 3: canlı AC simülasyon analizi (yayından ÖNCE başlat)
& .\.venv\Scripts\python.exe .\analysis\live_ac_detector.py
```

```powershell
# 4: 75 saniyelik demo: 15-39. örneklerde düşük güç sapması, 50-54'te 100 W güç olayı
& .\.venv\Scripts\python.exe .\mqtt\publisher_ac.py --count 75 --interval 1 --scenario demo
```

`--scenario pf` güç faktörü sapmasını, `--scenario normal` normal çalışmayı üretir. Anomali senaryoları 1 saniyelik örnekleme ister. 100 W bu 50 W sentetik yük için olaydır; elektriksel güvenlik sınırı değildir. AI'nın her örneği işaretleme garantisi yoktur; ilk modelde kesintili tespit ve yanlış alarmlar vardır.

Panel: http://127.0.0.1:8000/ . Bağlantı, bekleyen/inceleme gereken kayıt, aktif deneysel alarm ve tamamlanan alarmlar görünür. Tamamlanan alarmlar model kimliğine göre ayrılır; model yeniden üretildiğinde eski sürüm alarmları tabloda kalır fakat yeni model görünümüne karışmaz.

İlk dedektör çalışması mevcut son kayıttan başlar; geçmiş kayıtları varsayılan olarak yeniden analiz etmez. Checkpoint varsa kaldığı yerden sürer. `--replay-history` yalnızca bu model için checkpoint yokken geçmişten başlatır. Dedektör başlatılmadan yapılan bir yayını sonradan canlı gecikme testi sayma.

Ölçüm boşluğunda veya eksik/geç kayıt geldiğinde aktif alarm "tamamlandı" diye kaydedilmez: kesinti sayacı artar, geçmiş pencere sıfırlanır. Eksik kayıt sayacı da panelde görünür. Uzun süre veri gelmezse panelin ölçüm zamanı uyarısını dikkate al; son aktif durum taze ölçümün yerini tutmaz.

## Bağlantı kopması testi

Simülatör yayınlarken yalnız API'yi durdur. Subscriber çalışmaya devam eder ve ölçümleri `runtime/` SQLite kuyruğunda tutar. API'yi yeniden açınca eski kayıtlar önce, sırası korunarak gönderilir. Subscriber da kapatılırsa diske yazılmış ölçümler yeniden başlatılınca korunur.

MQTT QoS1 onayı yerel disk kaydından sonra verilir; broker onayı Supabase kaydı değildir. Sabit subscriber kimliği ve kalıcı broker oturumu kullanılır. Public broker oturumunu silerse, QoS0 gönderilirse, disk bozulur/dolarsa veya cihazın broker'a hiç ulaşmayan verisi varsa uçtan uca kayıpsızlık garanti edilmez. Aynı topic/cihaz için tek subscriber çalıştır.

API kaydı yazıp yanıt kaybolursa tekrar gönderilen UUID, aynı içerikle veritabanından doğrulanır. Eşleşen tekrar silinir; farklı içerik doğrulanmış tekrar sayılmaz. Ağ/5xx/429 hataları gecikmeli yeniden denenir; kalıcı 4xx hatalar diskte inceleme kuyruğuna ayrılır. Kuyruk 10.000 kayıtla sınırlıdır. Disk/kapasite hatasında mesaj onaylanmaz ve süreç durur; sorunu çözmeden sürekli yeniden başlatma.

```powershell
# Kuyruk adetleri
& .\.venv\Scripts\python.exe -m mqtt.delivery

# Kalıcı hatanın nedenini düzelttikten sonra tekrar dene
& .\.venv\Scripts\python.exe -m mqtt.delivery --requeue-dead
```

`runtime/` dosyalarını bekleyen veriler varken silme. Kuyruk yerel tüketim verisi içerebilir; Git'e eklenmez. Kayıt bazlı hata nedeni SQLite queue.error alanında tutulur. HTTP 401/403 için backend/API ayarını düzelt; 422 için şema/payload, 409 için UUID içerik çakışmasını incele.

## Kontroller

```powershell
& .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
node .\tests\dashboard_smoke.cjs
```

Python testleri sahte veritabanı HTTP sınırı kullanır; canlı Supabase'e yazmaz. Node kontrolü panel JavaScript'ini sahte ekran/HTTP verisiyle çalıştırır; görsel tarayıcı testi değildir. Yeni SQL ve gerçek yerel süreçlerle son demo ayrıca yapılmalıdır.

## Parçalar geldiğinde kalan iş

- Kesin cihaz modelinin desteklediği veri protokolü ve birimlerini doğrulamak.
- Gerilim/akım/aktif güç/PF/enerji alanlarını gerçek cihazdan ortak JSON sözleşmesine çevirmek.
- Güvenilir referansla ölçüm ve sayaç sıfırlanması davranışını kontrol etmek.
- Gerçek tüketim için özel broker, TLS ve cihaz başına topic yetkilerini kurmak. API yerelde kalır; internete açılacaksa ayrıca kimlik doğrulama gerekir.
- Gerçek normal çalışma verisini toplayıp ayrı model/bağımsız test hazırlamak. Sentetik model gerçek prizin güvenlik sistemi değildir.

230 V montajı veya fiziksel güvenlik testi bu yazılım hazırlığının parçası değildir; donanım seçimi ve uygun yetkinlikle yapılmalıdır.

## AI model v2

Varsayılan model EllipticEnvelope v2'dir. Karşılaştırma için `analysis/validate_ac_v2.py` çalıştırılır; yalnız aday üretir ve aktif dosyayı değiştirmez. Model yeniden eğitilmeden önce dedektörü durdur; model kimliği değiştiğinde yeni checkpoint kullanılır ve eski alarmlar kendi model kimliğinde kalır. Eski model bu bilgisayarda runtime/model-backup-* altında korunmuştur. Gerçek cihaz için bu sentetik modeli açma.
