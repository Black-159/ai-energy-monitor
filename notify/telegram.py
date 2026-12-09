"""Send optional Telegram notifications for live DC fan alarm transitions."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import os
import re
import sqlite3
import time

import httpx

from analysis.dc_fan_detector import FAN_ID, LIVE_WINDOW
from runtime_support import RUNTIME, process_lock
from settings import DEVICE_ID, MODE, SOURCE

TR = timezone(timedelta(hours=3))
STALE_AFTER = timedelta(seconds=15)


def utc_stamp(value):
    return datetime.fromisoformat(value).astimezone(timezone.utc).isoformat()


def configure_store(db, chat_id, now):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS subscriptions (
            chat_id TEXT PRIMARY KEY, since TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS notifications (
            chat_id TEXT NOT NULL, alarm_start TEXT NOT NULL, kind TEXT NOT NULL,
            phase TEXT NOT NULL, occurred_at TEXT NOT NULL, message TEXT NOT NULL,
            sent INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (chat_id, alarm_start, kind, phase)
        );
        CREATE TABLE IF NOT EXISTS measurement_state (
            chat_id TEXT PRIMARY KEY, last_sample TEXT NOT NULL, outage TEXT
        );
    """)
    with db:
        db.execute("INSERT OR IGNORE INTO subscriptions VALUES (?, ?)", (chat_id, now.isoformat()))
    return db.execute("SELECT since FROM subscriptions WHERE chat_id = ?", (chat_id,)).fetchone()[0]


def alarm_message(kind, current_a, title, timestamp):
    label = "Yüksek akım" if kind == "high_current" else "Düşük akım"
    clock = datetime.fromisoformat(timestamp).astimezone(TR).strftime("%d.%m.%Y %H:%M:%S")
    return f"{FAN_ID} | {title}\n{label} | Başlangıç akımı {current_a * 1000:.1f} mA\n{clock} TSİ"


def queue_notifications(db, chat_id, since, alarms, observed_at):
    window_start = observed_at - LIVE_WINDOW
    with db:
        for alarm in alarms:
            kind = alarm.get("kind")
            if kind not in ("high_current", "low_current"):
                continue
            start = utc_stamp(alarm["started_at"])
            detected = utc_stamp(alarm["detected_at"])
            if detected < since:
                continue
            # The live API can move an ongoing alarm's start to the window boundary.
            # Reuse its original notification key when the earlier start is known.
            if abs(datetime.fromisoformat(start) - window_start) <= timedelta(seconds=15):
                previous = db.execute("""
                    SELECT alarm_start FROM notifications AS open
                    WHERE chat_id = ? AND kind = ? AND phase = 'start' AND alarm_start <= ?
                    AND NOT EXISTS (
                        SELECT 1 FROM notifications AS closed WHERE closed.chat_id = open.chat_id
                        AND closed.alarm_start = open.alarm_start AND closed.kind = open.kind AND closed.phase = 'end'
                    )
                    ORDER BY alarm_start DESC LIMIT 1
                """, (chat_id, kind, start)).fetchone()
                if previous is None:
                    continue
                start = previous[0]
            phases = [("start", detected, "Alarm başladı")]
            if alarm["ended_at"] is not None:
                phases.append(("end", utc_stamp(alarm["ended_at"]), "Alarm tamamlandı"))
            for phase, occurred_at, title in phases:
                shown_at = start if phase == "start" else occurred_at
                message = alarm_message(kind, alarm["start_current"], title, shown_at)
                db.execute("""
                    INSERT OR IGNORE INTO notifications
                        (chat_id, alarm_start, kind, phase, occurred_at, message)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (chat_id, start, kind, phase, occurred_at, message))


def track_measurements(db, chat_id, since, latest, now):
    previous = db.execute(
        "SELECT last_sample, outage FROM measurement_state WHERE chat_id = ?", (chat_id,)
    ).fetchone()
    last, outage = previous if previous else (since, None)
    last = max(last, utc_stamp(latest)) if latest else last
    age = now - datetime.fromisoformat(last)
    phase = message = None
    if age >= STALE_AFTER and not outage:
        outage = (datetime.fromisoformat(last) + STALE_AFTER).isoformat()
        phase, message = "lost", "Ölçüm kesildi. En az 15 saniyedir yeni veri yok."
    elif age < STALE_AFTER and outage:
        phase, message = "restored", "Ölçüm geri geldi."
    with db:
        if phase:
            db.execute("""
                INSERT OR IGNORE INTO notifications
                    (chat_id, alarm_start, kind, phase, occurred_at, message)
                VALUES (?, ?, 'measurement', ?, ?, ?)
            """, (chat_id, outage, phase, now.isoformat(), f"{FAN_ID} | {message}"))
        db.execute("""
            INSERT INTO measurement_state VALUES (?, ?, ?)
            ON CONFLICT(chat_id) DO UPDATE SET last_sample = excluded.last_sample, outage = excluded.outage
        """, (chat_id, last, None if phase == "restored" else outage))


def send_message(client, token, chat_id, message):
    return client.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": message},
    )


def deliver_pending(db, client, token, chat_id):
    pending = db.execute("""
        SELECT rowid, message FROM notifications
        WHERE chat_id = ? AND sent = 0 ORDER BY occurred_at, rowid LIMIT 20
    """, (chat_id,)).fetchall()
    for rowid, message in pending:
        # Reserve before sending. An interrupted or ambiguous request must not
        # be repeated after a restart because Telegram may have delivered it.
        with db:
            db.execute("UPDATE notifications SET sent = -1 WHERE rowid = ?", (rowid,))
        try:
            response = send_message(client, token, chat_id, message)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):
            with db:
                db.execute("UPDATE notifications SET sent = 0 WHERE rowid = ?", (rowid,))
            raise
        data = response.json()
        if 400 <= response.status_code < 500 and data.get("ok") is False:
            with db:
                db.execute("UPDATE notifications SET sent = 0 WHERE rowid = ?", (rowid,))
        if response.status_code == 429:
            return max(10, int(data.get("parameters", {}).get("retry_after", 10)))
        if not response.is_success or data.get("ok") is not True:
            print(f"Telegram gonderimi basarisiz (HTTP {response.status_code}).", flush=True)
            return 30
        with db:
            db.execute("UPDATE notifications SET sent = 1 WHERE rowid = ?", (rowid,))
    return 10


def bot_config():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id or (MODE, DEVICE_ID, SOURCE) != ("dc", FAN_ID, "device"):
        return None
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", token) or not re.fullmatch(r"-?\d+", chat_id):
        raise ValueError("Telegram ayar biçimi geçersiz. Bot anahtarı ve sayısal sohbet kimliğini kontrol edin.")
    return token, chat_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--check-config", action="store_true")
    action.add_argument("--test", action="store_true")
    action.add_argument("--test-high-current", action="store_true", help="Yüksek akım alarmı biçiminde test mesajı gönder.")
    args = parser.parse_args()
    try:
        config = bot_config()
    except ValueError as error:
        parser.exit(2, f"{error}\n")
    if config is None:
        if args.test or args.test_high_current:
            parser.exit(3, "Telegram kapalı. DC fan profilini ve yerel .env ayarlarını kontrol edin.\n")
        raise SystemExit(3)
    token, chat_id = config
    if args.check_config:
        return
    if args.test or args.test_high_current:
        message = f"{FAN_ID} | Telegram test bildirimi"
        if args.test_high_current:
            message = "[TEST] " + alarm_message("high_current", .198, "Alarm başladı",
                                                datetime.now(timezone.utc).isoformat())
        try:
            with httpx.Client(timeout=8, trust_env=False) as client:
                response = send_message(client, token, chat_id, message)
                if not response.is_success or response.json().get("ok") is not True:
                    parser.exit(1, f"Telegram test mesajı gönderilemedi (HTTP {response.status_code}).\n")
        except (httpx.HTTPError, ValueError, AttributeError):
            parser.exit(1, "Telegram test mesajı gönderilemedi. Bağlantıyı ve bot ayarlarını kontrol edin.\n")
        print("Telegram test mesajı gönderildi.")
        return

    with process_lock("telegram-alerts"), closing(sqlite3.connect(RUNTIME / "telegram-alerts.sqlite")) as db:
        since = configure_store(db, chat_id, datetime.now(timezone.utc))
        next_delivery = 0
        with httpx.Client(timeout=8, trust_env=False) as client:
            while True:
                observed_at = datetime.now(timezone.utc)
                latest = None
                try:
                    response = client.get("http://127.0.0.1:8000/api/veriler",
                                          params={"device_id": FAN_ID, "source": "device", "limit": 1})
                    response.raise_for_status()
                    measurements = response.json()
                    latest = measurements[0].get("measured_at") if measurements else None
                except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as error:
                    print(f"Fan ölçümü okunamadı ({type(error).__name__}).", flush=True)
                try:
                    track_measurements(db, chat_id, since, latest, observed_at)
                except (ValueError, TypeError) as error:
                    print(f"Ölçüm zamanı geçersiz ({type(error).__name__}).", flush=True)
                try:
                    response = client.get("http://127.0.0.1:8000/api/analiz/alarmlar", params={"limit": 100})
                    response.raise_for_status()
                    queue_notifications(db, chat_id, since, response.json(), observed_at)
                except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
                    print(f"Fan alarmlari okunamadi ({type(error).__name__}).", flush=True)

                if time.monotonic() >= next_delivery:
                    try:
                        delay = deliver_pending(db, client, token, chat_id)
                    except (httpx.HTTPError, ValueError, TypeError, AttributeError) as error:
                        # Exception text can include the request URL and bot token.
                        print(f"Telegram gönderimi doğrulanamadı ({type(error).__name__}).", flush=True)
                        delay = 30
                    next_delivery = time.monotonic() + delay
                time.sleep(5)


if __name__ == "__main__":
    main()
