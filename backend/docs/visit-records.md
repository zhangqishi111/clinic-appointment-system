# 组员 3 接口与联调说明

接口沿用项目的[登录与会话约定](../../README.md#登录与会话)和 [MySQL 接口契约](mysql-contract.md#4-api-交付边界)。通过 `POST /api/auth/login` 登录后，调用以下接口时带上同一会话的 Cookie。后端从会话获取患者或医生身份。

## 接口一览

| 方法与路径 | 角色 | 请求参数 | 成功响应 |
| --- | --- | --- | --- |
| `GET /api/doctor/appointments` | 医生 | `date` 必填，`status` 可选 | HTTP 200，`data` 为当前医生的接诊清单 |
| `GET /api/appointments/{id}/record` | 本人预约的患者、负责该预约的医生 | 路径参数 `id` 为预约 ID | HTTP 200，`data` 为记录对象或 `null` |
| `PUT /api/appointments/{id}/record` | 负责该预约的医生 | 路径参数 `id`、JSON 请求体 | HTTP 200，`data` 为保存后的记录对象 |

### 查询医生接诊清单

`GET /api/doctor/appointments?date=2026-12-25&status=COMPLETED`

| 查询参数 | 必填 | 说明 |
| --- | --- | --- |
| `date` | 是 | 排班日期，格式为 `YYYY-MM-DD`，业务时区为 `Asia/Shanghai` |
| `status` | 否 | `BOOKED`、`CANCELLED` 或 `COMPLETED`。省略时返回该日期的所有状态 |

查询范围由会话中的 `doctorId` 决定。结果按排班开始时间、预约 ID 升序排列。预约 ID 返回十进制字符串，排班时间格式为 `HH:mm`。无匹配结果时返回 `{"data":[]}`。

以下以预约 1003 展示一条清单数据。

```json
{
  "data": [
    {
      "appointmentId": "1003",
      "patientName": "王患者",
      "date": "2026-12-25",
      "startTime": "11:00",
      "endTime": "11:30",
      "status": "COMPLETED"
    }
  ]
}
```

### 读取就诊记录

`GET /api/appointments/1003/record`

路径中的 `id` 是预约 ID 的十进制字符串。后端先在 MySQL 校验预约存在和归属。预约已完成时，再按 `appointmentId` 从 MongoDB 读取记录。授权范围内的预约尚未完成或没有就诊记录时，返回 HTTP 200 和 `{"data":null}`。

### 新增或修改就诊记录

`PUT /api/appointments/1003/record`

负责该预约的医生可以为状态为 `COMPLETED` 的预约保存记录。首次保存新增文档，再次保存更新同一文档，两种操作均返回 HTTP 200。请求体使用 `Content-Type: application/json`。

| JSON 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `chiefComplaint` | 字符串 | 是 | 去除首尾空白后须有内容 |
| `examItems` | 字符串数组 | 否 | 每项须有内容。允许空数组，省略时保存为 `[]` |
| `followUpNotes` | 字符串 | 否 | 随访备注，省略时保存为空字符串 |

```json
{
  "chiefComplaint": "咳嗽减轻",
  "examItems": [],
  "followUpNotes": "继续观察"
}
```

保存后返回以下结构。读取已填写记录时也返回相同结构。

```json
{
  "data": {
    "appointmentId": "1003",
    "chiefComplaint": "咳嗽减轻",
    "examItems": [],
    "followUpNotes": "继续观察"
  }
}
```

### 错误码

错误响应格式为 `{"code":"FORBIDDEN","message":"无权访问该预约的就诊记录"}`。

| HTTP 状态 | 错误码 | 使用场景 |
| --- | --- | --- |
| 400 | `INVALID_INPUT` | 日期缺失或格式不合法、状态无效、预约 ID 无效或保存请求体不符合字段要求 |
| 401 | `UNAUTHENTICATED` | 未登录或会话已过期 |
| 403 | `FORBIDDEN` | 角色或预约归属不匹配，或当前医生身份未关联医生 |
| 404 | `NOT_FOUND` | 请求的预约不存在 |
| 409 | `INVALID_STATE` | 医生尝试对 `BOOKED` 或 `CANCELLED` 预约保存记录 |
| 503 | `DATABASE_UNAVAILABLE` | 访问所需的数据库失败 |

## 部署与运行

| 组件 | 本地实测环境 |
| --- | --- |
| 操作系统和 Python | Windows 11、Python 3.13.5 |
| 后端依赖 | Flask 3.1.3、python-dotenv 1.2.4、PyMySQL 1.2.4、PyMongo 4.20.3 |
| MySQL 8.0.45 | `127.0.0.1:3306`，库名 `clinic_appointment` |
| MongoDB 9.0.9 | `127.0.0.1:27017`，库名 `clinic_visit_3306`，集合 `medical_records` |
| Flask | `http://127.0.0.1:5002`，接口统一使用 `/api` 前缀 |

### MySQL 数据初始化

确认本机 MySQL 和 MongoDB 服务已启动。从仓库根目录启动 MySQL 客户端并以管理员账号连接 `3306`。空库按以下顺序建表和导入样例。用相对路径可以避免 Windows MySQL 客户端读取含中文的绝对路径失败。

```sql
CREATE DATABASE IF NOT EXISTS clinic_appointment
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE clinic_appointment;
source backend/sql/schema.sql
source backend/sql/seed.sql
SELECT id, patient_id, schedule_id, status FROM appointments WHERE id = 1003;
```

原来的 `schema.sql` 在 MySQL 8.0.45 从空库创建 `appointments` 表时会报 `1215 Cannot add foreign key constraint`。原因是原来的生成列依赖了两个配置级联更新的外键字段。本地已修改 [schema.sql](../sql/schema.sql)，让生成列 `active_booking` 只依赖 `status`，并用 `(patient_id, schedule_id, active_booking)` 建立联合唯一索引。修改后实测从空库创建了 6 张表并导入 8 条预约。预约 1003 的患者 ID 为 3，排班 ID 为 101，状态为 `COMPLETED`。小组从空库部署时，请使用包含这项修复的建表脚本。

后端使用项目库的专用账号。接诊清单与就诊记录接口需要查询 `appointments`、`schedules`、`patients` 和 `users`。MongoDB 连接需要能创建索引并读写 `medical_records` 集合。

### 后端依赖与连接配置

从仓库根目录打开 PowerShell，已有虚拟环境时可直接安装依赖。

```powershell
Set-Location backend
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

在本地 `backend/.env` 填写下面的配置。示例中的账号、密码和会话密钥使用本机实际值，`SECRET_KEY` 可用 `python -c "import secrets; print(secrets.token_hex(32))"` 生成。

```dotenv
SECRET_KEY=<本地生成的会话密钥>
DEMO_AUTH=1
DEMO_PASSWORD=<本地演示登录密码>
SESSION_COOKIE_SECURE=0
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=<本地项目数据库账号>
MYSQL_PASSWORD=<本地项目数据库密码>
MYSQL_DATABASE=clinic_appointment
MONGODB_URI=mongodb://127.0.0.1:27017
MONGODB_DATABASE=clinic_visit_3306
```

### MongoDB 初始化与后端启动

在 `backend` 目录运行初始化命令。它会在 MySQL 中核对已完成的预约 1003，在 MongoDB 为 `appointmentId` 创建唯一索引并导入模拟记录。重复执行会保留该预约已保存的记录。初始化成功后再启动 Flask。

```powershell
.\.venv\Scripts\python.exe -m flask --app app visits init-db
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe -m flask --app app run --host 127.0.0.1 --port 5002
}
```

访问 `http://127.0.0.1:5002/api/health`，实测返回 `{"data":{"status":"ok"}}`。接口演示使用 `doctor_demo`（医生 7）和 `patient_demo_3`（患者 3），两者均使用本地 `DEMO_PASSWORD`。

## 联调验收

启用演示登录后，分别使用医生会话和患者会话执行下面的用例。

| 操作 | 预期结果 |
| --- | --- |
| `doctor_demo` 查询 `2026-12-25` 的 `COMPLETED` 接诊清单 | 列表包含预约 `1003` |
| `doctor_demo` 查询 `2026-12-28` 的清单 | 样例数据返回预约 `1008` |
| `doctor_demo` 查询 `2026-12-25` 的 `CANCELLED` 清单 | 样例数据返回预约 `1004` |
| 患者调用医生接诊清单 | HTTP 403 |
| 医生为本人负责且尚未填写记录的已完成预约首次保存，再用同一预约 ID 修改 | 两次均返回 HTTP 200，同一预约仅保留一份记录 |
| `patient_demo_3` 查看预约 1003 | HTTP 200，返回 `appointmentId` 为 `"1003"` 的记录 |
| 有权限的用户查看尚未填写的记录 | HTTP 200，返回 `{"data":null}` |
| `patient_demo` 查看预约 1003 的记录 | HTTP 403 |
| `doctor_demo` 向仍为 `BOOKED` 的预约 1001 写记录 | HTTP 409 |
