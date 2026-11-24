"""Главная страница и небольшой JSON API для неё."""
import json
from datetime import timedelta
from decimal import Decimal

from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from . import db, services
from .errors import DB_ERRORS, explain
from .forms import end_from_hours, parse_local_datetime


@ensure_csrf_cookie
def home(request):
    now = timezone.now()
    user_id = request.user.pk or 0  # для гостя 0: избранного нет
    tariffs = db.rows("tariffs_active")
    titles = {r["computer_id"]: r["games"] for r in db.rows("computer_game_titles")}
    rate = {t["category_code"]: t["price_per_hour"] for t in tariffs if t["kind"] == "hour"}
    rows = {}
    for t in tariffs:
        row = rows.setdefault(t["category_code"], {"key": t["category_code"], "label": t["category_name"],
                                                   "hour": None, "night": None})
        row[t["kind"]] = t
    seats = [{"id": c["computer_id"], "number": c["computer_number"], "name": c["computer_name"],
              "specs": c["specifications"] or "", "category": c["category_code"],
              "label": c["category_name"], "reason": c["busy_reason"] or "",
              "rate": rate.get(c["category_code"], ""), "games": titles.get(c["computer_id"], "")}
             for c in services.availability(now, now + timedelta(hours=1))]
    tariffs_json = [{"id": t["tariff_id"], "name": t["tariff_name"], "category": t["category_code"],
                     "kind": t["kind"], "price": str(t["price_per_hour"])} for t in tariffs]
    return render(request, "index.html", {
        "tariff_rows": list(rows.values()), "seats": seats, "tariffs_json": tariffs_json,
        "games": db.rows("games_with_fav", user_id=user_id),
        "today": timezone.localdate().isoformat(),
    })


@require_GET
def api_computers(request):
    start = parse_datetime(request.GET.get("start", "")) or timezone.now()
    end = parse_datetime(request.GET.get("end", "")) or start + timedelta(hours=1)
    if timezone.is_naive(start):
        start = timezone.make_aware(start)
    if timezone.is_naive(end):
        end = timezone.make_aware(end)
    if end <= start or end - start > services.MAX_BOOKING:
        return JsonResponse({"error": "Некорректный интервал."}, status=400)
    return JsonResponse({"computers": [
        {"id": c["computer_id"], "number": c["computer_number"], "category": c["category_code"],
         "available": not c["busy_reason"], "reason": c["busy_reason"] or ""}
        for c in services.availability(start, end)]})


@require_GET
def api_quote(request):
    """Стоимость считает сервер по цене из БД, а не браузер."""
    try:
        tariff_id = int(request.GET["tariff_id"])
        hours = int(request.GET.get("hours", 1))
    except (KeyError, ValueError):
        return JsonResponse({"error": "Тариф не найден."}, status=400)
    tariff = db.one("tariff_price", tariff_id=tariff_id)
    if not tariff:
        return JsonResponse({"error": "Тариф не найден."}, status=400)
    if not 1 <= hours <= 12:
        return JsonResponse({"error": "От 1 до 12 часов."}, status=400)
    return JsonResponse({"total": str(services.total_for_hours(tariff["price_per_hour"], hours)),
                         "hours": hours, "tariff": tariff["tariff_name"]})


def _json_body(request):
    try:
        return json.loads(request.body or "{}")
    except ValueError:
        return {}


@require_POST
def api_book(request):
    user = request.user
    if not user.is_authenticated:
        return JsonResponse({"ok": False, "error": "Войдите, чтобы забронировать место.", "login": True}, status=401)
    if user.is_admin_role:
        return JsonResponse({"ok": False, "error": "Администратор бронирует через админ-панель."}, status=403)
    data = _json_body(request)
    try:
        computer_id, hours = int(data.get("computer_id")), int(data.get("hours"))
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Заполните все поля формы."}, status=400)
    start = parse_local_datetime(data.get("date"), data.get("time"))
    if start is None:
        return JsonResponse({"ok": False, "error": "Укажите дату и время."}, status=400)
    try:
        booking_id = services.create_booking(user.pk, computer_id, start, end_from_hours(start, hours))
    except services.ServiceError as e:
        return JsonResponse({"ok": False, "error": str(e)}, status=409)
    except DB_ERRORS as e:
        return JsonResponse({"ok": False, "error": explain(e)}, status=409)
    return JsonResponse({"ok": True, "message": f"Заявка №{booking_id} создана и ждёт подтверждения администратора."})


@require_POST
def api_favorite(request):
    """Сердечко на карточке игры: запись в таблицу user_favorite_games (M:N)."""
    user = request.user
    if not user.is_authenticated or user.is_admin_role:
        return JsonResponse({"ok": False, "error": "Избранное доступно клиентам после входа.", "login": True},
                            status=401)
    data = _json_body(request)
    try:
        services.set_favorite(user.pk, int(data.get("game_id")), bool(data.get("on")))
    except (ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "Неверный запрос."}, status=400)
    except DB_ERRORS as e:  # например, игры с таким id нет: СУБД отклонит внешний ключ
        return JsonResponse({"ok": False, "error": explain(e)}, status=400)
    return JsonResponse({"ok": True})
