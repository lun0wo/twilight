"""Формы проверяют ввод на стороне приложения; окончательную защиту дают ограничения БД."""
import re
from datetime import datetime, timedelta

from django import forms
from django.contrib.auth import password_validation
from django.utils import timezone

from . import db

PHONE_OK = re.compile(r"^[0-9+\-() ]+$")


def _choices(rows, key, label):
    return [(str(r[key]), r[label]) for r in rows]


class RegisterForm(forms.Form):
    """Роли в форме нет: все новые пользователи — клиенты (DEFAULT в БД)."""
    full_name = forms.CharField(label="ФИО", max_length=150)
    email = forms.EmailField(label="Email", max_length=255)
    phone = forms.CharField(label="Телефон", max_length=20)
    password1 = forms.CharField(label="Пароль", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Повтор пароля", widget=forms.PasswordInput)

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        digits = [c for c in phone if c.isdigit()]
        if not PHONE_OK.match(phone) or not 10 <= len(digits) <= 15:
            raise forms.ValidationError("Введите корректный номер телефона.")
        return phone

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Пароли не совпадают.")
        elif p1:
            try:
                password_validation.validate_password(p1)
            except forms.ValidationError as exc:
                self.add_error("password1", exc)
        return data


class LoginForm(forms.Form):
    email = forms.EmailField(label="Email", widget=forms.EmailInput(attrs={"autofocus": True}))
    password = forms.CharField(label="Пароль", widget=forms.PasswordInput)


class ComputerForm(forms.Form):
    computer_number = forms.IntegerField(label="Номер места", min_value=1)
    computer_name = forms.CharField(label="Название", max_length=100)
    category = forms.ChoiceField(label="Категория")
    specifications = forms.CharField(label="Характеристики", max_length=255, required=False)
    status = forms.ChoiceField(label="Состояние", choices=[("available", "Доступен"), ("maintenance", "Обслуживание")])
    games = forms.MultipleChoiceField(label="Установленные игры", required=False,
                                      widget=forms.CheckboxSelectMultiple)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = _choices(db.rows("categories_all"), "category_code", "category_name")
        self.fields["games"].choices = _choices(db.rows("games_plain"), "game_id", "game_title")


class TariffForm(forms.Form):
    tariff_name = forms.CharField(label="Название", max_length=100)
    category = forms.ChoiceField(label="Категория")
    kind = forms.ChoiceField(label="Тип", choices=[("hour", "Почасовой"), ("night", "Ночной (23:00–08:00)")])
    price_per_hour = forms.DecimalField(label="Цена за час, ₽", min_value=0, max_digits=10, decimal_places=2)
    description = forms.CharField(label="Описание", max_length=255, required=False)
    is_active = forms.BooleanField(label="Доступен", required=False, initial=True)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = _choices(db.rows("categories_all"), "category_code", "category_name")


class GameForm(forms.Form):
    game_code = forms.RegexField(r"^[a-z0-9_]{2,20}$", label="Код (латиница)",
                                 error_messages={"invalid": "2–20 символов: a–z, 0–9, _"})
    game_title = forms.CharField(label="Название", max_length=100)
    genre = forms.CharField(label="Жанр", max_length=60)
    description = forms.CharField(label="Описание", max_length=255, required=False)


class StartSessionForm(forms.Form):
    computer = forms.ChoiceField(label="Компьютер", required=False)
    booking_id = forms.IntegerField(required=False, widget=forms.HiddenInput)
    tariff = forms.ChoiceField(label="Тариф")
    client_email = forms.EmailField(label="Email клиента", required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        comps = [(str(r["computer_id"]), f"№{r['computer_number']} · {r['category_name']}")
                 for r in db.rows("computers_staff") if r["status"] == "available"]
        self.fields["computer"].choices = [("", "—")] + comps
        self.fields["tariff"].choices = _choices(db.rows("tariffs_active"), "tariff_id", "tariff_name")


class PaymentForm(forms.Form):
    session = forms.ChoiceField(label="Сессия")
    payment_method = forms.ChoiceField(label="Способ оплаты",
                                       choices=[("cash", "Наличные"), ("card", "Карта"), ("online", "Онлайн")])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["session"].choices = [
            (str(r["session_id"]),
             f"Сессия №{r['session_id']} · {r['full_name']} · место {r['computer_number']} · {r['total_amount']} ₽")
            for r in db.rows("sessions_to_pay")]


def parse_local_datetime(date_str, time_str):
    """'2026-11-02' + '19:30' -> aware datetime во времени клуба или None."""
    try:
        naive = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return None
    return timezone.make_aware(naive, timezone.get_current_timezone())


def end_from_hours(start, hours):
    return start + timedelta(hours=int(hours))
