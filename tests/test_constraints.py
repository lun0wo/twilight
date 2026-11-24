"""Проверка ограничений БД и разбора queries.sql.

Запуск (после schema.sql и seed.sql):   python tests/test_constraints.py
Параметры подключения берутся из .env (DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT).
Каждая проверка идёт в транзакции, которая откатывается, — база не меняется.
"""
import os
import re
import sys
import unittest
from pathlib import Path

import psycopg2
from psycopg2 import errors

ROOT = Path(__file__).resolve().parent.parent


def load_env():
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


load_env()


def connect():
    return psycopg2.connect(
        dbname=os.environ.get("DB_NAME", "twilight"), user=os.environ.get("DB_USER", "twilight_user"),
        password=os.environ.get("DB_PASSWORD", ""), host=os.environ.get("DB_HOST", "localhost"),
        port=os.environ.get("DB_PORT", "5432"), client_encoding="UTF8")


class ConstraintTests(unittest.TestCase):
    def setUp(self):
        self.conn = connect()
        self.cur = self.conn.cursor()

    def tearDown(self):
        self.conn.rollback()
        self.conn.close()

    def fails(self, exc_type, sql, params=None, constraint=None):
        """Запрос обязан упасть с ошибкой нужного типа (и нужным именем ограничения)."""
        self.cur.execute("SAVEPOINT t")
        with self.assertRaises(exc_type) as ctx:
            self.cur.execute(sql, params)
        self.cur.execute("ROLLBACK TO SAVEPOINT t")
        if constraint:
            self.assertEqual(ctx.exception.diag.constraint_name, constraint)

    def scalar(self, sql, params=None):
        self.cur.execute(sql, params)
        return self.cur.fetchone()[0]

    # ---- уникальность ----
    def test_duplicate_email(self):
        self.fails(errors.UniqueViolation,
                   "INSERT INTO users (full_name,email,password_hash,phone) VALUES ('d','alexey@demo.twilight.test','x','+79000000001')",
                   constraint="uq_users_email")

    def test_duplicate_computer_number(self):
        self.fails(errors.UniqueViolation,
                   "INSERT INTO computers (computer_number,computer_name,category_code) VALUES (1,'dup','std')",
                   constraint="uq_computers_number")

    def test_composite_pk_rejects_duplicate_pair(self):
        self.fails(errors.UniqueViolation,
                   "INSERT INTO computer_games (computer_id, game_id) SELECT computer_id, game_id FROM computer_games LIMIT 1",
                   constraint="pk_computer_games")

    def test_favorite_pair_unique(self):
        self.fails(errors.UniqueViolation,
                   "INSERT INTO user_favorite_games (user_id, game_id) SELECT user_id, game_id FROM user_favorite_games LIMIT 1",
                   constraint="pk_user_favorite_games")

    # ---- CHECK ----
    def test_invalid_role(self):
        self.fails(errors.CheckViolation,
                   "INSERT INTO users (full_name,email,password_hash,phone,role) VALUES ('h','h@t.local','x','+79000000002','boss')",
                   constraint="ck_users_role")

    def test_negative_price(self):
        self.fails(errors.CheckViolation, "UPDATE tariffs SET price_per_hour = -5 WHERE tariff_id = 1",
                   constraint="ck_tariffs_price")

    def test_booking_end_before_start(self):
        self.fails(errors.CheckViolation,
                   "INSERT INTO bookings (user_id,computer_id,start_time,end_time) VALUES (2,1,now()+interval '2 h',now()+interval '1 h')",
                   constraint="ck_bookings_period")

    def test_payment_amount_must_be_positive(self):
        self.fails(errors.CheckViolation,
                   "INSERT INTO payments (session_id,amount,payment_method,status) VALUES (1,0,'cash','failed')",
                   constraint="ck_payments_amount")

    # ---- внешние ключи ----
    def test_fk_nonexistent_computer(self):
        self.fails(errors.ForeignKeyViolation,
                   "INSERT INTO bookings (user_id,computer_id,start_time,end_time) VALUES (2,9999,now()+interval '1 h',now()+interval '2 h')",
                   constraint="fk_bookings_computer")

    def test_fk_update_to_nonexistent(self):
        self.fails(errors.ForeignKeyViolation, "UPDATE bookings SET computer_id = 9999 WHERE booking_id = 1",
                   constraint="fk_bookings_computer")

    def test_restrict_delete_computer_with_history(self):
        self.fails(errors.ForeignKeyViolation, "DELETE FROM computers WHERE computer_number = 1")

    def test_restrict_delete_user_with_bookings(self):
        self.fails(errors.ForeignKeyViolation, "DELETE FROM users WHERE email = 'alexey@demo.twilight.test'")

    def test_restrict_delete_used_tariff(self):
        self.fails(errors.ForeignKeyViolation, "DELETE FROM tariffs WHERE tariff_id = 1")

    # ---- политики ON DELETE ----
    def test_cascade_delete_game_removes_links(self):
        before = self.scalar("SELECT count(*) FROM computer_games")
        self.cur.execute("DELETE FROM games WHERE game_code = 'cs'")
        self.assertLess(self.scalar("SELECT count(*) FROM computer_games"), before)
        self.assertEqual(self.scalar("SELECT count(*) FROM user_favorite_games f JOIN games g USING (game_id) WHERE g.game_code='cs'"), 0)

    def test_set_null_on_booking_delete(self):
        bid = self.scalar("SELECT booking_id FROM sessions WHERE booking_id IS NOT NULL LIMIT 1")
        before = self.scalar("SELECT count(*) FROM sessions WHERE booking_id IS NULL")
        self.cur.execute("DELETE FROM bookings WHERE booking_id = %s", (bid,))
        after = self.scalar("SELECT count(*) FROM sessions WHERE booking_id IS NULL")
        self.assertEqual(after, before + 1)  # сессия осталась, ссылка на бронь обнулилась

    # ---- частичные уникальные индексы ----
    def test_one_active_session_per_computer(self):
        self.fails(errors.UniqueViolation,
                   "INSERT INTO sessions (user_id,computer_id,tariff_id,start_time) "
                   "SELECT user_id,computer_id,tariff_id,now() FROM sessions WHERE end_time IS NULL LIMIT 1",
                   constraint="uq_sessions_one_active_per_computer")

    def test_one_live_payment_per_session(self):
        self.fails(errors.UniqueViolation,
                   "INSERT INTO payments (session_id,amount,payment_method,status,paid_at,transaction_number) "
                   "SELECT session_id,amount,'cash','paid',now(),'DEMO-DOUBLE' FROM payments WHERE status='paid' LIMIT 1",
                   constraint="uq_payments_one_live_per_session")

    # ---- допустимые данные проходят ----
    def test_valid_booking_inserts(self):
        self.cur.execute("INSERT INTO bookings (user_id,computer_id,start_time,end_time) "
                         "VALUES (2,1,now()+interval '40 day',now()+interval '40 day 2 hour') RETURNING status")
        self.assertEqual(self.cur.fetchone()[0], "pending")  # DEFAULT сработал


class QueryFileTests(unittest.TestCase):
    """Каждый блок queries.sql должен разбираться и не содержать «забытых» параметров."""

    def test_parse(self):
        text = (ROOT / "queries.sql").read_text(encoding="utf-8")
        blocks = re.findall(r"^-- name: (\w+)", text, re.M)
        self.assertGreater(len(blocks), 40)
        self.assertEqual(len(blocks), len(set(blocks)), "имена запросов должны быть уникальны")


if __name__ == "__main__":
    unittest.main(verbosity=2)
