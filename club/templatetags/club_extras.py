from django import template

register = template.Library()

_BOOKING = {"pending": "Ожидает", "confirmed": "Подтверждено", "cancelled": "Отменено", "completed": "Завершено"}
_PAYMENT = {"pending": "Ожидает оплаты", "paid": "Оплачено", "refunded": "Возвращено", "failed": "Ошибка оплаты"}
_COMPUTER = {"available": "Доступен", "occupied": "Занят", "maintenance": "Обслуживание"}
_METHOD = {"cash": "Наличные", "card": "Карта", "online": "Онлайн"}
_KIND = {"hour": "Почасовой", "night": "Ночной (23:00–08:00)"}


@register.filter
def money(value):
    """1490 -> '1 490 ₽'"""
    try:
        n = round(float(value))
    except (TypeError, ValueError):
        return "—"
    return f"{n:,}".replace(",", "\u00a0") + "\u00a0₽"


@register.filter
def badge(status):
    return {
        "available": "ok", "confirmed": "ok", "paid": "ok", "completed": "muted",
        "occupied": "warn", "pending": "warn",
        "maintenance": "bad", "cancelled": "bad", "failed": "bad", "refunded": "muted",
    }.get(status, "muted")


@register.filter
def booking_ru(v):
    return _BOOKING.get(v, v)


@register.filter
def payment_ru(v):
    return _PAYMENT.get(v, v)


@register.filter
def computer_ru(v):
    return _COMPUTER.get(v, v)


@register.filter
def method_ru(v):
    return _METHOD.get(v, v)


@register.filter
def kind_ru(v):
    return _KIND.get(v, v)
