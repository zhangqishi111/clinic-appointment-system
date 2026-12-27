import secrets
import re
from pymysql import MySQLError
from datetime import datetime, timezone
from functools import wraps

from flask import Blueprint, current_app, g, request, session
from werkzeug.security import check_password_hash

from .demo_users import find_user_by_username as demo_user
from .databases import connect_mysql


auth = Blueprint("auth", __name__)


def api_error(status, code, message):
    return {"code": code, "message": message}, status


def session_store():
    return current_app.extensions["clinic_sessions"]


def require_roles(*allowed_roles):
    """检查会话，可选检查角色，并把身份放入 g.identity。"""
    def decorate(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            session_id = session.get("session_id")
            record = session_store().get(session_id)

            if record is None:
                return api_error(401, "UNAUTHENTICATED", "请先登录")

            if record["expires_at"] <= datetime.now(timezone.utc):
                session_store().pop(session_id, None)
                session.clear()
                return api_error(401, "UNAUTHENTICATED", "会话已过期")

            identity = record["identity"]
            if allowed_roles and identity["role"] not in allowed_roles:
                return api_error(403, "FORBIDDEN", "无权执行该操作")

            g.identity = identity
            return view(*args, **kwargs)

        return wrapped

    return decorate


def find_user_by_username(username):
    # 预置账号仅走 DEMO_AUTH，禁止使用种子脚本的公开样例口令登录。
    if not re.fullmatch(r"[a-zA-Z0-9_]{3,64}", username):
        return None
    if re.fullmatch(r"(patient|doctor|admin)_demo(_[0-9]+)?", username.lower()):
        return demo_user(username.lower())
    with connect_mysql() as conn, conn.cursor() as cur:
        cur.execute("""
            SELECT CAST(u.id AS CHAR) AS userId, u.display_name AS displayName,
                   u.role, u.password_hash, CAST(p.id AS CHAR) AS patientId,
                   CAST(d.id AS CHAR) AS doctorId, d.enabled, a.status, a.reason
            FROM users u
            LEFT JOIN patients p ON p.user_id=u.id
            LEFT JOIN doctors d ON d.user_id=u.id
            LEFT JOIN doctor_applications a ON a.user_id=u.id
            WHERE u.username=%s
        """, (username,))
        row = cur.fetchone()
    if not row:
        return None
    fields = ("userId", "displayName", "role", "patientId", "doctorId")
    return {"identity": {k: row[k] for k in fields}, "password_hash": row["password_hash"],
            "status": row["status"], "reason": row["reason"], "enabled": row["enabled"]}


@auth.post("/auth/login")
def login():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return api_error(400, "INVALID_INPUT", "请提供 JSON 请求体")

    username = body.get("username")
    password = body.get("password")
    if (
        not isinstance(username, str)
        or not username.strip()
        or not isinstance(password, str)
        or not password
    ):
        return api_error(400, "INVALID_INPUT", "请输入账号和密码")

    try:
        user = find_user_by_username(username.strip())
    except MySQLError:
        return api_error(503, "DATABASE_UNAVAILABLE", "账号服务暂不可用，请稍后重试")
    if user is None or not check_password_hash(user["password_hash"], password):
        return api_error(401, "INVALID_CREDENTIALS", "账号或密码错误")

    identity = user["identity"]
    if identity["role"] == "DOCTOR":
        if user.get("status") == "PENDING":
            return api_error(403, "PENDING", "医生申请待审核，通过后即可登录")
        if user.get("status") == "REJECTED":
            return api_error(403, "REJECTED", "申请已驳回：" + user["reason"] + "。请更换账号重新申请。")
        if not identity["doctorId"] or not user.get("enabled", True):
            return api_error(403, "DISABLED", "医生账号未启用")
    if identity["role"] == "PATIENT" and not identity["patientId"]:
        return api_error(403, "DISABLED", "未关联患者档案")

    session_store().pop(session.get("session_id"), None)
    session.clear()

    session_id = secrets.token_urlsafe(32)
    expires_at = (
        datetime.now(timezone.utc) + current_app.permanent_session_lifetime
    )
    session_store()[session_id] = {
        "identity": user["identity"],
        "expires_at": expires_at,
    }
    session["session_id"] = session_id
    session.permanent = True

    return {"data": user["identity"]}


@auth.get("/auth/me")
@require_roles()
def me():
    return {"data": g.identity}


@auth.post("/auth/logout")
def logout():
    session_store().pop(session.get("session_id"), None)
    session.clear()
    return "", 204