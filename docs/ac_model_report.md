# AC simülasyonu: model v2 değerlendirmesi

Bu sonuçlar yalnızca sentetik 45–55 W yük ailesine aittir. Gerçek priz, cihaz genellemesi veya elektriksel güvenlik doğrulaması değildir.

## Değişiklik ve gerekçe

İlk Isolation Forest modeli (v1), canlı demoda küçük güç artışını kaçırdı. V2 aynı iki nedensel özelliği — son 10 örneğin güç ve güç faktörü ortalamasını — EllipticEnvelope ile öğrenir. Bu yöntem tek, yaklaşık eliptik normal özellik kümesi varsayar; bu varsayım genel ev cihazları için doğrulanmış değildir.

Eğitim: 10.000 normal örnek; ayrı normal kalibrasyon: 5.000 örnek. V2 eşiği normal skorların alt yüzde 0,1 dilimidir (v1 yüzde 1). Beş ardışık şüpheli örnek alarm başlatır. 75 W yalnız bu simülasyonun kural eşiğidir. V2, kural örneklerinde AI penceresini temizler; böylece kural sonrasında kalan geçmişten yeni AI alarmı üretilmez.

Yöntem kaynağı: [scikit-learn EllipticEnvelope](https://scikit-learn.org/stable/modules/generated/sklearn.covariance.EllipticEnvelope.html).

## Ayrı son test

İlk kullanılan 7307/7403/7507 koşuları pencere yankısı teşhisinden sonra geliştirme verisi sayıldı. Son ölçüm için yeni 9107/9209/9301 koşuları kullanıldı. Önceki rapor runtime/ac-candidate/exploratory_before_echo_fix.json içinde korunur. Model kimliği ve veri özetleri validation.json içindedir.

| Tohum | V1 hibrit olay | V1 yeni yanlış alarm | V2 hibrit olay | V2 yeni yanlış alarm | V2 olay dışı örnek |
|---|---|---|---|---|---|
| 9107 | 3/4 | 2 | 4/4 | 0 | 16 |
| 9209 | 4/4 | 2 | 4/4 | 0 | 15 |
| 9301 | 3/4 | 2 | 4/4 | 0 | 16 |

V2 toplam 12/12 olayı en az bir örnekte yakaladı; bu yüzde 100 örnek doğruluğu değildir. Olay dışı örnekler, biten AI olayının pencere nedeniyle bir süre devam etmesini de içerir. Yeni yanlış alarm sayısı bu kuyruklardan ayrıdır.

| Olay | Yalnız kural: işaretli/toplam | Yalnız AI: işaretli/toplam | Hibrit: işaretli/toplam | Hibrit ilk gecikmeler (sn) |
|---|---|---|---|---|
| power_spike | 9/9 | 0/9 | 9/9 | 0, 0, 0 |
| sustained_high_power | 90/90 | 0/90 | 90/90 | 0, 0, 0 |
| subtle_high_power | 0/120 | 100/120 | 100/120 | 6, 8, 6 |
| low_power_factor | 0/120 | 108/120 | 108/120 | 4, 4, 4 |

## Normal kontrol koşuları

Üç yeni tohum, her biri hem değişken hem sabit 0,8 güç faktörüyle birer saat çalıştırıldı: toplam 21.600 sentetik örnek (6 saat). Her iki model aynı verilerde ölçüldü.

| Model | Yeni yanlış alarm | İşaretli normal örnek |
|---|---|---|
| v1 | 2 | 5 |
| v2 | 1 | 2 |

Bu küçük sentetik örneklem gerçek kullanım yanlış alarm oranını kanıtlamaz. V2 tamamen hatasız değildir.

## Yeniden üretme

```powershell
& .\.venv\Scripts\python.exe -B .\analysis\validate_ac_v2.py
```

Karşılaştırma ve aday model runtime/ac-candidate altında oluşur; çalışan model bu komutla değiştirilmez. Etkin modeli yeniden eğitmeden önce canlı dedektörü durdur. `analysis/ac_simulation.py` varsayılan olarak v2; `--algorithm isolation_forest` v1 üretir. Model dosyaları yalnız güvenilir yerel kaynaklardan yüklenir ve Git dışında tutulur.

## Önceki sonuçlar ve kalan sınırlar

[V1 ilk raporu](ac_model_v1_report.md). Canlı sistem hâlâ yalnız açıkça etkinleştirilmiş ac-demo-01/simulator profilindedir. Gerçek cihaz için adaptör, ölçüm doğrulaması, normal veri toplama ve yeni bağımsız eğitim/test gerekir. Geçiş ısınma penceresi ve bitişte alarm kuyruğu vardır; kısa veya farklı türdeki sapmalar kaçabilir.

## Gerçek taşıma zincirinde v2 simülasyon demosu

2026-11-24 tarihinde ayrı test topic'iyle 75 sahte ölçüm, gerçek MQTT → HTTP → Supabase → dedektör → alarm tablosu üzerinden gönderildi.

| Alarm | Başlangıç gücü | Süre |
|---|---|---|
| ai | 55.78 W | 23.69 sn |
| rule | 100 W | 5.40 sn |

Her iki alarm veritabanından okunarak doğrulandı; kuyruk ve bekleyen alarm adedi sıfırdı. Test süreçleri sonunda kapatıldı, API açık bırakıldı. Bu fiziksel ölçüm değildir. Model kimliği: `0af7413634e34bba71faf92674224d38d64a09f1f04e9a83a94325ec9b7471ba`.
