-- =====================================================================
-- schema.sql — база данных компьютерного клуба TWILIGHT (PostgreSQL 18)
-- Запуск:  psql -U postgres -d twilight -f schema.sql
-- Скрипт можно запускать повторно: сначала он удаляет старые таблицы.
-- Соглашение об именах ограничений: pk_ первичный ключ, uq_ уникальность,
-- ck_ проверка, fk_ внешний ключ, idx_/uq_..._ индекс.
-- =====================================================================

DROP TABLE IF EXISTS payments, sessions, bookings, user_favorite_games,
                     computer_games, games, tariffs, computers,
                     categories, users CASCADE;

-- ---------- Справочник категорий мест ----------
CREATE TABLE categories (
    category_code VARCHAR(10)  NOT NULL,           -- 'std', 'prem', 'vip'
    category_name VARCHAR(50)  NOT NULL,           -- 'Standard', ...
    sort_order    SMALLINT     NOT NULL DEFAULT 0, -- порядок вывода на сайте
    CONSTRAINT pk_categories      PRIMARY KEY (category_code),
    CONSTRAINT uq_categories_name UNIQUE (category_name)
);

-- ---------- Пользователи (клиенты и администраторы) ----------
CREATE TABLE users (
    user_id       SERIAL,
    full_name     VARCHAR(150) NOT NULL,
    email         VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,            -- только хэш, не пароль
    phone         VARCHAR(20)  NOT NULL,
    role          VARCHAR(10)  NOT NULL DEFAULT 'client',
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT pk_users       PRIMARY KEY (user_id),
    CONSTRAINT uq_users_email UNIQUE (email),
    CONSTRAINT ck_users_role  CHECK (role IN ('admin', 'client')),
    CONSTRAINT ck_users_email CHECK (position('@' IN email) > 1)
);

-- ---------- Компьютеры ----------
CREATE TABLE computers (
    computer_id     SERIAL,
    computer_number INTEGER      NOT NULL,
    computer_name   VARCHAR(100) NOT NULL,
    specifications  VARCHAR(255),
    status          VARCHAR(20)  NOT NULL DEFAULT 'available',
    category_code   VARCHAR(10)  NOT NULL,
    CONSTRAINT pk_computers        PRIMARY KEY (computer_id),
    CONSTRAINT uq_computers_number UNIQUE (computer_number),
    CONSTRAINT ck_computers_number CHECK (computer_number > 0),
    CONSTRAINT ck_computers_status CHECK (status IN ('available', 'occupied', 'maintenance')),
    CONSTRAINT fk_computers_category FOREIGN KEY (category_code)
        REFERENCES categories (category_code) ON UPDATE CASCADE ON DELETE RESTRICT
);

-- ---------- Тарифы ----------
CREATE TABLE tariffs (
    tariff_id      SERIAL,
    tariff_name    VARCHAR(100)  NOT NULL,
    price_per_hour NUMERIC(10,2) NOT NULL,
    description    VARCHAR(255),
    is_active      BOOLEAN       NOT NULL DEFAULT TRUE,
    category_code  VARCHAR(10)   NOT NULL,
    kind           VARCHAR(10)   NOT NULL DEFAULT 'hour',    -- 'hour' или 'night'
    CONSTRAINT pk_tariffs        PRIMARY KEY (tariff_id),
    CONSTRAINT uq_tariffs_name   UNIQUE (tariff_name),
    CONSTRAINT uq_tariffs_cat_kind UNIQUE (category_code, kind),
    CONSTRAINT ck_tariffs_price  CHECK (price_per_hour >= 0),
    CONSTRAINT ck_tariffs_kind   CHECK (kind IN ('hour', 'night')),
    CONSTRAINT fk_tariffs_category FOREIGN KEY (category_code)
        REFERENCES categories (category_code) ON UPDATE CASCADE ON DELETE RESTRICT
);

-- ---------- Игры ----------
CREATE TABLE games (
    game_id     SERIAL,
    game_code   VARCHAR(20)  NOT NULL,              -- короткий код для оформления карточки
    game_title  VARCHAR(100) NOT NULL,
    genre       VARCHAR(60)  NOT NULL,
    description VARCHAR(255),
    CONSTRAINT pk_games       PRIMARY KEY (game_id),
    CONSTRAINT uq_games_code  UNIQUE (game_code),
    CONSTRAINT uq_games_title UNIQUE (game_title)
);

-- ---------- M:N «какие игры установлены на каких компьютерах» ----------
-- Составной первичный ключ: одна игра на одном компьютере встречается один раз.
CREATE TABLE computer_games (
    computer_id  INTEGER NOT NULL,
    game_id      INTEGER NOT NULL,
    installed_on DATE    NOT NULL DEFAULT CURRENT_DATE,
    CONSTRAINT pk_computer_games PRIMARY KEY (computer_id, game_id),
    CONSTRAINT fk_cg_computer FOREIGN KEY (computer_id)
        REFERENCES computers (computer_id) ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_cg_game FOREIGN KEY (game_id)
        REFERENCES games (game_id) ON UPDATE CASCADE ON DELETE CASCADE
);

-- ---------- M:N «избранные игры клиента» ----------
CREATE TABLE user_favorite_games (
    user_id  INTEGER     NOT NULL,
    game_id  INTEGER     NOT NULL,
    added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_user_favorite_games PRIMARY KEY (user_id, game_id),
    CONSTRAINT fk_ufg_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT fk_ufg_game FOREIGN KEY (game_id)
        REFERENCES games (game_id) ON UPDATE CASCADE ON DELETE CASCADE
);

-- ---------- Бронирования ----------
CREATE TABLE bookings (
    booking_id  SERIAL,
    user_id     INTEGER     NOT NULL,
    computer_id INTEGER     NOT NULL,
    start_time  TIMESTAMPTZ NOT NULL,
    end_time    TIMESTAMPTZ NOT NULL,
    status      VARCHAR(20) NOT NULL DEFAULT 'pending',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT pk_bookings        PRIMARY KEY (booking_id),
    CONSTRAINT ck_bookings_period CHECK (end_time > start_time),
    CONSTRAINT ck_bookings_status CHECK (status IN ('pending', 'confirmed', 'cancelled', 'completed')),
    CONSTRAINT fk_bookings_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_bookings_computer FOREIGN KEY (computer_id)
        REFERENCES computers (computer_id) ON UPDATE CASCADE ON DELETE RESTRICT
);
CREATE INDEX idx_bookings_computer_time ON bookings (computer_id, start_time);
CREATE INDEX idx_bookings_user          ON bookings (user_id);
CREATE INDEX idx_bookings_status        ON bookings (status);

-- ---------- Игровые сессии ----------
CREATE TABLE sessions (
    session_id   SERIAL,
    user_id      INTEGER       NOT NULL,
    computer_id  INTEGER       NOT NULL,
    tariff_id    INTEGER       NOT NULL,
    booking_id   INTEGER,                              -- сессия может быть без брони
    start_time   TIMESTAMPTZ   NOT NULL,
    end_time     TIMESTAMPTZ,                          -- NULL = сессия ещё идёт
    total_amount NUMERIC(10,2) NOT NULL DEFAULT 0,
    CONSTRAINT pk_sessions         PRIMARY KEY (session_id),
    CONSTRAINT uq_sessions_booking UNIQUE (booking_id),   -- по одной брони одна сессия
    CONSTRAINT ck_sessions_period  CHECK (end_time IS NULL OR end_time >= start_time),
    CONSTRAINT ck_sessions_total   CHECK (total_amount >= 0),
    CONSTRAINT fk_sessions_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_sessions_computer FOREIGN KEY (computer_id)
        REFERENCES computers (computer_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_sessions_tariff FOREIGN KEY (tariff_id)
        REFERENCES tariffs (tariff_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_sessions_booking FOREIGN KEY (booking_id)
        REFERENCES bookings (booking_id) ON UPDATE CASCADE ON DELETE SET NULL
);
CREATE INDEX idx_sessions_user     ON sessions (user_id);
CREATE INDEX idx_sessions_computer ON sessions (computer_id, start_time);
-- Не больше одной НЕзавершённой сессии на компьютер.
CREATE UNIQUE INDEX uq_sessions_one_active_per_computer
    ON sessions (computer_id) WHERE end_time IS NULL;

-- ---------- Платежи ----------
CREATE TABLE payments (
    payment_id         SERIAL,
    session_id         INTEGER       NOT NULL,
    amount             NUMERIC(10,2) NOT NULL,
    payment_method     VARCHAR(10)   NOT NULL,
    status             VARCHAR(10)   NOT NULL DEFAULT 'pending',
    paid_at            TIMESTAMPTZ,
    transaction_number VARCHAR(100),
    CONSTRAINT pk_payments        PRIMARY KEY (payment_id),
    CONSTRAINT uq_payments_txn    UNIQUE (transaction_number),
    CONSTRAINT ck_payments_amount CHECK (amount > 0),
    CONSTRAINT ck_payments_method CHECK (payment_method IN ('cash', 'card', 'online')),
    CONSTRAINT ck_payments_status CHECK (status IN ('pending', 'paid', 'refunded', 'failed')),
    CONSTRAINT ck_payments_paid_at CHECK (status <> 'paid' OR paid_at IS NOT NULL),
    CONSTRAINT fk_payments_session FOREIGN KEY (session_id)
        REFERENCES sessions (session_id) ON UPDATE CASCADE ON DELETE RESTRICT
);
CREATE INDEX idx_payments_session ON payments (session_id);
-- У сессии не больше одного «живого» платежа (ожидает или оплачен):
-- защита от двойного нажатия кнопки «Принять оплату».
CREATE UNIQUE INDEX uq_payments_one_live_per_session
    ON payments (session_id) WHERE status IN ('pending', 'paid');
