"""Бизнес-правила клуба. SQL — в queries.sql, здесь только последовательность шагов и проверки."""
import math
import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.utils import timezone

from . import db

MIN_BOOKING = timedelta(hours=1)
MAX_BOOKING = timedelta(hours=12)
MAX_ADVANCE = timedelta(days=30)
EARLY_START = timedelta(minutes=15)   # за сколько до начала брони можно стартовать сессию
NIGHT_START_HOUR, NIGHT_END_HOUR = 23, 8
PAYMENT_METHODS = ("cash", "card", "online")


class ServiceError(Exception):
    """Нарушено бизнес-правило (сообщение показываем пользователю)."""


# ---------- стоимость и время ----------
def billable_hours(start, end):
    """Округляем вверх до полного часа, минимум 1 час (так же считает SQL в session_finish)."""
    return max(1, math.ceil((end - start).total_seconds() / 3600))


def total_for_hours(price_per_hour, hours):
    return (Decimal(price_per_hour) * int(hours)).quantize(Decimal("0.01"))


def is_night_interval(start, end):
    """Интервал целиком внутри одной ночи 23:00–08:00 по времени клуба."""
    s = timezone.localtime(start)
    if s.hour >= NIGHT_START_HOUR:
        limit = (s + timedelta(days=1)).replace(hour=NIGHT_END_HOUR, minute=0, second=0, microsecond=0)
    elif s.hour < NIGHT_END_HOUR:
        limit = s.replace(hour=NIGHT_END_HOUR, minute=0, second=0, microsecond=0)
    else:
        return False
    return end <= limit


def check_tariff_fits(tariff, computer, start, end):
    if not tariff["is_active"]:
        raise ServiceError("Этот тариф сейчас недоступен.")
    if tariff["category_code"] != computer["category_code"]:
        raise ServiceError("Тариф относится к другой категории компьютеров.")
    if tariff["kind"] == "night" and not is_night_interval(start, end):
        raise ServiceError("Ночной тариф действует только с 23:00 до 08:00.")


def validate_interval(start, end, now=None):
    now = now or timezone.now()
    if start is None or end is None or timezone.is_naive(start) or timezone.is_naive(end):
        raise ServiceError("Укажите корректные дату и время.")
    if end <= start:
        raise ServiceError("Время окончания должно быть позже начала.")
    if start < now - timedelta(minutes=1):
        raise ServiceError("Нельзя бронировать время в прошлом.")
    if end - start < MIN_BOOKING:
        raise ServiceError("Минимальная длительность — 1 час.")
    if end - start > MAX_BOOKING:
        raise ServiceError("Максимальная длительность — 12 часов.")
    if start > now + MAX_ADVANCE:
        raise ServiceError("Бронировать можно не более чем на 30 дней вперёд.")


# ---------- доступность ----------
def availability(start, end):
    """Все компьютеры с причиной занятости на интервале (пусто = свободен)."""
    return db.rows("computers_availability", start_ts=start, end_ts=end, only_id=None)


# ---------- бронирование ----------
def create_booking(user_id, computer_id, start, end):
    validate_interval(start, end)
    with db.transaction() as tx:
        # блокируем строку компьютера: две заявки не пройдут проверку одновременно
        if not tx.one("computer_lock", computer_id=computer_id):
            raise ServiceError("Компьютер не найден.")
        row = tx.one("computers_availability", start_ts=start, end_ts=end, only_id=computer_id)
        if row["busy_reason"]:
            raise ServiceError(row["busy_reason"])
        return tx.one("booking_insert", user_id=user_id, computer_id=computer_id,
                      start_ts=start, end_ts=end)["booking_id"]


def cancel_booking_by_client(booking_id, user_id):
    if not db.one("booking_cancel_by_client", booking_id=booking_id, user_id=user_id):
        raise ServiceError("Отменить можно только свою ещё не начавшуюся бронь.")


def change_booking_status(booking_id, action):
    query = {"confirm": "booking_confirm", "cancel": "booking_cancel_staff",
             "complete": "booking_complete"}.get(action)
    if not query:
        raise ServiceError("Неизвестное действие.")
    if not db.one(query, booking_id=booking_id):
        raise ServiceError("Такой переход статуса недопустим.")


# ---------- сессии ----------
def start_session(tariff_id, computer_id=None, booking_id=None, client_id=None):
    now = timezone.now()
    with db.transaction() as tx:
        if booking_id:
            b = tx.one("booking_for_session", booking_id=booking_id)
            if not b:
                raise ServiceError("Бронирование не найдено.")
            if b["status"] != "confirmed":
                raise ServiceError("Сессию можно начать только по подтверждённой брони.")
            if b["has_session"]:
                raise ServiceError("По этой брони сессия уже создана.")
            if not (b["start_time"] - EARLY_START <= now < b["end_time"]):
                raise ServiceError("Сейчас не время этой брони.")
            computer_id, client_id = b["computer_id"], b["user_id"]
        if not computer_id or not client_id:
            raise ServiceError("Укажите компьютер и клиента.")
        computer = tx.one("computer_lock", computer_id=computer_id)
        tariff = tx.one("tariff_by_id", tariff_id=tariff_id)
        if not computer or not tariff:
            raise ServiceError("Компьютер или тариф не найдены.")
        if computer["status"] == "maintenance":
            raise ServiceError("Компьютер на обслуживании.")
        if computer["status"] == "occupied":
            raise ServiceError("Компьютер уже занят.")
        horizon = b["end_time"] if booking_id else now + MIN_BOOKING
        check_tariff_fits(tariff, computer, now, max(horizon, now + timedelta(minutes=1)))
        if not booking_id:
            row = tx.one("computers_availability", start_ts=now, end_ts=now + MIN_BOOKING, only_id=computer_id)
            if row["busy_reason"]:
                raise ServiceError(row["busy_reason"])
        sid = tx.one("session_insert", user_id=client_id, computer_id=computer_id,
                     tariff_id=tariff_id, booking_id=booking_id)["session_id"]
        tx.run("computer_occupy", computer_id=computer_id)
        return sid


def finish_session(session_id):
    with db.transaction() as tx:
        row = tx.one("session_finish", session_id=session_id)
        if not row:
            raise ServiceError("Сессия не найдена или уже завершена.")
        tx.run("computer_release", computer_id=row["computer_id"])
        if row["booking_id"]:
            tx.one("booking_complete", booking_id=row["booking_id"])
        return row


# ---------- платежи ----------
def register_payment(session_id, method):
    if method not in PAYMENT_METHODS:
        raise ServiceError("Выберите способ оплаты.")
    txn = "DEMO-" + uuid.uuid4().hex[:12].upper()  # демо: реального эквайринга нет
    row = db.one("payment_insert", session_id=session_id, method=method, txn=txn)
    if not row:
        raise ServiceError("Сессия не найдена или ещё не завершена.")
    return row


def refund_payment(payment_id):
    if not db.one("payment_refund", payment_id=payment_id):
        raise ServiceError("Вернуть можно только оплаченный платёж.")


# ---------- избранное ----------
def set_favorite(user_id, game_id, on):
    db.run("favorite_add" if on else "favorite_remove", user_id=user_id, game_id=game_id)


# ---------- статистика ----------
def day_bounds(date_from, date_to):
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(date_from, time.min), tz)
    end = timezone.make_aware(datetime.combine(date_to + timedelta(days=1), time.min), tz)
    return start, end


def period_stats(date_from, date_to):
    p_start, p_end = day_bounds(date_from, date_to)
    now = timezone.now()
    args = {"from_ts": p_start, "to_ts": p_end}
    with db.transaction() as tx:
        revenue = tx.one("stats_revenue", **args)["revenue"]
        sess = tx.one("stats_sessions", **args)
        bk = tx.one("stats_bookings", **args)
        by_tariff = [(r["tariff_name"], r["n"]) for r in tx.rows("stats_by_tariff", **args)]
        parts = {r["part"]: r["n"] for r in tx.rows("stats_by_daypart", **args)}
        util = tx.rows("stats_utilization", **args)
        top = tx.rows("stats_top_clients", **args)
        games = tx.rows("stats_game_popularity")
    period_minutes = max(1.0, (min(p_end, max(now, p_start)) - p_start).total_seconds() / 60)
    per_computer = [{"computer_number": r["computer_number"], "category_name": r["category_name"],
                     "percent": round(min(100.0, float(r["busy_minutes"]) / period_minutes * 100), 1)}
                    for r in util]
    total_busy = sum(float(r["busy_minutes"]) for r in util)
    return {
        "revenue": revenue, "finished_count": sess["finished_count"], "avg_check": sess["avg_check"],
        "bookings_total": bk["total"], "bookings_cancelled": bk["cancelled"],
        "cancel_percent": round(bk["cancelled"] / bk["total"] * 100, 1) if bk["total"] else 0,
        "utilization": round(min(100.0, total_busy / (period_minutes * max(1, len(util))) * 100), 1),
        "per_computer": sorted(per_computer, key=lambda x: -x["percent"]),
        "by_hour": [(k, parts.get(k, 0)) for k in
                    ("Ночь 23–08", "Утро 08–12", "День 12–18", "Вечер 18–23")],
        "by_tariff": by_tariff, "top_clients": top, "games": games,
        "date_from": date_from, "date_to": date_to,
    }


def live_summary():
    counts = {r["status"]: r["n"] for r in db.rows("live_summary")}
    return {
        "total": sum(counts.values()),
        "available": counts.get("available", 0),
        "occupied": counts.get("occupied", 0),
        "maintenance": counts.get("maintenance", 0),
        "active_sessions": len(db.rows("sessions_active")),
        "pending_bookings": db.one("bookings_pending_count")["n"],
    }
