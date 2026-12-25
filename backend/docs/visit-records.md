# 组员 3 接口与联调说明

接口沿用项目的[登录与会话约定](../../README.md#登录与会话)和 [MySQL 接口契约](mysql-contract.md#4-api-交付边界)。通过 `POST /api/auth/login` 登录后，调用以下接口时带上同一会话的 Cookie。后端从会话获取患者或医生身份。

首次接入前端请从[前端本地联调（Windows）](#前端本地联调windows)开始。

## 接口一览

| 方法与路径                            | 角色                             | 请求参数                       | 成功响应                                 |
| ------------------------------------- | -------------------------------- | ------------------------------ | ---------------------------------------- |
| `GET /api/doctor/appointments`      | 医生                             | `date` 必填，`status` 可选 | HTTP 200，`data` 为当前医生的接诊清单  |
| `GET /api/appointments/{id}/record` | 本人预约的患者、负责该预约的医生 | 路径参数 `id` 为预约 ID      | HTTP 200，`data` 为记录对象或 `null` |
| `PUT /api/appointments/{id}/record` | 负责该预约的医生                 | 路径参数 `id`、JSON 请求体   | HTTP 200，`data` 为保存后的记录对象    |

### 查询医生接诊清单

`GET /api/doctor/appointments?date=2026-12-25&status=COMPLETED`

| 查询参数   | 必填 | 说明                                                                   |
| ---------- | ---- | ---------------------------------------------------------------------- |
| `date`   | 是   | 排班日期，格式为 `YYYY-MM-DD`，业务时区为 `Asia/Shanghai`          |
| `status` | 否   | `BOOKED`、`CANCELLED` 或 `COMPLETED`。省略时返回该日期的所有状态 |

查询范围由会话中的 `doctorId` 决定。结果按排班开始时间、预约 ID 升序排列。预约 ID 返回十进制字符串，排班时间格式为 `HH:mm`。无匹配结果时返回 `{"data":[]}`。

以下以预约 1003 展示一条清单数据。

```json
{
  "data": [
    {
      "appointmentId": "1003",
      "patientName": "王患者",
      "date": "2026-12-25",
      "startTime": "09:30",
      "endTime": "10:00",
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

| JSON 字段          | 类型       | 必填 | 说明                                          |
| ------------------ | ---------- | ---- | --------------------------------------------- |
| `chiefComplaint` | 字符串     | 是   | 去除首尾空白后须有内容                        |
| `examItems`      | 字符串数组 | 否   | 每项须有内容。允许空数组，省略时保存为 `[]` |
| `followUpNotes`  | 字符串     | 否   | 随访备注，省略时保存为空字符串                |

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

| HTTP 状态 | 错误码                   | 使用场景                                                               |
| --------- | ------------------------ | ---------------------------------------------------------------------- |
| 400       | `INVALID_INPUT`        | 日期缺失或格式不合法、状态无效、预约 ID 无效或保存请求体不符合字段要求 |
| 401       | `UNAUTHENTICATED`      | 未登录或会话已过期                                                     |
| 403       | `FORBIDDEN`            | 角色或预约归属不匹配，或当前医生身份未关联医生                         |
| 404       | `NOT_FOUND`            | 请求的预约不存在                                                       |
| 409       | `INVALID_STATE`        | 医生尝试对 `BOOKED` 或 `CANCELLED` 预约保存记录                    |
| 503       | `DATABASE_UNAVAILABLE` | 访问所需的数据库失败                                                   |

## 前端本地联调（Windows）

前端开发服务器、Flask、MySQL 和 MongoDB 都运行在你自己的电脑上。浏览器把请求发给前端开发服务器，由它把 `/api` 转发给 Flask。MySQL 存预约和排班，MongoDB 存就诊记录。下面的脚本会在你本机建立一份独立的演示数据。

### 1. 准备环境并拉取分支

安装 Git、Python 3.11+、MySQL Server 8.0.16+（含 `mysql` 命令行客户端）和 MongoDB Community Server，并在 Windows「服务」中启动两个数据库。以下步骤使用 MySQL `127.0.0.1:3306` 和 MongoDB `127.0.0.1:27017`。如果安装时改过端口，后面的连接命令和 `.env` 也要对应修改。

首次下载时，在 PowerShell 执行：

```powershell
git clone --branch feat/visit-records https://github.com/zhangqishi111/clinic-appointment-system.git
Set-Location clinic-appointment-system
```

如果已经克隆过，在仓库根目录执行：

```powershell
git switch feat/visit-records
git pull --ff-only origin feat/visit-records
```

### 2. 初始化 MySQL

从仓库根目录用 MySQL 管理员账号登录，`-p` 会提示输入密码。如果系统找不到 `mysql`，用安装目录下 `bin\mysql.exe` 的完整路径启动客户端，当前目录仍保持在仓库根目录。

```powershell
mysql -h 127.0.0.1 -P 3306 -u root -p
```

在 `mysql>` 提示符执行下面的语句。请先把 `CREATE USER` 里的密码替换成你自己的密码。如果 `clinic_demo_v2` 已存在，选一个新的空库名，并同步修改 `USE`、`GRANT` 和下文的 `MYSQL_DATABASE`。如果已经有 `clinic_frontend` 账号，可以沿用它的密码，跳过 `CREATE USER`，再为新库执行 `GRANT`。

```sql
CREATE DATABASE clinic_demo_v2 CHARACTER SET utf8mb4;
USE clinic_demo_v2;
SOURCE backend/sql/schema.sql
SOURCE backend/sql/seed.sql
SOURCE backend/sql/verify.sql

CREATE USER 'clinic_frontend'@'127.0.0.1' IDENTIFIED BY '<本地数据库密码>';
GRANT SELECT, INSERT, UPDATE ON clinic_demo_v2.* TO 'clinic_frontend'@'127.0.0.1';
EXIT
```

逐条执行，遇到错误先处理再继续。`verify.sql` 的最后一组结果应显示预约 `1003` 属于患者 `3`（`patient_demo_3`）和医生 `7`，状态为 `COMPLETED`。它对应排班 `104`，时间为 09:30–10:00。

### 3. 安装后端依赖并配置连接

回到仓库根目录的 PowerShell，执行：

```powershell
Set-Location backend
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
notepad .env
```

在 `backend/.env` 填入生成的 `SECRET_KEY`、自设的演示登录密码和 MySQL 应用账号密码。保存为 UTF-8，保留在本机。

```dotenv
SECRET_KEY=<本地生成的会话密钥>
DEMO_AUTH=1
DEMO_PASSWORD=<本地演示登录密码>
SESSION_COOKIE_SECURE=0
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=clinic_frontend
MYSQL_PASSWORD=<本地项目数据库密码>
MYSQL_DATABASE=clinic_demo_v2
MONGODB_URI=mongodb://127.0.0.1:27017
MONGODB_DATABASE=clinic_visit_frontend
```

如果本机 MongoDB 启用了认证，`MONGODB_URI` 要使用自己的带认证连接串，连接账号需能在指定库创建索引和读写集合。

### 4. 初始化 MongoDB 并启动 Flask

保持 MongoDB 服务运行，让 `MYSQL_DATABASE` 指向已导入 `seed.sql` 的演示库，然后在 `backend` 目录执行以下命令。命令查出 MySQL 中所有状态为 `COMPLETED` 的预约，在 MongoDB 的 `clinic_visit_frontend.medical_records` 集合中创建 `appointmentId` 唯一索引，并为每条缺少病历的预约补入一条模拟记录。当前 `seed.sql` 只有预约 `1003` 已完成。重复运行会保留已有病历。如果 MySQL 没有已完成的预约，命令会提示先导入演示数据。

```powershell
.\.venv\Scripts\python.exe -m flask --app app visits init-db
if ($LASTEXITCODE -eq 0) {
    .\.venv\Scripts\python.exe -m flask --app app run --host 127.0.0.1 --port 5002
}
```

保持这个 PowerShell 窗口运行。打开 [Flask 健康检查](http://127.0.0.1:5002/api/health)，预期返回 `{"data":{"status":"ok"}}`。

### 5. 配置前端代理

如果前端用 Vite，把下面的 `server` 配置合并进现有的 `vite.config.js` 或 `vite.config.ts`，然后重启前端开发服务器。代理转发时保留 `/api` 前缀。 [Vite 开发代理说明](https://vite.dev/config/server-options.html#server-proxy)

```js
server: {
  proxy: {
    '/api': 'http://127.0.0.1:5002',
  },
},
```

前端统一用相对路径发请求，例如 `fetch('/api/health')`。从**前端开发服务器地址**打开 `/api/health`（例如 `http://localhost:5173/api/health`），确认也返回 `{"data":{"status":"ok"}}`。登录和后续请求都通过这个代理，浏览器会沿用同一个会话 Cookie。演示账号 `doctor_demo` 和 `patient_demo_3` 都使用第 3 步设置的 `DEMO_PASSWORD`。

当前分支可联调接诊清单和就诊记录。患者查号 `GET /api/schedules/available` 待接入，联调时可直接使用预置预约 `1003`。

## 联调验收

按上文初始化新版 MySQL 演示数据后，在 `backend` 目录运行自动验收。脚本查询 MySQL 样例，并在临时 MongoDB 集合中验证记录读写和权限。

```powershell
.\.venv\Scripts\python.exe test_visits.py
```

启用演示登录后，分别使用医生会话和患者会话执行下面的用例。

| 操作                                                                   | 预期结果                                              |
| ---------------------------------------------------------------------- | ----------------------------------------------------- |
| `doctor_demo` 查询 `2026-12-25` 的 `COMPLETED` 接诊清单          | 列表包含预约 `1003`                                 |
| `doctor_demo` 查询 `2026-12-28` 的清单                             | 样例数据返回预约 `1008`                             |
| `doctor_demo` 查询 `2026-12-25` 的 `CANCELLED` 清单              | 样例数据返回预约 `1004`                             |
| 患者调用医生接诊清单                                                   | HTTP 403                                              |
| 医生为本人负责且尚未填写记录的已完成预约首次保存，再用同一预约 ID 修改 | 两次均返回 HTTP 200，同一预约仅保留一份记录           |
| `patient_demo_3` 查看预约 1003                                       | HTTP 200，返回 `appointmentId` 为 `"1003"` 的记录 |
| 有权限的用户查看尚未填写的记录                                         | HTTP 200，返回 `{"data":null}`                      |
| `patient_demo` 查看预约 1003 的记录                                  | HTTP 403                                              |
| `doctor_demo` 向仍为 `BOOKED` 的预约 1001 写记录                   | HTTP 409                                              |
