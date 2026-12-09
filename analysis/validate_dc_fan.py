"""Replay the labeled fan experiment and write the rule only after it passes."""
import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from analysis.dc_fan_detector import (
    MAX_SAMPLE_GAP, RULE_FILE, CurrentBand, Sample, detect, read_samples,
)

TR = timezone(timedelta(hours=3))
SECOND = timedelta(seconds=1)
NORMAL_MINUTES = 30
BRAKE_SECONDS = 10
TAIL_SECONDS = 5
REPORT = Path(__file__).resolve().parents[1] / "docs" / "dc_fan_anomaly_report.md"


@dataclass(frozen=True)
class Label:
    name: str
    start: datetime
    duration: timedelta


def largest_measurement_gap(samples, start, end):
    times = sorted({sample.at for sample in samples if start <= sample.at < end})
    return max(
        zip([start, *times], [*times, end]),
        key=lambda interval: interval[1] - interval[0],
    )


def replay(samples, normal_start, normal_end, labels, end):
    split = normal_start + (normal_end - normal_start) * (2 / 3)
    training = [row for row in samples if normal_start <= row.at < split]
    evaluation = [row for row in samples if split <= row.at < end]
    gap_start, gap_end = largest_measurement_gap(samples, normal_start, end)
    if gap_end - gap_start > MAX_SAMPLE_GAP:
        return False, None, [
            "Ölçüm zaman dizisinde 1,8 sn üzerinde boşluk var. Kayıt kapsaması yetersiz.",
            f"En uzun boşluk {gap_start.astimezone(TR):%d.%m.%Y %H:%M:%S} – "
            f"{gap_end.astimezone(TR):%H:%M:%S} (TSİ), {(gap_end - gap_start).total_seconds():.2f} sn.",
        ]

    low, high = min(row.current for row in training), max(row.current for row in training)
    band = CurrentBand.fit(training)
    alarms = detect(evaluation, band, observed_until=end)
    normal_alarms = detect(
        [row for row in samples if normal_start <= row.at < normal_end],
        band,
        observed_until=normal_end,
    )
    remaining = [alarm for alarm in alarms if alarm.start.at >= normal_end]
    results = [
        f"- Normal aralık {normal_start.astimezone(TR):%d.%m.%Y %H:%M:%S} – {normal_end.astimezone(TR):%H:%M:%S} (TSİ).",
        f"- İlk 20 dk kalibrasyon aralığı ({len(training)} ölçüm) {low * 1000:.1f}–{high * 1000:.1f} mA.",
        f"- Alarm bandı {band.low * 1000:.1f}–{band.high * 1000:.1f} mA. Alt ve üst sınırın dışında en az 0,75 sn.",
        f"- Normal aralıkta yanlış alarm {len(normal_alarms)}. Son üçte birlik bölüm eşik hesabında kullanılmadı.",
        "",
        "| Olay (TSİ) | Sonuç | Akım yönü | Algılama gecikmesi |",
        "| --- | --- | --- | --- |",
    ]
    missed = 0
    for label in labels:
        matches = [
            alarm for alarm in remaining
            if label.start - SECOND <= alarm.start.at
            and label.start <= alarm.detected_at <= label.start + label.duration + SECOND
            and (not label.name.startswith("Fren") or alarm.kind == "high_current")
        ]
        if matches:
            alarm = min(matches, key=lambda item: item.detected_at)
            remaining.remove(alarm)
            delay = (alarm.detected_at - label.start).total_seconds()
            direction = "yüksek" if alarm.kind == "high_current" else "düşük"
            results.append(f"| {label.name} ({label.start.astimezone(TR):%H:%M:%S}) | Yakalandı | {direction} | {delay:.2f} sn |")
        else:
            missed += 1
            results.append(f"| {label.name} ({label.start.astimezone(TR):%H:%M:%S}) | Kaçırıldı | — | — |")
    false_alarms = len(normal_alarms) + len(remaining)
    results.extend([
        "",
        f"Yakalanan {len(labels) - missed}/{len(labels)}, kaçırılan {missed}, yanlış alarm {false_alarms}.",
        "Gecikme ölçüm zamanına göredir. Ağ aktarımı ve panelin beş saniyelik yenileme aralığı dahil değildir.",
    ])
    return missed == 0 and false_alarms == 0, band, results


def timestamp(value):
    parsed = datetime.fromisoformat(value)
    return parsed.replace(tzinfo=TR) if parsed.utcoffset() is None else parsed


def main(argv=None, *, report_path=None, activate=True):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--normal", nargs=2, type=timestamp, required=True)
    parser.add_argument("--fren", action="append", type=timestamp, required=True)
    parser.add_argument("--durdurma", action="append", nargs=2, metavar=("ISO_TIME", "SECONDS"), required=True)
    parser.add_argument("--measurements", type=Path, help="Supabase satırlarının JSON dışa aktarımı")
    args = parser.parse_args(argv)
    start, normal_end = args.normal
    if normal_end - start < timedelta(minutes=NORMAL_MINUTES) or len(args.fren) != 3 or len(args.durdurma) != 2:
        parser.error("30 dk normal çalışma, üç fren ve iki durdurma gerekli.")
    labels = [Label(f"Fren {i}", at, timedelta(seconds=BRAKE_SECONDS)) for i, at in enumerate(args.fren, 1)]
    for i, (at, seconds) in enumerate(args.durdurma, 1):
        if seconds not in {"2", "3"}:
            parser.error("Durdurma süresi 2 veya 3 saniye olmalı.")
        labels.append(Label(f"Durdurma {i}", timestamp(at), timedelta(seconds=int(seconds))))
    labels.sort(key=lambda label: label.start)
    adjacent = zip(labels, labels[1:])
    if labels[0].start < normal_end or any(
        right.start <= left.start + left.duration + SECOND for left, right in adjacent
    ):
        parser.error("Olaylar normal aralıktan sonra ve birbirinden ayrı olmalı.")
    end = labels[-1].start + labels[-1].duration + TAIL_SECONDS * SECOND
    try:
        if args.measurements:
            samples = [
                Sample.from_row(row)
                for row in json.loads(args.measurements.read_text(encoding="utf-8-sig"))
                if row.get("device_id") == "dc-fan-01" and row.get("source") == "device"
            ]
        else:
            from main import supabase
            samples = read_samples(supabase, start, end)
        samples = [row for row in samples if start <= row.at < end]
        passed, band, results = replay(samples, start, normal_end, labels, end)
    except (OSError, ValueError, KeyError, TypeError) as error:
        passed, band, results = False, None, [f"Ölçümler işlenemedi ({type(error).__name__})."]
    except Exception as error:
        from httpx import RequestError
        from postgrest.exceptions import APIError
        if not isinstance(error, (RequestError, APIError)):
            raise
        passed, band, results = False, None, [f"Supabase ölçümleri okunamadı ({type(error).__name__})."]
    status = "Başarılı" if passed else "Başarısız. Alarm kuralı oluşturulmadı."
    (report_path or REPORT).write_text("\n".join(["# DC fan anomali doğrulaması", "", status, "", *results, ""]), encoding="utf-8")
    if passed and activate and not args.measurements:
        temporary = RULE_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(dict(
            verification="passed", version=1, low_a=band.low, high_a=band.high,
        ), indent=2) + "\n", encoding="utf-8")
        temporary.replace(RULE_FILE)
    elif passed and args.measurements and activate:
        print("Dışa aktarılan veriyle doğrulama başarılı. Canlı etkinleştirme için Supabase üzerinden tekrar çalıştırın.")
    print(status)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
