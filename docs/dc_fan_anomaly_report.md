# DC fan anomali doğrulaması

Durum: Donanım deneyi ve Supabase okuması bekleniyor. Alarm kapalı.

- Profil: `dc-fan-01`, `source=device`.
- Normal akım bandı henüz ölçülmedi. Kural, normal aralığın ilk üçte ikisindeki akımın en küçük ve en büyük değerinden her iki yönde 4 mA payla bant çıkarır.
- Ölçüm akımı bant dışında en az 0,75 saniye kalırsa alarm oluşur. 1,8 saniyeyi aşan ölçüm boşluğu, arka arkaya gelen örnekleri birbirinden ayırır.
- Son normal bölüm kalibrasyona girmez. Geçme koşulu üç fren ve iki durdurmanın tamamını yakalamak ve etiketli kayıtta hiç yanlış alarm üretmemektir.
- Supabase bağlantısı bu oturumda kurulamadı. Yerel okuma API'sine erişim de soket izni nedeniyle başarısız oldu.

| Ölçüt | Gerçek fan sonucu |
| --- | --- |
| Normal akım bandı | Bekleniyor |
| Yakalanan fren | Ölçülmedi / 3 |
| Yakalanan durdurma | Ölçülmedi / 2 |
| Kaçırılan olay | Ölçülmedi |
| Yanlış alarm | Ölçülmedi |
| Algılama gecikmesi | Ölçülmedi |

Supabase okuması için mevcut uygulamanın ölçüm istemcisi kullanılır. Saatler tarihli ISO biçiminde verilir. Saat dilimi belirtilmediğinde Türkiye saati kullanılır. Aşağıdaki saatler yalnızca çalıştırma biçimini gösterir.

```powershell
python -m analysis.validate_dc_fan --normal 2026-12-08T16:00:00 2026-12-08T16:30:00 --fren 2026-12-08T16:30:20 --fren 2026-12-08T16:31:20 --fren 2026-12-08T16:32:20 --durdurma 2026-12-08T16:33:20 2 --durdurma 2026-12-08T16:34:20 3
```

Canlı Supabase kaydıyla başarılı doğrulama, `analysis/dc_fan_rule.json` dosyasını oluşturur. API bu dosya bulunduğunda yalnızca gerçek fan profilinin son 10 dakikalık ölçümlerinden aktif ve tamamlanan alarmları çıkarır. Panel beş saniyede bir yenilenir.
