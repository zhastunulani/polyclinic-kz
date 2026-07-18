-- «Поликлиника» веб-жүйесіне арналған қауіпсіз кеңейту
-- SQL Server / SQLEXPRESS. Скриптті бірнеше рет орындауға болады.

SET ANSI_NULLS ON;
SET QUOTED_IDENTIFIER ON;
SET XACT_ABORT ON;
GO

USE polyclinic_db;
GO

-- SQL Server жаңа бағанды сол batch ішінде алдын ала тексеретіндіктен,
-- баған бөлек batch-те қосылады. Бұл қадам да idempotent.
IF COL_LENGTH(N'dbo.doctors', N'department_id') IS NULL
  ALTER TABLE dbo.doctors ADD department_id INT NULL;
GO

BEGIN TRY
  BEGIN TRANSACTION;

  IF OBJECT_ID(N'dbo.departments', N'U') IS NULL
  BEGIN
    CREATE TABLE dbo.departments (
      department_id INT IDENTITY(1,1) NOT NULL
        CONSTRAINT PK_departments PRIMARY KEY,
      department_code NVARCHAR(20) NOT NULL
        CONSTRAINT UQ_departments_code UNIQUE,
      department_name NVARCHAR(120) NOT NULL
        CONSTRAINT UQ_departments_name UNIQUE,
      floor_number INT NULL,
      phone NVARCHAR(30) NULL,
      head_doctor_id INT NULL,
      active BIT NOT NULL
        CONSTRAINT DF_departments_active DEFAULT (1),
      created_at DATETIME2(0) NOT NULL
        CONSTRAINT DF_departments_created_at DEFAULT (SYSDATETIME()),
      CONSTRAINT CK_departments_floor CHECK (floor_number IS NULL OR floor_number BETWEEN 0 AND 30),
      CONSTRAINT FK_departments_head_doctor FOREIGN KEY (head_doctor_id)
        REFERENCES dbo.doctors(doctor_id)
    );
  END;

  IF OBJECT_ID(N'dbo.FK_doctors_departments', N'F') IS NULL
  BEGIN
    ALTER TABLE dbo.doctors ADD CONSTRAINT FK_doctors_departments
      FOREIGN KEY (department_id) REFERENCES dbo.departments(department_id);
  END;

  IF OBJECT_ID(N'dbo.employees', N'U') IS NULL
  BEGIN
    CREATE TABLE dbo.employees (
      employee_id INT IDENTITY(1,1) NOT NULL
        CONSTRAINT PK_employees PRIMARY KEY,
      doctor_id INT NULL,
      department_id INT NOT NULL,
      full_name NVARCHAR(150) NOT NULL,
      job_title NVARCHAR(100) NOT NULL,
      phone NVARCHAR(30) NOT NULL,
      email NVARCHAR(150) NULL,
      hire_date DATE NOT NULL,
      active BIT NOT NULL
        CONSTRAINT DF_employees_active DEFAULT (1),
      created_at DATETIME2(0) NOT NULL
        CONSTRAINT DF_employees_created_at DEFAULT (SYSDATETIME()),
      CONSTRAINT UQ_employees_phone UNIQUE (phone),
      CONSTRAINT FK_employees_doctor FOREIGN KEY (doctor_id)
        REFERENCES dbo.doctors(doctor_id),
      CONSTRAINT FK_employees_department FOREIGN KEY (department_id)
        REFERENCES dbo.departments(department_id)
    );

    CREATE UNIQUE INDEX UX_employees_email
      ON dbo.employees(email)
      WHERE email IS NOT NULL;

    CREATE UNIQUE INDEX UX_employees_doctor
      ON dbo.employees(doctor_id)
      WHERE doctor_id IS NOT NULL;
  END;

  IF OBJECT_ID(N'dbo.wards', N'U') IS NULL
  BEGIN
    CREATE TABLE dbo.wards (
      ward_id INT IDENTITY(1,1) NOT NULL
        CONSTRAINT PK_wards PRIMARY KEY,
      department_id INT NOT NULL,
      ward_number NVARCHAR(20) NOT NULL,
      floor_number INT NOT NULL,
      bed_count SMALLINT NOT NULL,
      ward_type NVARCHAR(20) NOT NULL
        CONSTRAINT DF_wards_type DEFAULT (N'жалпы'),
      active BIT NOT NULL
        CONSTRAINT DF_wards_active DEFAULT (1),
      CONSTRAINT UQ_wards_department_number UNIQUE (department_id, ward_number),
      CONSTRAINT CK_wards_floor CHECK (floor_number BETWEEN 0 AND 30),
      CONSTRAINT CK_wards_bed_count CHECK (bed_count BETWEEN 1 AND 20),
      CONSTRAINT CK_wards_type CHECK (ward_type IN (N'ерлер', N'әйелдер', N'балалар', N'жалпы')),
      CONSTRAINT FK_wards_department FOREIGN KEY (department_id)
        REFERENCES dbo.departments(department_id)
    );
  END;

  IF OBJECT_ID(N'dbo.users', N'U') IS NULL
  BEGIN
    CREATE TABLE dbo.users (
      user_id INT IDENTITY(1,1) NOT NULL
        CONSTRAINT PK_users PRIMARY KEY,
      username NVARCHAR(80) NOT NULL
        CONSTRAINT UQ_users_username UNIQUE,
      password_hash NVARCHAR(300) NOT NULL,
      role_name NVARCHAR(30) NOT NULL,
      doctor_id INT NULL,
      patient_id INT NULL,
      active BIT NOT NULL
        CONSTRAINT DF_users_active DEFAULT (1),
      created_at DATETIME2(0) NOT NULL
        CONSTRAINT DF_users_created_at DEFAULT (SYSDATETIME()),
      last_login_at DATETIME2(0) NULL,
      CONSTRAINT CK_users_role CHECK (role_name IN (N'head_doctor', N'doctor', N'patient')),
      CONSTRAINT CK_users_profile CHECK (
        (role_name IN (N'head_doctor', N'doctor') AND doctor_id IS NOT NULL AND patient_id IS NULL)
        OR
        (role_name = N'patient' AND patient_id IS NOT NULL AND doctor_id IS NULL)
      ),
      CONSTRAINT FK_users_doctor FOREIGN KEY (doctor_id)
        REFERENCES dbo.doctors(doctor_id),
      CONSTRAINT FK_users_patient FOREIGN KEY (patient_id)
        REFERENCES dbo.patients(patient_id)
    );

    CREATE UNIQUE INDEX UX_users_doctor
      ON dbo.users(doctor_id)
      WHERE doctor_id IS NOT NULL;

    CREATE UNIQUE INDEX UX_users_patient
      ON dbo.users(patient_id)
      WHERE patient_id IS NOT NULL;
  END;

  IF OBJECT_ID(N'dbo.appointment_history', N'U') IS NULL
  BEGIN
    CREATE TABLE dbo.appointment_history (
      history_id BIGINT IDENTITY(1,1) NOT NULL
        CONSTRAINT PK_appointment_history PRIMARY KEY,
      appointment_id INT NOT NULL,
      changed_by_user_id INT NULL,
      action_name NVARCHAR(30) NOT NULL,
      old_status NVARCHAR(20) NULL,
      new_status NVARCHAR(20) NULL,
      old_appointment_date DATETIME2 NULL,
      new_appointment_date DATETIME2 NULL,
      note NVARCHAR(255) NULL,
      changed_at DATETIME2(0) NOT NULL
        CONSTRAINT DF_appointment_history_changed_at DEFAULT (SYSDATETIME()),
      CONSTRAINT CK_appointment_history_action CHECK (
        action_name IN (N'created', N'confirmed', N'rescheduled', N'completed', N'cancelled', N'no_show')
      ),
      CONSTRAINT FK_appointment_history_appointment FOREIGN KEY (appointment_id)
        REFERENCES dbo.appointments(appointment_id),
      CONSTRAINT FK_appointment_history_user FOREIGN KEY (changed_by_user_id)
        REFERENCES dbo.users(user_id)
    );
  END;

  IF COL_LENGTH(N'dbo.appointments', N'updated_at') IS NULL
  BEGIN
    ALTER TABLE dbo.appointments ADD updated_at DATETIME2(0) NOT NULL
      CONSTRAINT DF_appointments_updated_at DEFAULT (SYSDATETIME());
  END;

  IF OBJECT_ID(N'dbo.chk_appointments_status', N'C') IS NOT NULL
    ALTER TABLE dbo.appointments DROP CONSTRAINT chk_appointments_status;

  IF OBJECT_ID(N'dbo.CK_appointments_status_web', N'C') IS NULL
    ALTER TABLE dbo.appointments ADD CONSTRAINT CK_appointments_status_web
      CHECK (status IN (N'scheduled', N'confirmed', N'completed', N'cancelled', N'no_show'));

  IF NOT EXISTS (SELECT 1 FROM dbo.departments WHERE department_code = N'ADM')
    INSERT dbo.departments (department_code, department_name, floor_number, phone)
    VALUES (N'ADM', N'Әкімшілік және басқару', 1, N'+7 7112 50 10 00');

  IF NOT EXISTS (SELECT 1 FROM dbo.departments WHERE department_code = N'THER')
    INSERT dbo.departments (department_code, department_name, floor_number, phone)
    VALUES (N'THER', N'Терапия бөлімі', 1, N'+7 7112 50 10 01');

  IF NOT EXISTS (SELECT 1 FROM dbo.departments WHERE department_code = N'CARD')
    INSERT dbo.departments (department_code, department_name, floor_number, phone)
    VALUES (N'CARD', N'Кардиология бөлімі', 2, N'+7 7112 50 10 02');

  IF NOT EXISTS (SELECT 1 FROM dbo.departments WHERE department_code = N'TRAUMA')
    INSERT dbo.departments (department_code, department_name, floor_number, phone)
    VALUES (N'TRAUMA', N'Травматология бөлімі', 3, N'+7 7112 50 10 03');

  IF NOT EXISTS (SELECT 1 FROM dbo.departments WHERE department_code = N'PED')
    INSERT dbo.departments (department_code, department_name, floor_number, phone)
    VALUES (N'PED', N'Педиатрия бөлімі', 1, N'+7 7112 50 10 04');

  IF NOT EXISTS (SELECT 1 FROM dbo.specialties WHERE specialty_name = N'Травматолог')
    INSERT dbo.specialties (specialty_name, description)
    VALUES (N'Травматолог', N'Сүйек-буын және жарақаттарды емдеу');

  DECLARE @ther INT = (SELECT department_id FROM dbo.departments WHERE department_code = N'THER');
  DECLARE @card INT = (SELECT department_id FROM dbo.departments WHERE department_code = N'CARD');
  DECLARE @trauma INT = (SELECT department_id FROM dbo.departments WHERE department_code = N'TRAUMA');
  DECLARE @ped INT = (SELECT department_id FROM dbo.departments WHERE department_code = N'PED');
  DECLARE @admin INT = (SELECT department_id FROM dbo.departments WHERE department_code = N'ADM');

  UPDATE d
  SET department_id = CASE s.specialty_name
    WHEN N'Кардиолог' THEN @card
    WHEN N'Педиатр' THEN @ped
    ELSE @ther
  END
  FROM dbo.doctors d
  JOIN dbo.specialties s ON s.specialty_id = d.specialty_id
  WHERE d.department_id IS NULL;

  IF NOT EXISTS (SELECT 1 FROM dbo.doctors d JOIN dbo.specialties s ON s.specialty_id=d.specialty_id WHERE s.specialty_name=N'Травматолог')
  BEGIN
    DECLARE @trauma_specialty INT = (SELECT specialty_id FROM dbo.specialties WHERE specialty_name=N'Травматолог');
    INSERT dbo.doctors (full_name, specialty_id, phone, room_number, hire_date, active, department_id)
    VALUES (N'Данияр Ақылбеков', @trauma_specialty, N'+7 701 100 00 09', N'302', '2020-02-10', 1, @trauma);
  END;

  INSERT dbo.employees (doctor_id, department_id, full_name, job_title, phone, email, hire_date, active)
  SELECT d.doctor_id, d.department_id, d.full_name,
         CASE WHEN d.doctor_id = 1 THEN N'Бас дәрігер' ELSE N'Дәрігер' END,
         d.phone, CONCAT(N'doctor', d.doctor_id, N'@polyclinic.kz'), d.hire_date, d.active
  FROM dbo.doctors d
  WHERE NOT EXISTS (SELECT 1 FROM dbo.employees e WHERE e.doctor_id = d.doctor_id);

  IF NOT EXISTS (SELECT 1 FROM dbo.employees WHERE phone = N'+7 7112 50 20 01')
    INSERT dbo.employees (department_id, full_name, job_title, phone, email, hire_date)
    VALUES (@admin, N'Айнұр Қалиқызы', N'Тіркеуші', N'+7 7112 50 20 01', N'registry@polyclinic.kz', '2022-09-01');

  IF NOT EXISTS (SELECT 1 FROM dbo.employees WHERE phone = N'+7 7112 50 20 02')
    INSERT dbo.employees (department_id, full_name, job_title, phone, email, hire_date)
    VALUES (@ther, N'Мөлдір Сапарова', N'Мейірбике', N'+7 7112 50 20 02', N'nurse1@polyclinic.kz', '2021-03-15');

  IF NOT EXISTS (SELECT 1 FROM dbo.wards WHERE department_id=@ther AND ward_number=N'101')
    INSERT dbo.wards (department_id, ward_number, floor_number, bed_count, ward_type)
    VALUES (@ther, N'101', 1, 4, N'әйелдер');

  IF NOT EXISTS (SELECT 1 FROM dbo.wards WHERE department_id=@card AND ward_number=N'201')
    INSERT dbo.wards (department_id, ward_number, floor_number, bed_count, ward_type)
    VALUES (@card, N'201', 2, 4, N'ерлер');

  IF NOT EXISTS (SELECT 1 FROM dbo.wards WHERE department_id=@trauma AND ward_number=N'301')
    INSERT dbo.wards (department_id, ward_number, floor_number, bed_count, ward_type)
    VALUES (@trauma, N'301', 3, 6, N'жалпы');

  UPDATE dbo.departments SET head_doctor_id = 1 WHERE department_code = N'ADM' AND head_doctor_id IS NULL;

  IF NOT EXISTS (SELECT 1 FROM dbo.users WHERE username=N'basdariger')
    INSERT dbo.users (username, password_hash, role_name, doctor_id)
    VALUES (N'basdariger', N'scrypt:32768:8:1$BMCx2LQYJgx1C8S5$99699d3f1f902c39bb13152ee1d0f2228a14fe426ff0d08ed346db48d603cd664c0eb9174ef642152b365b37ceb777b10885c404dedaa517b0366a5d899104d8', N'head_doctor', 1);

  IF NOT EXISTS (SELECT 1 FROM dbo.users WHERE username=N'dariger')
    INSERT dbo.users (username, password_hash, role_name, doctor_id)
    VALUES (N'dariger', N'scrypt:32768:8:1$vWyAjsRVShtQ4PCG$37926247593af957b6cb0e322dd15b987b87e8a0085bc7b38098e2fda786cef53c4ec6c630c1ceb783a733dcfd391fbe4bc32ebe2ae620e6411ed5b8b5a2d390', N'doctor', 2);

  IF NOT EXISTS (SELECT 1 FROM dbo.users WHERE username=N'pacient')
    INSERT dbo.users (username, password_hash, role_name, patient_id)
    VALUES (N'pacient', N'scrypt:32768:8:1$5SPFV1IGyqcNeP7Q$ff3b32587990f06d4492e6da3ba009285cb7d5ae89682ce00e7f963fa6db0b9f11a8a964e966eed7b214aae3d05d1fcea79786b7fca2d4fe71d3442145277472', N'patient', 1);

  IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID(N'dbo.appointments') AND name=N'IX_appointments_patient_date_web')
    CREATE INDEX IX_appointments_patient_date_web
      ON dbo.appointments(patient_id, appointment_date DESC)
      INCLUDE (doctor_id, status, reason);

  IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE object_id=OBJECT_ID(N'dbo.appointment_history') AND name=N'IX_appointment_history_appointment')
    CREATE INDEX IX_appointment_history_appointment
      ON dbo.appointment_history(appointment_id, changed_at DESC);

  -- Бұрын ANSI/UTF-8 аралас орындалған демонстрациялық жолдарды тазарту.
  UPDATE dbo.appointments SET reason=N'Қосымша қабылдау' WHERE appointment_id=15 AND reason LIKE N'%Р%';
  UPDATE dbo.appointments SET reason=N'Қайталама қабылдау' WHERE appointment_id=16 AND reason LIKE N'%Р%';
  UPDATE dbo.appointments SET reason=N'Терапевт кеңесі' WHERE appointment_id=17 AND reason LIKE N'%Р%';
  UPDATE dbo.appointments SET reason=N'Жалпы тексеріс' WHERE appointment_id=18 AND reason LIKE N'%Р%';
  UPDATE dbo.appointments SET reason=N'Қан қысымы' WHERE appointment_id=19 AND reason LIKE N'%Р%';
  UPDATE dbo.appointments SET reason=N'Жалпы тексеріс' WHERE appointment_id=20 AND reason LIKE N'%Р%';
  UPDATE dbo.appointments SET reason=N'Процедура арқылы жазылу' WHERE appointment_id=27 AND reason LIKE N'%Р%';

  COMMIT TRANSACTION;
END TRY
BEGIN CATCH
  IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;
  THROW;
END CATCH;
GO

SELECT N'Миграция сәтті аяқталды' AS result_message;
SELECT name AS table_name
FROM sys.tables
WHERE name IN (N'departments', N'employees', N'wards', N'users', N'appointment_history')
ORDER BY name;
GO
