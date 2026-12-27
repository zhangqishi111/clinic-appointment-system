"""Run with CLINIC_RUN_MYSQL_TESTS=1 on local MySQL. Uses a fresh random database."""

import json
import os
import secrets
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from dotenv import load_dotenv

from app import create_app
from app.databases import connect_mysql
from benchmarks.fixture import statements


def make_test_app():
    with patch.dict(os.environ, SECRET_KEY=secrets.token_hex(24), DEMO_AUTH="1",
                    DEMO_PASSWORD=secrets.token_hex(12), SESSION_COOKIE_SECURE="0"):
        app = create_app()
    app.testing = True
    return app


def login(app, name):
    client = app.test_client()
    response = client.post("/api/auth/login", json={
        "username": name, "password": app.config["DEMO_PASSWORD"],
    })
    if response.status_code != 200:
        raise AssertionError(response.get_json())
    return client


class InputTests(unittest.TestCase):
    def test_validation_before_database(self):
        app = make_test_app()
        self.addCleanup(app.extensions["clinic_mongo"].close)
        self.assertEqual(app.test_client().get("/api/departments").status_code, 401)
        patient = login(app, "patient_demo")
        self.assertEqual(patient.get("/api/admin/schedules").status_code, 403)
        for data in ({"scheduleId": "1", "patientId": "3"}, {"scheduleId": True},
                     {"scheduleId": "01"}, {"scheduleId": str(2**64)}, {}):
            response = patient.post("/api/appointments", json=data)
            self.assertEqual(response.status_code, 400)
        admin = login(app, "admin_demo")
        for data in ({"totalSlots": True}, {"enabled": 1}, {"remainingSlots": 1}, {}):
            self.assertEqual(admin.patch("/api/admin/schedules/1", json=data).status_code, 400)
        self.assertEqual(admin.get("/api/admin/schedules?date=2026-02-30").status_code, 400)


@unittest.skipUnless(os.getenv("CLINIC_RUN_MYSQL_TESTS") == "1", "requires local MySQL")
class BookingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load_dotenv(Path(__file__).resolve().parents[1] / ".env", encoding="utf-8-sig")
        cls.app = make_test_app()
        cls.addClassCleanup(cls.app.extensions["clinic_mongo"].close)
        config = cls.app.config
        if config["MYSQL_HOST"] not in ("localhost", "127.0.0.1", "::1"):
            raise RuntimeError("集成测试仅允许本机 MySQL")
        name = "clinic_test_" + secrets.token_hex(8)
        config["MYSQL_DATABASE"] = None
        with cls.app.app_context():
            server = connect_mysql()
        cls.addClassCleanup(server.close)
        with server.cursor() as cur:
            cur.execute(f"CREATE DATABASE {name} CHARACTER SET utf8mb4")
        # 仅删除本次成功创建的随机库，不接受外部传入的库名。
        cls.addClassCleanup(server.query, f"DROP DATABASE {name}")
        config["MYSQL_DATABASE"] = name
        server.select_db(name)
        with server.cursor() as cur:
            for script in ("schema.sql", "seed.sql"):
                sql = (Path(__file__).resolve().parents[1] / "sql" / script).read_text("utf8")
                # 两个初始化脚本只包含普通 DDL / DML。
                sql = "\n".join(line for line in sql.splitlines() if not line.lstrip().startswith("--"))
                for statement in sql.split(";"):
                    if statement.strip():
                        cur.execute(statement)
        cls.admin = login(cls.app, "admin_demo")
        cls.doctor = login(cls.app, "doctor_demo")
        cls.patient = login(cls.app, "patient_demo")
        cls.other = login(cls.app, "patient_demo_3")

    def setUp(self):
        self.clock = self.enterContext(patch("app.booking_store.now"))
        self.clock.return_value = datetime(2026, 12, 25, 10)

    def data(self, response, status=200):
        self.assertEqual(response.status_code, status, response.get_json())
        return response.get_json()["data"]

    def create(self, day, start="09:00", end="10:00", total=1):
        return self.admin.post("/api/admin/schedules", json={
            "date": day, "doctorId": "7", "startTime": start,
            "endTime": end, "totalSlots": total,
        })

    def reserve(self, key, client=None):
        return (client or self.patient).post("/api/appointments", json={"scheduleId": key})

    def remaining(self, day):
        rows = self.data(self.admin.get("/api/admin/schedules", query_string={"date": day}))
        return rows[0]["remainingSlots"]

    def test_catalog_and_ownership(self):
        self.assertEqual(self.data(self.patient.get("/api/departments"))[0]["departmentId"], "3")
        self.assertEqual(self.data(self.admin.get("/api/doctors?departmentId=3")),
                         [{"doctorId": "7", "doctorName": "演示医生"}])
        query = "/api/admin/schedules?departmentId=3&doctorId=7&date=2026-12-25&enabled=false"
        self.assertEqual([r["scheduleId"] for r in self.data(self.admin.get(query))], ["103"])
        completed = self.data(self.other.get("/api/appointments/me?status=COMPLETED"))
        self.assertEqual(completed[0]["appointmentId"], "1003")
        self.assertEqual(completed[0]["startTime"], "09:30")
        self.assertEqual(self.patient.post("/api/appointments/1003/cancel").status_code, 403)
        self.assertEqual(self.doctor.post("/api/appointments/1007/complete").status_code, 403)
        self.assertEqual(self.reserve("999999").status_code, 404)
        self.assertEqual(self.reserve("103").get_json()["code"], "INVALID_STATE")
        self.assertEqual(self.reserve("104").get_json()["code"], "INVALID_STATE")

    def test_overlap_and_reactivation(self):
        day = "2027-01-02"
        key = self.data(self.create(day), 201)["scheduleId"]
        path = "/api/admin/schedules/" + key
        self.assertEqual(self.create(day, "08:30", "09:30").get_json()["code"], "SCHEDULE_CONFLICT")
        self.data(self.create(day, "10:00", "11:00"), 201)
        self.assertFalse(self.data(self.admin.patch(path, json={"enabled": False}))["enabled"])
        self.data(self.create(day), 201)
        response = self.admin.patch(path, json={"enabled": True})
        self.assertEqual(response.get_json()["code"], "SCHEDULE_CONFLICT")

    def test_cancel_restore_and_rebook(self):
        day = "2027-01-03"
        key = self.data(self.create(day, total=3), 201)["scheduleId"]
        path = "/api/admin/schedules/" + key
        first = self.data(self.reserve(key), 201)["appointmentId"]
        self.assertEqual(self.reserve(key).get_json()["code"], "DUPLICATE_APPOINTMENT")
        self.data(self.reserve(key, self.other), 201)
        self.assertEqual(self.admin.patch(path, json={"totalSlots": 1}).status_code, 409)
        updated = self.data(self.admin.patch(path, json={"totalSlots": 4, "enabled": False}))
        self.assertEqual(updated["remainingSlots"], 2)
        self.assertEqual(self.reserve(key).status_code, 409)
        for _ in range(2):
            result = self.data(self.patient.post(f"/api/appointments/{first}/cancel"))
            self.assertEqual(result["status"], "CANCELLED")
        self.assertEqual(self.remaining(day), 3)
        self.data(self.admin.patch(path, json={"enabled": True}))
        self.assertNotEqual(self.data(self.reserve(key), 201)["appointmentId"], first)
        self.assertEqual(self.remaining(day), 2)

    def test_capacity_change_recounts_appointments(self):
        day = "2027-01-17"
        key = self.data(self.create(day, total=3), 201)["scheduleId"]
        path = "/api/admin/schedules/" + key
        cancelled = self.data(self.reserve(key), 201)["appointmentId"]
        self.data(self.patient.post(f"/api/appointments/{cancelled}/cancel"))
        completed = self.data(self.reserve(key), 201)["appointmentId"]
        self.data(self.reserve(key, self.other), 201)
        self.clock.return_value = datetime(2027, 1, 17, 9)
        self.data(self.doctor.post(f"/api/appointments/{completed}/complete"))

        # 明细含一次已预约、一次已完成、一次已取消。故意写入范围合法的错误余量。
        with self.app.app_context(), connect_mysql() as conn, conn.cursor() as cur:
            cur.execute("UPDATE schedules SET remaining_slots = 2 WHERE id = %s", (key,))
        rejected = self.admin.patch(path, json={"totalSlots": 1, "enabled": False})
        self.assertEqual(rejected.status_code, 409)
        self.assertEqual(rejected.get_json()["code"], "INVALID_STATE")
        row = self.data(self.admin.get("/api/admin/schedules", query_string={"date": day}))[0]
        self.assertEqual((row["totalSlots"], row["remainingSlots"], row["enabled"]), (3, 2, True))
        updated = self.data(self.admin.patch(path, json={"totalSlots": 4}))
        self.assertEqual((updated["totalSlots"], updated["remainingSlots"]), (4, 2))

    def test_role_profile_audit(self):
        audit = next(sql for sql in statements("verify.sql") if "roleProfileMismatches" in sql)
        with self.app.app_context(), connect_mysql() as conn, conn.cursor() as cur:
            cur.execute(audit)
            clean = cur.fetchone()
            self.assertEqual(clean["roleProfileMismatches"], 0)
            self.assertEqual(json.loads(clean["violatingUserIds"]), [])

            conn.begin()
            try:
                # 覆盖管理员带档案、双重绑定、角色错配及完全缺档。
                cur.execute("""
                    INSERT INTO patients (user_id, phone) VALUES (3, '13800000006'), (2, '13800000007')
                """)
                cur.execute("UPDATE users SET role = 'PATIENT' WHERE id = 8")
                cur.execute("UPDATE users SET role = 'DOCTOR' WHERE id = 1")
                cur.execute("""
                    INSERT INTO users (username, password_hash, role, display_name)
                    VALUES ('missing_profile', 'disabled', 'PATIENT', '缺档测试')
                """)
                missing = cur.lastrowid
                cur.execute(audit)
                bad = cur.fetchone()
                self.assertEqual(bad["roleProfileMismatches"], 5)
                self.assertCountEqual(json.loads(bad["violatingUserIds"]), [1, 2, 3, 8, missing])
            finally:
                conn.rollback()

    def test_start_boundary_and_terminal_state(self):
        day = "2027-01-04"
        key = self.data(self.create(day, total=2), 201)["scheduleId"]
        number = self.data(self.reserve(key), 201)["appointmentId"]
        path = "/api/appointments/" + number
        self.assertEqual(self.doctor.post(path + "/complete").status_code, 409)
        self.clock.return_value = datetime(2027, 1, 4, 9)
        self.assertEqual(self.reserve(key, self.other).status_code, 409)
        self.assertEqual(self.patient.post(path + "/cancel").status_code, 409)
        self.data(self.admin.patch("/api/admin/schedules/" + key, json={"enabled": False}))
        self.assertEqual(self.data(self.doctor.post(path + "/complete"))["status"], "COMPLETED")
        self.assertEqual(self.doctor.post(path + "/complete").status_code, 409)
        self.assertEqual(self.patient.post(path + "/cancel").status_code, 409)
        self.assertEqual(self.remaining(day), 1)

    def test_insert_failure_rolls_back_slot(self):
        day = "2027-01-05"
        key = self.data(self.create(day), 201)["scheduleId"]
        # 模拟会话引用了不存在的患者，强制在已扣号后触发真实外键异常。
        with patch("app.booking.identity_id", return_value=999999):
            self.assertEqual(self.reserve(key).status_code, 503)
        self.assertEqual(self.remaining(day), 1)
        self.data(self.reserve(key), 201)

    def race(self, requests):
        ready = Barrier(len(requests), timeout=10)

        def send(call):
            ready.wait()
            return call()

        with ThreadPoolExecutor(max_workers=len(requests)) as pool:
            return list(pool.map(send, requests))

    def test_stale_read_counterexample(self):
        # 反例仅限随机测试库：两个事务先普通读，再各自写回旧值减一。
        key = self.data(self.create("2027-01-16"), 201)["scheduleId"]
        with self.app.app_context(), connect_mysql() as first, connect_mysql() as second:
            with first.cursor() as a, second.cursor() as b:
                def read_slots(cur):
                    cur.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                    cur.execute("START TRANSACTION")
                    cur.execute("SELECT remaining_slots FROM schedules WHERE id=%s", (key,))
                    return cur.fetchone()["remaining_slots"]

                def stale_write(cur, patient, remaining):
                    cur.execute("UPDATE schedules SET remaining_slots=%s WHERE id=%s",
                                (remaining - 1, key))
                    cur.execute("INSERT INTO appointments (patient_id,schedule_id) VALUES (%s,%s)",
                                (patient, key))

                left, right = read_slots(a), read_slots(b)
                self.assertEqual((left, right), (1, 1))
                stale_write(a, 1, left)
                first.commit()
                try:
                    stale_write(b, 3, right)
                    b.execute("""
                        SELECT total_slots, remaining_slots,
                               (SELECT COUNT(*) FROM appointments WHERE schedule_id=%s) AS booked
                        FROM schedules WHERE id=%s
                    """, (key, key))
                    self.assertEqual(b.fetchone(), {"total_slots": 1, "remaining_slots": 0, "booked": 2})
                finally:
                    second.rollback()  # 观察完即回滚，不提交超订状态。

    def test_race_last_slot(self):
        day = "2027-01-06"
        key = self.data(self.create(day), 201)["scheduleId"]
        responses = self.race([lambda: self.reserve(key), lambda: self.reserve(key, self.other)])
        self.assertCountEqual([r.status_code for r in responses], [201, 409])
        rejected = next(r for r in responses if r.status_code == 409)
        self.assertEqual(rejected.get_json()["code"], "NO_SLOTS")
        self.assertEqual(self.remaining(day), 0)
        rows = [row for client in (self.patient, self.other)
                for row in self.data(client.get("/api/appointments/me"))
                if row["scheduleId"] == key]
        self.assertEqual(len(rows), 1)

    def test_race_first_schedule(self):
        day = "2027-01-07"
        second = login(self.app, "admin_demo")
        responses = self.race([
            lambda: self.create(day),
            lambda: second.post("/api/admin/schedules", json={
                "doctorId": "7", "date": day, "startTime": "09:30",
                "endTime": "10:30", "totalSlots": 1,
            }),
        ])
        self.assertCountEqual([r.status_code for r in responses], [201, 409])
        rejected = next(r for r in responses if r.status_code == 409)
        self.assertEqual(rejected.get_json()["code"], "SCHEDULE_CONFLICT")

    def test_last_slot_100_requests(self):
        # 模拟两位患者反复提交，并非 100 个不同账号。每个线程独立使用测试客户端。
        day = "2027-01-15"
        key = self.data(self.create(day), 201)["scheduleId"]
        cookie = self.app.config["SESSION_COOKIE_NAME"]
        tokens = [c.get_cookie(cookie).value for c in (self.patient, self.other)]

        def send(index):
            client = self.app.test_client()
            client.set_cookie(cookie, tokens[index % 2])
            response = self.reserve(key, client)
            return response.status_code, response.get_json().get("code", "SUCCESS")

        with ThreadPoolExecutor(max_workers=20) as pool:
            outcomes = Counter(pool.map(send, range(100)))
        self.assertEqual(outcomes, {(201, "SUCCESS"): 1, (409, "NO_SLOTS"): 99})
        with self.app.app_context(), connect_mysql() as conn, conn.cursor() as cur:
            cur.execute("""
                SELECT remaining_slots,
                       (SELECT COUNT(*) FROM appointments WHERE schedule_id = %s) AS bookings
                FROM schedules WHERE id = %s
            """, (key, key))
            self.assertEqual(cur.fetchone(), {"remaining_slots": 0, "bookings": 1})

    def test_concurrent_cancellations_restore_once(self):
        day = "2027-01-08"
        key = self.data(self.create(day, total=2), 201)["scheduleId"]
        number = self.data(self.reserve(key), 201)["appointmentId"]
        self.data(self.reserve(key, self.other), 201)
        second = login(self.app, "patient_demo")
        path = f"/api/appointments/{number}/cancel"
        responses = self.race([lambda: self.patient.post(path), lambda: second.post(path)])
        for response in responses:
            self.assertEqual(self.data(response)["status"], "CANCELLED")
        self.assertEqual(self.remaining(day), 1)

    def test_disabled_doctor(self):
        with self.app.app_context(), connect_mysql() as conn, conn.cursor() as cur:
            cur.execute("UPDATE doctors SET enabled = 0 WHERE id = 7")
            try:
                self.assertEqual(self.data(self.admin.get("/api/doctors?departmentId=3")), [])
                self.assertEqual(self.create("2027-01-09").get_json()["code"], "INVALID_STATE")
            finally:
                cur.execute("UPDATE doctors SET enabled = 1 WHERE id = 7")
