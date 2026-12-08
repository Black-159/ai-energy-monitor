# DC fan izleme mimarisi

```mermaid
flowchart TD
    Fan["ESP32 ve INA219"] --> Broker["MQTT broker"]
    Broker --> Subscriber["MQTT subscriber ve SQLite kuyruk"]
    Subscriber --> API["FastAPI"]
    API <--> DB["Supabase ölçümleri"]
    API --> Panel["Web paneli"]
    API --> Worker["Telegram bildirim süreci"]
    Worker --> Telegram["Telegram sohbeti"]
```

ESP32'nin ölçümleri MQTT üzerinden gelir. Subscriber teslim edilecek ölçümleri
yerel SQLite kuyruğunda tutar ve FastAPI'ye gönderir. FastAPI ölçümleri
Supabase'e yazar. Panel ve isteğe bağlı Telegram süreci, ölçümleri ve fan
alarmlarını FastAPI'den okur. Panel, CSV dışa aktarımında seçili zaman aralığının
ham ölçümlerini kullanır. Ölçüm zamanı TSİ, akım mA ve güç W olarak yazılır.

## Akım alarmı

Gerçek fan kuralı, doğrulanmış yerel akım bandını kullanır. Akım aynı yönde
en az 0,75 saniye bant dışındaysa alarm oluşur. Ölçümler arasındaki 1,8 saniyeyi
aşan boşluk sürekliliği böler. Panel, aktif uyarıyı ve son 7 günden en yeni
100 tamamlanan alarmı gösterir. Telegram ayarları varsa süreç, başlangıç,
bitiş, ölçüm kesintisi ve ölçümün geri gelmesi bildirimlerini kuyruğa alır.
Gönderim durumu `runtime/telegram-alerts.sqlite` içinde saklanır.

## Doğrulama

Deney aracı 30 dakikalık normal çalışmanın ilk 20 dakikasıyla akım bandını
hesaplar. Etiketlenen üç fren ve iki durdurmayı yakalamasını ve yanlış alarm
çıkmamasını kontrol eder. Canlı koşuda ölçüm kapsaması yetersizse en uzun kayıt
boşluğunu raporlar. Başarılı canlı doğrulama, yerel kural dosyasını üretir.

8 Aralık 2026 deneyinde subscriber kesintisi sırasında bazı ölçümler Supabase'e
ulaşmadı. Birleşik deney dosyasında Arduino seri logundan kurtarılan ölçümler
`recovered_from: "serial_log"` olarak işaretlidir. Bu birleşik kaydın çevrimdışı
tekrar oynatımında beş olay da yakalandı. Ayrıntılar
[DC fan anomali raporunda](dc_fan_anomaly_report.md) yer alır.
