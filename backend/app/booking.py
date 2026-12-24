import re
from datetime import date

from flask import Blueprint, current_app, g, request
from pymysql import MySQLError

from . import booking_store as store
from .auth import api_error, require_roles
from .booking_store import BookingError
from .databases import connect_mysql

booking = Blueprint("booking", __name__)


@booking.errorhandler(BookingError)
def booking_error(error):
    return api_error(error.status, error.code, str(error))


@booking.errorhandler(MySQLError)
def database_error(error):
    current_app.logger.warning("预约数据库操作失败（%s）", type(error).__name__)
    return api_error(503, "DATABASE_UNAVAILABLE", "预约服务暂不可用")


def invalid(message):
    raise BookingError(400, "INVALID_INPUT", message)


def parse_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", value):
        invalid("ID 必须是正整数的十进制字符串")
    if int(value) > 2**64 - 1:
        invalid("ID 超出范围")
    return int(value)


def identity_id(field):
    value = g.identity.get(field)
    if not value:
        raise BookingError(403, "FORBIDDEN", "账号未关联业务身份")
    return parse_id(value)


def parse_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{3}-[0-9]{2}-[0-9]{2}", value):
        invalid("日期格式应为 YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError:
        invalid("日期不存在")


def parse_time(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        invalid("时间格式应为 HH:mm")
    return value


def slots(value):
    if type(value) is not int or not 1 <= value <= 2**32 - 1:
        invalid("totalSlots 必须是有效正整数")
    return value


def body(allowed, *, partial=False):
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not data or data.keys() - allowed:
        invalid("请提供约定字段的 JSON 对象")
    if not partial and data.keys() != allowed:
        invalid("请求缺少必填字段")
    return data


@booking.get("/departments")
@require_roles("PATIENT", "ADMIN")
def departments():
    with connect_mysql() as conn, conn.cursor() as cur:
        cur.execute("SELECT CAST(id AS CHAR) AS departmentId, name FROM departments ORDER BY id")
        return {"data": cur.fetchall()}


@booking.get("/doctors")
@require_roles("ADMIN")
def doctors():
    department_id = parse_id(request.args.get("departmentId"))
    with connect_mysql() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT CAST(d.id AS CHAR) AS doctorId, u.display_name AS doctorName
            FROM doctors d JOIN users u ON u.id = d.user_id
            WHERE d.department_id = %s AND d.enabled = 1 ORDER BY d.id
        """, (department_id,))
        return {"data": cur.fetchall()}


@booking.get("/admin/schedules")
@require_roles("ADMIN")
def schedules():
    filters = {}
    for field, column in (("doctorId", "s.doctor_id"), ("departmentId", "d.department_id")):
        if field in request.args:
            filters[column] = parse_id(request.args[field])
    if "date" in request.args:
        filters["s.schedule_date"] = parse_date(request.args["date"])
    if "enabled" in request.args:
        enabled = request.args["enabled"]
        if enabled not in ("true", "false", "1", "0"):
            invalid("enabled 应为 true 或 false")
        filters["s.enabled"] = enabled in ("true", "1")
    with connect_mysql() as conn, conn.cursor() as cur:
        return {"data": store.list_schedules(cur, filters)}


@booking.post("/admin/schedules")
@require_roles("ADMIN")
def create_schedule():
    data = body({"doctorId", "date", "startTime", "endTime", "totalSlots"})
    doctor = parse_id(data["doctorId"])
    day = parse_date(data["date"])
    start, end = parse_time(data["startTime"]), parse_time(data["endTime"])
    if start >= end:
        invalid("开始时间必须早于结束时间")
    total = slots(data["totalSlots"])
    with store.transaction() as cur:
        result = store.create_schedule(cur, doctor, day, start, end, total)
    return {"data": result}, 201


@booking.patch("/admin/schedules/<schedule_id>")
@require_roles("ADMIN")
def update_schedule(schedule_id):
    key = parse_id(schedule_id)
    data = body({"totalSlots", "enabled"}, partial=True)
    total = slots(data["totalSlots"]) if "totalSlots" in data else None
    if "enabled" in data and type(data["enabled"]) is not bool:
        invalid("enabled 必须是布尔值")
    with store.transaction() as cur:
        result = store.update_schedule(cur, key, total, data.get("enabled"))
    return {"data": result}


@booking.post("/appointments")
@require_roles("PATIENT")
def create_appointment():
    patient = identity_id("patientId")
    schedule = parse_id(body({"scheduleId"})["scheduleId"])
    with store.transaction() as cur:
        key = store.reserve(cur, patient, schedule)
    return {"data": {"appointmentId": str(key), "status": "BOOKED"}}, 201


@booking.get("/appointments/me")
@require_roles("PATIENT")
def my_appointments():
    patient = identity_id("patientId")
    status = request.args.get("status")
    if status is not None and status not in ("BOOKED", "CANCELLED", "COMPLETED"):
        invalid("预约状态无效")
    with connect_mysql() as conn, conn.cursor() as cur:
        return {"data": store.my_appointments(cur, patient, status)}


@booking.post("/appointments/<appointment_id>/cancel")
@require_roles("PATIENT")
def cancel(appointment_id):
    key = parse_id(appointment_id)
    patient = identity_id("patientId")
    with store.transaction() as cur:
        store.cancel(cur, key, patient)
    return {"data": {"appointmentId": appointment_id, "status": "CANCELLED"}}


@booking.post("/appointments/<appointment_id>/complete")
@require_roles("DOCTOR")
def complete(appointment_id):
    key = parse_id(appointment_id)
    doctor = identity_id("doctorId")
    with store.transaction() as cur:
        store.complete(cur, key, doctor)
    return {"data": {"appointmentId": appointment_id, "status": "COMPLETED"}}
