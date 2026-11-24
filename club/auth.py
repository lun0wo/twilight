"""Вход, роли и защита страниц. Пользователи берутся из таблицы users."""
from functools import wraps
from urllib.parse import quote

from django.contrib.auth.hashers import check_password
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from . import db

_DUMMY_HASH = ("pbkdf2_sha256$600000$dummysalt$"
               "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")


class CurrentUser:
    """Тонкая обёртка над строкой users; в шаблонах ведёт себя как объект пользователя."""

    def __init__(self, row=None):
        self.__dict__["_row"] = row

    @property
    def is_authenticated(self):
        return self._row is not None

    @property
    def is_admin_role(self):
        return self._row is not None and self._row["role"] == "admin"

    @property
    def pk(self):
        return self._row["user_id"] if self._row else None

    @property
    def member_number(self):
        return f"TW-{self._row['user_id']:04d}" if self._row else ""

    def __getattr__(self, name):
        row = self.__dict__.get("_row")
        if row is not None and name in row:
            return row[name]
        raise AttributeError(name)


class CurrentUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        uid = request.session.get("uid")
        row = db.one("user_by_id", user_id=uid) if uid else None
        if uid and row is None:
            request.session.flush()  # пользователя удалили — сбрасываем сессию
        request.user = CurrentUser(row)
        return self.get_response(request)


def authenticate(email, password):
    """Возвращает строку пользователя или None."""
    row = db.one("user_by_email", email=email.strip().lower())
    if row is None:
        check_password(password, _DUMMY_HASH)  # выравниваем время ответа
        return None
    return row if check_password(password, row["password_hash"]) else None


def login(request, row):
    request.session.flush()  # новая сессия после входа (защита от фиксации сессии)
    request.session["uid"] = row["user_id"]


def logout(request):
    request.session.flush()


def _to_login(request):
    return redirect(f"/account/login/?next={quote(request.get_full_path())}")


def client_required(view):
    """Личный кабинет: нужен вход. Администратора отправляем в его панель."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return _to_login(request)
        if request.user.is_admin_role:
            return redirect("/admin-panel/")
        return view(request, *args, **kwargs)
    return wrapper


def staff_required(view):
    """Админ-панель: гость -> вход, клиент -> 403. Проверка на сервере."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return _to_login(request)
        if not request.user.is_admin_role:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return wrapper
