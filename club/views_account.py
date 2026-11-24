"""Личный кабинет клиента /account/ — запросы всегда фильтруются по user_id текущего клиента."""
from django.contrib import messages
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import db, services
from .auth import client_required
from .errors import DB_ERRORS, explain
from .forms import end_from_hours, parse_local_datetime


def _page(request, name, **params):
    return Paginator(db.SqlSequence(name, **params), 10).get_page(request.GET.get("page"))


@client_required
def home(request):
    uid = request.user.pk
    totals = db.one("user_totals", user_id=uid)
    return render(request, "account/home.html", {
        "active": db.one("session_active_by_user", user_id=uid),
        "upcoming": db.rows("bookings_upcoming_by_user", user_id=uid),
        "favorites": db.rows("favorites_by_user", user_id=uid),
        "paid_total": totals["paid_total"], "sessions_count": totals["sessions_count"],
    })


@client_required
def computers(request):
    """Свободные места на выбранное время."""
    date, time_, hours = request.GET.get("date"), request.GET.get("time"), request.GET.get("hours", "2")
    start = parse_local_datetime(date, time_)
    rows, error = [], None
    if start:
        try:
            end = end_from_hours(start, hours)
            services.validate_interval(start, end)
            rows = services.availability(start, end)
        except (services.ServiceError, ValueError) as e:
            error = str(e) if isinstance(e, services.ServiceError) else "Укажите длительность числом."
    return render(request, "account/computers.html", {
        "rows": rows, "error": error, "searched": bool(start), "hours_choices": range(1, 13),
        "date": date or timezone.localdate().isoformat(), "time": time_ or "19:00", "hours": hours,
    })


@client_required
@require_POST
def book(request):
    start = parse_local_datetime(request.POST.get("date"), request.POST.get("time"))
    try:
        if start is None:
            raise services.ServiceError("Укажите дату и время.")
        booking_id = services.create_booking(
            request.user.pk, int(request.POST.get("computer_id") or 0), start,
            end_from_hours(start, int(request.POST.get("hours") or 0)))
        messages.success(request, f"Заявка №{booking_id} создана и ждёт подтверждения администратора.")
    except (services.ServiceError, ValueError) as e:
        messages.error(request, str(e) if isinstance(e, services.ServiceError) else "Проверьте поля формы.")
        return redirect("account:computers")
    except DB_ERRORS as e:
        messages.error(request, explain(e))
        return redirect("account:computers")
    return redirect("account:bookings")


@client_required
def bookings(request):
    return render(request, "account/bookings.html",
                  {"page": _page(request, "bookings_by_user", user_id=request.user.pk), "now": timezone.now()})


@client_required
@require_POST
def cancel_booking(request, booking_id):
    try:
        services.cancel_booking_by_client(booking_id, request.user.pk)
        messages.success(request, "Бронирование отменено.")
    except services.ServiceError as e:
        messages.error(request, str(e))
    return redirect("account:bookings")


@client_required
def sessions(request):
    return render(request, "account/sessions.html", {"page": _page(request, "sessions_by_user", user_id=request.user.pk)})


@client_required
def payments(request):
    return render(request, "account/payments.html", {"page": _page(request, "payments_by_user", user_id=request.user.pk)})


@client_required
def tariffs(request):
    return render(request, "account/tariffs.html", {"tariffs": db.rows("tariffs_active")})
