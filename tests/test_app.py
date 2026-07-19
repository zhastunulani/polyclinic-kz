import re
import sys
import unittest
from datetime import datetime
from pathlib import Path

import pyodbc

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app import create_app  # noqa: E402
from db import connection_string  # noqa: E402


class PolyclinicAppTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"})

    def setUp(self):
        self.client = self.app.test_client()

    def csrf_from(self, response):
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match, "CSRF токені беттен табылмады")
        return match.group(1).decode()

    def login(self, username, password):
        login_page = self.client.get("/login")
        return self.client.post(
            "/login",
            data={"username": username, "password": password, "csrf_token": self.csrf_from(login_page)},
            follow_redirects=True,
        )

    def test_login_page(self):
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Жүйеге кіру".encode("utf-8"), response.data)

    def test_head_doctor_can_open_admin_pages(self):
        response = self.login("basdariger", "Admin123!")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Басқару панелі".encode("utf-8"), response.data)
        for path in ("/admin/employees", "/admin/patients", "/admin/departments", "/admin/wards", "/admin/appointments", "/admin/reports", "/admin/sql-lab"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_head_doctor_can_execute_predefined_sql_query(self):
        response = self.login("basdariger", "Admin123!")
        csrf = self.csrf_from(response)
        result = self.client.post(
            "/admin/sql-lab",
            data={"csrf_token": csrf, "query": "all_doctors"},
        )
        self.assertEqual(result.status_code, 200)
        self.assertIn(b"doctor_name", result.data)

    def test_doctor_is_restricted_to_doctor_area(self):
        self.login("dariger", "Doctor123!")
        response = self.client.get("/doctor/appointments")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Менің қабылдауларым".encode("utf-8"), response.data)
        self.assertEqual(self.client.get("/admin/employees").status_code, 403)

    def test_patient_can_open_schedule_but_not_doctor_area(self):
        self.login("pacient", "Patient123!")
        self.assertEqual(self.client.get("/patient/appointments").status_code, 200)
        self.assertEqual(self.client.get("/patient/doctors?date=2030-01-15").status_code, 200)
        self.assertEqual(self.client.get("/doctor/appointments").status_code, 403)

    def test_doctor_confirm_and_reschedule_workflow(self):
        connection = pyodbc.connect(connection_string(), autocommit=False)
        appointment_id = None
        try:
            cursor = connection.cursor()
            cursor.execute(
                "DELETE FROM dbo.appointment_history WHERE appointment_id IN (SELECT appointment_id FROM dbo.appointments WHERE reason=N'AUTOTEST-WORKFLOW')"
            )
            cursor.execute("DELETE FROM dbo.appointments WHERE reason=N'AUTOTEST-WORKFLOW'")
            appointment_id = cursor.execute(
                """
                INSERT dbo.appointments
                  (patient_id, doctor_id, appointment_date, reason, status)
                OUTPUT INSERTED.appointment_id
                VALUES (1, 2, ?, N'AUTOTEST-WORKFLOW', N'scheduled')
                """,
                datetime(2030, 1, 15, 9, 0),
            ).fetchone()[0]
            connection.commit()

            login_response = self.login("dariger", "Doctor123!")
            csrf = self.csrf_from(login_response)
            confirm = self.client.post(
                f"/doctor/appointments/{appointment_id}/action",
                data={"csrf_token": csrf, "action": "confirm"},
                follow_redirects=True,
            )
            self.assertEqual(confirm.status_code, 200)

            reschedule = self.client.post(
                f"/doctor/appointments/{appointment_id}/action",
                data={"csrf_token": csrf, "action": "reschedule", "new_date": "2030-01-15T10:00"},
                follow_redirects=True,
            )
            self.assertEqual(reschedule.status_code, 200)

            row = cursor.execute(
                "SELECT status, appointment_date FROM dbo.appointments WHERE appointment_id=?",
                appointment_id,
            ).fetchone()
            self.assertEqual(row.status, "scheduled")
            self.assertEqual(row.appointment_date, datetime(2030, 1, 15, 10, 0))
            history_count = cursor.execute(
                "SELECT COUNT(*) FROM dbo.appointment_history WHERE appointment_id=?",
                appointment_id,
            ).fetchone()[0]
            self.assertEqual(history_count, 2)
        finally:
            if appointment_id is not None:
                cursor = connection.cursor()
                cursor.execute("DELETE FROM dbo.appointment_history WHERE appointment_id=?", appointment_id)
                cursor.execute("DELETE FROM dbo.appointments WHERE appointment_id=?", appointment_id)
                connection.commit()
            connection.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
