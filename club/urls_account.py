from django.urls import path

from . import views_account as v
from . import views_auth as a

app_name = "account"
urlpatterns = [
    path("", v.home, name="home"),
    path("login/", a.login_view, name="login"),
    path("register/", a.register_view, name="register"),
    path("logout/", a.logout_view, name="logout"),
    path("computers/", v.computers, name="computers"),
    path("book/", v.book, name="book"),
    path("bookings/", v.bookings, name="bookings"),
    path("bookings/<int:booking_id>/cancel/", v.cancel_booking, name="cancel_booking"),
    path("sessions/", v.sessions, name="sessions"),
    path("payments/", v.payments, name="payments"),
    path("tariffs/", v.tariffs, name="tariffs"),
]
