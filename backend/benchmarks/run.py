"""From backend: python -m benchmarks.run --port PORT --output NEW_DIRECTORY."""

import argparse
import getpass
import json
import math
import os
import platform
import secrets
from importlib.metadata import version
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter_ns

import pymysql

from .fixture import SEED, audit, populate
from .workload import check_equivalence, queries

WARMUPS = 5
RUNS = 50

# Sequential changes to ONE isolated dataset. Never drop a constraint.
PHASES = {
    "minimal": [
        "ALTER TABLE doctors ADD KEY fk_dep(department_id), DROP KEY idx_doctors_department_enabled",
        """ALTER TABLE schedules ADD KEY fk_doc(doctor_id),
           DROP KEY idx_schedules_available, DROP KEY idx_schedules_doctor_date""",
        """ALTER TABLE appointments ADD KEY fk_sched(schedule_id),
           DROP KEY idx_appointments_schedule_status, DROP KEY idx_appointments_patient_status""",
    ],
    "single": [
        "ALTER TABLE schedules ADD KEY by_date(schedule_date)",
        "ALTER TABLE appointments ADD KEY by_status(status)",
    ],
    "original": [
        """ALTER TABLE doctors DROP KEY fk_dep,
           ADD KEY idx_doctors_department_enabled(department_id, enabled, id)""",
        """ALTER TABLE schedules DROP KEY fk_doc, DROP KEY by_date,
           ADD KEY idx_schedules_available(schedule_date, enabled, doctor_id, start_time),
           ADD KEY idx_schedules_doctor_date(doctor_id, schedule_date, start_time)""",
        """ALTER TABLE appointments DROP KEY fk_sched, DROP KEY by_status,
           ADD KEY idx_appointments_patient_status(patient_id, status, created_at),
           ADD KEY idx_appointments_schedule_status(schedule_id, status)""",
    ],
    "cover": [
        """ALTER TABLE appointments DROP KEY idx_appointments_patient_status,
           ADD KEY idx_appointments_patient_status(patient_id, status, schedule_id)""",
    ],
}


def measure(cur, workload, expected):
    samples = {name: [] for name in workload}
    rng = Random(SEED)
    for i in range(WARMUPS + RUNS):
        order = list(workload)
        rng.shuffle(order)
        for name in order:
            start = perf_counter_ns()
            cur.execute(workload[name])
            rows = cur.fetchall()
            elapsed = perf_counter_ns() - start
            key = "available" if name == "live" else name.replace("active_key", "duplicate")
            if bool(rows) == name.endswith("_miss") or expected.setdefault(key, rows) != rows:
                raise ValueError(f"Unexpected or inconsistent results: {name}")
            if i >= WARMUPS:
                samples[name].append(elapsed)

    results = {}
    for name, times in samples.items():
        sql = workload[name]
        row_count = cur.execute(sql)
        cur.execute("EXPLAIN " + sql)
        access = [(row[2], row[4], row[6]) for row in cur.fetchall()]
        cur.execute("EXPLAIN ANALYZE " + sql)
        plan = cur.fetchone()[0].strip().splitlines()
        results[name] = dict(rows=row_count, median_ms=median(times) / 1e6,
                             p95_ms=sorted(times)[math.ceil(0.95 * RUNS) - 1] / 1e6,
                             access=access, plan=plan, samples_ns=times)
    return results


def experiment(cur):
    populate(cur)
    counts = audit(cur)
    print(counts, flush=True)
    workload = queries(cur)
    counts["available_per_department"] = check_equivalence(cur, workload)
    cur.execute("""SELECT VERSION(), @@innodb_buffer_pool_size, @@time_zone,
                          @@transaction_isolation, @@log_bin""")
    mysql, pool, zone, isolation, binlog = cur.fetchone()
    env = dict(mysql=mysql, buffer_pool_bytes=pool, time_zone=zone, isolation=isolation,
               binlog=binlog, python=platform.python_version(), os=platform.system(),
               pymysql=version("PyMySQL"), warmups=WARMUPS, runs=RUNS)
    expected = {}
    results = {}
    for phase, changes in PHASES.items():
        for ddl in changes:
            cur.execute(ddl)
        cur.execute("ANALYZE TABLE doctors, schedules, appointments, patients, users, departments")
        if any(row[-1] != "OK" for row in cur.fetchall()):
            raise RuntimeError("ANALYZE failed")
        results[phase] = measure(cur, workload, expected)
        print(phase, {k: round(v["median_ms"], 4) for k, v in results[phase].items()}, flush=True)
    final = audit(cur)
    final["available_per_department"] = check_equivalence(cur, workload)
    if final != counts:
        raise ValueError("Data changed during benchmark")
    return dict(environment=env, fixture=counts, queries=workload, results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--user", default=os.getenv("MYSQL_USER", "clinic_bench"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    password = os.getenv("MYSQL_PASSWORD") or getpass.getpass("Local MySQL password: ")
    db = "clinic_bench_" + secrets.token_hex(8)
    with pymysql.connect(host="127.0.0.1", port=args.port, user=args.user,
                         password=password, charset="utf8mb4", autocommit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE {db} CHARACTER SET utf8mb4")
            try:
                conn.select_db(db)
                report = experiment(cur)
                (args.output / "results.json").write_text(
                    json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
            finally:
                cur.execute(f"DROP DATABASE {db}")


if __name__ == "__main__":
    main()
