"""Перевод ошибок PostgreSQL в понятные пользователю сообщения.

Каждое ограничение в schema.sql имеет своё имя (uq_, ck_, fk_), по нему мы и
узнаём, что именно нарушено. Так приложение показывает осмысленный текст,
а не «IntegrityError».
"""
import logging

import psycopg2

log = logging.getLogger(__name__)

BY_CONSTRAINT = {
    "uq_users_email": "Пользователь с таким email уже зарегистрирован.",
    "ck_users_email": "Введите корректный email.",
    "ck_users_role": "Недопустимая роль пользователя.",
    "uq_computers_number": "Компьютер с таким номером уже существует.",
    "ck_computers_number": "Номер компьютера должен быть положительным.",
    "ck_computers_status": "Недопустимое состояние компьютера.",
    "uq_tariffs_name": "Тариф с таким названием уже существует.",
    "uq_tariffs_cat_kind": "Для этой категории уже есть тариф такого типа.",
    "ck_tariffs_price": "Цена не может быть отрицательной.",
    "uq_games_code": "Игра с таким кодом уже есть.",
    "uq_games_title": "Игра с таким названием уже есть.",
    "ck_bookings_period": "Время окончания должно быть позже начала.",
    "uq_sessions_booking": "По этой брони сессия уже создана.",
    "uq_sessions_one_active_per_computer": "На этом компьютере уже идёт сессия.",
    "ck_sessions_period": "Время окончания сессии не может быть раньше начала.",
    "ck_payments_amount": "Сумма платежа должна быть больше нуля.",
    "uq_payments_one_live_per_session": "Платёж по этой сессии уже зарегистрирован.",
    "uq_payments_txn": "Платёж с таким номером транзакции уже есть.",
    "ck_payments_paid_at": "У оплаченного платежа должна быть дата оплаты.",
}


def explain(exc):
    """Возвращает текст для пользователя по исключению psycopg2."""
    name = getattr(getattr(exc, "diag", None), "constraint_name", None)
    if name in BY_CONSTRAINT:
        return BY_CONSTRAINT[name]
    code = getattr(exc, "pgcode", None)
    if code == "23503":  # нарушение внешнего ключа
        msg = getattr(exc.diag, "message_primary", "") or ""
        if msg.startswith("update or delete"):
            return "Нельзя удалить: на эту запись ссылаются другие данные (брони, сессии, платежи)."
        return "Указана несуществующая связанная запись."
    if code == "23505":
        return "Такая запись уже существует."
    if code == "23514":
        return "Данные не прошли проверку правил базы данных."
    if code == "23502":
        return "Заполните обязательное поле."
    if code == "22001":
        return "Значение слишком длинное."
    if code in ("22P02", "22007", "22008", "22003"):
        return "Неверный формат значения."
    log.exception("Необработанная ошибка БД: %s", exc)
    return "Не удалось выполнить операцию. Попробуйте ещё раз."


DB_ERRORS = (psycopg2.Error,)
