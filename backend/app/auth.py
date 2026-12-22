import secrets
from datetime import datetime, timezone
from functools import wraps

from flask import Blueprint, current_app, g, request, session
from werkzeug.security import check_password_hash

from .demo_users import find_user_by_username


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

    user = find_user_by_username(username.strip())
    if user is None or not check_password_hash(user["password_hash"], password):
        return api_error(401, "INVALID_CREDENTIALS", "账号或密码错误")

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