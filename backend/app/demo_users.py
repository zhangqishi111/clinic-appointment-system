from flask import current_app
from werkzeug.security import generate_password_hash


DEMO_IDENTITIES = {
    "patient_demo": {
        "userId": "1",
        "role": "PATIENT",
        "displayName": "演示患者",
        "patientId": "1",
        "doctorId": None,
    },
    "patient_demo_3": {
        "userId": "5",
        "role": "PATIENT",
        "displayName": "王患者",
        "patientId": "3",
        "doctorId": None,
    },
    "doctor_demo": {
        "userId": "2",
        "role": "DOCTOR",
        "displayName": "演示医生",
        "patientId": None,
        "doctorId": "7",
    },
    "admin_demo": {
        "userId": "3",
        "role": "ADMIN",
        "displayName": "演示管理员",
        "patientId": None,
        "doctorId": None,
    },
}


def find_user_by_username(username):
    """返回账号的密码哈希和 API 身份对象。"""
    if not current_app.config["DEMO_AUTH"]:
        return None

    identity = DEMO_IDENTITIES.get(username)
    if identity is None:
        return None

    if "clinic_demo_password_hash" not in current_app.extensions:
        current_app.extensions["clinic_demo_password_hash"] = (
            generate_password_hash(current_app.config["DEMO_PASSWORD"])
        )

    return {
        "password_hash": current_app.extensions["clinic_demo_password_hash"],
        "identity": identity,
    }
