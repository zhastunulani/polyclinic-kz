import os
import re
from contextlib import contextmanager

from flask import current_app, g

try:
    import pyodbc
except ImportError:  # Linux deployment uses PostgreSQL only.
    pyodbc = None

try:
    import psycopg
except ImportError:  # Local SQL Server development does not require psycopg.
    psycopg = None


def is_postgres():
    return bool(os.getenv("DATABASE_URL"))


def connection_string():
    server = os.getenv("DB_SERVER", r".\SQLEXPRESS")
    database = os.getenv("DB_NAME", "polyclinic_db")
    driver = os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")
    return (
        f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};"
        "Trusted_Connection=yes;TrustServerCertificate=yes;"
    )


def _postgres_sql(sql):
    sql = re.sub(r"\bdbo\.", "", sql, flags=re.IGNORECASE)
    sql = re.sub(r"\bN'", "'", sql)
    sql = re.sub(r"\bSYSDATETIME\(\)|\bGETDATE\(\)", "CURRENT_TIMESTAMP", sql, flags=re.IGNORECASE)
    sql = re.sub(
        r"DATEADD\s*\(\s*DAY\s*,\s*-30\s*,\s*CURRENT_TIMESTAMP\s*\)",
        "(CURRENT_TIMESTAMP - INTERVAL '30 days')",
        sql,
        flags=re.IGNORECASE,
    )
    sql = re.sub(
        r"IIF\s*\(\s*(\w+)\s*=\s*1\s*,\s*0\s*,\s*1\s*\)",
        r"CASE WHEN \1=1 THEN 0 ELSE 1 END",
        sql,
        flags=re.IGNORECASE,
    )
    sql = re.sub(r"\bINSERT\s+(?!INTO\b)", "INSERT INTO ", sql, flags=re.IGNORECASE)

    top_match = re.search(r"\bSELECT\s+TOP\s*\(\s*(\d+)\s*\)", sql, flags=re.IGNORECASE)
    if top_match:
        limit = top_match.group(1)
        sql = sql[: top_match.start()] + "SELECT" + sql[top_match.end() :]
        sql = f"{sql.rstrip().rstrip(';')} LIMIT {limit}"

    output_match = re.search(r"\bOUTPUT\s+INSERTED\.(\w+)", sql, flags=re.IGNORECASE)
    if output_match:
        column = output_match.group(1)
        sql = sql[: output_match.start()] + sql[output_match.end() :]
        sql = f"{sql.rstrip().rstrip(';')} RETURNING {column}"
    return sql.replace("?", "%s")


class CursorAdapter:
    def __init__(self, cursor, postgres=False):
        self._cursor = cursor
        self._postgres = postgres

    def execute(self, sql, *params):
        if len(params) == 1 and isinstance(params[0], (tuple, list)):
            params = tuple(params[0])
        if self._postgres:
            sql = _postgres_sql(sql)
        self._cursor.execute(sql, params)
        return self

    def fetchone(self):
        return self._cursor.fetchone()

    def fetchall(self):
        return self._cursor.fetchall()

    @property
    def description(self):
        return self._cursor.description

    @property
    def rowcount(self):
        return self._cursor.rowcount


def get_db():
    if "db" not in g:
        if is_postgres():
            if psycopg is None:
                raise RuntimeError("psycopg is required when DATABASE_URL is configured")
            g.db = psycopg.connect(os.environ["DATABASE_URL"])
        else:
            if pyodbc is None:
                raise RuntimeError("pyodbc is required for local SQL Server")
            g.db = pyodbc.connect(
                current_app.config.get("DATABASE_CONNECTION", connection_string()),
                autocommit=False,
            )
    return g.db


def cursor():
    return CursorAdapter(get_db().cursor(), postgres=is_postgres())


def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def rows_as_dicts(cursor_object):
    columns = [column[0] for column in cursor_object.description]
    return [dict(zip(columns, row)) for row in cursor_object.fetchall()]


def fetch_all(sql, params=()):
    cursor_object = cursor()
    cursor_object.execute(sql, params)
    return rows_as_dicts(cursor_object)


def fetch_one(sql, params=()):
    cursor_object = cursor()
    cursor_object.execute(sql, params)
    row = cursor_object.fetchone()
    if row is None:
        return None
    columns = [column[0] for column in cursor_object.description]
    return dict(zip(columns, row))


@contextmanager
def transaction():
    connection = get_db()
    try:
        yield CursorAdapter(connection.cursor(), postgres=is_postgres())
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def integrity_errors():
    errors = []
    if pyodbc is not None:
        errors.extend((pyodbc.IntegrityError, pyodbc.DataError))
    if psycopg is not None:
        errors.extend((psycopg.IntegrityError, psycopg.DataError))
    return tuple(errors)


def init_app(app):
    app.teardown_appcontext(close_db)
