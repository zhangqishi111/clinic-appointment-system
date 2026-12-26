"""只使用本机随机测试库，不修改演示库。"""
import os
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from app import create_app
from app.databases import connect_mysql
from dotenv import load_dotenv


@unittest.skipUnless(os.getenv("CLINIC_RUN_MYSQL_TESTS") == "1", "requires local MySQL")
class RegistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load_dotenv(Path(__file__).resolve().parents[1] / ".env")
        with patch.dict(os.environ, SECRET_KEY=secrets.token_hex(), DEMO_AUTH="1",
                        DEMO_PASSWORD=secrets.token_hex()):
            cls.app = create_app()
        cls.app.testing = True
        cls.addClassCleanup(cls.app.extensions["clinic_mongo"].close)
        config = cls.app.config
        if config["MYSQL_HOST"] not in ("127.0.0.1", "localhost", "::1"):
            raise RuntimeError("local MySQL only")
        config["MYSQL_DATABASE"] = None
        with cls.app.app_context():
            server = connect_mysql()
        cls.addClassCleanup(server.close)
        db = "clinic_test_" + secrets.token_hex(8)
        server.query("CREATE DATABASE " + db + " CHARACTER SET utf8mb4")
        cls.addClassCleanup(server.query, "DROP DATABASE " + db)
        server.select_db(db)
        config["MYSQL_DATABASE"] = db
        cls.db = server
        with server.cursor() as cur:
            for file in ("schema.sql", "seed.sql", "registration.sql"):
                src = (Path(__file__).parents[1] / "sql" / file).read_text(encoding="utf8")
                for statement in src.split(";"):
                    if statement.strip():
                        cur.execute(statement)

    def setUp(self):
        self.client = self.app.test_client()
        self.password = secrets.token_hex()
        self.doctor = dict(username="test_doc", password=self.password, displayName="测试医生",
                           role="DOCTOR", licenseNo="T-123", departmentId="3", title="医师")
        self.patient = dict(username="test_person", password=self.password, displayName="测试患者",
                            role="PATIENT", phone="13900001234")

    def login(self, client, data):
        return client.post("/api/auth/login", json=dict(username=data["username"],password=data["password"]))

    def admin(self):
        c = self.app.test_client()
        self.assertEqual(self.login(c, dict(username="admin_demo",
                         password=self.app.config["DEMO_PASSWORD"])).status_code, 200)
        return c

    def register(self, data):
        return self.client.post("/api/auth/register", json=data)

    def test_validation(self):
        for invalid in [dict(role="ADMIN"), dict(userId="3"), dict(phone="123"),
                        dict(username="!"), dict(password="short")]:
            self.assertEqual(self.register(self.patient | invalid).status_code, 400)
        self.assertEqual(self.login(self.client,dict(username="ADMIN_DEMO",password="clinic123")).status_code,401)
        self.assertEqual(self.client.get("/api/admin/doctor-applications").status_code,401)

    def test_patient(self):
        self.assertEqual(self.register(self.patient).status_code,201)
        self.assertEqual(self.register(self.patient).status_code,409)
        with self.db.cursor() as cur:
            cur.execute("SELECT password_hash FROM users WHERE username='test_person'")
            self.assertNotEqual(cur.fetchone()["password_hash"],self.password)
        with patch.dict(self.app.config,DEMO_AUTH=False):
            self.assertEqual(self.login(self.client,self.patient).json["data"]["role"],"PATIENT")
        self.assertEqual(self.client.get("/api/appointments/me").json["data"],[])
        self.assertEqual(self.client.get("/api/admin/doctor-applications").status_code,403)
        self.assertEqual(self.client.post("/api/admin/doctor-applications/9/review",
                                           json={"status":"APPROVED"}).status_code,403)

    def test_doctor_and_concurrent_review(self):
        self.assertEqual(self.register(self.doctor | dict(departmentId="999")).status_code,400)
        self.assertEqual(self.register(self.doctor | dict(licenseNo="LIC-内-0007")).status_code,409)
        self.assertEqual(self.register(self.doctor).status_code,201)
        self.assertEqual(self.register(self.doctor | dict(username="duplicate")).status_code,409)
        self.assertEqual(self.login(self.client,self.doctor | dict(password="wrong")).status_code,401)
        self.assertEqual(self.login(self.client,self.doctor).json["code"],"PENDING")
        admins=[self.admin(),self.admin()]
        rows=admins[0].get("/api/admin/doctor-applications?status=PENDING").json["data"]
        uid=next(r["userId"] for r in rows if r["username"]=="test_doc")
        url=f"/api/admin/doctor-applications/{uid}/review"
        with ThreadPoolExecutor(2) as pool:
            codes=list(pool.map(lambda c:c.post(url,json={"status":"APPROVED"}).status_code,admins))
        self.assertEqual(sorted(codes),[200,409])
        doctor=self.login(self.client,self.doctor).json["data"]
        self.assertTrue(doctor["doctorId"])
        self.assertEqual(self.client.get("/api/doctor/appointments?date=2026-12-25").json["data"],[])

    def test_rejection(self):
        doctor=self.doctor | dict(username="declined",licenseNo="X-456")
        self.assertEqual(self.register(doctor).status_code,201)
        admin=self.admin()
        rows=admin.get("/api/admin/doctor-applications").json["data"]
        uid=next(r["userId"] for r in rows if r["username"]=="declined")
        url=f"/api/admin/doctor-applications/{uid}/review"
        self.assertEqual(admin.post(url,json={"status":"REJECTED"}).status_code,400)
        self.assertEqual(admin.post(url,json={"status":"REJECTED","reason":"请核对资料"}).status_code,200)
        self.assertEqual(self.login(self.client,doctor).json["code"],"REJECTED")
        self.assertEqual(self.register(doctor | dict(username="corrected")).status_code,201)
