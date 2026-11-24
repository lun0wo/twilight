"""Работа с PostgreSQL напрямую через psycopg2.

Все SQL-запросы лежат в файле queries.sql и вызываются по имени:
    rows = db.rows("bookings_by_user", user_id=5)
"""
import re
from contextlib import contextmanager

import psycopg2
import psycopg2.extras
from django.conf import settings

# :name  и  :'name'  ->  %(name)s   (не трогаем приведения типов вида ::int)
_PARAM = re.compile(r"(?<!:):(?:'([A-Za-z_][A-Za-z0-9_]*)'|([A-Za-z_][A-Za-z0-9_]*))")
_BLOCK = re.compile(r"^-- name: (\w+)[ \t]*$(.*?)(?=^-- name: |\Z)", re.S | re.M)


def parse_queries(text):
    """Разбирает queries.sql на словарь {имя: SQL с параметрами %(x)s}."""
    queries = {}
    for m in _BLOCK.finditer(text):
        name, body = m.group(1), m.group(2)
        lines = [ln for ln in body.splitlines()
                 if not ln.lstrip().startswith("--") and not ln.lstrip().startswith("\\")]
        sql = "\n".join(lines).strip().rstrip(";").strip()
        sql = sql.replace("%", "%%")  # знак % в самом SQL не должен считаться параметром
        queries[name] = _PARAM.sub(lambda mm: "%(" + (mm.group(1) or mm.group(2)) + ")s", sql)
    return queries


_QUERIES = None


def Q(name):
    global _QUERIES
    if _QUERIES is None:
        path = settings.BASE_DIR / "queries.sql"
        _QUERIES = parse_queries(path.read_text(encoding="utf-8"))
    return _QUERIES[name]


def connect():
    return psycopg2.connect(
        **settings.DB,
        client_encoding="UTF8",
        options="-c timezone=Europe/Moscow",
        cursor_factory=psycopg2.extras.RealDictCursor,
    )


class Tx:
    """Обёртка над курсором внутри одной транзакции."""

    def __init__(self, cur):
        self.cur = cur

    def rows(self, name, **params):
        self.cur.execute(Q(name), params)
        return self.cur.fetchall()

    def one(self, name, **params):
        self.cur.execute(Q(name), params)
        return self.cur.fetchone()

    def run(self, name, **params):
        self.cur.execute(Q(name), params)
        return self.cur.rowcount


@contextmanager
def transaction():
    """Все запросы внутри with выполняются атомарно: при исключении — откат."""
    conn = connect()
    try:
        with conn.cursor() as cur:
            yield Tx(cur)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def rows(name, **params):
    with transaction() as tx:
        return tx.rows(name, **params)


def one(name, **params):
    with transaction() as tx:
        return tx.one(name, **params)


def run(name, **params):
    with transaction() as tx:
        return tx.run(name, **params)


class SqlSequence:
    """Результат запроса как «последовательность» для django Paginator:
    число строк считается отдельным COUNT, страница — через LIMIT/OFFSET."""

    def __init__(self, name, **params):
        self.sql = Q(name)
        self.params = params
        self._count = None

    def count(self):
        if self._count is None:
            with transaction() as tx:
                tx.cur.execute(f"SELECT count(*) AS n FROM ({self.sql}) AS q", self.params)
                self._count = tx.cur.fetchone()["n"]
        return self._count

    def __len__(self):
        return self.count()

    def __getitem__(self, key):
        if not isinstance(key, slice):
            raise TypeError("поддерживаются только срезы")
        start = key.start or 0
        stop = key.stop if key.stop is not None else self.count()
        with transaction() as tx:
            tx.cur.execute(f"{self.sql} LIMIT %(_limit)s OFFSET %(_offset)s",
                           {**self.params, "_limit": max(0, stop - start), "_offset": start})
            return tx.cur.fetchall()
