# AI destekli AC enerji izleme â€” geliÅŸtirme sÃ¼rÃ¼mÃ¼

230 V cihaz Ã¶lÃ§Ã¼mleri iÃ§in MQTT â†’ FastAPI â†’ Supabase â†’ web paneli altyapÄ±sÄ±.
AÃ§ma-kapama/rÃ¶le yoktur. GerÃ§ek donanÄ±m henÃ¼z seÃ§ilmedi ve test edilmedi.
Bu sÃ¼rÃ¼m AC veri sÃ¶zleÅŸmesini hazÄ±rlar; eski 5 V modelinin doÄŸruluÄŸunu AC iÃ§in iddia etmez.

## Windows kurulumu

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path mqtt/mqtt.env)) { Copy-Item mqtt/mqtt.env.example mqtt/mqtt.env }
```

.env iÃ§inde kendi Supabase projenin backend anahtarÄ±nÄ± yerel olarak ayarla. AnahtarÄ± paylaÅŸma.
VeritabanÄ±nda Ã¶nce database/000_base.sql, sonra database/001_ac_fields.sql Ã§alÄ±ÅŸtÄ±r.
Var olan tabloda yeni alanlar eklenir; eski veri silinmez. Eski projenin id sÃ¼tunu bigint olmalÄ±dÄ±r.
MQTT topic iÃ§indeki CHANGE-ME yerine benzersiz rastgele kimlik yaz.

```powershell
& .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Panel: http://127.0.0.1:8000/ â€” API: /docs.
AyrÄ± terminalde subscriber: `.\.venv\Scripts\python.exe mqtt/subscriber.py`.
Sentetik AC yayÄ±n: `.\.venv\Scripts\python.exe mqtt/publisher_ac.py`.
30 sahte kayÄ±t Ã¼retir. VarsayÄ±lan test broker ÅŸifresiz ve herkese aÃ§Ä±ktÄ±r; yalnÄ±zca sahte veriye uygundur.
AC demo yayÄ±ncÄ±sÄ± ÅŸu anda yalnÄ±zca anonim TCP test broker iÃ§indir. TLS/hesaplÄ± broker iÃ§in yayÄ±ncÄ± uyarlanmalÄ±dÄ±r.
GerÃ§ek tÃ¼ketimi public broker'a gÃ¶ndermeden Ã¶nce Ã¶zel broker ve TLS yapÄ±landÄ±rÄ±lmalÄ±.
API auth iÃ§ermez; internete aÃ§Ä±lmamalÄ±dÄ±r. Backend secret yalnÄ±zca gÃ¼venilen sunucuda tutulmalÄ±dÄ±r.

## Ã–lÃ§Ã¼m sÃ¶zleÅŸmesi

voltage V RMS, current A RMS, power aktif W, energy_wh Wh, frequency_hz Hz,
power_factor 0..1, measured_at saat dilimli ISO zaman, measurement_id UUID, source simulator/device.
AC power sensÃ¶rden okunur; V*I gÃ¶rÃ¼nÃ¼r gÃ¼Ã§tÃ¼r. PF=1 olmadÄ±ÄŸÄ±nda aktif gÃ¼ce eÅŸit deÄŸildir.
energy_wh sayaÃ§/simÃ¼lasyon koÅŸusu toplamÄ±dÄ±r; cihaz resetinde sÄ±fÄ±rlanabilir.
PZEM/Shelly adaptÃ¶rÃ¼ henÃ¼z yazÄ±lmadÄ±. DonanÄ±m seÃ§imine gÃ¶re birim dÃ¶nÃ¼ÅŸÃ¼mleri doÄŸrulanacak.

## AI durumu

analysis altÄ±ndaki mevcut deneyler 5 V DC araÅŸtÄ±rmasÄ±dÄ±r. live_detector AC iÃ§in varsayÄ±lan olarak engellenmiÅŸtir.
Model yÃ¼kÃ¼ tanÄ±yan normal AC verisiyle eÄŸitilmeden AC'de kullanÄ±lmayacak; 1.3 W sÄ±nÄ±rÄ± AC'ye taÅŸÄ±nmadÄ±.
AC modeli, versiyonlama, uygun eÅŸik ve cihaz bazlÄ± checkpoint sonraki aÅŸamadÄ±r.

## Kontroller

```powershell
& .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

## TakÄ±m Ã§alÄ±ÅŸmasÄ±

.env ve mqtt/mqtt.env ekip arkadaÅŸÄ±na gÃ¶nderilmez; herkes Ã¶rnek dosyadan kendi ayarÄ±nÄ± oluÅŸturur.
Ã–zellik branch'i aÃ§ â†’ kÃ¼Ã§Ã¼k commit â†’ pull request â†’ inceleme.
GerÃ§ek donanÄ±mdan veri alÄ±mÄ±, gÃ¼venlik/eriÅŸim kontrolÃ¼ ve AC model eÄŸitimi ayrÄ± gÃ¶revlerdir.
230 V baÄŸlantÄ± ÅŸemasÄ± bu depoda yoktur; montaj ve muhafaza yetkin kiÅŸi kontrolÃ¼ gerektirir.

## Mevcut bilgisayardaki AC geçişi

Aktif klasör: `C:\Users\alper\OneDrive\Masaüstü\iot`.
Yerel `.env`: MONITOR_MODE=ac, MONITOR_DEVICE_ID=ac-demo-01, MONITOR_SOURCE=simulator.
Yerel `mqtt/mqtt.env`: DEVICE_ID=ac-demo-01; topic de bu cihazı içermeli.
Ortam değişkenleri dosya ayarlarının önüne geçer; eski `$env:DEVICE_ID` değerini kaldır veya aynı kimliğe ayarla.
API ve subscriber eski süreçlerde yeni ayarları almaz; Ctrl+C ile durdurup yeniden başlat.
Eski Supabase satırları ve DC checkpoint dosyası korunur; AC panelinde eski DC kayıtları gösterilmez.

DC araştırmasına dönmek için API `.env` içinde MONITOR_MODE=dc, MONITOR_DEVICE_ID=sim-dc-01,
MONITOR_SOURCE=simulator ayarla, API'yi yeniden başlat. DC yayınında MQTT cihaz/topic kimliğini de sim-dc-01 yap.
Dedektör için ayrıca ENABLE_LEGACY_DC_DETECTOR=1 gerekir. API AC modundayken eski dedektörlerin
analiz okuması ve alarm yazması sunucuda engellenir. AC modeli hazır olana kadar AC alarmı oluşturulmaz.

POST JSON sayısal alanları gerçek JSON sayısı olmalı; `"230"`, true, NaN/Infinity reddedilir.
Dört alanlı eski sayısal HTTP payload kabul edilir; MQTT zaman, UUID ve kaynak da ister.
AC testi: API → subscriber → `mqtt/publisher_ac.py --count 3 --interval 2`.
Önce SQL geçişini uygula; yeni sütunlar yoksa AC POST 502 döner.
