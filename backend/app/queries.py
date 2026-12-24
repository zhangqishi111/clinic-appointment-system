from flask import Blueprint, current_app, request
from pymysql import MySQLError

from .auth import api_error, require_roles
from .booking import parse_date, parse_id
from .booking_store import BookingError, now
from .databases import connect_mysql

queries = Blueprint("queries", __name__)


@queries.errorhandler(BookingError)
def query_input_error(error):
    return api_error(error.status, error.code, str(error))


@queries.errorhandler(MySQLError)
def query_database_error(error):
    current_app.logger.warning("查询数据库失败（%s）", type(error).__name__)
    return api_error(503, "DATABASE_UNAVAILABLE", "查询服务暂不可用")


@queries.get("/schedules/available")
@require_roles("PATIENT")
def available_schedules():
    department_id = parse_id(request.args.get("departmentId"))
    schedule_date = parse_date(request.args.get("date"))
    with connect_mysql() as conn, conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT CAST(s.id AS CHAR) AS scheduleId, u.display_name AS doctorName,
                   TIME_FORMAT(s.start_time, '%%H:%%i') AS startTime,
                   TIME_FORMAT(s.end_time, '%%H:%%i') AS endTime,
                   s.remaining_slots AS remainingSlots
            FROM schedules s
            JOIN doctors d ON d.id = s.doctor_id
            JOIN users u ON u.id = d.user_id
            JOIN departments dep ON dep.id = d.department_id
            WHERE dep.id = %s AND s.schedule_date = %s
              AND s.enabled = 1 AND s.remaining_slots > 0
              AND TIMESTAMP(s.schedule_date, s.start_time) > %s
            ORDER BY s.start_time, s.id
            """,
            (department_id, schedule_date, now()),
        )
        return {"data": cursor.fetchall()}


@queries.get("/admin/appointment-stats")
@require_roles("ADMIN")
def appointment_stats():
    start_date = parse_date(request.args.get("startDate"))
    end_date = parse_date(request.args.get("endDate"))
    if start_date >= end_date:
        return api_error(400, "INVALID_INPUT", "startDate 必须早于 endDate")

    params = [start_date, end_date]
    department_filter = ""
    if "departmentId" in request.args:
        params.append(parse_id(request.args["departmentId"]))
        department_filter = "AND dep.id = %s"

    with connect_mysql() as conn, conn.cursor() as cursor:
        cursor.execute(
            f"""
            SELECT DATE_SUB(s.schedule_date, INTERVAL WEEKDAY(s.schedule_date) DAY) AS weekStart,
                   CAST(dep.id AS CHAR) AS departmentId, dep.name AS departmentName,
                   COUNT(*) AS totalCount,
                   COUNT(CASE WHEN a.status = 'CANCELLED' THEN 1 END) AS cancelledCount
            FROM appointments a
            JOIN schedules s ON s.id = a.schedule_id
            JOIN doctors d ON d.id = s.doctor_id
            JOIN departments dep ON dep.id = d.department_id
            WHERE s.schedule_date >= %s AND s.schedule_date < %s
              {department_filter}
            GROUP BY weekStart, dep.id, dep.name
            ORDER BY weekStart, dep.id
            """,
            tuple(params),
        )
        rows = cursor.fetchall()

    for row in rows:
        row["weekStart"] = row["weekStart"].isoformat()
        row["cancelRate"] = row["cancelledCount"] / row["totalCount"]
    return {"data": rows}
