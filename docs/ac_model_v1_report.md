# AC simülasyon modeli — ilk değerlendirme

Bu çalışma yalnızca sentetik 45–55 W yük ailesi içindir. Gerçek priz doğrulaması değildir.

## Yöntem

Isolation Forest: normal 10.000 örnekte eğitim; farklı tohumla üretilmiş normal 5.000 örnekte yüzde 1 alt skor eşiği. Test verileri eşik seçimine girmez. On örneklik geçmiş penceresi, beş ardışık şüpheli örnek ve deney amaçlı 75 W kuralı kullanılır. 75 W elektriksel güvenlik sınırı değildir.

Üç ayrı 1.800 örneklik test koşusu: toplam 5.400 örnek ve 12 sentetik olay.

| Test tohumu | Yalnız kural | Hibrit | Yeni yanlış alarm | Olay dışı işaretli örnek | Olay dışı işaret dönemleri |
|---|---|---|---|---|---|
| 3301 | 2/4 | 4/4 | 2 | 6 | 2 |
| 4409 | 2/4 | 4/4 | 1 | 1 | 1 |
| 5501 | 2/4 | 4/4 | 1 | 16 | 3 |

Olay yakalandı demek, o olay içinde en az bir örneğin işaretlenmesi demektir; yüzde 100 doğruluk veya olay boyunca kesintisiz tespit anlamına gelmez. Olay dışı dönemler, olaydan devam eden alarm kuyruklarını da içerir; yeni yanlış alarm sayısı bunlardan ayrıdır.

| Olay | İlk tespit gecikmesi (sn) | İşaretlenen / olay örneği (üç test toplamı) |
|---|---|---|
| power_spike | 0, 0, 0 | 9/9 |
| sustained_high_power | 0, 0, 0 | 90/90 |
| subtle_high_power | 14, 10, 12 | 42/120 |
| low_power_factor | 4, 4, 11 | 17/120 |

## Kullanım

```powershell
& .\.venv\Scripts\python.exe -B .\analysis\ac_simulation.py
```

Yerel model: `analysis/ac_artifacts/ac_simulation.joblib`. Eğitim bilgileri `metadata.json`, ayrıntılı sonuçlar `evaluation.json` içindedir. Üretilmiş dosyalar Git dışında tutulur; komut aynı eğitim ve testleri yeniden oluşturur. Yalnızca güvenilir yerel joblib dosyaları yüklenmelidir.

## Sınırlar ve sonraki adım

Model düşük sapmalarda kesintili tespit ve normal dönemlerde yanlış alarm üretiyor. Eğitim tamamlandı; canlı AC analizine bağlanmadı, API `ai_ready` alanı false kaldı. Gerçek cihaz verisiyle normal yük profili ve bağımsız doğrulama gerekir. Bu sonuçlar bir elektriksel koruma veya arıza teşhis garantisi değildir. Mevcut testleri tekrar tekrar eşik seçmek için kullanmak yerine, iyileştirmeler yeni ayar verisinde denenmeli ve yeni kapalı test setinde ölçülmeli.
