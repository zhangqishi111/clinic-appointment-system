"""患者注册与医生准入。批准前不创建可供排班的 doctors 行。"""
import re

from flask import Blueprint, g, request
from pymysql import MySQLError
from pymysql.err import IntegrityError
from werkzeug.security import generate_password_hash

from .auth import api_error, require_roles
from .booking import parse_id
from .booking_store import BookingError, transaction
from .databases import connect_mysql

registration = Blueprint("registration", __name__)


@registration.errorhandler(BookingError)
def reject(error):
    return api_error(error.status, error.code, str(error))


@registration.errorhandler(MySQLError)
def unavailable(error):
    return api_error(503, "DATABASE_UNAVAILABLE", "账号服务暂不可用，请稍后重试")


def invalid(message):
    raise BookingError(400, "INVALID_INPUT", message)


def value(data, key, limit, label):
    raw = data.get(key)
    if not isinstance(raw, str) or not raw.strip() or len(raw.strip()) > limit:
        invalid(f"{label}不能为空，最多 {limit} 个字符")
    return raw.strip()


@registration.get("/auth/departments")
def public_departments():
    with connect_mysql() as conn, conn.cursor() as cur:
        cur.execute("SELECT CAST(id AS CHAR) AS departmentId, name FROM departments ORDER BY id")
        return {"data": cur.fetchall()}


@registration.post("/auth/register")
def register():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or body.get("role") not in ("PATIENT", "DOCTOR"):
        invalid("仅允许患者和医生注册")
    role = body["role"]
    fields = {"username", "password", "displayName", "role"}
    fields |= {"phone"} if role == "PATIENT" else {"departmentId", "title", "licenseNo"}
    if set(body) != fields:
        invalid("请按注册身份提供完整信息")
    name = value(body, "displayName", 100, "姓名")
    username = value(body, "username", 32, "账号")
    if not re.fullmatch(r"[A-Za-z0-9_]{3,32}", username):
        invalid("账号为 3 至 32 位字母、数字或下划线")
    if re.fullmatch(r"(patient|doctor|admin)_demo(_[0-9]+)?", username.lower()):
        return api_error(409, "USERNAME_TAKEN", "该账号已被占用")
    password = body["password"]
    if not isinstance(password, str) or not 8 <= len(password) <= 128 or not password.strip():
        invalid("密码长度需为 8 至 128 位，不能全为空格")
    if role == "PATIENT":
        phone = value(body, "phone", 11, "手机号")
        if not re.fullmatch(r"1[3-9][0-9]{9}", phone):
            invalid("请输入有效的 11 位手机号")
    else:
        department = parse_id(body["departmentId"])
        title = value(body, "title", 64, "职称")
        license_no = value(body, "licenseNo", 64, "执业证号")
    password_hash = generate_password_hash(password)
    try:
        with transaction() as cur:
            cur.execute("""INSERT INTO users (username,password_hash,role,display_name)
                           VALUES (%s,%s,%s,%s)""", (username, password_hash, role, name))
            user_id = cur.lastrowid
            if role == "PATIENT":
                cur.execute("INSERT INTO patients (user_id,phone) VALUES (%s,%s)", (user_id, phone))
            else:
                cur.execute("SELECT id FROM departments WHERE id=%s", (department,))
                if not cur.fetchone():
                    invalid("所选科室不存在")
                cur.execute("SELECT id FROM doctors WHERE license_no=%s", (license_no,))
                if cur.fetchone():
                    raise BookingError(409, "LICENSE_TAKEN", "该执业证号已登记")
                cur.execute("""INSERT INTO doctor_applications
                               (user_id,department_id,title,license_no) VALUES (%s,%s,%s,%s)""",
                            (user_id, department, title, license_no))
    except IntegrityError as exc:
        if exc.args[0] != 1062:
            raise
        if "uk_application_license" in str(exc):
            return api_error(409, "LICENSE_TAKEN", "该执业证号已登记或正在审核")
        return api_error(409, "USERNAME_TAKEN", "该账号已被占用")
    return {"data": {"username": username, "role": role,
                     "status": "ACTIVE" if role == "PATIENT" else "PENDING"}}, 201


@registration.get("/admin/doctor-applications")
@require_roles("ADMIN")
def applications():
    status = request.args.get("status", "")
    if status not in ("", "PENDING", "APPROVED", "REJECTED"):
        invalid("审核状态无效")
    with connect_mysql() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT CAST(a.user_id AS CHAR) AS userId, u.username, u.display_name AS displayName,
                   dep.name AS departmentName, a.license_no AS licenseNo, a.title, a.status,
                   CAST(a.applied_at AS CHAR) AS appliedAt, a.reason,
                   CAST(a.reviewed_at AS CHAR) AS reviewedAt, reviewer.display_name AS reviewer
            FROM doctor_applications a
            JOIN users u ON a.user_id=u.id
            JOIN departments dep ON dep.id=a.department_id
            LEFT JOIN users reviewer ON reviewer.id=a.reviewed_by
            WHERE (%s='' OR a.status=%s)
            ORDER BY a.status, a.applied_at DESC, a.user_id DESC
        """, (status, status))
        return {"data": cur.fetchall()}


@registration.post("/admin/doctor-applications/<user_id>/review")
@require_roles("ADMIN")
def review(user_id):
    uid = parse_id(user_id)
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or body.get("status") not in ("APPROVED", "REJECTED"):
        invalid("请选择通过或驳回")
    status = body["status"]
    reason = value(body, "reason", 200, "驳回原因") if status == "REJECTED" else None
    try:
        with transaction() as cur:
            cur.execute("""SELECT status, department_id, title, license_no
                           FROM doctor_applications WHERE user_id=%s FOR UPDATE""", (uid,))
            row = cur.fetchone()
            if not row:
                raise BookingError(404, "NOT_FOUND", "申请不存在")
            if row["status"] != "PENDING":
                raise BookingError(409, "ALREADY_REVIEWED", "申请已处理，请刷新列表")
            if status == "APPROVED":
                cur.execute("""INSERT INTO doctors (user_id,department_id,license_no,title)
                               VALUES (%s,%s,%s,%s)""",
                            (uid, row["department_id"], row["license_no"], row["title"]))
            cur.execute("""UPDATE doctor_applications SET status=%s,reason=%s,
                           reviewed_by=%s,reviewed_at=NOW(6) WHERE user_id=%s""",
                        (status, reason, g.identity["userId"], uid))
    except IntegrityError as exc:
        if exc.args[0] != 1062:
            raise
        return api_error(409, "LICENSE_TAKEN", "医生账号或执业证号已登记")
    return {"data": {"userId": user_id, "status": status}}
