"""Label arbitrary fan events and replay them with the existing band, without calibration."""
from datetime import datetime, timedelta
import json
import math
from time import sleep

import httpx
from postgrest.exceptions import APIError

from analysis.dc_fan_detector import (
    FAN_ID, SOURCE, MAX_SAMPLE_GAP, CurrentBand, Sample, detect, read_samples, verified_band,
)
from analysis.validate_dc_fan import SECOND, TR, largest_measurement_gap, timestamp


NAMES = {"brake": "Fren", "stop": "Durdurma"}


def record(output_dir, save_session, now):
    band = verified_band("dc", FAN_ID, SOURCE)
    if band is None:
        raise ValueError("Doğrulanmış fan kuralı bulunamadı.")
    started = now()
    path = output_dir / started.strftime("%Y%m%d-%H%M%S-%f") / "session.json"
    path.parent.mkdir(parents=True)
    events = []
    session = {"mode": "free", "started_at": started.isoformat(), "events": events,
               "low_a": band.low, "high_a": band.high}
    save_session(path, session)
    print(f"Serbest deney hazır. TSİ {started:%H:%M:%S} · Kayıt {path}")
    print("f = fren, d = durdurma. Başlatmak için harfi yazıp Enter'a, bitirmek için tekrar Enter'a bas.")
    print("Geçmiş olay için örnek: f 15:42:10 6 (TSİ, saniye). q = bitir ve raporla.")
    while True:
        parts = input("f / d / q > ").lower().split()
        if parts == ["q"]:
            break
        if len(parts) not in (1, 3) or parts[0] not in ("f", "d"):
            print("f, d, q veya örneğin d 15:42:10 3 gir.")
            continue
        kind = "brake" if parts[0] == "f" else "stop"
        at = now()
        if len(parts) == 1:
            input(f"{NAMES[kind]} başladı. Bittiğinde Enter'a bas: ")
            seconds = (now() - at).total_seconds()
        else:
            try:
                clock = datetime.strptime(parts[1], "%H:%M:%S").time()
                seconds = float(parts[2].replace(",", "."))
            except ValueError:
                print("Saat veya süre geçersiz. Örnek: f 15:42:10 6")
                continue
            entered_at = datetime.combine(at.date(), clock, TR)
            if entered_at > at and started.date() < at.date():
                entered_at -= timedelta(days=1)
            if entered_at > at or seconds > (at - entered_at).total_seconds():
                print("Henüz bitmemiş bir olay girilemez.")
                continue
            at = entered_at
        if not math.isfinite(seconds) or seconds <= 0:
            print("Süre pozitif olmalı.")
            continue
        if any(at < timestamp(e["start"]) + e["seconds"] * SECOND
               and timestamp(e["start"]) < at + seconds * SECOND for e in events):
            print("Bu zaman aralığında zaten bir olay var.")
            continue
        events.append({"kind": kind, "start": at.isoformat(), "seconds": seconds})
        events.sort(key=lambda e: e["start"])
        save_session(path, session)
        print(f"Kaydedildi · {NAMES[kind]} · {at:%H:%M:%S} · {seconds:.2f} sn")
    if not events:
        print("Olay kaydedilmedi.")
        return None
    last = events[-1]
    wait = (timestamp(last["start"]) - now()).total_seconds() + last["seconds"] + 5
    if wait > 0:
        sleep(min(wait, 5))
    return path


def report_session(path, session, measurements=None):
    band = CurrentBand(session["low_a"], session["high_a"])
    events = sorted(session["events"], key=lambda event: timestamp(event["start"]))
    if not events:
        raise ValueError("Oturumda olay yok.")
    windows = []
    for event in events:
        start = timestamp(event["start"])
        duration = float(event["seconds"])
        if not math.isfinite(duration) or duration <= 0 or (windows and start < windows[-1][1]):
            raise ValueError("Geçersiz veya çakışan olay.")
        windows.append((start, start + duration * SECOND, NAMES[event["kind"]]))
    first, last = windows[0][0] - 3 * SECOND, windows[-1][1] + 3 * SECOND
    if measurements:
        rows = json.loads(measurements.read_text(encoding="utf-8-sig"))
        samples = [Sample.from_row(r) for r in rows
                   if r.get("device_id") == FAN_ID and r.get("source") == SOURCE]
    else:
        from main import supabase
        try:
            samples = read_samples(supabase, first, last)
        except (httpx.HTTPError, APIError):
            print(f"Ölçümler okunamadı. Etiketler saklandı. Tekrar dene: --session \"{path}\"")
            return 1
    samples = [s for s in samples if first <= s.at < last]
    remaining = detect(samples, band, observed_until=last)
    lines = ["# Serbest DC fan deneyi", "",
             f"Oturum bandı {band.low*1000:.2f}–{band.high*1000:.2f} mA. Kalibrasyon yapılmadı.",
             "Olay etiketleri kullanıcıya aittir. Gecikme ölçüm zamanına göredir.",
             "Normal kontrol aralığı olmadığı için yanlış alarm oranı hesaplanmadı.", "",
             "| Olay | Başlangıç (TSİ) | Süre (sn) | Tepe (mA) | Sonuç | Gecikme (sn) |",
             "| --- | --- | --- | --- | --- | --- |"]
    hits = missing = 0
    for i, (start, end, name) in enumerate(windows):
        currents = [s.current for s in samples if start <= s.at < end]
        peak = f"{max(currents)*1000:.2f}" if currents else "—"
        # Allow one sample of timing uncertainty, never borrow the next event's detection.
        until = min(end + SECOND, windows[i+1][0]) if i+1 < len(windows) else end + SECOND
        left, right = largest_measurement_gap(samples, start - SECOND, until + SECOND)
        match = next((a for a in remaining if start - SECOND <= a.start.at < end
                      and start <= a.detected_at < until), None)
        delay = "—"
        if not currents or right - left > MAX_SAMPLE_GAP:
            outcome = "Veri yetersiz"
            missing += 1
        elif match:
            remaining.remove(match)
            hits += 1
            outcome = "Yakalandı · " + ("yüksek akım" if match.kind == "high_current" else "düşük akım")
            delay = f"{(match.detected_at-start).total_seconds():.2f}"
        else:
            outcome = "Ayrı alarm yok"
        lines.append(f"| {name} | {start.astimezone(TR):%d.%m.%Y %H:%M:%S.%f}"[:-3]
                     + f" | { (end-start).total_seconds():.2f} | {peak} | {outcome} | {delay} |")
    lines.extend(["", f"Toplam {len(events)} olay · Yakalanan {hits} · "
                  f"Ayrı alarm yok {len(events)-hits-missing} · Veri yetersiz {missing}"])
    report = path.with_name(f"{path.stem}-report.md")
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[5:]))
    print(f"Deney raporu: {report}")
    return 1 if missing else 0
