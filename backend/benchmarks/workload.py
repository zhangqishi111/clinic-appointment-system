"""Fixed inputs; keep the application projection, filters and ordering."""

from unittest.mock import Mock

from app.booking_store import my_appointments
from .fixture import DAY, statements

# Same projection and predicates as feat/visit-records@222bb44:doctor_appointments.sql.
DOCTOR = """
    SELECT CAST(a.id AS CHAR) AS appointmentId, u.display_name AS patientName,
           CAST(s.schedule_date AS CHAR) AS date,
           TIME_FORMAT(s.start_time, '%%H:%%i') AS startTime,
           TIME_FORMAT(s.end_time, '%%H:%%i') AS endTime, a.status
    FROM schedules AS s
    JOIN appointments AS a ON a.schedule_id = s.id
    JOIN patients AS p ON p.id = a.patient_id
    JOIN users AS u ON u.id = p.user_id
    WHERE s.doctor_id = %s AND s.schedule_date = %s
      AND (%s IS NULL OR a.status = %s)
    ORDER BY s.start_time, a.id
"""

# Count only matching appointments, including zero for an empty schedule.
LIVE = """
    SELECT CAST(s.id AS CHAR) AS scheduleId, u.display_name AS doctorName,
           TIME_FORMAT(s.start_time, '%H:%i') AS startTime,
           TIME_FORMAT(s.end_time, '%H:%i') AS endTime,
           s.total_slots - COUNT(a.id) AS remainingSlots
    FROM schedules s
    JOIN doctors d ON d.id = s.doctor_id
    JOIN users u ON u.id = d.user_id
    JOIN departments dep ON dep.id = d.department_id
    LEFT JOIN appointments a ON a.schedule_id = s.id AND a.status IN ('BOOKED','COMPLETED')
    WHERE dep.id = @department AND s.schedule_date = DATE(@as_of)
      AND s.enabled = 1 AND TIMESTAMP(s.schedule_date, s.start_time) > @as_of
    GROUP BY s.id, u.id
    HAVING remainingSlots > 0
    ORDER BY s.start_time, s.id
"""


def queries(cur):
    _, clock, department, available, weekly, *_ = statements("verify.sql")
    cur.execute(clock)
    cur.execute(department)
    workload = {
        "available": available,
        "live": LIVE.strip(),
        "weekly": weekly,
        "all_departments": weekly.replace("AND dep.id = @department", ""),
        "doctor": cur.mogrify(DOCTOR, (3, DAY, None, None)).strip(),
    }
    for name, status in (("history", None), ("cancelled", "CANCELLED")):
        # Capture the actual SQL without maintaining a second copy of the route.
        recorder = Mock()
        my_appointments(recorder, 1, status)
        workload[name] = cur.mogrify(*recorder.execute.call_args.args).strip()
    for suffix, status in (("", "BOOKED"), ("_miss", "CANCELLED")):
        cur.execute("""
            SELECT a.patient_id, a.schedule_id FROM appointments a
            JOIN schedules s ON s.id = a.schedule_id
            WHERE s.schedule_date = %s AND s.enabled = 1 AND s.remaining_slots > 0
              AND a.status = %s ORDER BY a.id LIMIT 1
        """, (DAY, status))
        pair = cur.fetchone()
        workload["duplicate" + suffix] = cur.mogrify("""
            SELECT id FROM appointments WHERE patient_id = %s AND schedule_id = %s
              AND status IN ('BOOKED', 'COMPLETED') LIMIT 1
        """, pair).strip()
        workload["active_key" + suffix] = cur.mogrify("""
            SELECT id FROM appointments WHERE patient_id = %s AND active_schedule_id = %s
        """, pair).strip()
    return workload


def check_equivalence(cur, workload):
    # All departments, including empty slots and fully booked schedules.
    sizes = []
    for dep in range(1, 11):
        cur.execute("SET @department = %s", (dep,))
        cur.execute(workload["available"])
        cached = cur.fetchall()
        cur.execute(workload["live"])
        if cached != cur.fetchall():
            raise ValueError(f"Availability mismatch: {dep}")
        sizes.append(len(cached))
    cur.execute(statements("verify.sql")[2])
    cur.execute("""
        SELECT COUNT(*) FROM appointments
        WHERE NOT (active_schedule_id <=> IF(status IN ('BOOKED','COMPLETED'),schedule_id,NULL))
    """)
    if cur.fetchone()[0]:
        raise ValueError("Active appointment key mismatch")
    return sizes
