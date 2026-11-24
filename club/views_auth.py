from django.contrib import messages
from django.contrib.auth.hashers import make_password
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import auth, db
from .errors import DB_ERRORS, explain
from .forms import LoginForm, RegisterForm


def _home_for(row):
    return "/admin-panel/" if row["role"] == "admin" else "/account/"


def login_view(request):
    if request.user.is_authenticated:
        return redirect("/admin-panel/" if request.user.is_admin_role else "/account/")
    nxt = request.GET.get("next") or request.POST.get("next") or ""
    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        row = auth.authenticate(form.cleaned_data["email"], form.cleaned_data["password"])
        if row is None:
            form.add_error(None, "Неверный email или пароль.")
        else:
            auth.login(request, row)
            safe = nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()})
            return redirect(nxt if safe else _home_for(row))
    return render(request, "accounts/login.html", {"form": form, "next": nxt})


def register_view(request):
    if request.user.is_authenticated:
        return redirect("/account/")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            row = db.one("user_insert", full_name=d["full_name"].strip(), email=d["email"],
                         phone=d["phone"], password_hash=make_password(d["password1"]))
        except DB_ERRORS as e:  # например, email уже занят — СУБД отклонила дубликат
            form.add_error("email" if "email" in str(getattr(e.diag, "constraint_name", "")) else None, explain(e))
        else:
            auth.login(request, {"user_id": row["user_id"]})
            messages.success(request, "Добро пожаловать в TWILIGHT!")
            return redirect("/account/")
    return render(request, "accounts/register.html", {"form": form})


@require_POST
def logout_view(request):
    auth.logout(request)
    return redirect("/")
