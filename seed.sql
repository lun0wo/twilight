-- =====================================================================
-- seed.sql — тестовые данные TWILIGHT. Запускать ПОСЛЕ schema.sql:
--   psql -U postgres -d twilight -f seed.sql
-- Пароль всех демо-пользователей: Twilight#2026 (в БД лежит только хэш. Сами пароли пользователей мы не видим).
-- Даты считаются от текущего момента, поэтому данные всегда «свежие».
-- =====================================================================

-- Категории
INSERT INTO categories (category_code, category_name, sort_order) VALUES
    ('std',  'Standard', 1),
    ('prem', 'Premium',  2),
    ('vip',  'VIP',      3);

-- Пользователи: 1 администратор и 4 клиента
INSERT INTO users (full_name, email, password_hash, phone, role) VALUES
    ('Админ Демо',      'admin@demo.twilight.test',  'pbkdf2_sha256$600000$twadminsalt01$RxvrSRJySCdeN/p6IJIREQwIB6YIdpPD5C8c3N/RO+Y=',  '+7 900 000-00-00', 'admin'),
    ('Алексей Морозов', 'alexey@demo.twilight.test', 'pbkdf2_sha256$600000$twalexeysalt01$5mP7TAzP3vQj5BbVUKT4DTT7tuiSYB8GUZOEJsLm/8s=', '+7 900 111-22-01', 'client'),
    ('Мария Лебедева',  'maria@demo.twilight.test',  'pbkdf2_sha256$600000$twmariasalt01$Y4lfDlMJXOXtFINMQsEoqzs5rhfV4Bm3QLLVCm6Dqhc=',  '+7 900 111-22-02', 'client'),
    ('Игорь Соколов',   'igor@demo.twilight.test',   'pbkdf2_sha256$600000$twigorsalt01$77Ikmv3RNzz+BPCq8hTXUhDjIqLABFvPWmNqLFOCnz4=',   '+7 900 111-22-03', 'client'),
    ('Дарья Волкова',   'daria@demo.twilight.test',  'pbkdf2_sha256$600000$twdariasalt01$eb3SFYU19vNKKztpWsYTmUC2zqOJByaEQaAFzsYTlxQ=',  '+7 900 111-22-04', 'client');

-- 24 компьютера: места 1–12 Standard, 13–20 Premium, 21–24 VIP.
-- 7 и 19 на обслуживании, 3, 15 и 22 заняты (по ним ниже создаются активные сессии).
INSERT INTO computers (computer_number, computer_name, specifications, status, category_code)
SELECT n,
       'TW-' || lpad(n::text, 2, '0'),
       CASE WHEN n <= 12 THEN 'Демо: игровой ПК базового уровня, монитор 24"'
            WHEN n <= 20 THEN 'Демо: повышенная производительность, монитор 27" 2K'
            ELSE              'Демо: максимальная комплектация, отдельная зона' END,
       CASE WHEN n IN (7, 19)    THEN 'maintenance'
            WHEN n IN (3, 15, 22) THEN 'occupied'
            ELSE 'available' END,
       CASE WHEN n <= 12 THEN 'std' WHEN n <= 20 THEN 'prem' ELSE 'vip' END
FROM generate_series(1, 24) AS n;

-- Тарифы (цены демонстрационные)
INSERT INTO tariffs (tariff_name, price_per_hour, description, is_active, category_code, kind) VALUES
    ('Standard · Почасовой', 150, 'Демо-тариф',                true, 'std',  'hour'),
    ('Standard · Ночной',    110, 'Демо-тариф (23:00–08:00)',  true, 'std',  'night'),
    ('Premium · Почасовой',  220, 'Демо-тариф',                true, 'prem', 'hour'),
    ('Premium · Ночной',     165, 'Демо-тариф (23:00–08:00)',  true, 'prem', 'night'),
    ('VIP · Почасовой',      350, 'Демо-тариф',                true, 'vip',  'hour'),
    ('VIP · Ночной',         255, 'Демо-тариф (23:00–08:00)',  true, 'vip',  'night');

-- Игры
INSERT INTO games (game_code, game_title, genre, description) VALUES
    ('sims',    'The Sims 4',            'Симулятор жизни',               'Построй дом, заведи семью и проживи историю на своих условиях.'),
    ('cs',      'Counter-Strike 2',      'Командный шутер',               'Тактика, раунды и точная стрельба против соперников.'),
    ('dota',    'Dota 2',                'MOBA',                          'Пятеро на пятеро, долгие матчи и командная стратегия.'),
    ('metro33', 'Metro 2033 Redux',      'Постапокалиптический шутер',    'Подземная Москва после войны и тени, которые пугают сильнее пуль.'),
    ('exodus',  'Metro Exodus',          'Шутер с элементами выживания',  'Путешествие по открытому миру на поезде через руины России.'),
    ('revil',   'Resident Evil Village', 'Survival horror',               'Деревня в горах, таинственный замок и напряжение на каждом шагу.'),
    ('requiem', 'Resident Evil Requiem', 'Survival horror',               'Новая глава серии: страх, головоломки и тёмные коридоры.'),
    ('cyber',   'Cyberpunk 2077',        'Action RPG',                    'Ночной город будущего, где каждый выбор меняет историю.'),
    ('mc',      'Minecraft',             'Песочница',                     'Строй, исследуй и создавай всё, что придумаешь, хоть вдвоём.'),
    ('rdr2',    'Red Dead Redemption 2', 'Action-adventure',              'Дикий Запад, большой мир и история, которую хочется пройти до конца.');

-- M:N «игры на компьютерах»: VIP — все игры, Premium — все кроме одной, Standard — пять игр
INSERT INTO computer_games (computer_id, game_id)
SELECT c.computer_id, g.game_id
FROM computers c CROSS JOIN games g
WHERE c.category_code = 'vip'
   OR (c.category_code = 'prem' AND g.game_code <> 'requiem')
   OR (c.category_code = 'std'  AND g.game_code IN ('sims', 'cs', 'dota', 'mc', 'cyber'));

-- M:N «избранное клиентов»
INSERT INTO user_favorite_games (user_id, game_id)
SELECT u.user_id, g.game_id
FROM (VALUES ('alexey@demo.twilight.test', 'cs'),   ('alexey@demo.twilight.test', 'dota'),
             ('maria@demo.twilight.test',  'sims'), ('maria@demo.twilight.test',  'revil'),
             ('maria@demo.twilight.test',  'cyber'),('igor@demo.twilight.test',   'cs'),
             ('daria@demo.twilight.test',  'rdr2')) AS f(email, code)
JOIN users u ON u.email = f.email
JOIN games g ON g.game_code = f.code;

-- Бронирования: 5 завершённых (по ним будут сессии), 2 подтверждённых,
-- 2 ожидающих и 2 отменённых. Пересечений по одному компьютеру нет.
INSERT INTO bookings (user_id, computer_id, start_time, end_time, status)
SELECT u.user_id, c.computer_id,
       date_trunc('day', now()) + b.day_shift * INTERVAL '1 day' + b.start_hour * INTERVAL '1 hour',
       date_trunc('day', now()) + b.day_shift * INTERVAL '1 day' + (b.start_hour + b.hours) * INTERVAL '1 hour',
       b.status
FROM (VALUES
    ('alexey@demo.twilight.test',  1, -6, 19, 2, 'completed'),
    ('maria@demo.twilight.test',  10, -5, 14, 3, 'completed'),
    ('igor@demo.twilight.test',   17, -4, 21, 2, 'completed'),
    ('daria@demo.twilight.test',  21, -3, 18, 1, 'completed'),
    ('alexey@demo.twilight.test',  5, -2, 12, 2, 'completed'),
    ('alexey@demo.twilight.test',  5,  1, 18, 2, 'confirmed'),
    ('igor@demo.twilight.test',   17,  1, 18, 2, 'confirmed'),
    ('maria@demo.twilight.test',  10,  2, 17, 3, 'pending'),
    ('daria@demo.twilight.test',  21,  2, 20, 2, 'pending'),
    ('maria@demo.twilight.test',   5,  3, 18, 2, 'cancelled'),
    ('igor@demo.twilight.test',    8,  4, 18, 2, 'cancelled')
) AS b(email, num, day_shift, start_hour, hours, status)
JOIN users u     ON u.email = b.email
JOIN computers c ON c.computer_number = b.num;

-- Сессии по завершённым броням (почасовой тариф категории компьютера)
INSERT INTO sessions (user_id, computer_id, tariff_id, booking_id, start_time, end_time, total_amount)
SELECT b.user_id, b.computer_id, t.tariff_id, b.booking_id, b.start_time, b.end_time,
       t.price_per_hour * CAST(EXTRACT(EPOCH FROM (b.end_time - b.start_time)) / 3600 AS INTEGER)
FROM bookings b
JOIN computers c ON c.computer_id = b.computer_id
JOIN tariffs t   ON t.category_code = c.category_code AND t.kind = 'hour'
WHERE b.status = 'completed';

-- Завершённые сессии без брони (в том числе ночные)
INSERT INTO sessions (user_id, computer_id, tariff_id, booking_id, start_time, end_time, total_amount)
SELECT u.user_id, c.computer_id, t.tariff_id, CAST(NULL AS INTEGER),
       date_trunc('day', now()) - s.days_ago * INTERVAL '1 day' + s.start_hour * INTERVAL '1 hour',
       date_trunc('day', now()) - s.days_ago * INTERVAL '1 day' + (s.start_hour + s.hours) * INTERVAL '1 hour',
       t.price_per_hour * s.hours
FROM (VALUES
    ('maria@demo.twilight.test',   2, 3, 23, 5, 'night'),
    ('igor@demo.twilight.test',    4, 1, 10, 2, 'hour'),
    ('daria@demo.twilight.test',  14, 2, 15, 3, 'hour'),
    ('alexey@demo.twilight.test',  9, 4, 21, 2, 'hour'),
    ('maria@demo.twilight.test',  18, 5, 19, 4, 'hour'),
    ('igor@demo.twilight.test',   23, 6, 23, 6, 'night'),
    ('daria@demo.twilight.test',  11, 7, 13, 1, 'hour'),
    ('alexey@demo.twilight.test', 16, 8, 20, 3, 'hour')
) AS s(email, num, days_ago, start_hour, hours, kind)
JOIN users u     ON u.email = s.email
JOIN computers c ON c.computer_number = s.num
JOIN tariffs t   ON t.category_code = c.category_code AND t.kind = s.kind;

-- Три активные сессии (end_time = NULL); их компьютеры выше уже помечены «занят»
INSERT INTO sessions (user_id, computer_id, tariff_id, start_time)
SELECT u.user_id, c.computer_id, t.tariff_id, now() - a.minutes * INTERVAL '1 minute'
FROM (VALUES ('alexey@demo.twilight.test',  3, 50),
             ('igor@demo.twilight.test',   15, 95),
             ('daria@demo.twilight.test',  22, 20)) AS a(email, num, minutes)
JOIN users u     ON u.email = a.email
JOIN computers c ON c.computer_number = a.num
JOIN tariffs t   ON t.category_code = c.category_code AND t.kind = 'hour';

-- Платежи по завершённым сессиям. Последняя завершённая сессия остаётся
-- неоплаченной — её можно оплатить из админ-панели.
INSERT INTO payments (session_id, amount, payment_method, status, paid_at, transaction_number)
SELECT s.session_id, s.total_amount,
       (ARRAY['cash', 'card', 'online'])[1 + s.session_id % 3],
       'paid', s.end_time, 'DEMO-' || lpad(s.session_id::text, 6, '0')
FROM sessions s
WHERE s.end_time IS NOT NULL
  AND s.session_id <> (SELECT MAX(session_id) FROM sessions WHERE end_time IS NOT NULL);

-- Для разнообразия статусов: один возврат и одна неудачная оплата
UPDATE payments SET status = 'refunded'
WHERE payment_id = (SELECT MIN(payment_id) FROM payments);
UPDATE payments SET status = 'failed', paid_at = NULL, transaction_number = NULL
WHERE payment_id = (SELECT MIN(payment_id) FROM payments WHERE status = 'paid');
