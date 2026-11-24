-- =====================================================================
-- integrity_checks.sql — демонстрация защиты целостности (для защиты проекта).
-- Запуск (после schema.sql и seed.sql):
--   psql -U twilight_user -d twilight -f integrity_checks.sql
-- Каждый запрос ниже ДОЛЖЕН завершиться ошибкой — это и есть проверка.
-- В конце всё откатывается, база остаётся без изменений.
-- =====================================================================
\set ON_ERROR_ROLLBACK on
\echo
BEGIN;

\echo '--- 1. Дубликат email (UNIQUE uq_users_email) ---'
INSERT INTO users (full_name, email, password_hash, phone)
VALUES ('Дубликат', 'alexey@demo.twilight.test', 'x', '+7 900 000-00-01');

\echo '--- 2. Недопустимая роль (CHECK ck_users_role) ---'
INSERT INTO users (full_name, email, password_hash, phone, role)
VALUES ('Хакер', 'h@test.local', 'x', '+7 900 000-00-02', 'superadmin');

\echo '--- 3. Отрицательная цена тарифа (CHECK ck_tariffs_price) ---'
UPDATE tariffs SET price_per_hour = -1 WHERE tariff_id = 1;

\echo '--- 4. Бронь с концом раньше начала (CHECK ck_bookings_period) ---'
INSERT INTO bookings (user_id, computer_id, start_time, end_time)
VALUES (2, 1, now() + INTERVAL '2 hour', now() + INTERVAL '1 hour');

\echo '--- 5. Бронь несуществующего компьютера (FOREIGN KEY fk_bookings_computer) ---'
INSERT INTO bookings (user_id, computer_id, start_time, end_time)
VALUES (2, 9999, now() + INTERVAL '1 hour', now() + INTERVAL '2 hour');

\echo '--- 6. Смена внешнего ключа на несуществующее значение ---'
UPDATE bookings SET computer_id = 9999 WHERE booking_id = 1;

\echo '--- 7. Удаление компьютера с историей (ON DELETE RESTRICT) ---'
DELETE FROM computers WHERE computer_number = 1;

\echo '--- 8. Удаление пользователя с бронями (ON DELETE RESTRICT) ---'
DELETE FROM users WHERE email = 'alexey@demo.twilight.test';

\echo '--- 9. Повтор пары (компьютер, игра): составной PRIMARY KEY ---'
INSERT INTO computer_games (computer_id, game_id)
SELECT computer_id, game_id FROM computer_games LIMIT 1;

\echo '--- 10. Вторая активная сессия на том же компьютере (частичный UNIQUE-индекс) ---'
INSERT INTO sessions (user_id, computer_id, tariff_id, start_time)
SELECT user_id, computer_id, tariff_id, now() FROM sessions WHERE end_time IS NULL LIMIT 1;

\echo '--- 11. Платёж с нулевой суммой (CHECK ck_payments_amount) ---'
INSERT INTO payments (session_id, amount, payment_method, status)
VALUES (1, 0, 'cash', 'failed');

\echo '--- 12. Повторная оплата одной сессии (частичный UNIQUE-индекс) ---'
INSERT INTO payments (session_id, amount, payment_method, status, paid_at, transaction_number)
SELECT session_id, amount, 'cash', 'paid', now(), 'DEMO-DOUBLE'
FROM payments WHERE status = 'paid' LIMIT 1;

\echo '--- 13. Удаление игры: связи удаляются КАСКАДНО (ошибки не будет) ---'
SELECT (SELECT count(*) FROM computer_games) AS links_before;
DELETE FROM games WHERE game_code = 'cs';
SELECT (SELECT count(*) FROM computer_games) AS links_after;

\echo '--- 14. Удаление брони: у сессии booking_id станет NULL (ON DELETE SET NULL) ---'
DELETE FROM bookings WHERE booking_id = (SELECT booking_id FROM sessions WHERE booking_id IS NOT NULL LIMIT 1);
SELECT count(*) AS sessions_without_booking FROM sessions WHERE booking_id IS NULL;

ROLLBACK;
\echo 'Готово: изменения отменены (ROLLBACK).'
