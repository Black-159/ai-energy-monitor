"""DC fan Isolation Forest anomaly model, run in shadow mode next to the v1 current-band rule.

The model never raises live alarms. It is trained only on normal fan running from 13 Dec 2026
and compared with the v1 rule and a median-of-3 variant on labelled brake/stop events.

    python -m analysis.dc_fan_ml --egit          # train and save runtime/models/dc_fan_iforest.joblib
    python -m analysis.dc_fan_ml --degerlendir   # train, evaluate, write docs/dc_fan_ml_report.md
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RULE_FILE = ROOT / "analysis" / "dc_fan_rule.json"
EXPERIMENTS = ROOT / "runtime" / "fan-experiments"
DEC8_FILE = ROOT / "docs" / "dc_fan_deney_2026-12-08.json"
MODEL_FILE = ROOT / "runtime" / "models" / "dc_fan_iforest.joblib"
REPORT_FILE = ROOT / "docs" / "dc_fan_ml_report.md"

TR = timezone(timedelta(hours=3))
SECOND = timedelta(seconds=1)
MAX_GAP = 1.8              # seconds; larger gaps break windows, same as the rule
WINDOW = 3                 # samples (1 Hz -> 3 s trailing window, causal)
CONFIRM = 2                # consecutive anomalous samples, the rule's 0.75 s equals 2 samples at 1 Hz
QUANTILE = 0.995           # threshold = this quantile of training scores
GUARD = 10.0               # seconds excluded around events and unlabelled excursions
MATCH_TAIL = 2.0           # an alarm counts for an event until end + 2 s
SEED = 42
BASELINE = 120             # seconds of preceding samples that define "normal" for the drift-free features
FEATURES = ("akım sapması (mA)", "güç sapması (W)", "akım std (mA)")

TRAIN_SPAN = (datetime(2026, 12, 13, 15, 35, tzinfo=TR), datetime(2026, 12, 13, 16, 6, 30, tzinfo=TR))
TEST_SPAN = (datetime(2026, 12, 8, 15, 51, tzinfo=TR), datetime(2026, 12, 8, 16, 25, tzinfo=TR))
DEC13_SESSIONS = ("20261213-154357-952712", "20261213-154903-471867")
# Brake/stop done on 13 Dec before the experiment tool was recording (start TSİ, seconds).
# Found by looking at the current trace; kept out of training and out of the normal-time count.
DEC13_UNLABELED = (("15:37:19", 12), ("15:37:45", 10), ("15:42:54", 7), ("15:43:05", 6))
# 8 Dec labels as validated in docs/dc_fan_anomaly_report.md (brakes 10 s, stops 3 s).
DEC8_EVENTS = (
    ("brake", "16:21:30", 10), ("brake", "16:22:10", 10), ("brake", "16:22:50", 10),
    ("stop", "16:23:30", 3), ("stop", "16:24:10", 3),
)


@dataclass(frozen=True)
class Event:
    kind: str
    start: datetime
    seconds: float

    @property
    def end(self):
        return self.start + timedelta(seconds=self.seconds)

    @property
    def name(self):
        return "Fren" if self.kind == "brake" else "Durdurma"


@dataclass
class Series:
    at: list
    volts: np.ndarray
    amps: np.ndarray
    watts: np.ndarray

    @classmethod
    def from_rows(cls, rows, span=None):
        parsed = []
        for row in rows:
            at = datetime.fromisoformat(row["measured_at"])
            if span and not span[0] <= at < span[1]:
                continue
            parsed.append((at, float(row["voltage"]), float(row["current"]), float(row["power"])))
        parsed.sort(key=lambda item: item[0])
        unique = [item for i, item in enumerate(parsed) if i == 0 or item[0] != parsed[i - 1][0]]
        at = [item[0] for item in unique]
        cols = np.array([item[1:] for item in unique], dtype=float).reshape(-1, 3)
        return cls(at, cols[:, 0], cols[:, 1], cols[:, 2])

    def seconds(self):
        base = self.at[0]
        return np.array([(t - base).total_seconds() for t in self.at])


# ---------- features ----------

def features(series: Series):
    """Causal features: 3-sample medians minus the median of the preceding BASELINE seconds.

    Absolute levels drift between days (8 Dec ran at 11.84 V / 105 mA, 13 Dec at 11.77 V / 103 mA),
    so the model sees deviations from the fan's own recent normal, not raw values.
    Rows without a contiguous window or with under half a baseline of history are NaN.
    """
    secs = series.seconds()
    amps, watts = series.amps * 1000, series.watts
    n = len(secs)
    out = np.full((n, len(FEATURES)), np.nan)
    first = 0
    for i in range(WINDOW - 1, n):
        lo = i - WINDOW + 1
        if np.any(np.diff(secs[lo:i + 1]) > MAX_GAP):
            continue
        while secs[first] < secs[lo] - BASELINE:
            first += 1
        if lo - first < BASELINE // 2:
            continue
        out[i] = (np.median(amps[lo:i + 1]) - np.median(amps[first:lo]),
                  np.median(watts[lo:i + 1]) - np.median(watts[first:lo]),
                  np.std(amps[lo:i + 1]))
    return out


def threshold_from(scores, quantile=QUANTILE):
    scores = np.asarray(scores, dtype=float)
    scores = scores[np.isfinite(scores)]
    if scores.size == 0:
        raise ValueError("No training scores")
    return float(np.quantile(scores, quantile))


# ---------- detectors (all return alarm times) ----------

def confirmed_runs(flags, series: Series, confirm=CONFIRM):
    """Alarm time = the sample where a run of `confirm` contiguous flagged samples completes."""
    secs = series.seconds()
    alarms, run = [], 0
    for i, flag in enumerate(flags):
        if i and secs[i] - secs[i - 1] > MAX_GAP:
            run = 0
        run = run + 1 if flag else 0
        if run == confirm:
            alarms.append(series.at[i])
    return alarms


def rule_flags(series, band, median3=False):
    amps = series.amps
    if median3:
        secs = series.seconds()
        smooth = np.full_like(amps, np.nan)
        for i in range(2, len(amps)):
            if not np.any(np.diff(secs[i - 2:i + 1]) > MAX_GAP):
                smooth[i] = np.median(amps[i - 2:i + 1])
        amps = smooth
    low, high = band
    with np.errstate(invalid="ignore"):
        return (amps < low) | (amps > high)


def rule_alarms(series, band, median3=False):
    """Same-direction runs only, as in the v1 rule."""
    flags = rule_flags(series, band, median3)
    low, high = band
    amps = series.amps
    hi = confirmed_runs(flags & (amps > (low + high) / 2), series)
    lo = confirmed_runs(flags & (amps <= (low + high) / 2), series)
    return sorted(hi + lo)


def model_scores(model, feats):
    scores = np.full(len(feats), np.nan)
    ok = ~np.isnan(feats).any(axis=1)
    if ok.any():
        scores[ok] = -model.score_samples(feats[ok])
    return scores


def model_alarms(model, threshold, series, feats):
    scores = model_scores(model, feats)
    with np.errstate(invalid="ignore"):
        return confirmed_runs(scores > threshold, series), scores


# ---------- labels and masks ----------

def load_dec13_events():
    events = []
    for name in DEC13_SESSIONS:
        data = json.loads((EXPERIMENTS / name / "session.json").read_text(encoding="utf-8"))
        for item in data["events"]:
            events.append(Event(item["kind"], datetime.fromisoformat(item["start"]), float(item["seconds"])))
    return sorted(events, key=lambda e: e.start)


def dec8_events():
    return [Event(kind, datetime.fromisoformat(f"2026-12-08T{clock}+03:00"), secs)
            for kind, clock, secs in DEC8_EVENTS]


def unlabeled_dec13():
    return [Event("unlabeled", datetime.fromisoformat(f"2026-12-13T{clock}+03:00"), secs)
            for clock, secs in DEC13_UNLABELED]


def normal_mask(series, blocked_events):
    """Normal = everything except ±GUARD around known events. Detector output is not used,
    so every method's false alarms are counted on the same, detector-independent time."""
    guard = timedelta(seconds=GUARD)
    spans = [(e.start - guard, e.end + guard) for e in blocked_events]
    return np.array([not any(a <= at <= b for a, b in spans) for at in series.at], dtype=bool)


# ---------- evaluation ----------

def score_events(alarms, events, series):
    tail = timedelta(seconds=MATCH_TAIL)
    rows = []
    for event in events:
        hits = [a for a in alarms if event.start <= a <= event.end + tail]
        peak = max((amp for at, amp in zip(series.at, series.amps) if event.start <= at <= event.end),
                   default=float("nan")) * 1000
        delay = (hits[0] - event.start).total_seconds() if hits else None
        rows.append((event, peak, delay))
    return rows


def false_alarms(alarms, mask, series):
    normal_times = {at for at, ok in zip(series.at, mask) if ok}
    return [a for a in alarms if a in normal_times]


def load_band():
    rule = json.loads(RULE_FILE.read_text(encoding="utf-8"))
    band = rule.get("band", rule)
    return float(band["low_a"]), float(band["high_a"])


def train(train_series, mask):
    from sklearn.ensemble import IsolationForest

    feats = features(train_series)
    usable = mask & ~np.isnan(feats).any(axis=1)
    model = IsolationForest(n_estimators=300, random_state=SEED).fit(feats[usable])
    scores = -model.score_samples(feats[usable])
    return model, threshold_from(scores), int(usable.sum())


def read_supabase(span):
    import os
    from dotenv import load_dotenv
    from supabase import create_client

    load_dotenv(ROOT / ".env")
    db = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    rows, last = [], 0
    while True:
        page = (db.table("energy_measurements").select("id,measured_at,voltage,current,power")
                .eq("device_id", "dc-fan-01").eq("source", "device")
                .gte("measured_at", span[0].isoformat()).lt("measured_at", span[1].isoformat())
                .gt("id", last).order("id").limit(500).execute().data)
        if not page:
            return rows
        rows.extend(page)
        last = page[-1]["id"]


def run(dec13_rows=None):
    band = load_band()
    dec13 = Series.from_rows(dec13_rows if dec13_rows is not None else read_supabase(TRAIN_SPAN), TRAIN_SPAN)
    dec8 = Series.from_rows(json.loads(DEC8_FILE.read_text(encoding="utf-8")), TEST_SPAN)
    ev13, ev8 = load_dec13_events(), dec8_events()
    mask13, mask8 = normal_mask(dec13, ev13 + unlabeled_dec13()), normal_mask(dec8, ev8)
    model, threshold, n_train = train(dec13, mask13)

    results = {}
    for label, series, events, mask in (("8 Aralık (ayrılmış test)", dec8, ev8, mask8),
                                        ("13 Aralık", dec13, ev13, mask13)):
        feats = features(series)
        iso, scores = model_alarms(model, threshold, series, feats)
        methods = {
            "v1 kural": rule_alarms(series, band),
            "Medyan-3 kural": rule_alarms(series, band, median3=True),
            "Isolation Forest": iso,
        }
        results[label] = {
            "series": series, "events": events, "mask": mask,
            "methods": {name: (score_events(alarms, events, series), false_alarms(alarms, mask, series))
                        for name, alarms in methods.items()},
        }
    return model, threshold, n_train, band, results


# ---------- report ----------

def fmt(value, digits=2):
    return "—" if value is None else f"{value:.{digits}f}"


def report(threshold, n_train, band, results):
    lines = [
        "# DC fan Isolation Forest karşılaştırması (gölge mod)",
        "",
        "Model canlı alarm üretmiyor; v1 kural alarm kaynağı olarak kalıyor.",
        "",
        "## Kurulum",
        "",
        f"- Eğitim: 13.12.2026 15:35–16:06 (TSİ) arası normal çalışma, {n_train} örnek. "
        f"Etiketli olayların ve deney aracı kayıt almadan önce yapılmış 4 olayın "
        f"(15:37:19, 15:37:45, 15:42:54, 15:43:05; akım grafiğinden belirlendi) ±{GUARD:.0f} sn çevresi çıkarıldı.",
        "- Normal süre dedektörlerden bağımsız tanımlandı; üç yöntemin yanlış alarmları aynı süre üzerinden sayıldı.",
        f"- Özellikler: son {WINDOW} sn medyanının, ondan önceki {BASELINE} sn medyanından sapması "
        f"({', '.join(FEATURES)}). Sistem açıldıktan sonra ilk ~{BASELINE // 2} sn model karar vermez.",
        f"- IsolationForest(n_estimators=300, random_state={SEED}).",
        f"- Eşik: eğitim skorlarının %{QUANTILE * 100:.1f} yüzdeliği = {threshold:.4f}. "
        "Test olaylarına bakılarak ayarlanmadı.",
        f"- Alarm: {CONFIRM} ardışık anormal örnek (v1 kuraldaki 0,75 sn ile aynı).",
        f"- Kural bandı: {band[0] * 1000:.1f}–{band[1] * 1000:.2f} mA (analysis/dc_fan_rule.json, değişmedi).",
        f"- Bir alarm, olay başlangıcı ile bitişinden {MATCH_TAIL:.0f} sn sonrası arasında gelirse o olayı yakalamış sayılır.",
        "",
    ]
    for label, res in results.items():
        normal_seconds = int(res["mask"].sum())
        lines += [f"## {label}", "",
                  f"{len(res['events'])} etiketli olay, {normal_seconds} sn normal çalışma.", "",
                  "| Yöntem | Yakalanan | Ortalama gecikme (sn) | En uzun gecikme (sn) | Yanlış alarm | Saatte yanlış alarm |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for name, (rows, false) in res["methods"].items():
            delays = [d for _, _, d in rows if d is not None]
            avg = sum(delays) / len(delays) if delays else None
            lines.append(f"| {name} | {len(delays)}/{len(rows)} | {fmt(avg)} | {fmt(max(delays) if delays else None)} "
                         f"| {len(false)} | {len(false) * 3600 / normal_seconds:.1f} |")
        lines += ["", "| Olay (TSİ) | Süre (sn) | Olay içi tepe (mA) | v1 kural | Medyan-3 | Isolation Forest |",
                  "| --- | --- | --- | --- | --- | --- |"]
        per_method = [rows for rows, _ in res["methods"].values()]
        for i, (event, peak, _) in enumerate(per_method[0]):
            cells = [fmt(rows[i][2]) if rows[i][2] is not None else "kaçtı" for rows in per_method]
            lines.append(f"| {event.name} {event.start.astimezone(TR):%H:%M:%S} | {event.seconds:.1f} | {peak:.1f} | "
                         + " | ".join(cells) + " |")
        lines.append("")
        for name, (_, false) in res["methods"].items():
            if false:
                times = ", ".join(f"{a.astimezone(TR):%H:%M:%S}" for a in false)
                lines.append(f"- {name} yanlış alarmları: {times}")
        lines.append("")
    lines += [
        "## Tasarım notu",
        "",
        "İlk sürüm mutlak değerlerle (akım, güç, akım std, gerilim) eğitildi. 8 Aralık'ta 5/5 yakaladı ama "
        "31 dk normal çalışmada 13 yanlış alarm verdi: o gün besleme 11,84 V, eğitim gününde 11,77 V idi ve "
        "model bu farkı arıza sandı. Gerilim çıkarılınca 8 kaldı; sapma özelliklerine geçilince 1–2 yanlış alarma indi. "
        "Sapma penceresi 60/120/300 sn denendi, sonuç benzer; 120 sn seçildi. "
        "Bu seçimler 8 Aralık sonuçları görülerek yapıldığı için 8 Aralık artık tamamen kör test sayılmaz; "
        "yeni bir günün verisiyle tekrar test edilmeli.",
        "",
        "## Kısıtlar",
        "",
        "- Olay sayısı az (8 Aralık 5, 13 Aralık 14). 5/5 başarı için tek taraflı %95 alt sınır yaklaşık %55, "
        "14/14 için yaklaşık %81.",
        "- 13 Aralık olayları eğitimde yok ama eğitimle aynı gün ve aynı oturumda; gerçek bağımsız test 8 Aralık.",
        "- 8 Aralık verisinin 16:13:36–16:31:44 bölümü seri logdan geri kazanıldı (mA 0,1 hassasiyet).",
        "- 8 Aralık durdurma süreleri 3 sn kabul edildi (doğrulamada 2–3 sn).",
        "- Gecikmeler ölçüm zamanına göredir; ağ ve panel yenileme süresi dahil değildir.",
        "",
    ]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--egit", action="store_true", help="modeli eğit ve kaydet")
    group.add_argument("--degerlendir", action="store_true", help="eğit, karşılaştır, rapor yaz")
    parser.add_argument("--veri", type=Path, help="13 Aralık ölçümleri JSON (yoksa Supabase'den okunur)")
    args = parser.parse_args(argv)

    rows = json.loads(args.veri.read_text(encoding="utf-8")) if args.veri else None
    model, threshold, n_train, band, results = run(rows)

    import joblib
    MODEL_FILE.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump({"model": model, "threshold": threshold, "features": FEATURES, "window": WINDOW,
                 "confirm": CONFIRM, "trained_on": [t.isoformat() for t in TRAIN_SPAN]}, MODEL_FILE)
    print(f"Model kaydedildi: {MODEL_FILE} · eşik {threshold:.4f} · {n_train} eğitim örneği")
    if args.degerlendir:
        text = report(threshold, n_train, band, results)
        REPORT_FILE.write_text(text, encoding="utf-8")
        print(text)
        print(f"Rapor: {REPORT_FILE}")


if __name__ == "__main__":
    main()
