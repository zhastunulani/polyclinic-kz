import os
from time import perf_counter
from datetime import date, datetime, time, timedelta

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

import db
from auth import ROLE_LABELS, csrf_token, roles_required, validate_csrf


STATUS_LABELS = {
    "scheduled": "Жоспарланған",
    "confirmed": "Расталған",
    "completed": "Аяқталған",
    "cancelled": "Болдырылмаған",
    "no_show": "Келмеді",
}
SLOT_HOURS = (9, 10, 11, 12, 14, 15, 16)

SQL_LAB_QUERIES = (
    {
        "id": "all_doctors",
        "title": "Барлық дәрігерлер тізімі",
        "category": "Дәрігерлер",
        "description": "Дәрігердің мамандығын, бөлімін, кабинетін және белсенділік күйін көрсетеді.",
        "sql": """
SELECT d.doctor_id, d.full_name AS doctor_name,
       s.specialty_name, dp.department_name,
       d.room_number, d.phone, d.active
FROM dbo.doctors d
JOIN dbo.specialties s ON s.specialty_id = d.specialty_id
LEFT JOIN dbo.departments dp ON dp.department_id = d.department_id
ORDER BY d.full_name;
""",
    },
    {
        "id": "free_doctors",
        "title": "Алдағы уақытта бос дәрігерлер",
        "category": "Дәрігерлер",
        "description": "Қазіргі уақыттан кейін жоспарланған немесе расталған қабылдауы жоқ белсенді дәрігерлер.",
        "sql": """
SELECT d.doctor_id, d.full_name AS doctor_name,
       s.specialty_name, d.room_number
FROM dbo.doctors d
JOIN dbo.specialties s ON s.specialty_id = d.specialty_id
WHERE d.active = 1
  AND NOT EXISTS (
    SELECT 1
    FROM dbo.appointments a
    WHERE a.doctor_id = d.doctor_id
      AND a.appointment_date >= GETDATE()
      AND a.status IN (N'scheduled', N'confirmed')
  )
ORDER BY d.full_name;
""",
    },
    {
        "id": "occupied_doctors",
        "title": "Алдағы уақытта бос емес дәрігерлер",
        "category": "Дәрігерлер",
        "description": "Қазіргі уақыттан кейін кемінде бір белсенді қабылдауы бар дәрігерлер және қабылдау саны.",
        "sql": """
SELECT d.doctor_id, d.full_name AS doctor_name,
       s.specialty_name, COUNT(a.appointment_id) AS upcoming_appointments
FROM dbo.doctors d
JOIN dbo.specialties s ON s.specialty_id = d.specialty_id
JOIN dbo.appointments a ON a.doctor_id = d.doctor_id
WHERE a.appointment_date >= GETDATE()
  AND a.status IN (N'scheduled', N'confirmed')
GROUP BY d.doctor_id, d.full_name, s.specialty_name
ORDER BY upcoming_appointments DESC, d.full_name;
""",
    },
    {
        "id": "doctors_with_bookings",
        "title": "Жазбасы бар дәрігерлер",
        "category": "Қабылдаулар",
        "description": "Алдағы белсенді жазбалардың саны мен ең жақын қабылдау уақытын көрсетеді.",
        "sql": """
SELECT d.doctor_id, d.full_name AS doctor_name,
       s.specialty_name, COUNT(a.appointment_id) AS booking_count,
       MIN(a.appointment_date) AS nearest_appointment
FROM dbo.doctors d
JOIN dbo.specialties s ON s.specialty_id = d.specialty_id
JOIN dbo.appointments a ON a.doctor_id = d.doctor_id
WHERE a.appointment_date >= GETDATE()
  AND a.status IN (N'scheduled', N'confirmed')
GROUP BY d.doctor_id, d.full_name, s.specialty_name
ORDER BY booking_count DESC, nearest_appointment;
""",
    },
    {
        "id": "incoming_patients",
        "title": "Алдағы уақытта келетін пациенттер",
        "category": "Пациенттер",
        "description": "Қазіргі уақыттан кейінгі жоспарланған және расталған қабылдаулардың толық тізімі.",
        "sql": """
SELECT a.appointment_id, a.appointment_date,
       p.full_name AS patient_name, p.phone,
       d.full_name AS doctor_name, a.reason, a.status
FROM dbo.appointments a
JOIN dbo.patients p ON p.patient_id = a.patient_id
JOIN dbo.doctors d ON d.doctor_id = a.doctor_id
WHERE a.appointment_date >= GETDATE()
  AND a.status IN (N'scheduled', N'confirmed')
ORDER BY a.appointment_date;
""",
    },
    {
        "id": "cancelled_patients",
        "title": "Қабылдаудан бас тартқан пациенттер",
        "category": "Пациенттер",
        "description": "Күйі cancelled болған қабылдауларды пациент және дәрігер деректерімен шығарады.",
        "sql": """
SELECT a.appointment_id, a.appointment_date,
       p.full_name AS patient_name, p.phone,
       d.full_name AS doctor_name, a.reason
FROM dbo.appointments a
JOIN dbo.patients p ON p.patient_id = a.patient_id
JOIN dbo.doctors d ON d.doctor_id = a.doctor_id
WHERE a.status = N'cancelled'
ORDER BY a.appointment_date DESC;
""",
    },
    {
        "id": "no_show_patients",
        "title": "Қабылдауға келмеген пациенттер",
        "category": "Пациенттер",
        "description": "No-show күйі қойылған пациенттерді анықтайды.",
        "sql": """
SELECT a.appointment_id, a.appointment_date,
       p.full_name AS patient_name, p.phone,
       d.full_name AS doctor_name
FROM dbo.appointments a
JOIN dbo.patients p ON p.patient_id = a.patient_id
JOIN dbo.doctors d ON d.doctor_id = a.doctor_id
WHERE a.status = N'no_show'
ORDER BY a.appointment_date DESC;
""",
    },
    {
        "id": "patients_without_visits",
        "title": "Қабылдауы жоқ пациенттер",
        "category": "Пациенттер",
        "description": "Жүйеде тіркелген, бірақ ешбір қабылдауға жазылмаған пациенттер.",
        "sql": """
SELECT p.patient_id, p.full_name AS patient_name,
       p.birth_date, p.phone, p.city
FROM dbo.patients p
WHERE NOT EXISTS (
  SELECT 1 FROM dbo.appointments a
  WHERE a.patient_id = p.patient_id
)
ORDER BY p.full_name;
""",
    },
    {
        "id": "busiest_doctors",
        "title": "Ең көп қабылдауы бар 5 дәрігер",
        "category": "Агрегация",
        "description": "COUNT және GROUP BY арқылы дәрігерлер жүктемесін салыстырады.",
        "sql": """
SELECT TOP (5) d.doctor_id, d.full_name AS doctor_name,
       s.specialty_name,
       COUNT(a.appointment_id) AS appointment_count,
       COUNT(DISTINCT a.patient_id) AS unique_patients
FROM dbo.doctors d
JOIN dbo.specialties s ON s.specialty_id = d.specialty_id
LEFT JOIN dbo.appointments a ON a.doctor_id = d.doctor_id
GROUP BY d.doctor_id, d.full_name, s.specialty_name
ORDER BY appointment_count DESC, d.full_name;
""",
    },
    {
        "id": "status_summary",
        "title": "Қабылдауларды күйі бойынша бөлу",
        "category": "Агрегация",
        "description": "Әр қабылдау күйінің санын есептеп, ең жиі кездесетінін жоғары шығарады.",
        "sql": """
SELECT status, COUNT(*) AS appointment_count
FROM dbo.appointments
GROUP BY status
ORDER BY appointment_count DESC;
""",
    },
    {
        "id": "department_workload",
        "title": "Бөлімдер бойынша жүктеме",
        "category": "Бөлімдер",
        "description": "Әр бөлімдегі дәрігерлер мен қабылдаулар санын салыстырады.",
        "sql": """
SELECT dp.department_name,
       COUNT(DISTINCT d.doctor_id) AS doctor_count,
       COUNT(a.appointment_id) AS appointment_count
FROM dbo.departments dp
LEFT JOIN dbo.doctors d ON d.department_id = dp.department_id
LEFT JOIN dbo.appointments a ON a.doctor_id = d.doctor_id
GROUP BY dp.department_id, dp.department_name
ORDER BY appointment_count DESC, dp.department_name;
""",
    },
    {
        "id": "popular_diagnoses",
        "title": "Ең жиі қойылған диагноздар",
        "category": "Диагноздар",
        "description": "Диагнозы толтырылған қабылдаулар бойынша жиілік есебін береді.",
        "sql": """
SELECT dg.diagnosis_code, dg.diagnosis_name,
       COUNT(a.appointment_id) AS diagnosis_count
FROM dbo.diagnoses dg
LEFT JOIN dbo.appointments a ON a.diagnosis_id = dg.diagnosis_id
GROUP BY dg.diagnosis_id, dg.diagnosis_code, dg.diagnosis_name
ORDER BY diagnosis_count DESC, dg.diagnosis_name;
""",
    },
)


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY", "polyclinic-local-development-key"),
        DATABASE_CONNECTION=db.connection_string(),
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.context_processor
    def inject_labels():
        return {
            "role_labels": ROLE_LABELS,
            "status_labels": STATUS_LABELS,
            "today": date.today(),
        }

    @app.get("/")
    def index():
        if session.get("user_id"):
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    @app.get("/health")
    def health():
        db.fetch_one("SELECT 1 AS ok")
        return {"status": "ok"}

    @app.route("/login", methods=("GET", "POST"))
    def login():
        if request.method == "POST":
            validate_csrf()
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = db.fetch_one(
                """
                SELECT u.user_id, u.username, u.password_hash, u.role_name,
                       u.doctor_id, u.patient_id, u.active,
                       COALESCE(d.full_name, p.full_name) AS full_name
                FROM dbo.users u
                LEFT JOIN dbo.doctors d ON d.doctor_id=u.doctor_id
                LEFT JOIN dbo.patients p ON p.patient_id=u.patient_id
                WHERE u.username=?
                """,
                (username,),
            )
            if not user or not user["active"] or not check_password_hash(user["password_hash"], password):
                flash("Логин немесе құпиясөз қате.", "error")
            else:
                session.clear()
                session.update(
                    user_id=user["user_id"],
                    username=user["username"],
                    role_name=user["role_name"],
                    doctor_id=user["doctor_id"],
                    patient_id=user["patient_id"],
                    full_name=user["full_name"],
                )
                with db.transaction() as cursor:
                    cursor.execute(
                        "UPDATE dbo.users SET last_login_at=SYSDATETIME() WHERE user_id=?",
                        user["user_id"],
                    )
                csrf_token()
                return redirect(url_for("dashboard"))
        return render_template("login.html")

    @app.post("/logout")
    def logout():
        validate_csrf()
        session.clear()
        return redirect(url_for("login"))

    @app.get("/dashboard")
    @roles_required("head_doctor", "doctor", "patient")
    def dashboard():
        role = session["role_name"]
        if role == "head_doctor":
            stats = db.fetch_one(
                """
                SELECT
                  (SELECT COUNT(*) FROM dbo.patients) AS patients_count,
                  (SELECT COUNT(*) FROM dbo.doctors WHERE active=1) AS doctors_count,
                  (SELECT COUNT(*) FROM dbo.employees WHERE active=1) AS employees_count,
                  (SELECT COUNT(*) FROM dbo.appointments
                   WHERE CAST(appointment_date AS DATE)=CAST(GETDATE() AS DATE)
                     AND status IN (N'scheduled', N'confirmed')) AS today_count
                """
            )
            upcoming = db.fetch_all(
                """
                SELECT TOP (8) a.appointment_id, a.appointment_date, a.status,
                       p.full_name AS patient_name, d.full_name AS doctor_name
                FROM dbo.appointments a
                JOIN dbo.patients p ON p.patient_id=a.patient_id
                JOIN dbo.doctors d ON d.doctor_id=a.doctor_id
                WHERE a.appointment_date>=GETDATE()
                  AND a.status IN (N'scheduled', N'confirmed')
                ORDER BY a.appointment_date
                """
            )
            return render_template("admin/dashboard.html", stats=stats, upcoming=upcoming)
        if role == "doctor":
            return redirect(url_for("doctor_appointments"))
        return redirect(url_for("patient_appointments"))

    @app.get("/doctor/appointments")
    @roles_required("doctor", "head_doctor")
    def doctor_appointments():
        selected_status = request.args.get("status", "active")
        selected_date = request.args.get("date", "")
        sql = """
            SELECT a.appointment_id, a.appointment_date, a.reason, a.status,
                   p.patient_id, p.full_name AS patient_name, p.phone,
                   p.birth_date, dg.diagnosis_name
            FROM dbo.appointments a
            JOIN dbo.patients p ON p.patient_id=a.patient_id
            LEFT JOIN dbo.diagnoses dg ON dg.diagnosis_id=a.diagnosis_id
            WHERE a.doctor_id=?
        """
        params = [session["doctor_id"]]
        if selected_status == "active":
            sql += " AND a.status IN (N'scheduled', N'confirmed')"
        elif selected_status in STATUS_LABELS:
            sql += " AND a.status=?"
            params.append(selected_status)
        if selected_date:
            sql += " AND CAST(a.appointment_date AS DATE)=?"
            params.append(selected_date)
        sql += " ORDER BY CASE WHEN a.appointment_date>=GETDATE() THEN 0 ELSE 1 END, a.appointment_date"
        appointments = db.fetch_all(sql, tuple(params))
        return render_template(
            "doctor/appointments.html",
            appointments=appointments,
            selected_status=selected_status,
            selected_date=selected_date,
        )

    @app.post("/doctor/appointments/<int:appointment_id>/action")
    @roles_required("doctor", "head_doctor")
    def doctor_appointment_action(appointment_id):
        validate_csrf()
        action = request.form.get("action", "")
        new_date = request.form.get("new_date", "")
        perform_appointment_action(
            appointment_id,
            action,
            new_date,
            required_doctor_id=session["doctor_id"],
        )
        return redirect(request.referrer or url_for("doctor_appointments"))

    @app.get("/patient/doctors")
    @roles_required("patient")
    def patient_doctors():
        specialty_id = request.args.get("specialty_id", type=int)
        selected_date_text = request.args.get("date", (date.today() + timedelta(days=1)).isoformat())
        try:
            selected_date = date.fromisoformat(selected_date_text)
        except ValueError:
            selected_date = date.today() + timedelta(days=1)
            selected_date_text = selected_date.isoformat()

        specialties = db.fetch_all(
            "SELECT specialty_id, specialty_name FROM dbo.specialties ORDER BY specialty_name"
        )
        doctor_sql = """
            SELECT d.doctor_id, d.full_name AS doctor_name, d.room_number,
                   s.specialty_id, s.specialty_name, dp.department_name
            FROM dbo.doctors d
            JOIN dbo.specialties s ON s.specialty_id=d.specialty_id
            LEFT JOIN dbo.departments dp ON dp.department_id=d.department_id
            WHERE d.active=1
        """
        params = []
        if specialty_id:
            doctor_sql += " AND s.specialty_id=?"
            params.append(specialty_id)
        doctor_sql += " ORDER BY s.specialty_name, d.full_name"
        doctors = db.fetch_all(doctor_sql, tuple(params))

        booked_rows = db.fetch_all(
            """
            SELECT doctor_id, appointment_date
            FROM dbo.appointments
            WHERE CAST(appointment_date AS DATE)=?
              AND status IN (N'scheduled', N'confirmed')
            """,
            (selected_date_text,),
        )
        booked = {(row["doctor_id"], row["appointment_date"].replace(second=0, microsecond=0)) for row in booked_rows}
        now = datetime.now()
        for doctor in doctors:
            doctor["slots"] = []
            for hour in SLOT_HOURS:
                slot = datetime.combine(selected_date, time(hour=hour))
                if slot > now and (doctor["doctor_id"], slot) not in booked:
                    doctor["slots"].append(slot)
        return render_template(
            "patient/doctors.html",
            doctors=doctors,
            specialties=specialties,
            specialty_id=specialty_id,
            selected_date=selected_date_text,
        )

    @app.get("/patient/appointments")
    @roles_required("patient")
    def patient_appointments():
        appointments = db.fetch_all(
            """
            SELECT a.appointment_id, a.appointment_date, a.reason, a.status,
                   d.full_name AS doctor_name, s.specialty_name, d.room_number,
                   dg.diagnosis_name
            FROM dbo.appointments a
            JOIN dbo.doctors d ON d.doctor_id=a.doctor_id
            JOIN dbo.specialties s ON s.specialty_id=d.specialty_id
            LEFT JOIN dbo.diagnoses dg ON dg.diagnosis_id=a.diagnosis_id
            WHERE a.patient_id=?
            ORDER BY a.appointment_date DESC
            """,
            (session["patient_id"],),
        )
        return render_template("patient/appointments.html", appointments=appointments)

    @app.post("/patient/appointments/new")
    @roles_required("patient")
    def patient_appointment_new():
        validate_csrf()
        doctor_id = request.form.get("doctor_id", type=int)
        appointment_date = parse_datetime(request.form.get("appointment_date", ""))
        reason = request.form.get("reason", "").strip()
        if not doctor_id or not appointment_date or not reason:
            flash("Дәрігерді, уақытты және шағымды толық көрсетіңіз.", "error")
            return redirect(url_for("patient_doctors"))
        if appointment_date <= datetime.now() or appointment_date.hour not in SLOT_HOURS or appointment_date.minute != 0:
            flash("Қабылдау уақыты қолжетімді жұмыс уақытынан таңдалуы керек.", "error")
            return redirect(url_for("patient_doctors", date=appointment_date.date().isoformat()))

        doctor = db.fetch_one("SELECT doctor_id FROM dbo.doctors WHERE doctor_id=? AND active=1", (doctor_id,))
        if not doctor:
            flash("Таңдалған дәрігер табылмады.", "error")
            return redirect(url_for("patient_doctors"))
        conflict = db.fetch_one(
            """
            SELECT appointment_id FROM dbo.appointments
            WHERE doctor_id=? AND appointment_date=?
              AND status IN (N'scheduled', N'confirmed')
            """,
            (doctor_id, appointment_date),
        )
        if conflict:
            flash("Бұл уақытқа басқа пациент жазылып қойды. Басқа уақыт таңдаңыз.", "error")
            return redirect(url_for("patient_doctors", date=appointment_date.date().isoformat()))
        try:
            with db.transaction() as cursor:
                row = cursor.execute(
                    """
                    INSERT dbo.appointments
                      (patient_id, doctor_id, diagnosis_id, appointment_date, reason, status)
                    OUTPUT INSERTED.appointment_id
                    VALUES (?, ?, NULL, ?, ?, N'scheduled')
                    """,
                    session["patient_id"], doctor_id, appointment_date, reason,
                ).fetchone()
                add_history(cursor, row[0], "created", None, "scheduled", None, appointment_date)
            flash("Қабылдауға сәтті жазылдыңыз.", "success")
            return redirect(url_for("patient_appointments"))
        except db.integrity_errors():
            flash("Бұл уақыт бос емес. Басқа уақыт таңдаңыз.", "error")
            return redirect(url_for("patient_doctors", date=appointment_date.date().isoformat()))

    @app.post("/patient/appointments/<int:appointment_id>/cancel")
    @roles_required("patient")
    def patient_appointment_cancel(appointment_id):
        validate_csrf()
        appointment = db.fetch_one(
            """
            SELECT appointment_id, status, appointment_date
            FROM dbo.appointments
            WHERE appointment_id=? AND patient_id=?
            """,
            (appointment_id, session["patient_id"]),
        )
        if not appointment:
            abort(404)
        if appointment["status"] not in ("scheduled", "confirmed"):
            flash("Бұл қабылдауды болдырмауға болмайды.", "error")
        else:
            with db.transaction() as cursor:
                cursor.execute(
                    "UPDATE dbo.appointments SET status=N'cancelled', updated_at=SYSDATETIME() WHERE appointment_id=?",
                    appointment_id,
                )
                add_history(
                    cursor,
                    appointment_id,
                    "cancelled",
                    appointment["status"],
                    "cancelled",
                    appointment["appointment_date"],
                    appointment["appointment_date"],
                    "Пациент болдырмады",
                )
            flash("Қабылдау болдырылмады.", "success")
        return redirect(url_for("patient_appointments"))

    @app.get("/admin/employees")
    @roles_required("head_doctor")
    def admin_employees():
        employees = db.fetch_all(
            """
            SELECT e.employee_id, e.full_name, e.job_title, e.phone, e.email,
                   e.hire_date, e.active, dp.department_name, s.specialty_name
            FROM dbo.employees e
            JOIN dbo.departments dp ON dp.department_id=e.department_id
            LEFT JOIN dbo.doctors d ON d.doctor_id=e.doctor_id
            LEFT JOIN dbo.specialties s ON s.specialty_id=d.specialty_id
            ORDER BY e.active DESC, dp.department_name, e.full_name
            """
        )
        departments = db.fetch_all(
            "SELECT department_id, department_name FROM dbo.departments WHERE active=1 ORDER BY department_name"
        )
        specialties = db.fetch_all(
            "SELECT specialty_id, specialty_name FROM dbo.specialties ORDER BY specialty_name"
        )
        return render_template(
            "admin/employees.html",
            employees=employees,
            departments=departments,
            specialties=specialties,
        )

    @app.post("/admin/employees/new")
    @roles_required("head_doctor")
    def admin_employee_new():
        validate_csrf()
        full_name = request.form.get("full_name", "").strip()
        job_title = request.form.get("job_title", "").strip()
        department_id = request.form.get("department_id", type=int)
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip() or None
        hire_date = request.form.get("hire_date", "")
        specialty_id = request.form.get("specialty_id", type=int)
        room_number = request.form.get("room_number", "").strip()
        if not all((full_name, job_title, department_id, phone, hire_date)):
            flash("Міндетті өрістерді толық толтырыңыз.", "error")
            return redirect(url_for("admin_employees"))
        try:
            with db.transaction() as cursor:
                doctor_id = None
                if specialty_id:
                    if not room_number:
                        raise ValueError("Дәрігер үшін кабинет нөмірі қажет.")
                    doctor_id = cursor.execute(
                        """
                        INSERT dbo.doctors
                          (full_name, specialty_id, phone, room_number, hire_date, active, department_id)
                        OUTPUT INSERTED.doctor_id
                        VALUES (?, ?, ?, ?, ?, 1, ?)
                        """,
                        full_name, specialty_id, phone, room_number, hire_date, department_id,
                    ).fetchone()[0]
                cursor.execute(
                    """
                    INSERT dbo.employees
                      (doctor_id, department_id, full_name, job_title, phone, email, hire_date)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    doctor_id, department_id, full_name, job_title, phone, email, hire_date,
                )
            flash("Қызметкер қосылды.", "success")
        except db.integrity_errors() + (ValueError,) as error:
            flash(f"Қызметкерді қосу мүмкін болмады: {error}", "error")
        return redirect(url_for("admin_employees"))

    @app.get("/admin/patients")
    @roles_required("head_doctor")
    def admin_patients():
        search = request.args.get("q", "").strip()
        sql = """
            SELECT p.patient_id, p.full_name, p.birth_date, p.gender, p.phone,
                   p.email, p.policy_number, p.city, p.verified,
                   (SELECT COUNT(*) FROM dbo.appointments a WHERE a.patient_id=p.patient_id) AS appointment_count
            FROM dbo.patients p
            WHERE 1=1
        """
        params = []
        if search:
            sql += " AND (p.full_name LIKE ? OR p.phone LIKE ? OR p.policy_number LIKE ?)"
            pattern = f"%{search}%"
            params.extend((pattern, pattern, pattern))
        sql += " ORDER BY p.full_name"
        patients = db.fetch_all(sql, tuple(params))
        return render_template("admin/patients.html", patients=patients, search=search)

    @app.post("/admin/patients/<int:patient_id>/verify")
    @roles_required("head_doctor")
    def admin_patient_verify(patient_id):
        validate_csrf()
        with db.transaction() as cursor:
            cursor.execute("UPDATE dbo.patients SET verified=IIF(verified=1,0,1) WHERE patient_id=?", patient_id)
            if cursor.rowcount == 0:
                abort(404)
        flash("Пациенттің верификация күйі жаңартылды.", "success")
        return redirect(request.referrer or url_for("admin_patients"))

    @app.post("/admin/employees/<int:employee_id>/toggle")
    @roles_required("head_doctor")
    def admin_employee_toggle(employee_id):
        validate_csrf()
        with db.transaction() as cursor:
            employee = cursor.execute(
                "SELECT doctor_id, active FROM dbo.employees WHERE employee_id=?",
                employee_id,
            ).fetchone()
            if not employee:
                abort(404)
            new_active = 0 if employee[1] else 1
            cursor.execute("UPDATE dbo.employees SET active=? WHERE employee_id=?", new_active, employee_id)
            if employee[0]:
                cursor.execute("UPDATE dbo.doctors SET active=? WHERE doctor_id=?", new_active, employee[0])
        flash("Қызметкер күйі жаңартылды.", "success")
        return redirect(url_for("admin_employees"))

    @app.get("/admin/departments")
    @roles_required("head_doctor")
    def admin_departments():
        departments = db.fetch_all(
            """
            SELECT dp.department_id, dp.department_code, dp.department_name,
                   dp.floor_number, dp.phone, dp.active,
                   d.full_name AS head_doctor_name,
                   (SELECT COUNT(*) FROM dbo.employees e WHERE e.department_id=dp.department_id) AS employee_count,
                   (SELECT COUNT(*) FROM dbo.wards w WHERE w.department_id=dp.department_id) AS ward_count
            FROM dbo.departments dp
            LEFT JOIN dbo.doctors d ON d.doctor_id=dp.head_doctor_id
            ORDER BY dp.active DESC, dp.department_name
            """
        )
        return render_template("admin/departments.html", departments=departments)

    @app.post("/admin/departments/new")
    @roles_required("head_doctor")
    def admin_department_new():
        validate_csrf()
        code = request.form.get("code", "").strip().upper()
        name = request.form.get("name", "").strip()
        floor = request.form.get("floor", type=int)
        phone = request.form.get("phone", "").strip() or None
        if not code or not name:
            flash("Бөлім коды мен атауы міндетті.", "error")
        else:
            try:
                with db.transaction() as cursor:
                    cursor.execute(
                        "INSERT dbo.departments (department_code, department_name, floor_number, phone) VALUES (?, ?, ?, ?)",
                        code, name, floor, phone,
                    )
                flash("Жаңа бөлім қосылды.", "success")
            except db.integrity_errors():
                flash("Мұндай код немесе атау бұрыннан бар.", "error")
        return redirect(url_for("admin_departments"))

    @app.get("/admin/wards")
    @roles_required("head_doctor")
    def admin_wards():
        wards = db.fetch_all(
            """
            SELECT w.ward_id, w.ward_number, w.floor_number, w.bed_count,
                   w.ward_type, w.active, dp.department_name
            FROM dbo.wards w
            JOIN dbo.departments dp ON dp.department_id=w.department_id
            ORDER BY w.active DESC, dp.department_name, w.ward_number
            """
        )
        departments = db.fetch_all(
            "SELECT department_id, department_name FROM dbo.departments WHERE active=1 ORDER BY department_name"
        )
        return render_template("admin/wards.html", wards=wards, departments=departments)

    @app.post("/admin/wards/new")
    @roles_required("head_doctor")
    def admin_ward_new():
        validate_csrf()
        department_id = request.form.get("department_id", type=int)
        ward_number = request.form.get("ward_number", "").strip()
        floor = request.form.get("floor", type=int)
        bed_count = request.form.get("bed_count", type=int)
        ward_type = request.form.get("ward_type", "жалпы")
        try:
            with db.transaction() as cursor:
                cursor.execute(
                    """
                    INSERT dbo.wards (department_id, ward_number, floor_number, bed_count, ward_type)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    department_id, ward_number, floor, bed_count, ward_type,
                )
            flash("Палата қосылды.", "success")
        except db.integrity_errors():
            flash("Палата деректерін тексеріңіз: нөмір қайталануы немесе шектеу қатесі бар.", "error")
        return redirect(url_for("admin_wards"))

    @app.post("/admin/wards/<int:ward_id>/toggle")
    @roles_required("head_doctor")
    def admin_ward_toggle(ward_id):
        validate_csrf()
        with db.transaction() as cursor:
            cursor.execute("UPDATE dbo.wards SET active=IIF(active=1,0,1) WHERE ward_id=?", ward_id)
            if cursor.rowcount == 0:
                abort(404)
        flash("Палата күйі жаңартылды.", "success")
        return redirect(url_for("admin_wards"))

    @app.get("/admin/appointments")
    @roles_required("head_doctor")
    def admin_appointments():
        appointments = db.fetch_all(
            """
            SELECT a.appointment_id, a.appointment_date, a.reason, a.status,
                   p.full_name AS patient_name, d.full_name AS doctor_name,
                   s.specialty_name
            FROM dbo.appointments a
            JOIN dbo.patients p ON p.patient_id=a.patient_id
            JOIN dbo.doctors d ON d.doctor_id=a.doctor_id
            JOIN dbo.specialties s ON s.specialty_id=d.specialty_id
            ORDER BY CASE WHEN a.appointment_date>=GETDATE() THEN 0 ELSE 1 END, a.appointment_date
            """
        )
        return render_template("admin/appointments.html", appointments=appointments)

    @app.post("/admin/appointments/<int:appointment_id>/action")
    @roles_required("head_doctor")
    def admin_appointment_action(appointment_id):
        validate_csrf()
        perform_appointment_action(
            appointment_id,
            request.form.get("action", ""),
            request.form.get("new_date", ""),
        )
        return redirect(url_for("admin_appointments"))

    @app.get("/admin/reports")
    @roles_required("head_doctor")
    def admin_reports():
        busy_doctors = db.fetch_all(
            """
            SELECT d.full_name AS doctor_name, s.specialty_name,
                   COUNT(a.appointment_id) AS appointment_count,
                   COUNT(DISTINCT a.patient_id) AS patient_count
            FROM dbo.doctors d
            JOIN dbo.specialties s ON s.specialty_id=d.specialty_id
            LEFT JOIN dbo.appointments a ON a.doctor_id=d.doctor_id
              AND a.appointment_date>=DATEADD(DAY,-30,GETDATE())
            GROUP BY d.doctor_id, d.full_name, s.specialty_name
            ORDER BY appointment_count DESC, d.full_name
            """
        )
        status_summary = db.fetch_all(
            """
            SELECT status, COUNT(*) AS status_count
            FROM dbo.appointments
            GROUP BY status
            ORDER BY status_count DESC
            """
        )
        department_summary = db.fetch_all(
            """
            SELECT dp.department_name,
                   (SELECT COUNT(*) FROM dbo.employees e
                    WHERE e.department_id=dp.department_id AND e.active=1) AS employee_count,
                   (SELECT COUNT(*) FROM dbo.wards w
                    WHERE w.department_id=dp.department_id AND w.active=1) AS ward_count,
                   (SELECT COALESCE(SUM(w.bed_count),0) FROM dbo.wards w
                    WHERE w.department_id=dp.department_id AND w.active=1) AS bed_count
            FROM dbo.departments dp
            ORDER BY dp.department_name
            """
        )
        return render_template(
            "admin/reports.html",
            busy_doctors=busy_doctors,
            status_summary=status_summary,
            department_summary=department_summary,
        )

    @app.route("/admin/sql-lab", methods=("GET", "POST"))
    @roles_required("head_doctor")
    def admin_sql_lab():
        selected_id = request.values.get("query", SQL_LAB_QUERIES[0]["id"])
        selected_query = next(
            (item for item in SQL_LAB_QUERIES if item["id"] == selected_id),
            SQL_LAB_QUERIES[0],
        )
        result_rows = None
        result_columns = []
        execution_ms = None
        error_message = None

        if request.method == "POST":
            validate_csrf()
            started_at = perf_counter()
            try:
                result_rows = db.fetch_all(selected_query["sql"])
                result_columns = list(result_rows[0].keys()) if result_rows else []
            except Exception as error:
                error_message = str(error)
            execution_ms = round((perf_counter() - started_at) * 1000, 2)

        return render_template(
            "admin/sql_lab.html",
            queries=SQL_LAB_QUERIES,
            selected_query=selected_query,
            result_rows=result_rows,
            result_columns=result_columns,
            execution_ms=execution_ms,
            error_message=error_message,
        )

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("error.html", code=403, message="Бұл бөлімге кіруге рұқсатыңыз жоқ."), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404, message="Сұралған жазба немесе бет табылмады."), 404

    @app.errorhandler(500)
    def internal_error(_error):
        return render_template("error.html", code=500, message="Серверде қате пайда болды."), 500

    def add_history(cursor, appointment_id, action, old_status, new_status, old_date, new_date, note=None):
        cursor.execute(
            """
            INSERT dbo.appointment_history
              (appointment_id, changed_by_user_id, action_name, old_status, new_status,
               old_appointment_date, new_appointment_date, note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            appointment_id,
            session.get("user_id"),
            action,
            old_status,
            new_status,
            old_date,
            new_date,
            note,
        )

    def perform_appointment_action(appointment_id, action, new_date_text, required_doctor_id=None):
        params = [appointment_id]
        sql = "SELECT appointment_id, doctor_id, status, appointment_date FROM dbo.appointments WHERE appointment_id=?"
        if required_doctor_id is not None:
            sql += " AND doctor_id=?"
            params.append(required_doctor_id)
        appointment = db.fetch_one(sql, tuple(params))
        if not appointment:
            abort(404)

        allowed = {
            "confirm": ("confirmed", "confirmed", ("scheduled",)),
            "complete": ("completed", "completed", ("scheduled", "confirmed")),
            "cancel": ("cancelled", "cancelled", ("scheduled", "confirmed")),
            "no_show": ("no_show", "no_show", ("scheduled", "confirmed")),
        }
        if action == "reschedule":
            new_date = parse_datetime(new_date_text)
            if appointment["status"] not in ("scheduled", "confirmed"):
                flash("Аяқталған немесе болдырылмаған қабылдауды ауыстыруға болмайды.", "error")
                return
            if not new_date or new_date <= datetime.now() or new_date.hour not in SLOT_HOURS or new_date.minute != 0:
                flash("Жаңа уақытты жұмыс уақытынан және болашақ күннен таңдаңыз.", "error")
                return
            conflict = db.fetch_one(
                """
                SELECT appointment_id FROM dbo.appointments
                WHERE doctor_id=? AND appointment_date=? AND appointment_id<>?
                  AND status IN (N'scheduled', N'confirmed')
                """,
                (appointment["doctor_id"], new_date, appointment_id),
            )
            if conflict:
                flash("Дәрігер бұл уақытта бос емес.", "error")
                return
            try:
                with db.transaction() as cursor:
                    cursor.execute(
                        """
                        UPDATE dbo.appointments
                        SET appointment_date=?, status=N'scheduled', updated_at=SYSDATETIME()
                        WHERE appointment_id=?
                        """,
                        new_date, appointment_id,
                    )
                    add_history(
                        cursor,
                        appointment_id,
                        "rescheduled",
                        appointment["status"],
                        "scheduled",
                        appointment["appointment_date"],
                        new_date,
                    )
                flash("Қабылдау жаңа уақытқа ауыстырылды.", "success")
            except db.integrity_errors():
                flash("Дәрігер бұл уақытта бос емес.", "error")
            return

        if action not in allowed:
            abort(400, description="Белгісіз әрекет.")
        new_status, history_action, valid_statuses = allowed[action]
        if appointment["status"] not in valid_statuses:
            flash("Бұл қабылдаудың ағымдағы күйінде әрекет орындалмайды.", "error")
            return
        with db.transaction() as cursor:
            cursor.execute(
                "UPDATE dbo.appointments SET status=?, updated_at=SYSDATETIME() WHERE appointment_id=?",
                new_status, appointment_id,
            )
            add_history(
                cursor,
                appointment_id,
                history_action,
                appointment["status"],
                new_status,
                appointment["appointment_date"],
                appointment["appointment_date"],
            )
        flash("Қабылдау күйі жаңартылды.", "success")

    return app


def parse_datetime(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).replace(second=0, microsecond=0)
    except ValueError:
        return None


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=os.getenv("FLASK_DEBUG") == "1")
