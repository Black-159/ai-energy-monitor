# MQTT ile AC simülasyonu

Güncel kurulum ve AC/DC profil açıklaması proje kökündeki README.md içindedir.
Tüm komutlar proje kökünde çalıştırılır; .env / mqtt.env mevcutsa üzerlerine örnek dosya kopyalama.

1. API: `& .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload`
2. Ayrı terminal: `& .\.venv\Scripts\python.exe .\mqtt\subscriber.py`
3. Ayrı terminal: `& .\.venv\Scripts\python.exe .\mqtt\publisher_ac.py --count 3 --interval 2`

API panelinde MONITOR_DEVICE_ID, MQTT dosyasında DEVICE_ID aynı olmalı (AC için ac-demo-01).
Her iki MQTT programı aynı topic/TLS/hesap ayarlarını okur. Ortam değişkenleri dosyadan önceliklidir.
Gerçek Supabase anahtarı yalnızca backend .env içinde kalır. Public broker yalnızca sahte test içindir;
benzersiz topic kimlik doğrulama sağlamaz. Gerçek cihaz için özel broker, TLS ve topic erişim kısıtları gerekir.

MESAJ ATLANDI: cihaz/JSON/zaman/UUID/kaynak ve sayısal değerleri kontrol et.
POST HATA: API çalışıyor mu kontrol et. HTTP 502: API veritabanına ulaşamıyor veya şema eksik olabilir.
HTTP 409: ölçüm UUID'si zaten kaydedilmiş. Yayın QoS1 olsa da HTTP kuyruğu runtime/ altında SQLite ile kalıcıdır;
Ağ ve geçici HTTP hatalarında sırası korunan kalıcı tekrar yapılır. Kalıcı 4xx hatalar diskte incelemeye ayrılır. Broker onayı veritabanı kaydını garanti etmez.
Eski publisher.py basit PF=1 sentetik deneydir; AC gösterimi için publisher_ac.py kullan.

Güncel kopma testi ve kuyruk komutları: [Donanım öncesi kurulum](../docs/PARCA_ONCESI_KURULUM.md).
