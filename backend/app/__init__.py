import os
from datetime import timedelta

from flask import Flask

from .auth import auth
from .booking import booking
from .databases import configure_databases
from .queries import queries
from .registration import registration
from .visits import visits


def create_app():
    app = Flask(__name__)

    secret_key = os.environ.get("SECRET_KEY")
    if not secret_key:
        raise RuntimeError("请先在 backend/.env 中设置 SECRET_KEY")

    demo_auth = os.environ.get("DEMO_AUTH") == "1"
    demo_password = os.environ.get("DEMO_PASSWORD", "")
    if demo_auth and not demo_password:
        raise RuntimeError("启用本地演示登录时，请设置 DEMO_PASSWORD")

    app.config.update(
        SECRET_KEY=secret_key,
        DEMO_AUTH=demo_auth,
        DEMO_PASSWORD=demo_password,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        SESSION_REFRESH_EACH_REQUEST=False,
    )

    # 单进程开发用的会话存储。退出时可以在服务端撤销会话。
    app.extensions["clinic_sessions"] = {}
    configure_databases(app)

    for module in (auth, booking, visits, queries, registration):
        app.register_blueprint(module, url_prefix="/api")

    @app.get("/api/health")
    def health():
        return {"data": {"status": "ok"}}

    return app
