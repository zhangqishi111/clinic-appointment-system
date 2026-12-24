import os

import pymysql
from flask import current_app
from pymongo import MongoClient


def configure_databases(app):
    app.config.update(
        MYSQL_HOST=os.getenv("MYSQL_HOST", "127.0.0.1"),
        MYSQL_PORT=int(os.getenv("MYSQL_PORT", "3306")),
        MYSQL_USER=os.getenv("MYSQL_USER", "clinic_app"),
        MYSQL_PASSWORD=os.getenv("MYSQL_PASSWORD", ""),
        MYSQL_DATABASE=os.getenv("MYSQL_DATABASE", "clinic_appointment"),
        MONGODB_DATABASE=os.getenv("MONGODB_DATABASE", "clinic_appointment"),
    )
    app.extensions["clinic_mongo"] = MongoClient(
        os.getenv("MONGODB_URI", "mongodb://127.0.0.1:27017"),
        connect=False,
        serverSelectionTimeoutMS=3000,
        timeoutMS=5000,
    )


def connect_mysql():
    config = current_app.config
    return pymysql.connect(
        host=config["MYSQL_HOST"],
        port=config["MYSQL_PORT"],
        user=config["MYSQL_USER"],
        password=config["MYSQL_PASSWORD"],
        database=config["MYSQL_DATABASE"],
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        connect_timeout=3,
        read_timeout=5,
        write_timeout=5,
        autocommit=True,
        init_command="SET time_zone = '+08:00'",
    )


def medical_records():
    client = current_app.extensions["clinic_mongo"]
    return client[current_app.config["MONGODB_DATABASE"]]["medical_records"]
