-- 门诊预约与就诊记录管理系统 MySQL schema
-- 目标版本：MySQL 8.0.16+，要求执行 CHECK 约束。
-- 执行前请先 USE 目标数据库。本文件不创建数据库本身。

SET NAMES utf8mb4;
SET time_zone = '+08:00';

CREATE TABLE IF NOT EXISTS users (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    username VARCHAR(64) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('PATIENT', 'DOCTOR', 'ADMIN') NOT NULL,
    display_name VARCHAR(100) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uk_users_username (username)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS departments (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    name VARCHAR(100) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uk_departments_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS patients (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NOT NULL,
    phone VARCHAR(32) NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uk_patients_user (user_id),
    CONSTRAINT chk_patients_phone CHECK (CHAR_LENGTH(TRIM(phone)) > 0),
    CONSTRAINT fk_patients_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS doctors (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    user_id BIGINT UNSIGNED NOT NULL,
    department_id BIGINT UNSIGNED NOT NULL,
    license_no VARCHAR(64) NOT NULL,
    title VARCHAR(64) NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    UNIQUE KEY uk_doctors_user (user_id),
    UNIQUE KEY uk_doctors_license (license_no),
    KEY idx_doctors_department_enabled (department_id, enabled, id),
    CONSTRAINT chk_doctors_enabled CHECK (enabled IN (0, 1)),
    CONSTRAINT fk_doctors_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT fk_doctors_department
        FOREIGN KEY (department_id) REFERENCES departments(id)
        ON UPDATE CASCADE ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS schedules (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    doctor_id BIGINT UNSIGNED NOT NULL,
    schedule_date DATE NOT NULL,
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    total_slots INT UNSIGNED NOT NULL,
    remaining_slots INT UNSIGNED NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6)
        ON UPDATE CURRENT_TIMESTAMP(6),
    PRIMARY KEY (id),
    KEY idx_schedules_available
        (schedule_date, enabled, doctor_id, start_time),
    KEY idx_schedules_doctor_date
        (doctor_id, schedule_date, start_time),
    CONSTRAINT fk_schedules_doctor
        FOREIGN KEY (doctor_id) REFERENCES doctors(id)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    CONSTRAINT chk_schedules_enabled CHECK (enabled IN (0, 1)),
    CONSTRAINT chk_schedules_time CHECK (
        start_time >= '00:00:00' AND start_time < end_time AND end_time < '24:00:00'
    ),
    CONSTRAINT chk_schedules_total_slots CHECK (total_slots > 0),
    CONSTRAINT chk_schedules_remaining_slots
        CHECK (remaining_slots <= total_slots)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS appointments (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    patient_id BIGINT UNSIGNED NOT NULL,
    schedule_id BIGINT UNSIGNED NOT NULL,
    status ENUM('BOOKED', 'CANCELLED', 'COMPLETED') NOT NULL DEFAULT 'BOOKED',
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    cancelled_at DATETIME(6) NULL,
    completed_at DATETIME(6) NULL,
    -- 取消释放唯一键；已接诊仍占号。生成列只读，应用无需传入。
    active_schedule_id BIGINT UNSIGNED
        GENERATED ALWAYS AS (CASE WHEN status <> 'CANCELLED' THEN schedule_id END) STORED,
    PRIMARY KEY (id),
    UNIQUE KEY uk_appointments_active_patient_schedule
        (patient_id, active_schedule_id),
    KEY idx_appointments_patient_status
        (patient_id, status, created_at),
    KEY idx_appointments_schedule_status
        (schedule_id, status),
    CONSTRAINT fk_appointments_patient
        FOREIGN KEY (patient_id) REFERENCES patients(id)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    -- schedule_id 是存储生成列的基础列，禁止级联更新。
    CONSTRAINT fk_appointments_schedule
        FOREIGN KEY (schedule_id) REFERENCES schedules(id)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CONSTRAINT chk_appointments_timestamps CHECK (
        (status = 'BOOKED' AND cancelled_at IS NULL AND completed_at IS NULL)
        OR (status = 'CANCELLED' AND cancelled_at IS NOT NULL AND completed_at IS NULL)
        OR (status = 'COMPLETED' AND cancelled_at IS NULL AND completed_at IS NOT NULL)
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 医生申请。已有数据库可单独执行此段，保留原有账号和排班。
CREATE TABLE IF NOT EXISTS doctor_applications (
    user_id BIGINT UNSIGNED NOT NULL,
    department_id BIGINT UNSIGNED NOT NULL,
    license_no VARCHAR(64) NOT NULL,
    title VARCHAR(64) NOT NULL,
    status ENUM('PENDING','APPROVED','REJECTED') NOT NULL DEFAULT 'PENDING',
    applied_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    reviewed_by BIGINT UNSIGNED NULL,
    reviewed_at DATETIME(6) NULL,
    reason VARCHAR(200) NULL,
    active_license VARCHAR(64) GENERATED ALWAYS AS
        (CASE WHEN status <> 'REJECTED' THEN license_no END) STORED,
    PRIMARY KEY (user_id),
    UNIQUE KEY uk_application_license (active_license),
    KEY idx_application_status (status, applied_at),
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (department_id) REFERENCES departments(id),
    FOREIGN KEY (reviewed_by) REFERENCES users(id),
    CONSTRAINT chk_review CHECK (
        (status='PENDING' AND reviewed_by IS NULL AND reviewed_at IS NULL AND reason IS NULL)
        OR (status='APPROVED' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL AND reason IS NULL)
        OR (status='REJECTED' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL AND reason IS NOT NULL)
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
