-- =====================================================================
-- queries.sql — SQL-запросы приложения TWILIGHT (написаны самостоятельно).
-- Сайт выполняет именно эти запросы: файл читается при старте приложения
-- (блоки разделены строками "-- name: <имя>").
-- Вручную в psql запускайте запросы по одному (копируйте блок): параметры
-- вида :name / :'name' берутся из переменных, заданных ниже командой \set.
-- ВНИМАНИЕ: в файле есть INSERT/UPDATE/DELETE, целиком его не запускайте.
-- =====================================================================
\set email 'alexey@demo.twilight.test'
\set full_name 'Тест Тестов'
\set password_hash 'hash'
\set phone '+7 900 000-00-01'
\set user_id 2
\set computer_id 5
\set game_id 1
\set tariff_id 1
\set booking_id 1
\set session_id 1
\set only_id NULL
\set start_ts '2026-12-01 19:00+03'
\set end_ts   '2026-12-01 21:00+03'
\set from_ts  '2026-01-01 00:00+03'
\set to_ts    '2027-01-01 00:00+03'
\set method 'card'
\set txn 'DEMO-TEST-000001'
\set status 'pending'
\set q '%Алексей%'
\set day '2026-12-01'
\set spec 'Демо'
\set name 'Тест'
\set title 'Тест'
\set code 'test'
\set genre 'Жанр'
\set descr 'Описание'
\set number 99
\set category 'std'
\set kind 'hour'
\set price 100
\set active true
\set only_active 0
\set payment_id 1

-- ============================ ПОЛЬЗОВАТЕЛИ ============================

-- name: user_by_email
-- Сценарий: вход. Находим пользователя по email, хэш проверяет приложение.
SELECT user_id, full_name, email, password_hash, phone, role
FROM users
WHERE email = :'email';

-- name: user_by_id
-- Сценарий: определить текущего пользователя по идентификатору из сессии.
SELECT user_id, full_name, email, phone, role
FROM users
WHERE user_id = :user_id;

-- name: client_by_email
-- Сценарий: администратор начинает сессию «с улицы» и ищет клиента по email.
SELECT user_id, full_name
FROM users
WHERE email = :'email' AND role = 'client';

-- name: user_insert
-- Сценарий: регистрация. Роль не передаётся: по умолчанию 'client'.
INSERT INTO users (full_name, email, password_hash, phone)
VALUES (:'full_name', :'email', :'password_hash', :'phone')
RETURNING user_id;

-- ============================ ТАРИФЫ ============================

-- name: tariffs_active
-- Сценарий: главная страница и калькулятор — только действующие тарифы.
SELECT t.tariff_id, t.tariff_name, t.price_per_hour, t.description,
       t.category_code, c.category_name, t.kind
FROM tariffs t
JOIN categories c ON c.category_code = t.category_code
WHERE t.is_active
ORDER BY t.tariff_id;

-- name: tariffs_all
-- Сценарий: админ-панель, список всех тарифов.
SELECT t.tariff_id, t.tariff_name, t.price_per_hour, t.description,
       t.is_active, t.category_code, c.category_name, t.kind
FROM tariffs t
JOIN categories c ON c.category_code = t.category_code
ORDER BY t.tariff_id;

-- name: tariff_by_id
-- Сценарий: открыть тариф на редактирование / проверить тариф при старте сессии.
SELECT tariff_id, tariff_name, price_per_hour, description, is_active, category_code, kind
FROM tariffs
WHERE tariff_id = :tariff_id;

-- name: tariff_price
-- Сценарий: расчёт стоимости в калькуляторе (цену считает сервер, не браузер).
SELECT tariff_id, tariff_name, price_per_hour
FROM tariffs
WHERE tariff_id = :tariff_id AND is_active;

-- name: tariff_insert
-- Сценарий: администратор добавляет тариф (категория, тип, цена за час).
INSERT INTO tariffs (tariff_name, price_per_hour, description, is_active, category_code, kind)
VALUES (:'name', :price, :'descr', :active, :'category', :'kind')
RETURNING tariff_id;

-- name: tariff_update
-- Сценарий: администратор меняет цену или параметры тарифа; история сессий не меняется.
UPDATE tariffs
SET tariff_name = :'name', price_per_hour = :price, description = :'descr',
    is_active = :active, category_code = :'category', kind = :'kind'
WHERE tariff_id = :tariff_id;

-- name: tariff_toggle
-- Сценарий: включить/выключить тариф вместо удаления (история сессий сохраняется).
UPDATE tariffs SET is_active = NOT is_active WHERE tariff_id = :tariff_id
RETURNING tariff_name, is_active;

-- name: tariff_delete
-- Сценарий: удаление. Если тариф уже использовался в сессиях, СУБД откажет (ON DELETE RESTRICT).
DELETE FROM tariffs WHERE tariff_id = :tariff_id;

-- ============================ КОМПЬЮТЕРЫ ============================

-- name: categories_all
-- Сценарий: списки выбора категории в формах компьютера и тарифа.
SELECT category_code, category_name FROM categories ORDER BY sort_order;

-- name: computers_availability
-- Сценарий: карта зала и поиск свободных мест на интервал [start_ts, end_ts).
-- busy_reason пустой, если место свободно. :only_id = NULL — все компьютеры.
SELECT c.computer_id, c.computer_number, c.computer_name, c.specifications,
       c.status, c.category_code, cat.category_name,
       CASE
         WHEN c.status = 'maintenance' THEN 'Компьютер на обслуживании.'
         WHEN EXISTS (SELECT 1 FROM bookings b
                      WHERE b.computer_id = c.computer_id
                        AND b.status IN ('pending', 'confirmed')
                        AND b.start_time < :'end_ts' AND b.end_time > :'start_ts')
              THEN 'На это время место уже забронировано.'
         WHEN EXISTS (SELECT 1 FROM sessions s
                      LEFT JOIN bookings sb ON sb.booking_id = s.booking_id
                      WHERE s.computer_id = c.computer_id AND s.end_time IS NULL
                        AND s.start_time < :'end_ts'
                        AND COALESCE(sb.end_time, now()) > :'start_ts')
              THEN 'Сейчас на этом месте идёт сессия.'
       END AS busy_reason
FROM computers c
JOIN categories cat ON cat.category_code = c.category_code
WHERE (:only_id IS NULL OR c.computer_id = :only_id)
ORDER BY c.computer_number;

-- name: computers_staff
-- Сценарий: админ-панель, список компьютеров с числом установленных игр.
SELECT c.computer_id, c.computer_number, c.computer_name, c.specifications, c.status,
       c.category_code, cat.category_name,
       (SELECT count(*) FROM computer_games cg WHERE cg.computer_id = c.computer_id) AS games_count
FROM computers c
JOIN categories cat ON cat.category_code = c.category_code
ORDER BY c.computer_number;

-- name: computer_by_id
-- Сценарий: открыть компьютер на редактирование.
SELECT computer_id, computer_number, computer_name, specifications, status, category_code
FROM computers
WHERE computer_id = :computer_id;

-- name: computer_lock
-- Сценарий: блокируем строку компьютера на время бронирования/старта сессии,
-- чтобы две заявки не прошли проверку одновременно.
SELECT computer_id, status, category_code
FROM computers
WHERE computer_id = :computer_id
FOR UPDATE;

-- name: computer_insert
-- Сценарий: администратор добавляет компьютер.
INSERT INTO computers (computer_number, computer_name, specifications, status, category_code)
VALUES (:number, :'name', :'spec', :'status', :'category')
RETURNING computer_id;

-- name: computer_update
-- Сценарий: администратор меняет данные компьютера.
UPDATE computers
SET computer_number = :number, computer_name = :'name', specifications = :'spec',
    status = :'status', category_code = :'category'
WHERE computer_id = :computer_id;

-- name: computer_set_status
-- Сценарий: отправить на обслуживание / вернуть в работу. Занятый компьютер не трогаем.
UPDATE computers SET status = :'status'
WHERE computer_id = :computer_id AND status <> 'occupied'
RETURNING computer_number;

-- name: computer_occupy
-- Сценарий: при старте сессии компьютер получает состояние «занят».
UPDATE computers SET status = 'occupied' WHERE computer_id = :computer_id;

-- name: computer_release
-- Сценарий: при завершении сессии компьютер снова становится «доступен».
UPDATE computers SET status = 'available'
WHERE computer_id = :computer_id AND status = 'occupied';

-- name: computer_delete
-- Сценарий: удаление. Если у компьютера есть брони или сессии, СУБД откажет (RESTRICT).
-- Связи «компьютер — игра» удаляются каскадно (ON DELETE CASCADE).
DELETE FROM computers WHERE computer_id = :computer_id;

-- name: live_summary
-- Сценарий: дашборд, сколько компьютеров в каждом состоянии.
SELECT status, count(*) AS n FROM computers GROUP BY status;

-- ============================ ИГРЫ (M:N) ============================

-- name: games_with_fav
-- Сценарий: каталог игр на главной; is_fav — в избранном ли у текущего клиента
-- (для гостя передаётся :user_id = 0).
SELECT g.game_id, g.game_code, g.game_title, g.genre, g.description,
       (f.user_id IS NOT NULL) AS is_fav
FROM games g
LEFT JOIN user_favorite_games f ON f.game_id = g.game_id AND f.user_id = :user_id
ORDER BY g.game_id;

-- name: games_staff
-- Сценарий: админ-панель, игры с числом компьютеров и поклонников.
SELECT g.game_id, g.game_code, g.game_title, g.genre, g.description,
       (SELECT count(*) FROM computer_games cg WHERE cg.game_id = g.game_id) AS installed_count,
       (SELECT count(*) FROM user_favorite_games f WHERE f.game_id = g.game_id) AS fans_count
FROM games g
ORDER BY g.game_title;

-- name: game_by_id
-- Сценарий: открыть игру на редактирование.
SELECT game_id, game_code, game_title, genre, description FROM games WHERE game_id = :game_id;

-- name: game_insert
-- Сценарий: администратор добавляет игру в каталог.
INSERT INTO games (game_code, game_title, genre, description)
VALUES (:'code', :'title', :'genre', :'descr')
RETURNING game_id;

-- name: game_update
-- Сценарий: администратор правит данные игры.
UPDATE games SET game_code = :'code', game_title = :'title', genre = :'genre', description = :'descr'
WHERE game_id = :game_id;

-- name: game_delete
-- Строки в computer_games и user_favorite_games удалятся каскадно.
DELETE FROM games WHERE game_id = :game_id;

-- name: computer_game_ids
-- Сценарий: какие игры отмечены на компьютере (форма редактирования).
SELECT game_id FROM computer_games WHERE computer_id = :computer_id;

-- name: computer_games_clear
-- Сценарий: перед сохранением формы компьютера снимаем старые отметки установленных игр.
DELETE FROM computer_games WHERE computer_id = :computer_id;

-- name: computer_game_add
-- Сценарий: отмечаем игру установленной на компьютере (строка связки M:N).
INSERT INTO computer_games (computer_id, game_id) VALUES (:computer_id, :game_id)
ON CONFLICT DO NOTHING;

-- name: computer_game_titles
-- Сценарий: подсказка на карте зала — какие игры стоят на месте.
SELECT cg.computer_id, string_agg(g.game_title, ', ' ORDER BY g.game_title) AS games
FROM computer_games cg
JOIN games g ON g.game_id = cg.game_id
GROUP BY cg.computer_id;

-- name: favorite_add
-- Сценарий: сердечко на карточке игры. Составной PK не даст добавить дубль.
INSERT INTO user_favorite_games (user_id, game_id) VALUES (:user_id, :game_id)
ON CONFLICT DO NOTHING;

-- name: favorite_remove
-- Сценарий: клиент снимает сердечко — удаляем строку связки.
DELETE FROM user_favorite_games WHERE user_id = :user_id AND game_id = :game_id;

-- name: favorites_by_user
-- Сценарий: «Любимые игры» в личном кабинете.
SELECT g.game_id, g.game_title, g.genre
FROM user_favorite_games f
JOIN games g ON g.game_id = f.game_id
WHERE f.user_id = :user_id
ORDER BY f.added_at;

-- ============================ БРОНИРОВАНИЯ ============================

-- name: booking_insert
-- Сценарий: клиент бронирует место. Статус по умолчанию 'pending'.
INSERT INTO bookings (user_id, computer_id, start_time, end_time)
VALUES (:user_id, :computer_id, :'start_ts', :'end_ts')
RETURNING booking_id;

-- name: bookings_by_user
-- Сценарий: «Мои брони».
SELECT b.booking_id, b.start_time, b.end_time, b.status,
       c.computer_number, cat.category_name
FROM bookings b
JOIN computers c   ON c.computer_id = b.computer_id
JOIN categories cat ON cat.category_code = c.category_code
WHERE b.user_id = :user_id
ORDER BY b.start_time DESC;

-- name: bookings_upcoming_by_user
-- Сценарий: ближайшие брони на главной странице кабинета.
SELECT b.booking_id, b.start_time, b.end_time, b.status,
       c.computer_number, cat.category_name
FROM bookings b
JOIN computers c   ON c.computer_id = b.computer_id
JOIN categories cat ON cat.category_code = c.category_code
WHERE b.user_id = :user_id AND b.status IN ('pending', 'confirmed') AND b.end_time >= now()
ORDER BY b.start_time
LIMIT 5;

-- name: booking_cancel_by_client
-- Сценарий: клиент отменяет СВОЮ ещё не начавшуюся бронь (чужую условие user_id не пропустит).
UPDATE bookings SET status = 'cancelled'
WHERE booking_id = :booking_id AND user_id = :user_id
  AND status IN ('pending', 'confirmed') AND start_time > now()
RETURNING booking_id;

-- name: bookings_staff
-- Сценарий: админ-панель, список броней с фильтрами (пустой фильтр = NULL).
SELECT b.booking_id, b.start_time, b.end_time, b.status,
       u.full_name, u.phone, u.email, c.computer_number
FROM bookings b
JOIN users u     ON u.user_id = b.user_id
JOIN computers c ON c.computer_id = b.computer_id
WHERE (CAST(:'status' AS VARCHAR) IS NULL OR b.status = :'status')
  AND (CAST(:'q' AS VARCHAR) IS NULL
       OR u.full_name ILIKE :'q' OR u.email ILIKE :'q' OR u.phone ILIKE :'q')
  AND (CAST(:'day' AS DATE) IS NULL
       OR (b.start_time >= CAST(:'day' AS DATE) AND b.start_time < CAST(:'day' AS DATE) + 1))
ORDER BY b.start_time DESC;

-- name: bookings_pending
-- Сценарий: дашборд, заявки, ожидающие подтверждения.
SELECT b.booking_id, b.start_time, b.end_time, u.full_name, u.phone, c.computer_number
FROM bookings b
JOIN users u     ON u.user_id = b.user_id
JOIN computers c ON c.computer_id = b.computer_id
WHERE b.status = 'pending'
ORDER BY b.start_time
LIMIT 8;

-- name: booking_confirm
-- Сценарий: администратор подтверждает заявку; работает только из статуса «ожидает».
UPDATE bookings SET status = 'confirmed'
WHERE booking_id = :booking_id AND status = 'pending'
RETURNING booking_id;

-- name: booking_cancel_staff
-- Сценарий: администратор отклоняет или отменяет активную бронь.
UPDATE bookings SET status = 'cancelled'
WHERE booking_id = :booking_id AND status IN ('pending', 'confirmed')
RETURNING booking_id;

-- name: booking_complete
-- Нельзя завершить бронь, по которой ещё идёт сессия.
UPDATE bookings SET status = 'completed'
WHERE booking_id = :booking_id AND status = 'confirmed'
  AND NOT EXISTS (SELECT 1 FROM sessions s
                  WHERE s.booking_id = bookings.booking_id AND s.end_time IS NULL)
RETURNING booking_id;

-- name: booking_for_session
-- Сценарий: старт сессии по брони. Блокируем бронь и проверяем, нет ли уже сессии.
SELECT b.booking_id, b.user_id, b.computer_id, b.start_time, b.end_time, b.status,
       u.full_name, c.computer_number,
       EXISTS (SELECT 1 FROM sessions s WHERE s.booking_id = b.booking_id) AS has_session
FROM bookings b
JOIN users u     ON u.user_id = b.user_id
JOIN computers c ON c.computer_id = b.computer_id
WHERE b.booking_id = :booking_id
FOR UPDATE OF b;

-- ============================ СЕССИИ ============================

-- name: session_insert
-- Сценарий: начало сессии. :booking_id может быть NULL (игра без брони).
INSERT INTO sessions (user_id, computer_id, tariff_id, booking_id, start_time)
VALUES (:user_id, :computer_id, :tariff_id, :booking_id, now())
RETURNING session_id;

-- name: session_finish
-- Сценарий: завершение сессии. Часы округляются вверх, минимум 1 час;
-- итог фиксируется в sessions.total_amount (история не зависит от будущих цен).
UPDATE sessions s
SET end_time = now(),
    total_amount = t.price_per_hour *
        GREATEST(1, CAST(CEIL(EXTRACT(EPOCH FROM (now() - s.start_time)) / 3600.0) AS INTEGER))
FROM tariffs t
WHERE t.tariff_id = s.tariff_id AND s.session_id = :session_id AND s.end_time IS NULL
RETURNING s.session_id, s.computer_id, s.booking_id, s.total_amount;

-- name: sessions_by_user
-- Сценарий: «История сессий» клиента.
SELECT s.session_id, s.start_time, s.end_time, s.total_amount,
       c.computer_number, t.tariff_name
FROM sessions s
JOIN computers c ON c.computer_id = s.computer_id
JOIN tariffs t   ON t.tariff_id = s.tariff_id
WHERE s.user_id = :user_id
ORDER BY s.start_time DESC;

-- name: session_active_by_user
-- Сценарий: показать клиенту его идущую сессию в кабинете.
SELECT s.session_id, s.start_time, c.computer_number, t.tariff_name
FROM sessions s
JOIN computers c ON c.computer_id = s.computer_id
JOIN tariffs t   ON t.tariff_id = s.tariff_id
WHERE s.user_id = :user_id AND s.end_time IS NULL
LIMIT 1;

-- name: sessions_staff
-- Сценарий: админ-панель, все сессии; :only_active = 1 — только идущие.
SELECT s.session_id, s.start_time, s.end_time, s.total_amount,
       u.full_name, c.computer_number, t.tariff_name
FROM sessions s
JOIN users u     ON u.user_id = s.user_id
JOIN computers c ON c.computer_id = s.computer_id
JOIN tariffs t   ON t.tariff_id = s.tariff_id
WHERE (:only_active = 0 OR s.end_time IS NULL)
ORDER BY s.start_time DESC;

-- name: sessions_active
-- Сценарий: дашборд, идущие сейчас сессии.
SELECT s.session_id, s.start_time, u.full_name, c.computer_number, t.tariff_name
FROM sessions s
JOIN users u     ON u.user_id = s.user_id
JOIN computers c ON c.computer_id = s.computer_id
JOIN tariffs t   ON t.tariff_id = s.tariff_id
WHERE s.end_time IS NULL
ORDER BY s.start_time;

-- ============================ ПЛАТЕЖИ ============================

-- name: sessions_to_pay
-- Сценарий: форма приёма оплаты — завершённые сессии без «живого» платежа.
SELECT s.session_id, s.total_amount, s.end_time, u.full_name, c.computer_number
FROM sessions s
JOIN users u     ON u.user_id = s.user_id
JOIN computers c ON c.computer_id = s.computer_id
WHERE s.end_time IS NOT NULL AND s.total_amount > 0
  AND NOT EXISTS (SELECT 1 FROM payments p
                  WHERE p.session_id = s.session_id AND p.status IN ('pending', 'paid'))
ORDER BY s.end_time DESC;

-- name: payment_insert
-- Сценарий: приём оплаты. Сумму берём из сессии, а не из формы — подделать нельзя.
INSERT INTO payments (session_id, amount, payment_method, status, paid_at, transaction_number)
SELECT s.session_id, s.total_amount, :'method', 'paid', now(), :'txn'
FROM sessions s
WHERE s.session_id = :session_id AND s.end_time IS NOT NULL
RETURNING payment_id, amount, transaction_number;

-- name: payment_refund
-- Сценарий: возврат оплаченного платежа; освобождает «живой» платёж сессии.
UPDATE payments SET status = 'refunded'
WHERE payment_id = :payment_id AND status = 'paid'
RETURNING payment_id;

-- name: payments_by_user
-- Сценарий: «Платежи» клиента.
SELECT p.payment_id, p.amount, p.payment_method, p.status, p.paid_at, p.transaction_number,
       s.session_id, c.computer_number
FROM payments p
JOIN sessions s  ON s.session_id = p.session_id
JOIN computers c ON c.computer_id = s.computer_id
WHERE s.user_id = :user_id
ORDER BY p.payment_id DESC;

-- name: payments_staff
-- Сценарий: админ-панель, платежи с фильтром по статусу (NULL = все).
SELECT p.payment_id, p.amount, p.payment_method, p.status, p.paid_at, p.transaction_number,
       s.session_id, u.full_name, c.computer_number
FROM payments p
JOIN sessions s  ON s.session_id = p.session_id
JOIN users u     ON u.user_id = s.user_id
JOIN computers c ON c.computer_id = s.computer_id
WHERE (CAST(:'status' AS VARCHAR) IS NULL OR p.status = :'status')
ORDER BY p.payment_id DESC;

-- ============================ СТАТИСТИКА ============================

-- name: stats_revenue
-- Сценарий: выручка за период — только оплаченные платежи.
SELECT COALESCE(SUM(amount), 0) AS revenue
FROM payments
WHERE status = 'paid' AND paid_at >= :'from_ts' AND paid_at < :'to_ts';

-- name: stats_sessions
-- Сценарий: число завершённых сессий и средний чек.
SELECT count(*) AS finished_count, COALESCE(AVG(total_amount), 0) AS avg_check
FROM sessions
WHERE end_time >= :'from_ts' AND end_time < :'to_ts';

-- name: stats_bookings
-- Сценарий: сколько броней и какая доля отменена.
SELECT count(*) AS total, count(*) FILTER (WHERE status = 'cancelled') AS cancelled
FROM bookings
WHERE start_time >= :'from_ts' AND start_time < :'to_ts';

-- name: stats_by_tariff
-- Сценарий: популярность тарифов (GROUP BY).
SELECT t.tariff_name, count(*) AS n
FROM sessions s
JOIN tariffs t ON t.tariff_id = s.tariff_id
WHERE s.start_time >= :'from_ts' AND s.start_time < :'to_ts'
GROUP BY t.tariff_name
ORDER BY n DESC, t.tariff_name;

-- name: stats_by_daypart
-- Сценарий: в какое время суток чаще начинают играть.
SELECT CASE WHEN h >= 23 OR h < 8 THEN 'Ночь 23–08'
            WHEN h < 12 THEN 'Утро 08–12'
            WHEN h < 18 THEN 'День 12–18'
            ELSE 'Вечер 18–23' END AS part,
       count(*) AS n
FROM (SELECT EXTRACT(HOUR FROM start_time) AS h
      FROM sessions
      WHERE start_time >= :'from_ts' AND start_time < :'to_ts') AS x
GROUP BY part
ORDER BY n DESC;

-- name: stats_utilization
-- Сценарий: загрузка каждого компьютера — минуты занятости внутри периода.
SELECT c.computer_id, c.computer_number, cat.category_name,
       COALESCE(SUM(GREATEST(0, EXTRACT(EPOCH FROM
           (LEAST(COALESCE(s.end_time, now()), :'to_ts') - GREATEST(s.start_time, :'from_ts'))) / 60)), 0)
           AS busy_minutes
FROM computers c
JOIN categories cat ON cat.category_code = c.category_code
LEFT JOIN sessions s ON s.computer_id = c.computer_id
     AND s.start_time < :'to_ts' AND COALESCE(s.end_time, now()) > :'from_ts'
GROUP BY c.computer_id, c.computer_number, cat.category_name
ORDER BY c.computer_number;

-- name: stats_top_clients
-- Сценарий: лучшие клиенты (GROUP BY + HAVING): минимум 2 завершённые сессии.
SELECT u.full_name, count(*) AS sessions_count, SUM(s.total_amount) AS spent
FROM sessions s
JOIN users u ON u.user_id = s.user_id
WHERE s.end_time IS NOT NULL AND s.end_time >= :'from_ts' AND s.end_time < :'to_ts'
GROUP BY u.user_id, u.full_name
HAVING count(*) >= 2
ORDER BY spent DESC
LIMIT 5;

-- name: stats_game_popularity
-- Сценарий: игры — у скольких клиентов в избранном и на скольких компьютерах стоят (две M:N).
SELECT g.game_title,
       count(f.user_id) AS fans,
       (SELECT count(*) FROM computer_games cg WHERE cg.game_id = g.game_id) AS installed
FROM games g
LEFT JOIN user_favorite_games f ON f.game_id = g.game_id
GROUP BY g.game_id, g.game_title
ORDER BY fans DESC, g.game_title;

-- name: computers_without_games
-- Сценарий: контроль данных — компьютеры, на которых не отмечено ни одной игры (LEFT JOIN ... IS NULL).
SELECT c.computer_number, c.computer_name
FROM computers c
LEFT JOIN computer_games cg ON cg.computer_id = c.computer_id
WHERE cg.game_id IS NULL
ORDER BY c.computer_number;

-- name: user_totals
-- Сценарий: сводка на главной странице кабинета.
SELECT (SELECT count(*) FROM sessions
        WHERE user_id = :user_id AND end_time IS NOT NULL) AS sessions_count,
       (SELECT COALESCE(SUM(p.amount), 0)
        FROM payments p JOIN sessions s ON s.session_id = p.session_id
        WHERE s.user_id = :user_id AND p.status = 'paid') AS paid_total;

-- name: games_plain
-- Сценарий: список игр для флажков на форме компьютера.
SELECT game_id, game_title FROM games ORDER BY game_title;

-- name: bookings_pending_count
-- Сценарий: дашборд, сколько заявок ждут подтверждения.
SELECT count(*) AS n FROM bookings WHERE status = 'pending';
