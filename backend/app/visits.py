import re
from datetime import date, datetime, timezone
from pathlib import Path

import click
from flask import Blueprint, abort, current_app, g, request
from pymongo import ReturnDocument
from pymongo.errors import PyMongoError
from pymysql import MySQLError

from .auth import api_error, require_roles
from .databases import connect_mysql, medical_records

visits = Blueprint("visits", __name__)

APPOINTMENT_SQL = """
    SELECT a.patient_id, s.doctor_id, a.status
      FROM appointments AS a
      JOIN schedules AS s ON s.id = a.schedule_id
     WHERE a.id = %s
"""
RECORD_FIELDS = ("appointmentId", "chiefComplaint", "examItems", "followUpNotes")
RECORD_PROJECTION = {field: 1 for field in RECORD_FIELDS} | {"_id": 0}
APPOINTMENT_STATUSES = {"BOOKED", "CANCELLED", "COMPLETED"}
DOCTOR_APPOINTMENTS_SQL = (
    Path(__file__).resolve().parents[1] / "sql" / "doctor_appointments.sql"
).read_text(encoding="utf-8")


def find_appointment(appointment_id):
    with connect_mysql() as connection, connection.cursor() as cursor:
        cursor.execute(APPOINTMENT_SQL, (appointment_id,))
        return cursor.fetchone()


def require_appointment(appointment_id):
    if not re.fullmatch(r"[1-9][0-9]{0,19}", appointment_id):
        abort(api_error_response(400, "INVALID_INPUT", "预约 ID 应为正整数的十进制字符串"))
    number = int(appointment_id)
    if number > 2**64 - 1:
        abort(api_error_response(400, "INVALID_INPUT", "预约 ID 超出范围"))

    appointment = find_appointment(number)
    if appointment is None:
        abort(api_error_response(404, "NOT_FOUND", "预约不存在"))

    if g.identity["role"] == "PATIENT":
        owner = str(appointment["patient_id"])
        user = g.identity["patientId"]
    else:
        owner = str(appointment["doctor_id"])
        user = g.identity["doctorId"]
    if owner != user:
        abort(api_error_response(403, "FORBIDDEN", "无权访问该预约的就诊记录"))
    return appointment


def api_error_response(status, code, message):
    return current_app.make_response(api_error(status, code, message))


@visits.errorhandler(MySQLError)
@visits.errorhandler(PyMongoError)
def database_unavailable(error):
    current_app.logger.warning("就诊记录数据库操作失败（%s）", type(error).__name__)
    return api_error(503, "DATABASE_UNAVAILABLE", "就诊记录服务暂不可用")


@visits.get("/doctor/appointments")
@require_roles("DOCTOR")
def get_doctor_appointments():
    raw_date = request.args.get("date", "")
    try:
        schedule_date = date.fromisoformat(raw_date)
    except ValueError:
        return api_error(400, "INVALID_INPUT", "date 必须是有效日期，格式为 YYYY-MM-DD")
    if schedule_date.isoformat() != raw_date:
        return api_error(400, "INVALID_INPUT", "date 格式必须为 YYYY-MM-DD")

    status = request.args.get("status")
    if status is not None and status not in APPOINTMENT_STATUSES:
        return api_error(400, "INVALID_INPUT", "status 必须为 BOOKED、CANCELLED 或 COMPLETED")

    try:
        doctor_id = int(g.identity.get("doctorId"))
    except (TypeError, ValueError):
        return api_error(403, "FORBIDDEN", "当前登录身份未关联医生")
    with connect_mysql() as connection, connection.cursor() as cursor:
        cursor.execute(
            DOCTOR_APPOINTMENTS_SQL,
            {"doctor_id": doctor_id, "schedule_date": schedule_date, "status": status},
        )
        appointments = cursor.fetchall()
    return {"data": appointments}


@visits.get("/appointments/<appointment_id>/record")
@require_roles("PATIENT", "DOCTOR")
def get_record(appointment_id):
    appointment = require_appointment(appointment_id)
    if appointment["status"] != "COMPLETED":
        return {"data": None}
    record = medical_records().find_one(
        {"appointmentId": appointment_id}, projection=RECORD_PROJECTION
    )
    return {"data": record}


@visits.put("/appointments/<appointment_id>/record")
@require_roles("DOCTOR")
def put_record(appointment_id):
    appointment = require_appointment(appointment_id)
    if appointment["status"] != "COMPLETED":
        return api_error(409, "INVALID_STATE", "预约完成接诊后才能填写就诊记录")

    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return api_error(400, "INVALID_INPUT", "请提供 JSON 请求体")
    chief_complaint = body.get("chiefComplaint")
    exam_items = body.get("examItems", [])
    follow_up_notes = body.get("followUpNotes", "")
    if not isinstance(chief_complaint, str) or not chief_complaint.strip():
        return api_error(400, "INVALID_INPUT", "请填写患者主诉")
    if not isinstance(exam_items, list) or not all(
        isinstance(item, str) and item.strip() for item in exam_items
    ):
        return api_error(400, "INVALID_INPUT", "检查项目应为字符串数组")
    if not isinstance(follow_up_notes, str):
        return api_error(400, "INVALID_INPUT", "随访备注应为字符串")

    now = datetime.now(timezone.utc)
    record = medical_records().find_one_and_update(
        {"appointmentId": appointment_id},
        {
            "$set": {
                "chiefComplaint": chief_complaint.strip(),
                "examItems": [item.strip() for item in exam_items],
                "followUpNotes": follow_up_notes.strip(),
                "updatedAt": now,
            },
            "$setOnInsert": {"createdAt": now},
        },
        upsert=True,
        projection=RECORD_PROJECTION,
        return_document=ReturnDocument.AFTER,
    )
    return {"data": record}


@visits.cli.command("init-db")
def initialize_visit_records():
    """创建 MongoDB 唯一索引，并为预约 1003 导入演示记录。"""
    try:
        appointment = find_appointment(1003)
        expected = {"patient_id": 3, "doctor_id": 7, "status": "COMPLETED"}
        if appointment != expected:
            raise click.ClickException("预约 1003 与演示约定不符，请先检查 MySQL 样例数据。")

        records = medical_records()
        records.create_index("appointmentId", unique=True)
        recorded_at = datetime(2026, 12, 25, 4, 10, tzinfo=timezone.utc)
        result = records.update_one(
            {"appointmentId": "1003"},
            {
                "$setOnInsert": {
                    "chiefComplaint": "咳嗽三天",
                    "examItems": ["血常规：未见明显异常"],
                    "followUpNotes": "一周后随访",
                    "createdAt": recorded_at,
                    "updatedAt": recorded_at,
                }
            },
            upsert=True,
        )
    except (MySQLError, PyMongoError) as error:
        raise click.ClickException(
            f"初始化失败（{type(error).__name__}），请检查两库连接、权限和已有索引。"
        ) from error

    if result.upserted_id is None:
        click.echo("唯一索引可用，保留预约 1003 的现有记录。")
    else:
        click.echo("唯一索引可用，已导入预约 1003 的模拟就诊记录。")
