import re
from datetime import date, datetime, timezone
from pathlib import Path

import click
from flask import Blueprint, abort, current_app, g, request
from pymongo import ReturnDocument, UpdateOne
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
DEMO_VISIT_NOTES = (
    (
        "咳嗽三天，夜间较明显",
        [
            "肺部听诊：双肺呼吸音清，未闻及明显啰音",
            "血常规：白细胞计数在参考范围内",
        ],
        "一周后随访，记录夜间咳嗽的变化。",
    ),
    (
        "间断上腹部不适一周，常在餐后出现",
        [
            "腹部查体：腹软，上腹部无明显压痛",
            "血常规：血红蛋白和白细胞计数在参考范围内",
            "腹部超声：肝胆胰脾未见明显异常",
        ],
        "复诊时核对不适发作的时间与进食记录。",
    ),
    (
        "右膝活动后不适两周，上下楼时较明显",
        [
            "膝关节视诊：右膝未见明显红肿",
            "膝关节触诊：髌骨周围轻度压痛",
            "关节活动度检查：屈伸范围基本正常",
            "右膝 X 线：未见明显骨折或脱位",
        ],
        "复诊时对比上下楼时的不适程度与膝关节活动情况。",
    ),
)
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
    """创建 MongoDB 唯一索引，并为 MySQL 演示库的已完成预约导入就诊记录。"""
    try:
        with connect_mysql() as connection, connection.cursor() as cursor:
            cursor.execute("""
                SELECT id
                  FROM appointments
                 WHERE status = 'COMPLETED'
                 ORDER BY id
            """)
            appointments = cursor.fetchall()
        if not appointments:
            raise click.ClickException("MySQL 中没有已完成的预约，请先导入 seed.sql 演示数据。")

        records = medical_records()
        records.create_index("appointmentId", unique=True)
        recorded_at = datetime.now(timezone.utc)
        updates = []
        for index, appointment in enumerate(appointments):
            chief_complaint, exam_items, follow_up_notes = DEMO_VISIT_NOTES[
                index % len(DEMO_VISIT_NOTES)
            ]
            updates.append(UpdateOne(
                {"appointmentId": str(appointment["id"])},
                {"$setOnInsert": {
                    "chiefComplaint": chief_complaint,
                    "examItems": exam_items,
                    "followUpNotes": follow_up_notes,
                    "createdAt": recorded_at,
                    "updatedAt": recorded_at,
                }},
                upsert=True,
            ))
        result = records.bulk_write(updates, ordered=False)
    except (MySQLError, PyMongoError) as error:
        raise click.ClickException(
            f"初始化失败（{type(error).__name__}），请检查两库连接、权限和已有索引。"
        ) from error

    click.echo(
        f"已处理 {len(appointments)} 条已完成预约，新增 {result.upserted_count} 条模拟就诊记录，"
        f"保留 {result.matched_count} 条已有记录。"
    )
