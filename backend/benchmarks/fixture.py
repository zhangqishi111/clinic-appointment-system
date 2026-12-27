"""Synthetic workload for a newly created, disposable database only."""

from datetime import date, datetime, time, timedelta
from pathlib import Path
from random import Random

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"
SEED = 20261225
PATIENTS = 20_000
DOCTORS = 100
DAYS = 180
DAY = date(2026, 12, 25)


def statements(filename):
    lines = (SQL_DIR / filename).read_text(encoding="utf8").splitlines()
    sql = "\n".join(line for line in lines if not line.lstrip().startswith("--"))
    return [part.strip() for part in sql.split(";") if part.strip()]


def populate(cur):
    for sql in statements("schema.sql"):
        cur.execute(sql)
    cur.executemany("INSERT INTO departments (id,name) VALUES (%s,%s)",
                    [(i, f"科室{i}") for i in range(1, 11)])
    cur.executemany("""
        INSERT INTO users (id,username,password_hash,role,display_name)
        VALUES (%s,%s,%s,%s,%s)
    """, [(i, f"user{i}", "disabled", "PATIENT" if i <= PATIENTS else "DOCTOR", f"模拟用户{i}")
          for i in range(1, PATIENTS + DOCTORS + 1)])
    cur.execute("""
        INSERT INTO patients (id,user_id,phone)
        SELECT id,id,CONCAT('138', LPAD(id, 8, '0')) FROM users WHERE role='PATIENT'
    """)
    cur.executemany("""
        INSERT INTO doctors (id,user_id,department_id,license_no,title)
        VALUES (%s,%s,%s,%s,%s)
    """, [(i, PATIENTS + i, (i - 1) % 10 + 1, f"license{i}", "医师")
          for i in range(1, DOCTORS + 1)])

    rng = Random(SEED)
    patients = range(1, PATIENTS + 1)
    for offset in range(1 - DAYS, 1):
        day = DAY + timedelta(days=offset)
        schedules, appointments = [], []
        for doctor in range(1, DOCTORS + 1):
            for hour in (11, 14):
                start = datetime.combine(day, time(hour))
                sid = (offset + DAYS - 1) * DOCTORS * 2 + len(schedules) + 1
                enabled = rng.random() >= 0.05
                occupied = rng.randint(0, 12)
                cancelled = rng.randint(0, 3)
                schedules.append((sid, doctor, day, start.time(), time(hour + 1),
                                  12, 12 - occupied, enabled))
                for n, patient in enumerate(rng.sample(patients, occupied + cancelled)):
                    status = "CANCELLED" if n < cancelled else ("BOOKED" if offset == 0 else "COMPLETED")
                    created = start - timedelta(hours=rng.randint(8, 168))
                    appointments.append((patient, sid, status, created,
                                         created + timedelta(hours=1) if n < cancelled else None,
                                         start if status == "COMPLETED" else None))
        cur.executemany("""
            INSERT INTO schedules
                (id,doctor_id,schedule_date,start_time,end_time,total_slots,remaining_slots,enabled)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, schedules)
        cur.executemany("""
            INSERT INTO appointments
                (patient_id,schedule_id,status,created_at,cancelled_at,completed_at)
            VALUES (%s,%s,%s,%s,%s,%s)
        """, appointments)
        if offset % 30 == 0:
            print(f"Loaded {DAYS + offset}/{DAYS} days", flush=True)


def audit(cur):
    cur.execute(statements("verify.sql")[5])
    checked, errors = cur.fetchone()
    if checked != DAYS * DOCTORS * 2 or errors != 0:
        raise ValueError(f"Invalid schedule balances: {checked=}, {errors=}")
    cur.execute("SELECT status, COUNT(*) FROM appointments GROUP BY status")
    counts = dict(cur.fetchall())
    cur.execute("SELECT COUNT(DISTINCT patient_id), COUNT(DISTINCT schedule_id) FROM appointments")
    patients, schedules = cur.fetchone()
    return dict(seed=SEED, patients=PATIENTS, doctors=DOCTORS, schedules=checked,
                mismatches=int(errors), appointments=sum(counts.values()), statuses=counts,
                patients_with_history=patients, empty_schedules=checked - schedules)
