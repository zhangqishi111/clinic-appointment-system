"""Exercise verify.sql against the registration API and malformed profile data."""

import json
import os
import secrets
import unittest
from pathlib import Path
from unittest.mock import patch

from dotenv import load_dotenv
from pymysql import MySQLError

from app import create_app
from app.databases import connect_mysql
from benchmarks.fixture import statements


@unittest.skipUnless(os.getenv("CLINIC_RUN_MYSQL_TESTS") == "1", "requires local MySQL")
class RegistrationAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load_dotenv(Path(__file__).resolve().parents[1] / ".env", encoding="utf-8-sig")
        with patch.dict(os.environ, SECRET_KEY=secrets.token_hex(), DEMO_AUTH="1",
                        DEMO_PASSWORD=secrets.token_hex(), SESSION_COOKIE_SECURE="0"):
            cls.app = create_app()
        cls.app.testing = True
        cls.addClassCleanup(cls.app.extensions["clinic_mongo"].close)
        config = cls.app.config
        if config["MYSQL_HOST"] not in ("localhost", "127.0.0.1", "::1"):
            raise RuntimeError("local MySQL only")
        config["MYSQL_DATABASE"] = None
        with cls.app.app_context():
            cls.db = connect_mysql()
        cls.addClassCleanup(cls.db.close)
        name = "clinic_test_" + secrets.token_hex(8)
        cls.db.query("CREATE DATABASE " + name + " CHARACTER SET utf8mb4")
        cls.addClassCleanup(cls.db.query, "DROP DATABASE " + name)
        cls.db.select_db(name)
        config["MYSQL_DATABASE"] = name
        with cls.db.cursor() as cur:
            for script in ("schema.sql", "seed.sql"):
                for sql in statements(script):
                    cur.execute(sql)
        cls.audit = next(sql for sql in statements("verify.sql") if "roleProfileMismatches" in sql)

    def assert_violations(self, *expected):
        with self.db.cursor() as cur:
            cur.execute(self.audit)
            result = cur.fetchone()
        self.assertCountEqual(json.loads(result["violatingUserIds"]), expected)
        self.assertEqual(result["roleProfileMismatches"], len(expected))

    def test_patient_phone_required_but_not_unique(self):
        self.db.begin()
        self.addCleanup(self.db.rollback)
        with self.db.cursor() as cur:
            for invalid, code in [(None, 1048), ("", 3819), ("   ", 3819)]:
                with self.subTest(phone=invalid):
                    with self.assertRaises(MySQLError) as error:
                        cur.execute("UPDATE patients SET phone=%s WHERE id=1", (invalid,))
                    self.assertEqual(error.exception.args[0], code)
            cur.execute("UPDATE patients SET phone='13900001234' WHERE id IN (1, 2)")
            self.assertEqual(cur.rowcount, 2)

    def test_registration_and_review_lifecycle(self):
        client = self.app.test_client()
        admin = self.app.test_client()
        login = admin.post("/api/auth/login", json={
            "username": "admin_demo", "password": self.app.config["DEMO_PASSWORD"],
        })
        self.assertEqual(login.status_code, 200)
        self.assert_violations()
        common = dict(password=secrets.token_hex(12), displayName="验收用户")
        patient = client.post("/api/auth/register", json=dict(
            common, role="PATIENT", username="audit_patient", phone="13800002345"))
        self.assertEqual(patient.status_code, 201, patient.json)
        self.assert_violations()

        # A rejection releases the license. Both application rows remain after reapplying.
        for user, status in [("audit_first", "REJECTED"), ("audit_retry", "APPROVED")]:
            response = client.post("/api/auth/register", json=dict(
                common, role="DOCTOR", username=user, departmentId="3",
                licenseNo="AUDIT-01", title="医师"))
            self.assertEqual(response.status_code, 201, response.json)
            self.assertEqual(response.json["data"]["status"], "PENDING")
            self.assert_violations()
            with self.db.cursor() as cur:
                cur.execute("SELECT id FROM users WHERE username=%s", (user,))
                uid = cur.fetchone()["id"]
            body = {"status": status}
            if status == "REJECTED":
                body["reason"] = "请核对资料"
            review = admin.post(f"/api/admin/doctor-applications/{uid}/review", json=body)
            self.assertEqual(review.status_code, 200, review.json)
            self.assert_violations()

    def test_invalid_application_and_profile_combinations(self):
        self.db.begin()
        self.addCleanup(self.db.rollback)
        with self.db.cursor() as cur:
            # Seeded doctors 2 and 8 already have profiles. Accounts 1 and 3 are patient/admin.
            cur.execute("""INSERT INTO doctor_applications
                           (user_id,department_id,license_no,title,status,reviewed_by,reviewed_at,reason)
                           VALUES (2,3,'early','医师','PENDING',NULL,NULL,NULL),
                                  (8,3,'rejected','医师','REJECTED',3,NOW(),'退回'),
                                  (1,3,'patient','医师','PENDING',NULL,NULL,NULL),
                                  (3,3,'admin','医师','PENDING',NULL,NULL,NULL)""")
            self.assert_violations(1, 2, 3, 8)
            cur.execute("""INSERT INTO users (username,password_hash,role,display_name)
                           VALUES ('audit_missing','disabled','DOCTOR','缺少档案')""")
            missing = cur.lastrowid
            self.assert_violations(1, 2, 3, 8, missing)
            cur.execute("""INSERT INTO doctor_applications
                           (user_id,department_id,license_no,title,status,reviewed_by,reviewed_at)
                           VALUES (%s,3,'missing','医师','APPROVED',3,NOW())""", (missing,))
            self.assert_violations(1, 2, 3, 8, missing)
            cur.execute("""INSERT INTO doctors (user_id,department_id,license_no,title)
                           VALUES (%s,3,'missing','医师')""", (missing,))
            self.assert_violations(1, 2, 3, 8)
            cur.execute("UPDATE doctor_applications SET reviewed_by=5 WHERE user_id=%s", (missing,))
            self.assert_violations(1, 2, 3, 8, missing)
