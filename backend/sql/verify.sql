-- 在未进行业务操作的样例库中执行。只读，固定上海时间，不依赖机器日期。
SET NAMES utf8mb4;
SET @as_of = '2026-12-25 10:00:00';
SET @department = 3;

-- 1. 只返回 101，余量 2。医生姓名来自账号表。
SELECT CAST(s.id AS CHAR) AS scheduleId, u.display_name AS doctorName,
       TIME_FORMAT(s.start_time, '%H:%i') AS startTime,
       TIME_FORMAT(s.end_time, '%H:%i') AS endTime,
       s.remaining_slots AS remainingSlots
FROM schedules s
JOIN doctors d ON d.id = s.doctor_id
JOIN users u ON u.id = d.user_id
JOIN departments dep ON dep.id = d.department_id
WHERE dep.id = @department AND s.schedule_date = DATE(@as_of)
  AND s.enabled = 1 AND s.remaining_slots > 0
  AND TIMESTAMP(s.schedule_date, s.start_time) > @as_of
ORDER BY s.start_time, s.id;

-- 2. 内科：周一 2026-12-21，4 条预约，1 条取消，取消率 0.25。
SELECT DATE_SUB(s.schedule_date, INTERVAL WEEKDAY(s.schedule_date) DAY) AS weekStart,
       CAST(dep.id AS CHAR) AS departmentId, dep.name AS departmentName,
       COUNT(*) AS totalCount, SUM(a.status = 'CANCELLED') AS cancelledCount,
       SUM(a.status = 'CANCELLED') / COUNT(*) AS cancelRate
FROM appointments a
JOIN schedules s ON s.id = a.schedule_id
JOIN doctors d ON d.id = s.doctor_id
JOIN departments dep ON dep.id = d.department_id
WHERE s.schedule_date >= '2026-12-21' AND s.schedule_date < '2026-12-28'
  AND dep.id = @department
GROUP BY weekStart, dep.id, dep.name
ORDER BY weekStart, dep.id;

-- 3. 逐排班核账：7 个排班，0 个余量不符。已完成仍占号。
SELECT COUNT(*) AS schedulesChecked,
       SUM(s.total_slots <> s.remaining_slots + COALESCE(a.occupied, 0)) AS mismatches
FROM schedules s
LEFT JOIN (
    SELECT schedule_id, COUNT(*) AS occupied
    FROM appointments
    WHERE status IN ('BOOKED', 'COMPLETED')
    GROUP BY schedule_id
) a ON a.schedule_id = s.id;

-- 4. 就诊记录联调：1003，患者 3，医生 7，COMPLETED。
SELECT CAST(a.id AS CHAR) AS appointmentId, CAST(a.patient_id AS CHAR) AS patientId,
       CAST(s.doctor_id AS CHAR) AS doctorId, u.display_name AS patientName, a.status
FROM appointments a
JOIN schedules s ON s.id = a.schedule_id
JOIN patients p ON p.id = a.patient_id
JOIN users u ON u.id = p.user_id
WHERE a.id = 1003;

-- 5. 角色与档案归属：演示库预期 0 个违规账号，编号列表为空数组。
-- 按申请人关联，每个账号最多一份申请。审核人角色错误时列出该申请的账号编号。
-- 预置医生没有申请，直接建档。注册医生仅在审核通过后建档。
SELECT COUNT(*) AS roleProfileMismatches,
       COALESCE(JSON_ARRAYAGG(u.id), JSON_ARRAY()) AS violatingUserIds
FROM users u
LEFT JOIN patients p ON p.user_id = u.id
LEFT JOIN doctors d ON d.user_id = u.id
LEFT JOIN doctor_applications a ON a.user_id = u.id
LEFT JOIN users reviewer ON reviewer.id = a.reviewed_by
WHERE (p.id IS NOT NULL) <> (u.role = 'PATIENT')
   OR (d.id IS NOT NULL) <> (u.role = 'DOCTOR' AND (a.user_id IS NULL OR a.status = 'APPROVED'))
   OR (a.user_id IS NOT NULL AND u.role <> 'DOCTOR')
   OR (a.reviewed_by IS NOT NULL AND (reviewer.id IS NULL OR reviewer.role <> 'ADMIN'));
