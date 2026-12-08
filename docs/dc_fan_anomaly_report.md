# DC fan anomali doğrulaması

Başarılı

- Normal aralık 08.12.2026 15:51:00 – 16:21:00 (TSİ).
- İlk 20 dk kalibrasyon aralığı (1200 ölçüm) 93.1–118.1 mA.
- Alarm bandı 89.1–122.1 mA. Alt ve üst sınırın dışında en az 0,75 sn.
- Normal aralıkta yanlış alarm 0. Son üçte birlik bölüm eşik hesabında kullanılmadı.

| Olay (TSİ) | Sonuç | Akım yönü | Algılama gecikmesi |
| --- | --- | --- | --- |
| Fren 1 (16:21:30) | Yakalandı | yüksek | 2.63 sn |
| Fren 2 (16:22:10) | Yakalandı | yüksek | 5.63 sn |
| Fren 3 (16:22:50) | Yakalandı | yüksek | 3.63 sn |
| Durdurma 1 (16:23:30) | Yakalandı | yüksek | 1.63 sn |
| Durdurma 2 (16:24:10) | Yakalandı | yüksek | 2.63 sn |

Yakalanan 5/5, kaçırılan 0, yanlış alarm 0.
Gecikme ölçüm zamanına göredir. Ağ aktarımı ve panelin beş saniyelik yenileme aralığı dahil değildir.

## Veri kaynağı notu

Deney sırasında 16:13:36 – 16:31:44 (TSİ) arasında subscriber `PermissionError` (WinError 5) ile çöktü ve bu 1088 saniyelik ölçümler Supabase'e yazılamadı.
ESP32 aynı ölçümleri seri porta da yazdırdığı için kayıp bölüm Arduino seri monitör logundan geri kazanıldı:

- Supabase'deki 15:51:00 – 16:13:36 aralığındaki 1357 ölçümün tamamı seri logdaki satırlarla V/mA/W olarak birebir eşleşti (uyuşmazlık 0), ölçüm aralığı sabit 1 sn.
- Boşluktan sonraki ilk Supabase kaydı (16:31:44) seri logda tam 1088 satır sonra geliyor; bu, 1 sn aralığın kesintisiz sürdüğünü doğrular.
- Geri kazanılan satırlara zaman damgası `16:13:36.631 + satır farkı × 1 sn` olarak verildi. Değerler seri logdaki yuvarlanmış hallerdir (mA 0,1, W 0,001 hassasiyet).
- Birleşik veri: `docs/dc_fan_deney_2026-12-08.json` (geri kazanılan satırlarda `recovered_from: "serial_log"`).

Doğrulama `--measurements` ile bu birleşik veri üzerinden yapıldı; bu yüzden betik `analysis/dc_fan_rule.json` dosyasını otomatik oluşturmadı.

## Gözlemler

- Bu fanda tam durdurma akımı düşürmüyor, yükseltiyor (yaklaşık 200 mA'e kadar). İki olay türü de "yüksek akım" olarak yakalandı.
- Fren akımları 114–138 mA, üst sınır 122,1 mA. Fren 2'nin 5,6 sn gecikmesi akımın sınırı geç aşmasından. Daha hafif bir fren kaçabilir; eşik payı dar.
