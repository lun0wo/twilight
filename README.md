# TWILIGHT — база данных и сайт компьютерного клуба
PostgreSQL + Django (без ORM: все запросы написаны вручную в `queries.sql`).

Подробная инструкция по запуску приложения

Просим не ругаться на наши кривые руки, если что-то слетело из стилей :) Мы очень старались, чтобы выглядело красиво, но мы, к сожалению, ещё пока не супер-программисты (

## Что где лежит

'schema.sql' - DDL: создание всех таблиц, ограничений и индексов (можно запускать повторно)
'seed.sql' - тестовые данные (запускать после 'schema.sql') 
'queries.sql' - 70 собственных SQL-запросов приложения, каждый с описанием сценария
'integrity_checks.sql' - демонстрация отказов СУБД (дубликаты, FK, CHECK, RESTRICT, CASCADE)
'tests/test_constraints.py' - то же самое автоматической проверкой
'club/', 'config/', 'templates/', 'static/' - веб-приложение

## Запуск с нуля через командную строку Windows и pgAdmin

**1. Создать пользователя и базу** (в pgAdmin: Query Tool либо через psql):

CREATE USER twilight_user WITH PASSWORD 'ваш-пароль';
CREATE DATABASE twilight OWNER twilight_user;


**2. Создать таблицы и наполнить их:**

set PGCLIENTENCODING=UTF8
psql -U twilight_user -d twilight -f schema.sql
psql -U twilight_user -d twilight -f seed.sql

**3. Окружение и зависимости:**

python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
notepad .env

**4. Запуск:**

python manage.py runserver

Сайт: http://127.0.0.1:8000/

Демо-вход (пароль у всех `Twilight#2026`):
- администратор `admin@demo.twilight.test` 
- клиенты `alexey@…`, `maria@…`, `igor@…`, `daria@…` (`@demo.twilight.test`) 

## Проверка защиты целостности и попытка "поломки" БД

psql -U twilight_user -d twilight -f integrity_checks.sql
python tests/test_constraints.py

Скрипт `integrity_checks.sql` выполняется в транзакции и в конце откатывается, база не меняется.

Сброс данных: снова `schema.sql` и `seed.sql`.
