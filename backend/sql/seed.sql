-- 仅用于全新的本地演示库；重复执行不重置状态，不用于升级旧库。
-- 仅数据库样例哈希对应 clinic123；Flask 演示登录仍使用本地 DEMO_PASSWORD。

SET NAMES utf8mb4;
SET time_zone = '+08:00';

START TRANSACTION;

INSERT INTO users
    (id, username, password_hash, role, display_name)
VALUES
    (1, 'patient_demo',
     'pbkdf2:sha256:600000$L8hF8KxvWvhIpsvm$96b79ee7b455add51819e66592076069c80c61132edf87cd58f80dd41900f66f',
     'PATIENT', '演示患者'),
    (2, 'doctor_demo',
     'pbkdf2:sha256:600000$L8hF8KxvWvhIpsvm$96b79ee7b455add51819e66592076069c80c61132edf87cd58f80dd41900f66f',
     'DOCTOR', '演示医生'),
    (3, 'admin_demo',
     'pbkdf2:sha256:600000$L8hF8KxvWvhIpsvm$96b79ee7b455add51819e66592076069c80c61132edf87cd58f80dd41900f66f',
     'ADMIN', '演示管理员'),
    (4, 'patient_demo_2',
     'pbkdf2:sha256:600000$L8hF8KxvWvhIpsvm$96b79ee7b455add51819e66592076069c80c61132edf87cd58f80dd41900f66f',
     'PATIENT', '李患者'),
    (5, 'patient_demo_3',
     'pbkdf2:sha256:600000$L8hF8KxvWvhIpsvm$96b79ee7b455add51819e66592076069c80c61132edf87cd58f80dd41900f66f',
     'PATIENT', '王患者'),
    (6, 'patient_demo_4',
     'pbkdf2:sha256:600000$L8hF8KxvWvhIpsvm$96b79ee7b455add51819e66592076069c80c61132edf87cd58f80dd41900f66f',
     'PATIENT', '赵患者'),
    (7, 'patient_demo_5',
     'pbkdf2:sha256:600000$L8hF8KxvWvhIpsvm$96b79ee7b455add51819e66592076069c80c61132edf87cd58f80dd41900f66f',
     'PATIENT', '陈患者'),
    (8, 'doctor_demo_2',
     'pbkdf2:sha256:600000$L8hF8KxvWvhIpsvm$96b79ee7b455add51819e66592076069c80c61132edf87cd58f80dd41900f66f',
     'DOCTOR', '李医生')
ON DUPLICATE KEY UPDATE id = users.id;

INSERT INTO departments (id, name) VALUES
    (3, '内科'),
    (4, '外科')
ON DUPLICATE KEY UPDATE id = departments.id;

INSERT INTO patients (id, user_id, phone) VALUES
    (1, 1, '13800000001'),
    (2, 4, '13800000002'),
    (3, 5, '13800000003'),
    (4, 6, '13800000004'),
    (5, 7, '13800000005')
ON DUPLICATE KEY UPDATE id = patients.id;

INSERT INTO doctors
    (id, user_id, department_id, license_no, title)
VALUES
    (7, 2, 3, 'LIC-内-0007', '主治医师'),
    (8, 8, 4, 'LIC-外-0008', '副主任医师')
ON DUPLICATE KEY UPDATE id = doctors.id;

INSERT INTO schedules
    (id, doctor_id, schedule_date, start_time, end_time,
     total_slots, remaining_slots, enabled)
VALUES
    (101, 7, '2026-12-25', '11:00:00', '11:30:00', 3, 2, TRUE),
    (102, 7, '2026-12-25', '11:30:00', '12:00:00', 1, 0, TRUE),
    (103, 7, '2026-12-25', '13:00:00', '13:30:00', 3, 3, FALSE),
    (104, 7, '2026-12-25', '09:30:00', '10:00:00', 3, 2, TRUE),
    (105, 8, '2026-12-25', '11:00:00', '11:30:00', 3, 2, TRUE),
    (106, 7, '2026-12-26', '11:00:00', '11:30:00', 2, 2, TRUE),
    (107, 7, '2026-12-28', '11:00:00', '11:30:00', 2, 1, TRUE)
ON DUPLICATE KEY UPDATE id = schedules.id;

-- 固定时钟 2026-12-25 10:00：patient_demo 可约 101、取消 1001；patient_demo_3 可查看 1003。
INSERT INTO appointments
    (id, patient_id, schedule_id, status, created_at, cancelled_at, completed_at)
VALUES
    (1001, 1, 102, 'BOOKED',    '2026-12-20 09:00:00', NULL, NULL),
    (1002, 2, 101, 'BOOKED',    '2026-12-20 09:01:00', NULL, NULL),
    (1003, 3, 104, 'COMPLETED', '2026-12-20 09:02:00', NULL, '2026-12-25 09:50:00'),
    (1004, 4, 101, 'CANCELLED', '2026-12-20 09:03:00', '2026-12-21 08:00:00', NULL),
    (1007, 5, 105, 'BOOKED',    '2026-12-20 09:06:00', NULL, NULL),
    (1008, 2, 107, 'BOOKED',    '2026-12-20 09:07:00', NULL, NULL)
ON DUPLICATE KEY UPDATE id = appointments.id;

COMMIT;
