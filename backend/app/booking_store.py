"""MySQL 预约业务。写操作统一按医生（仅维护排班时）→ 排班 → 预约加锁。"""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from pymysql.err import IntegrityError

from .databases import connect_mysql


class BookingError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status = status
        self.code = code


def invalid_state(message):
    raise BookingError(409, "INVALID_STATE", message)


def now():
    # MySQL DATETIME 保存上海本地时间；与连接的 +08:00 保持一致。
    return datetime.now(timezone(timedelta(hours=8))).replace(tzinfo=None)


@contextmanager
def transaction():
    with connect_mysql() as conn, conn.cursor() as cur:
        # 共享连接默认 autocommit=True。普通定位查询不应固定后续读的旧快照。
        cur.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
        conn.begin()
        try:
            yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise


SCHEDULE_FIELDS = """
    CAST(s.id AS CHAR) AS scheduleId,
    CAST(d.id AS CHAR) AS doctorId, u.display_name AS doctorName,
    CAST(dep.id AS CHAR) AS departmentId, dep.name AS departmentName,
    CAST(s.schedule_date AS CHAR) AS date,
    TIME_FORMAT(s.start_time, '%%H:%%i') AS startTime,
    TIME_FORMAT(s.end_time, '%%H:%%i') AS endTime
"""
SCHEDULE_JOINS = """
    JOIN doctors d ON d.id = s.doctor_id
    JOIN users u ON u.id = d.user_id
    JOIN departments dep ON dep.id = d.department_id
"""


def list_schedules(cur, filters):
    # 列名仅来自路由内的固定映射；用户提供的值全部单独绑定。
    where = " AND ".join(f"{column} = %s" for column in filters) or "TRUE"
    cur.execute(f"""
        SELECT {SCHEDULE_FIELDS}, s.total_slots AS totalSlots,
               s.remaining_slots AS remainingSlots, s.enabled
        FROM schedules s {SCHEDULE_JOINS}
        WHERE {where}
        ORDER BY s.schedule_date, s.start_time, s.id
    """, tuple(filters.values()))
    rows = cur.fetchall()
    for row in rows:
        row["enabled"] = bool(row["enabled"])
    return rows


def my_appointments(cur, patient, status):
    cur.execute(f"""
        SELECT CAST(a.id AS CHAR) AS appointmentId, a.status, {SCHEDULE_FIELDS}
        FROM appointments a JOIN schedules s ON s.id = a.schedule_id
        {SCHEDULE_JOINS}
        WHERE a.patient_id = %s AND (%s IS NULL OR a.status = %s)
        ORDER BY s.schedule_date DESC, s.start_time DESC, a.id DESC
    """, (patient, status, status))
    return cur.fetchall()


def lock_doctor(cur, doctor):
    # 即使当天还没有排班，也有稳定的行可锁，串行化该医生的新增和重新启用。
    cur.execute("SELECT enabled FROM doctors WHERE id = %s FOR UPDATE", (doctor,))
    row = cur.fetchone()
    if not row:
        raise BookingError(404, "NOT_FOUND", "医生不存在")
    return row["enabled"]


def check_overlap(cur, doctor, day, start, end, exclude=0):
    cur.execute("""
        SELECT id FROM schedules
        WHERE doctor_id = %s AND schedule_date = %s AND enabled = 1 AND id <> %s
          AND start_time < %s AND end_time > %s
        LIMIT 1 FOR UPDATE
    """, (doctor, day, exclude, end, start))
    if cur.fetchone():
        raise BookingError(409, "SCHEDULE_CONFLICT", "该医生已有重叠的启用排班")


def create_schedule(cur, doctor, day, start, end, total):
    if not lock_doctor(cur, doctor):
        invalid_state("医生已停用")
    check_overlap(cur, doctor, day, start, end)
    cur.execute("""
        INSERT INTO schedules
            (doctor_id, schedule_date, start_time, end_time, total_slots, remaining_slots)
        VALUES (%s, %s, %s, %s, %s, %s)
    """, (doctor, day, start, end, total, total))
    return list_schedules(cur, {"s.id": cur.lastrowid})[0]


def lock_schedule(cur, key):
    cur.execute("""
        SELECT doctor_id, schedule_date, start_time, end_time, enabled,
               total_slots, remaining_slots, TIMESTAMP(schedule_date, start_time) AS starts_at
        FROM schedules WHERE id = %s FOR UPDATE
    """, (key,))
    row = cur.fetchone()
    if not row:
        raise BookingError(404, "NOT_FOUND", "排班不存在")
    return row


def update_schedule(cur, key, total, enabled):
    cur.execute("SELECT doctor_id FROM schedules WHERE id = %s", (key,))
    target = cur.fetchone()
    if not target:
        raise BookingError(404, "NOT_FOUND", "排班不存在")
    doctor = target["doctor_id"]
    active = lock_doctor(cur, doctor)
    row = lock_schedule(cur, key)
    if enabled and not row["enabled"]:
        if not active:
            invalid_state("医生已停用")
        check_overlap(cur, doctor, row["schedule_date"], row["start_time"], row["end_time"], key)

    # 预约写操作也先锁同一排班。调容量时按此时的明细重新计算余量。
    if total is None:
        total = row["total_slots"]
        remaining = row["remaining_slots"]
    else:
        cur.execute("""
            SELECT COUNT(*) AS occupied FROM appointments
            WHERE schedule_id = %s AND status IN ('BOOKED', 'COMPLETED')
        """, (key,))
        occupied = cur.fetchone()["occupied"]
        if total < occupied:
            invalid_state("新总号源不能少于已占用号源")
        remaining = total - occupied
    if enabled is None:
        enabled = row["enabled"]
    cur.execute("""
        UPDATE schedules SET total_slots = %s, remaining_slots = %s, enabled = %s
        WHERE id = %s
    """, (total, remaining, enabled, key))
    return list_schedules(cur, {"s.id": key})[0]


def duplicate():
    return BookingError(409, "DUPLICATE_APPOINTMENT", "已预约该排班")


def reserve(cur, patient, schedule):
    row = lock_schedule(cur, schedule)
    created = now()
    if not row["enabled"] or created >= row["starts_at"]:
        invalid_state("排班已停用或已开始")
    if not row["remaining_slots"]:
        raise BookingError(409, "NO_SLOTS", "该排班号源已满")
    # 直接使用有效预约唯一键；已取消记录的 active_schedule_id 为 NULL。
    cur.execute("""
        SELECT id FROM appointments WHERE patient_id = %s AND active_schedule_id = %s
    """, (patient, schedule))
    if cur.fetchone():
        raise duplicate()

    cur.execute("UPDATE schedules SET remaining_slots = remaining_slots - 1 WHERE id = %s",
                (schedule,))
    try:
        cur.execute("""
            INSERT INTO appointments (patient_id, schedule_id, created_at)
            VALUES (%s, %s, %s)
        """, (patient, schedule, created))
    except IntegrityError as error:
        if error.args[0] == 1062 and "uk_appointments_active_patient_schedule" in str(error):
            raise duplicate() from error
        raise
    return cur.lastrowid


def lock_appointment(cur, key):
    # 先定位，拿到排班锁后再读最新预约。预约的排班与患者不可修改。
    cur.execute("SELECT schedule_id FROM appointments WHERE id = %s", (key,))
    target = cur.fetchone()
    if not target:
        raise BookingError(404, "NOT_FOUND", "预约不存在")
    schedule = lock_schedule(cur, target["schedule_id"])
    cur.execute("""
        SELECT patient_id, schedule_id, status FROM appointments
        WHERE id = %s AND schedule_id = %s FOR UPDATE
    """, (key, target["schedule_id"]))
    appointment = cur.fetchone()
    if not appointment:
        raise BookingError(404, "NOT_FOUND", "预约不存在")
    return appointment, schedule


def cancel(cur, key, patient):
    appointment, schedule = lock_appointment(cur, key)
    if appointment["patient_id"] != patient:
        raise BookingError(403, "FORBIDDEN", "只能取消本人预约")
    if appointment["status"] == "CANCELLED":
        return
    cancelled = now()
    if appointment["status"] != "BOOKED" or cancelled >= schedule["starts_at"]:
        invalid_state("仅能在排班开始前取消待接诊预约")
    cur.execute("""
        UPDATE appointments SET status = 'CANCELLED', cancelled_at = %s WHERE id = %s
    """, (cancelled, key))
    cur.execute("""
        UPDATE schedules SET remaining_slots = remaining_slots + 1 WHERE id = %s
    """, (appointment["schedule_id"],))


def complete(cur, key, doctor):
    appointment, schedule = lock_appointment(cur, key)
    if schedule["doctor_id"] != doctor:
        raise BookingError(403, "FORBIDDEN", "只能完成本人负责的预约")
    completed = now()
    if appointment["status"] != "BOOKED" or completed < schedule["starts_at"]:
        invalid_state("仅能在排班开始后完成待接诊预约")
    cur.execute("""
        UPDATE appointments SET status = 'COMPLETED', completed_at = %s WHERE id = %s
    """, (completed, key))
