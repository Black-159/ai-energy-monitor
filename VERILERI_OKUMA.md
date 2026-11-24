# Ölçümleri okuma

Proje klasöründe PowerShell açın:

```powershell
& .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

API zaten açıksa `--reload` değişikliği yükler. Tarayıcıdan http://127.0.0.1:8000/docs sayfasını yenileyin. GET /api/veriler → Try it out → Execute ile kayıtları okuyun. Bu istek kayıt eklemez.

- http://127.0.0.1:8000/api/veriler : Son 20 ölçüm.
- http://127.0.0.1:8000/api/veriler?limit=3 : Son 3 ölçüm.
- http://127.0.0.1:8000/api/veriler?device_id=esp32-demo&limit=3 : Bu cihazın son 3 ölçümü.

GET okumak, POST eklemek için kullanılır. `limit` en fazla kaç kayıt getirileceğini, `device_id` cihaz filtresini belirtir. En yeni kayıt ilk sıradadır. `created_at` sunucuya kayıt zamanıdır; cihaz ölçüm zamanı değildir. Zaman damgaları saat dilimi bilgisi taşır.

Yanıt JSON dizisidir. Kayıt bulunmazsa 200 ve [] gelir. limit 1–100 arasında olmalı; yanlış değer 422 döndürür. Supabase erişilemiyorsa 502 döner. API ve Supabase açık olmalıdır; GET için publisher ve subscriber gerekli değildir.

Bu sürüm yerel öğrenme demosudur, kullanıcı yetkilendirmesi içermez. `127.0.0.1` üzerinde kullanın. İnternete açmadan önce erişim kontrolü eklenmelidir.

## Otomatik testler

```powershell
& .\.venv\Scripts\python.exe -B -m unittest discover -s .\tests -v
```

Testler gerçek tabloya erişmez; veritabanı HTTP yanıtlarını yerelde taklit eder. Supabase anahtarı gerekmez. Kurulu Starlette sürümü TestClient için httpx kullanımı hakkında bir deprecation uyarısı verebilir; bu uyarı test başarısızlığı değildir.
