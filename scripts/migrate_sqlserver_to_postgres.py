import os
from pathlib import Path

import psycopg
import pyodbc


TABLES = (
    "specialties",
    "patients",
    "departments",
    "doctors",
    "diagnoses",
    "appointments",
    "employees",
    "wards",
    "users",
    "appointment_history",
)
BIT_COLUMNS = {"active", "verified"}


def sql_server_connection():
    server = os.getenv("DB_SERVER", r".\SQLEXPRESS")
    database = os.getenv("DB_NAME", "polyclinic_db")
    driver = os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")
    return pyodbc.connect(
        f"DRIVER={{{driver}}};SERVER={server};DATABASE={database};"
        "Trusted_Connection=yes;TrustServerCertificate=yes;"
    )


def main():
    target_url = os.environ.get("DATABASE_URL")
    if not target_url:
        raise SystemExit("DATABASE_URL is required")

    schema_path = Path(__file__).resolve().parents[1] / "sql" / "02_postgres_schema.sql"
    source = sql_server_connection()
    target = psycopg.connect(target_url)
    try:
        with target.cursor() as cursor:
            cursor.execute(schema_path.read_text(encoding="utf-8"))
            cursor.execute("SET CONSTRAINTS ALL DEFERRED")
            cursor.execute(
                "TRUNCATE appointment_history, users, wards, employees, appointments, "
                "diagnoses, doctors, departments, patients, specialties RESTART IDENTITY CASCADE"
            )

            source_cursor = source.cursor()
            for table in TABLES:
                source_cursor.execute(f"SELECT * FROM dbo.{table}")
                columns = [column[0] for column in source_cursor.description]
                rows = []
                for source_row in source_cursor.fetchall():
                    row = list(source_row)
                    for index, column in enumerate(columns):
                        if column in BIT_COLUMNS and row[index] is not None:
                            row[index] = int(row[index])
                    rows.append(tuple(row))
                if rows:
                    placeholders = ", ".join(["%s"] * len(columns))
                    cursor.executemany(
                        f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})",
                        rows,
                    )
                print(f"{table}: {len(rows)} rows")

            for table in TABLES:
                id_column = "history_id" if table == "appointment_history" else table.rstrip("s") + "_id"
                if table == "specialties":
                    id_column = "specialty_id"
                elif table == "diagnoses":
                    id_column = "diagnosis_id"
                cursor.execute(
                    "SELECT setval(pg_get_serial_sequence(%s, %s), "
                    f"COALESCE((SELECT MAX({id_column}) FROM {table}), 1), true)",
                    (table, id_column),
                )
        target.commit()
    except Exception:
        target.rollback()
        raise
    finally:
        source.close()
        target.close()


if __name__ == "__main__":
    main()
