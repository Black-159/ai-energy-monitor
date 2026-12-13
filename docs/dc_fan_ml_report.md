# DC fan Isolation Forest karşılaştırması (gölge mod)

Model canlı alarm üretmiyor; v1 kural alarm kaynağı olarak kalıyor.

## Kurulum

- Eğitim: 13.12.2026 15:35–16:06 (TSİ) arası normal çalışma, 1435 örnek. Etiketli olayların ve deney aracı kayıt almadan önce yapılmış 4 olayın (15:37:19, 15:37:45, 15:42:54, 15:43:05; akım grafiğinden belirlendi) ±10 sn çevresi çıkarıldı.
- Normal süre dedektörlerden bağımsız tanımlandı; üç yöntemin yanlış alarmları aynı süre üzerinden sayıldı.
- Özellikler: son 3 sn medyanının, ondan önceki 120 sn medyanından sapması (akım sapması (mA), güç sapması (W), akım std (mA)). Sistem açıldıktan sonra ilk ~60 sn model karar vermez.
- IsolationForest(n_estimators=300, random_state=42).
- Eşik: eğitim skorlarının %99.5 yüzdeliği = 0.6715. Test olaylarına bakılarak ayarlanmadı.
- Alarm: 2 ardışık anormal örnek (v1 kuraldaki 0,75 sn ile aynı).
- Kural bandı: 89.1–122.14 mA (analysis/dc_fan_rule.json, değişmedi).
- Bir alarm, olay başlangıcı ile bitişinden 2 sn sonrası arasında gelirse o olayı yakalamış sayılır.

## 8 Aralık (ayrılmış test)

5 etiketli olay, 1881 sn normal çalışma.

| Yöntem | Yakalanan | Ortalama gecikme (sn) | En uzun gecikme (sn) | Yanlış alarm | Saatte yanlış alarm |
| --- | --- | --- | --- | --- | --- |
| v1 kural | 5/5 | 3.23 | 5.63 | 0 | 0.0 |
| Medyan-3 kural | 5/5 | 4.23 | 6.63 | 0 | 0.0 |
| Isolation Forest | 5/5 | 3.03 | 3.63 | 2 | 3.8 |

| Olay (TSİ) | Süre (sn) | Olay içi tepe (mA) | v1 kural | Medyan-3 | Isolation Forest |
| --- | --- | --- | --- | --- | --- |
| Fren 16:21:30 | 10.0 | 138.0 | 2.63 | 3.63 | 2.63 |
| Fren 16:22:10 | 10.0 | 134.8 | 5.63 | 6.63 | 3.63 |
| Fren 16:22:50 | 10.0 | 134.3 | 3.63 | 4.63 | 3.63 |
| Durdurma 16:23:30 | 3.0 | 200.0 | 1.63 | 2.63 | 2.63 |
| Durdurma 16:24:10 | 3.0 | 200.5 | 2.63 | 3.63 | 2.63 |

- Isolation Forest yanlış alarmları: 16:01:22, 16:24:33

## 13 Aralık

14 etiketli olay, 1497 sn normal çalışma.

| Yöntem | Yakalanan | Ortalama gecikme (sn) | En uzun gecikme (sn) | Yanlış alarm | Saatte yanlış alarm |
| --- | --- | --- | --- | --- | --- |
| v1 kural | 13/14 | 2.63 | 5.58 | 0 | 0.0 |
| Medyan-3 kural | 13/14 | 3.63 | 6.58 | 0 | 0.0 |
| Isolation Forest | 14/14 | 2.58 | 3.55 | 1 | 2.4 |

| Olay (TSİ) | Süre (sn) | Olay içi tepe (mA) | v1 kural | Medyan-3 | Isolation Forest |
| --- | --- | --- | --- | --- | --- |
| Fren 15:44:04 | 7.2 | 179.5 | 1.46 | 2.46 | 2.46 |
| Durdurma 15:44:19 | 4.7 | 194.1 | 1.40 | 2.40 | 1.40 |
| Fren 15:49:08 | 5.6 | 122.9 | 5.58 | 6.58 | 2.58 |
| Durdurma 15:49:21 | 5.1 | 196.8 | 2.14 | 3.14 | 2.14 |
| Fren 15:50:05 | 7.3 | 127.8 | 3.78 | 4.78 | 2.78 |
| Durdurma 15:50:48 | 3.0 | 195.0 | 1.99 | 2.99 | 1.99 |
| Fren 15:50:56 | 4.6 | 125.7 | 4.42 | 5.42 | 3.42 |
| Fren 15:52:43 | 6.7 | 137.1 | 3.55 | 4.55 | 3.55 |
| Durdurma 15:52:54 | 2.6 | 195.5 | 1.71 | 2.71 | 2.71 |
| Fren 15:53:16 | 3.8 | 136.8 | 1.80 | 2.80 | 2.80 |
| Fren 15:55:00 | 4.2 | 153.9 | 2.17 | 3.17 | 2.17 |
| Fren 15:55:09 | 4.8 | 121.7 | kaçtı | kaçtı | 3.01 |
| Durdurma 15:55:29 | 4.0 | 195.3 | 1.67 | 2.67 | 2.67 |
| Fren 16:01:47 | 4.0 | 128.7 | 2.49 | 3.49 | 2.49 |

- Isolation Forest yanlış alarmları: 15:48:48

## Tasarım notu

İlk sürüm mutlak değerlerle (akım, güç, akım std, gerilim) eğitildi. 8 Aralık'ta 5/5 yakaladı ama 31 dk normal çalışmada 13 yanlış alarm verdi: o gün besleme 11,84 V, eğitim gününde 11,77 V idi ve model bu farkı arıza sandı. Gerilim çıkarılınca 8 kaldı; sapma özelliklerine geçilince 1–2 yanlış alarma indi. Sapma penceresi 60/120/300 sn denendi, sonuç benzer; 120 sn seçildi. Bu seçimler 8 Aralık sonuçları görülerek yapıldığı için 8 Aralık artık tamamen kör test sayılmaz; yeni bir günün verisiyle tekrar test edilmeli.

## Kısıtlar

- Olay sayısı az (8 Aralık 5, 13 Aralık 14). 5/5 başarı için tek taraflı %95 alt sınır yaklaşık %55, 14/14 için yaklaşık %81.
- 13 Aralık olayları eğitimde yok ama eğitimle aynı gün ve aynı oturumda; gerçek bağımsız test 8 Aralık.
- 8 Aralık verisinin 16:13:36–16:31:44 bölümü seri logdan geri kazanıldı (mA 0,1 hassasiyet).
- 8 Aralık durdurma süreleri 3 sn kabul edildi (doğrulamada 2–3 sn).
- Gecikmeler ölçüm zamanına göredir; ağ ve panel yenileme süresi dahil değildir.
