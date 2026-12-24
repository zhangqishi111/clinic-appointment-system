"""Run from backend with the project virtual environment and local demo data."""
import os
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

from app import create_app
from app.databases import medical_records


def main():
    load_dotenv(Path(__file__).with_name(".env"), encoding="utf-8-sig")
    app = create_app()
    if not app.config["DEMO_AUTH"]:
        raise RuntimeError("Set DEMO_AUTH=1 for the local demo.")
    app.config["MONGODB_DATABASE"] = "visit_test_" + uuid4().hex

    def login(username):
        client = app.test_client()
        result = client.post("/api/auth/login", json={
            "username": username, "password": os.environ["DEMO_PASSWORD"]
        })
        if result.status_code != 200:
            raise RuntimeError(f"Login failed for {username}")
        return client

    doctor = login("doctor_demo")
    patient = login("patient_demo_3")
    other = login("patient_demo")
    admin = login("admin_demo")
    url = "/api/appointments/1003/record"
    query = "/api/doctor/appointments?date=2026-12-"

    def check(case, actual, expected):
        if actual != expected:
            raise AssertionError(f"{case}: expected {expected!r}, got {actual!r}")
        print(f"{case} PASS {actual}")

    def listing(case, params, ids):
        r = doctor.get(query + params)
        check(case, r.status_code, 200)
        rows = r.json["data"]
        check(case, [row["appointmentId"] for row in rows], ids)
        return rows

    def error(case, response, status, code):
        check(case, (response.status_code, response.json["code"]), (status, code))

    listing("T01", "25", ["1003", "1002", "1004", "1001"])
    completed, = listing("T02", "25&status=COMPLETED", ["1003"])
    check("T02 time", (completed["startTime"], completed["endTime"]), ("09:30", "10:00"))
    listing("T03", "25&status=CANCELLED", ["1004"])
    listing("T04", "26", [])
    listing("T05", "28", ["1008"])
    error("T06", doctor.get(query + "32"), 400, "INVALID_INPUT")

    with app.app_context():
        records = medical_records()
    # Create a fresh collection before enabling cleanup. Never clear the demo collection.
    db = records.database
    db.create_collection(records.name)
    try:
        records.create_index("appointmentId", unique=True)
        r = patient.get(url)
        check("T07", (r.status_code, r.json), (200, {"data": None}))
        initial = "咳嗽三天"
        revised = "咳嗽已减轻，夜间好转"
        for case, text in [("T08", initial), ("T09", revised)]:
            r = doctor.put(url, json={"chiefComplaint": text})
            doc = records.find_one({"appointmentId": "1003"})
            check(case, (r.status_code, doc["chiefComplaint"], records.count_documents({})),
                  (200, text, 1))
        r = patient.get(url)
        check("T10", (r.status_code, r.json["data"]["chiefComplaint"]), (200, revised))
        result = app.test_cli_runner().invoke(args=["visits", "init-db"])
        check("T11", (result.exit_code, records.count_documents({}),
                      records.find_one({"appointmentId": "1003"})["chiefComplaint"]),
              (0, 1, revised))
        error("T12", app.test_client().get(url), 401, "UNAUTHENTICATED")
        error("T13", other.get(url), 403, "FORBIDDEN")
        error("T14", patient.put(url, json={"chiefComplaint": initial}), 403, "FORBIDDEN")
        error("T15", admin.get(url), 403, "FORBIDDEN")
        error("T16", doctor.get(url.replace("1003", "1007")), 403, "FORBIDDEN")
        error("T17", doctor.put(url.replace("1003", "1001"),
                                json={"chiefComplaint": initial}), 409, "INVALID_STATE")
        error("T18", doctor.put(url, json={}), 400, "INVALID_INPUT")
        error("T19", patient.get(url.replace("1003", "99999999")), 404, "NOT_FOUND")
    finally:
        records.drop()


if __name__ == "__main__":
    main()
