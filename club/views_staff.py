"""Админ-панель /admin-panel/ — только role = 'admin' (проверка на сервере в staff_required)."""
from datetime import date as date_cls, timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import db, services
from .auth import staff_required
from .errors import DB_ERRORS, explain
from .forms import ComputerForm, GameForm, PaymentForm, StartSessionForm, TariffForm


def _next(request, default):
    nxt = request.POST.get("next", "")
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}):
        return redirect(nxt)
    return redirect(default)


def _page(request, name, **params):
    return Paginator(db.SqlSequence(name, **params), 15).get_page(request.GET.get("page"))


def _resolve_period(request):
    today = timezone.localdate()
    preset = request.GET.get("period", "today")
    if preset == "week":
        return preset, today - timedelta(days=6), today
    if preset == "month":
        return preset, today - timedelta(days=29), today
    if preset == "custom":
        try:
            d_from = date_cls.fromisoformat(request.GET.get("date_from") or today.isoformat())
            d_to = date_cls.fromisoformat(request.GET.get("date_to") or d_from.isoformat())
        except ValueError:
            d_from = d_to = today
        return preset, min(d_from, d_to), max(d_from, d_to)
    return "today", today, today


def _form_page(request, form, title, back):
    return render(request, "staff/form.html", {"form": form, "title": title, "back": back})


# ---------- обзор и статистика ----------
@staff_required
def dashboard(request):
    preset, d_from, d_to = _resolve_period(request)
    return render(request, "staff/dashboard.html", {
        "live": services.live_summary(), "stats": services.period_stats(d_from, d_to), "preset": preset,
        "active_sessions": db.rows("sessions_active"), "pending": db.rows("bookings_pending"),
    })


@staff_required
def stats(request):
    preset, d_from, d_to = _resolve_period(request)
    return render(request, "staff/stats.html", {"stats": services.period_stats(d_from, d_to), "preset": preset})


# ---------- компьютеры ----------
@staff_required
def computers(request):
    return render(request, "staff/computers.html", {"items": db.rows("computers_staff")})


@staff_required
def computer_edit(request, pk=None):
    obj = None
    if pk:
        obj = db.one("computer_by_id", computer_id=pk)
        if not obj:
            raise Http404
    occupied = bool(obj and obj["status"] == "occupied")
    if request.method == "POST":
        form = ComputerForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            args = dict(number=d["computer_number"], name=d["computer_name"], spec=d["specifications"] or None,
                        status="occupied" if occupied else d["status"], category=d["category"])
            try:
                with db.transaction() as tx:
                    if obj:
                        tx.run("computer_update", computer_id=pk, **args)
                        computer_id = pk
                        tx.run("computer_games_clear", computer_id=computer_id)
                    else:
                        computer_id = tx.one("computer_insert", **args)["computer_id"]
                    for game_id in d["games"]:
                        tx.run("computer_game_add", computer_id=computer_id, game_id=int(game_id))
                messages.success(request, "Компьютер сохранён.")
                return redirect("staff:computers")
            except DB_ERRORS as e:
                form.add_error(None, explain(e))
    else:
        initial = {}
        if obj:
            initial = {"computer_number": obj["computer_number"], "computer_name": obj["computer_name"],
                       "category": obj["category_code"], "specifications": obj["specifications"],
                       "status": obj["status"] if obj["status"] != "occupied" else "available",
                       "games": [str(r["game_id"]) for r in db.rows("computer_game_ids", computer_id=pk)]}
        form = ComputerForm(initial=initial)
    return _form_page(request, form, "Компьютер", "staff:computers")


@staff_required
@require_POST
def computer_status(request, pk):
    target = request.POST.get("status")
    if target not in ("available", "maintenance"):
        messages.error(request, "Недопустимый статус.")
    else:
        row = db.one("computer_set_status", computer_id=pk, status=target)
        if row:
            messages.success(request, f"Компьютер №{row['computer_number']} обновлён.")
        else:
            messages.error(request, "Занятый компьютер нельзя перевести вручную: завершите сессию.")
    return redirect("staff:computers")


@staff_required
@require_POST
def computer_delete(request, pk):
    try:
        db.run("computer_delete", computer_id=pk)
        messages.success(request, "Компьютер удалён.")
    except DB_ERRORS as e:  # есть брони/сессии — СУБД откажет (ON DELETE RESTRICT)
        messages.error(request, explain(e))
    return redirect("staff:computers")


# ---------- тарифы ----------
@staff_required
def tariffs(request):
    return render(request, "staff/tariffs.html", {"items": db.rows("tariffs_all")})


@staff_required
def tariff_edit(request, pk=None):
    obj = None
    if pk:
        obj = db.one("tariff_by_id", tariff_id=pk)
        if not obj:
            raise Http404
    if request.method == "POST":
        form = TariffForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            args = dict(name=d["tariff_name"], price=d["price_per_hour"], descr=d["description"] or None,
                        active=d["is_active"], category=d["category"], kind=d["kind"])
            try:
                if obj:
                    db.run("tariff_update", tariff_id=pk, **args)
                else:
                    db.one("tariff_insert", **args)
                messages.success(request, "Тариф сохранён. История сессий не изменится.")
                return redirect("staff:tariffs")
            except DB_ERRORS as e:
                form.add_error(None, explain(e))
    else:
        initial = {}
        if obj:
            initial = {"tariff_name": obj["tariff_name"], "category": obj["category_code"], "kind": obj["kind"],
                       "price_per_hour": obj["price_per_hour"], "description": obj["description"],
                       "is_active": obj["is_active"]}
        form = TariffForm(initial=initial)
    return _form_page(request, form, "Тариф", "staff:tariffs")


@staff_required
@require_POST
def tariff_toggle(request, pk):
    row = db.one("tariff_toggle", tariff_id=pk)
    if row:
        messages.success(request, f"Тариф «{row['tariff_name']}»: {'включён' if row['is_active'] else 'отключён'}.")
    return redirect("staff:tariffs")


@staff_required
@require_POST
def tariff_delete(request, pk):
    try:
        db.run("tariff_delete", tariff_id=pk)
        messages.success(request, "Тариф удалён.")
    except DB_ERRORS as e:
        messages.error(request, explain(e))
    return redirect("staff:tariffs")


# ---------- игры ----------
@staff_required
def games(request):
    return render(request, "staff/games.html", {"items": db.rows("games_staff")})


@staff_required
def game_edit(request, pk=None):
    obj = None
    if pk:
        obj = db.one("game_by_id", game_id=pk)
        if not obj:
            raise Http404
    if request.method == "POST":
        form = GameForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            args = dict(code=d["game_code"], title=d["game_title"], genre=d["genre"], descr=d["description"] or None)
            try:
                if obj:
                    db.run("game_update", game_id=pk, **args)
                else:
                    db.one("game_insert", **args)
                messages.success(request, "Игра сохранена.")
                return redirect("staff:games")
            except DB_ERRORS as e:
                form.add_error(None, explain(e))
    else:
        form = GameForm(initial=obj and {"game_code": obj["game_code"], "game_title": obj["game_title"],
                                         "genre": obj["genre"], "description": obj["description"]})
    return _form_page(request, form, "Игра", "staff:games")


@staff_required
@require_POST
def game_delete(request, pk):
    try:
        db.run("game_delete", game_id=pk)
        messages.success(request, "Игра удалена (связи с компьютерами и избранным удалены каскадно).")
    except DB_ERRORS as e:
        messages.error(request, explain(e))
    return redirect("staff:games")


# ---------- бронирования ----------
@staff_required
def bookings(request):
    status = request.GET.get("status", "") or None
    q = request.GET.get("q", "").strip()
    day = request.GET.get("date", "") or None
    if day:
        try:
            date_cls.fromisoformat(day)
        except ValueError:
            messages.error(request, "Неверная дата в фильтре.")
            day = None
    page = _page(request, "bookings_staff", status=status, q=f"%{q}%" if q else None, day=day)
    return render(request, "staff/bookings.html", {
        "page": page,
        "statuses": [("pending", "Ожидает"), ("confirmed", "Подтверждено"),
                     ("cancelled", "Отменено"), ("completed", "Завершено")],
        "f": {"status": status or "", "q": q, "date": day or ""},
    })


@staff_required
@require_POST
def booking_action(request, pk):
    try:
        services.change_booking_status(pk, request.POST.get("action"))
        messages.success(request, "Статус бронирования обновлён.")
    except services.ServiceError as e:
        messages.error(request, str(e))
    return _next(request, "staff:bookings")


# ---------- сессии ----------
@staff_required
def sessions(request):
    only = 1 if request.GET.get("active") == "1" else 0
    return render(request, "staff/sessions.html",
                  {"page": _page(request, "sessions_staff", only_active=only), "only_active": bool(only)})


@staff_required
def session_start(request):
    booking = None
    initial = {}
    booking_id = request.GET.get("booking")
    if booking_id and booking_id.isdigit():
        booking = db.one("booking_for_session", booking_id=int(booking_id))
        if booking:
            initial = {"booking_id": booking["booking_id"]}
    form = StartSessionForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            client_id = None
            if not d["booking_id"]:
                if not d["computer"] or not d["client_email"]:
                    raise services.ServiceError("Укажите компьютер и email клиента.")
                client = db.one("client_by_email", email=d["client_email"].strip().lower())
                if not client:
                    raise services.ServiceError("Клиент с таким email не найден.")
                client_id = client["user_id"]
            services.start_session(int(d["tariff"]), computer_id=int(d["computer"]) if d["computer"] else None,
                                   booking_id=d["booking_id"] or None, client_id=client_id)
            messages.success(request, "Сессия начата.")
            return redirect("staff:sessions")
        except services.ServiceError as e:
            form.add_error(None, str(e))
        except DB_ERRORS as e:
            form.add_error(None, explain(e))
    return render(request, "staff/session_start.html", {"form": form, "booking": booking})


@staff_required
@require_POST
def session_finish(request, pk):
    try:
        row = services.finish_session(pk)
        messages.success(request, f"Сессия завершена. К оплате: {row['total_amount']} ₽.")
    except services.ServiceError as e:
        messages.error(request, str(e))
    return _next(request, "staff:sessions")


# ---------- платежи ----------
@staff_required
def payments(request):
    status = request.GET.get("status", "") or None
    return render(request, "staff/payments.html", {
        "page": _page(request, "payments_staff", status=status), "status": status or "",
        "statuses": [("pending", "Ожидает оплаты"), ("paid", "Оплачено"),
                     ("refunded", "Возвращено"), ("failed", "Ошибка оплаты")],
    })


@staff_required
def payment_new(request):
    initial = {"session": request.GET.get("session")} if request.GET.get("session") else {}
    form = PaymentForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            row = services.register_payment(int(form.cleaned_data["session"]), form.cleaned_data["payment_method"])
            messages.success(request, f"Платёж принят: {row['amount']} ₽ ({row['transaction_number']}).")
            return redirect("staff:payments")
        except services.ServiceError as e:
            form.add_error(None, str(e))
        except DB_ERRORS as e:  # дубль платежа отклоняет уникальный индекс
            form.add_error(None, explain(e))
    return _form_page(request, form, "Принять оплату", "staff:payments")


@staff_required
@require_POST
def payment_refund(request, pk):
    try:
        services.refund_payment(pk)
        messages.success(request, "Платёж отмечен как возвращённый.")
    except services.ServiceError as e:
        messages.error(request, str(e))
    return redirect("staff:payments")
