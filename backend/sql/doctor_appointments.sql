-- 使用 PyMySQL 命名参数绑定医生、排班日期和可选的预约状态。
SELECT
    CAST(a.id AS CHAR) AS appointmentId,
    u.display_name AS patientName,
    CAST(s.schedule_date AS CHAR) AS date,
    TIME_FORMAT(s.start_time, '%%H:%%i') AS startTime,
    TIME_FORMAT(s.end_time, '%%H:%%i') AS endTime,
    a.status
FROM schedules AS s
JOIN appointments AS a ON a.schedule_id = s.id
JOIN patients AS p ON p.id = a.patient_id
JOIN users AS u ON u.id = p.user_id
WHERE s.doctor_id = %(doctor_id)s
  AND s.schedule_date = %(schedule_date)s
  AND (%(status)s IS NULL OR a.status = %(status)s)
ORDER BY s.start_time, a.id
