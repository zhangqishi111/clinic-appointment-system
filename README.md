# 门诊预约与就诊记录管理系统

数据库课程期末项目。患者注册后可预约门诊并查看本人记录。医生提交申请，管理员审核通过后建档，再安排出诊。医生完成接诊并填写就诊记录，管理员维护排班及查看统计。开发和演示使用模拟数据。

本分支已实现健康检查、演示登录、身份查询、退出，以及组员 2 的 9 个 MySQL 接口：科室、医生、管理员排班查询/新增/修改、患者预约/列表/取消、医生完成接诊。组员 3 的接诊清单和就诊记录接口也已合入。启动和演示登录无需连接数据库。号源查询和统计查询见下文的团队接口约定。

## 💾 组员 2 的数据库交付与验收

数据库设计已经完成内部 v0 → v1 → v2 → final 迭代。队友开发时只依据最终文件，不依据中间版本：

- [设计迭代记录](docs/design/00-design-iteration-log.md)
- [最终设计与关系模式](docs/design/04-final-design.md)
- [最终 E-R 图源文件](docs/design/06-final-er.mmd)
- [模式优化、索引实测与并发对照（含复现步骤）](docs/design/07-optimization-study.md)
- [队友交付清单](docs/design/05-team-handoff.md)
- [MySQL 建表脚本](backend/sql/schema.sql)
- [已有六表库补建医生申请表](backend/sql/registration.sql)
- [MySQL 演示数据](backend/sql/seed.sql)
- [只读验收查询](backend/sql/verify.sql)
- [MySQL 与 API 字段契约](backend/docs/mysql-contract.md)

在仓库根目录启动 MySQL 命令行客户端（项目要求 MySQL 8.0.16+），登录后逐条执行，遇错即停。请使用**全新空库**；如果库名已存在，换一个新名字，不要删除原库。旧版脚本可能只建成了前五张表，重跑脚本不会迁移旧表或重置已有数据。

~~~sql
CREATE DATABASE clinic_demo_v2 CHARACTER SET utf8mb4;
USE clinic_demo_v2;
SOURCE backend/sql/schema.sql
SOURCE backend/sql/seed.sql
SOURCE backend/sql/verify.sql
~~~

写操作前核对五组结果。仅排班 `101` 可约，余量为 2。内科当周 4 条预约中有 1 条取消。7 个排班余量差错为 0。已完成预约 `1003` 属于患者 `3` 和医生 `7`。角色与档案验收应返回 `roleProfileMismatches = 0` 和 `violatingUserIds = []`。这些是固定时钟下的 SQL 样例，不会修改 Flask 时钟或创建 MongoDB 记录。

**已有完整六表的库**请先选中业务库，执行 `SOURCE backend/sql/registration.sql` 补建申请表，再运行新版验收或使用普通账号登录。已有数据无需重导。第五项验收要求待审和已驳回的医生账号没有医生档案，审核通过后有一份医生档案。预置医生无需申请。完整判断规则见[字段契约](backend/docs/mysql-contract.md)。

**患者手机号升级**　新库已包含必填约束。若旧库的 `patients.phone` 仍允许为空，请先选中业务库，用[升级脚本](backend/sql/require_patient_phone.sql)中的首条查询检查缺失号码，核实并补齐后执行一次 `SOURCE backend/sql/require_patient_phone.sql`。脚本不代填号码。患者注册仍需提供 11 位手机号，不同患者可共用联系电话。

与组员 3 联调时，`1003` 应为 `patient_demo_3`（王患者）、排班 `104`（09:30–10:00）。如果之前导入过 `4fc8e6e` 的样例，重复执行种子脚本不会变更归属，请在新的演示库初始化，并让双方连接同一库。不要混用两个分支的建表脚本。

## 🔧 本地启动（Windows PowerShell）

从仓库根目录运行：

~~~powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
notepad .env
~~~

在本地 .env 填入生成的 SECRET_KEY，自设 DEMO_PASSWORD，将 DEMO_AUTH 设为 1。本地 HTTP 使用 SESSION_COOKIE_SECURE=0。提交时保留 .env.example，实际 .env 由 Git 忽略。

预约接口和接诊清单需要填写 `MYSQL_HOST`、`MYSQL_PORT`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_DATABASE`。按上面的示例建库时将 `MYSQL_DATABASE` 改为 `clinic_demo_v2`，使用有该库 SELECT、INSERT、UPDATE 权限的开发账号。已有 .env 请手动补齐配置，保存为 UTF-8 无 BOM。就诊记录还需配置 MongoDB，初始化和验收步骤见[接诊清单与就诊记录](backend/docs/visit-records.md)。

~~~powershell
.\.venv\Scripts\python.exe -m flask --app app run --debug
~~~

打开 http://127.0.0.1:5000/api/health，预期返回 {"data":{"status":"ok"}}。演示账号为 patient_demo、patient_demo_3、doctor_demo、admin_demo，共用本地配置的 DEMO_PASSWORD。前端本地开发可将 /api 代理到 http://127.0.0.1:5000。

另开 PowerShell 验收医生登录、会话及退出：

~~~powershell
$api = 'http://127.0.0.1:5000/api'
$body = @{
    username = 'doctor_demo'
    password = (Read-Host '输入本地演示密码')
} | ConvertTo-Json

Invoke-RestMethod "$api/auth/login" -Method Post -ContentType 'application/json' -Body $body -SessionVariable clinicSession
Invoke-RestMethod "$api/auth/me" -WebSession $clinicSession
(Invoke-WebRequest "$api/auth/logout" -Method Post -WebSession $clinicSession -UseBasicParsing).StatusCode
Invoke-RestMethod "$api/auth/me" -WebSession $clinicSession
~~~

预期前两次请求均返回 DOCTOR，退出返回 204，最后一次请求返回 HTTP 401。会话保存在本地后端进程中，服务重启后需要重新登录。

## 🔍 组员 2 的自动化测试

在 `backend` 目录使用 Python 3.11+。默认只运行不依赖数据库的校验。完整测试需要显式开启，且仅允许本机 MySQL。测试读取环境变量，可通过以下命令加载本地 .env。请使用有权建库和删除测试库的本机测试账号。测试只在随机新建的 `clinic_test_*` 库中写入，结束后删除该临时库，不会清空业务库。

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:CLINIC_RUN_MYSQL_TESTS = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Remove-Item Env:CLINIC_RUN_MYSQL_TESTS
~~~

完整测试覆盖权限、排班冲突、调整容量、重复预约、并发抢号、重复取消、接诊时间边界和回滚。回滚测试故意触发一次外键错误，日志出现 `IntegrityError` 属于预期。手工联调时请新建尚未开始的排班，接口按实际上海时间判断。

[注册与档案验收测试](backend/tests/test_registration_audit.py)在患者注册、医生申请、驳回、换账号重申及批准后分别执行第五项查询，检查合法账号均未被列出。同时构造提前建档、通过后缺档、申请人或审核人角色错误等反例，核对违规账号的数量和编号。

其中 `test_last_slot_100_requests` 用两个已登录患者会话、最多 20 个线程，通过 Flask 测试客户端向同一排班提交 100 次预约。预期 1 次 HTTP 201、99 次 HTTP 409（`NO_SLOTS`），直接查 MySQL 应为 1 条预约、余量 0。该实验验证一致性，不代表 100 个独立用户或生产环境的吞吐量。

## 两项 MySQL 查询的开发约定

各表采用复数表名、蛇形字段名，主外键为 `BIGINT UNSIGNED`。JSON 中的 ID 统一用十进制字符串。以下样例已包含在种子脚本中，不用手工补录。

| 表 | 查询所需字段 |
| --- | --- |
| departments | id、name |
| users | id、display_name（医生姓名返回为 doctorName） |
| doctors | id、department_id（关联 departments.id）、user_id（关联 users.id） |
| schedules | id、doctor_id（关联 doctors.id）、schedule_date（DATE）、start_time 和 end_time（TIME）、remaining_slots（整数）、enabled（布尔值） |
| appointments | id、schedule_id（关联 schedules.id）、status（BOOKED、CANCELLED、COMPLETED） |

### 按科室和日期查询可预约号源

- 接口为 GET /api/schedules/available，departmentId、date 均必填。关联 schedules → doctors → departments，按科室及排班日期筛选。
- 只返回启用、剩余号源大于 0 且排班开始时刻严格晚于当前时刻的记录，时间按 Asia/Shanghai 比较。按开始时间、排班 ID 升序，时间返回 HH:mm。
- 验收时将业务时钟固定为 2026-12-25 10:00（上海时间）。用真实时钟演示时，将样例日期和时段相对于当前时间调整。

| 排班 ID | 科室 ID | 日期 | 时段 | 启用 | 余量 | 预期 |
| --- | --- | --- | --- | --- | --- | --- |
| 101 | 3 | 2026-12-25 | 11:00–11:30 | 是 | 2 | 返回 |
| 102 | 3 | 2026-12-25 | 11:30–12:00 | 是 | 0 | 已满 |
| 103 | 3 | 2026-12-25 | 13:00–13:30 | 否 | 3 | 已停用 |
| 104 | 3 | 2026-12-25 | 09:30–10:00 | 是 | 2 | 已开始 |
| 105 | 4 | 2026-12-25 | 11:00–11:30 | 是 | 2 | 科室不同 |
| 106 | 3 | 2026-12-26 | 11:00–11:30 | 是 | 2 | 日期不同 |

准备科室 3「内科」、科室 4「外科」，各关联一位医生。查询 departmentId=3、date=2026-12-25 应只返回 scheduleId="101"。

### 按周和科室统计预约量及取消率

- 接口为 GET /api/admin/appointment-stats，startDate 和 endDate 必填，可选 departmentId。先按排班日期筛选，包含 startDate、排除 endDate。
- 关联 appointments → schedules → doctors → departments。周起点为周一，按周起点、科室编号及名称分组。预约总量为组内预约记录数，取消数为状态为 CANCELLED 的记录数，取消率为取消数除以预约总量。没有预约的分组省略。
- 内科排班 101 有一条 BOOKED 和一条 CANCELLED，102 有一条 BOOKED，104 有一条 COMPLETED。外科排班 105 和 2026-12-28 的内科排班 107 各有一条 BOOKED，分别验证科室筛选和结束日期排除。
- 查询 startDate=2026-12-21、endDate=2026-12-28、departmentId=3，预期只返回下面这一组。

~~~json
{
  "data": [
    {
      "weekStart": "2026-12-21",
      "departmentId": "3",
      "departmentName": "内科",
      "totalCount": 4,
      "cancelledCount": 1,
      "cancelRate": 0.25
    }
  ]
}
~~~

## 数据分工

- MySQL 管理账号、患者、医生、医生申请、科室、排班和预约。组员 2 负责关系设计、预约与排班、验收和优化。
- MongoDB 管理就诊记录，由组员 3 主负责。MySQL 预约主键在 API 和 MongoDB 中统一表示为十进制字符串，例如 "1024"。MongoDB 对 appointmentId 建立唯一索引，每个预约最多一份记录。
- 组长负责登录基础功能、公共权限校验、号源和预约统计查询。组员 3 负责接诊清单查询。组员 4 负责前端、注册、医生审核、注册账号的数据库登录及联调。

## 业务规则

| 事项 | 约定 |
| --- | --- |
| 排班 | 每条排班属于一名医生，包含日期、起止时间、总号源、剩余号源和启停状态。仅启用、尚未开始且有剩余号源的排班可预约。同一医生的启用排班允许首尾相接。 |
| 创建预约 | 新预约状态为 BOOKED。同一患者对同一排班只能有一条有效预约。检查并扣减号源、写入预约在同一事务完成，最后一个号源只能被成功预约一次。 |
| 取消预约 | 患者在排班开始前取消本人的 BOOKED 预约，状态改为 CANCELLED，并在同一事务恢复一个号源。重复取消返回当前状态，号源只恢复一次。 |
| 完成接诊 | 排班开始后，负责该预约的医生可将 BOOKED 改为 COMPLETED。CANCELLED 与 COMPLETED 为终态。 |
| 就诊记录 | 医生只能为本人已完成的接诊新增或修改记录。患者可查看本人的记录。 |
| 排班维护 | 停用后停止新预约，已有预约仍可取消或接诊。有预约历史的排班保留。调整总号源时按该排班的已预约、已完成明细统计占号数，新总量须覆盖占号数，余量在同一事务内重算。 |
| 预约统计 | 按排班日期所在周和科室分组，周一为起点。预约量包含已取消记录。取消率为取消数除以预约量，返回 0 到 1 的小数。 |

## 角色权限与身份字段

| 角色 | 权限及范围 |
| --- | --- |
| PATIENT | 查号源、创建预约、取消本人预约、查看本人预约和就诊记录。 |
| DOCTOR | 查本人接诊清单、完成本人接诊、读取和填写本人负责的就诊记录。 |
| ADMIN | 审核医生申请、查看及维护排班、查看预约汇总统计。 |

登录身份包含 userId（账号 ID）、role（角色）、displayName（显示名）、patientId 和 doctorId。患者只有 patientId，医生只有 doctorId，管理员两者均为空。身份字段由后端从已验证的会话中取得。前端按角色展示菜单。

公共校验顺序为验证登录 → 校验角色 → 查询预约归属 → 校验业务状态 → 执行操作。就诊记录接口先在 MySQL 校验预约，再使用 appointmentId 访问 MongoDB。组长提供公共校验，组员 2、3 在各自接口中接入。

## 患者注册与医生审核

新库执行最新版 `backend/sql/schema.sql` 即包含申请表。已有库请使用具备建表权限的账号选中实际业务库，在仓库根目录的 MySQL 客户端执行 `SOURCE backend/sql/registration.sql`。此脚本只创建缺少的申请表，不重置已有患者、医生、预约或病历。重启 Flask 后按 [前端运行说明](frontend/README.md) 打开登录页。

- 患者提交账号、密码、姓名和 11 位手机号，系统在同一事务内创建 users 和 patients 记录。成功后用新账号登录。
- 医生填写姓名、科室、职称和执业证号后提交申请。管理员在「医生审核」核对资料，选择通过或填写原因驳回。审核通过后系统创建医生档案，可在排班管理选择该医生。驳回保留原申请和账号，释放执业证号，可换用新账号重新提交。
- 注册账号使用 3 至 32 位字母、数字或下划线，密码为 8 至 128 位。注册密码由 Werkzeug 哈希后存储。预设演示账号继续使用本地 DEMO_PASSWORD。管理员不开放注册。
- 医生审核采用人工确认，仅用于模拟数据，系统不连接外部资质核验服务。

| 接口 | 身份与用途 |
| --- | --- |
| GET /api/auth/departments | 注册页公开读取科室名称和编号 |
| POST /api/auth/register | 公共字段为 username、password、displayName、role。PATIENT 另传 phone，DOCTOR 另传 departmentId、title、licenseNo |
| GET /api/admin/doctor-applications | 管理员查询申请，可用 status 筛选 PENDING、APPROVED、REJECTED |
| POST /api/admin/doctor-applications/{userId}/review | 仅管理员可提交 status 为 APPROVED 或 REJECTED 的审核结果，驳回必须提供 reason |

## 登录与会话

三种角色共用 /login 页面。POST /api/auth/login 接收 username 和 password，成功时返回身份对象并设置 HttpOnly 会话 Cookie，有效期 8 小时。采用同源部署及 SameSite=Lax，HTTPS 下启用 Secure。本地开发可使用 /api 代理。数据库保存口令哈希。

GET /api/auth/me 返回当前身份。POST /api/auth/logout 使会话失效并清除 Cookie，返回 204。账号或口令错误统一返回 401 INVALID_CREDENTIALS。

## 核心接口

下表路径统一加 /api 前缀。日期格式 YYYY-MM-DD，时区 Asia/Shanghai，日期区间包含 startDate 且排除 endDate。响应通常为 {"data": ...}。预约接口中的 {id} 为 appointmentId，排班接口中的 {id} 为 scheduleId。

| 方法与路径 | 角色 | 请求和响应约定 |
| --- | --- | --- |
| GET /departments | 患者、管理员 | 返回 departmentId、name 的列表。 |
| GET /doctors | 管理员 | 参数 departmentId，返回该科室可排班医生的 doctorId、doctorName。 |
| GET /schedules/available | 患者 | 参数 departmentId、date，返回 scheduleId、doctorName、startTime、endTime、remainingSlots。 |
| POST /appointments | 患者 | 请求体 scheduleId，返回 201 和 appointmentId、status。患者取自会话。 |
| GET /appointments/me | 患者 | 可选 status，返回本人预约 ID、科室、医生、排班时间及状态。 |
| POST /appointments/{id}/cancel | 患者 | 返回 appointmentId、status。 |
| GET /doctor/appointments | 医生 | 参数 date，可选 status，返回本人接诊清单，含 appointmentId、患者显示名、排班时间及状态。 |
| POST /appointments/{id}/complete | 医生 | 返回 appointmentId、status。 |
| GET /appointments/{id}/record | 患者、医生 | 返回 appointmentId、chiefComplaint、examItems、followUpNotes。尚未填写时返回 data: null。 |
| PUT /appointments/{id}/record | 医生 | 请求体 chiefComplaint、examItems、followUpNotes，按预约 ID 新增或更新，返回保存后的记录。examItems 为字符串数组。 |
| GET /admin/schedules | 管理员 | 可按 departmentId、doctorId、date、enabled 筛选。按日期、开始时间升序返回排班，含排班 ID、医生及科室、时间、总量、余量和启停状态。 |
| POST /admin/schedules | 管理员 | 接收 doctorId、date、startTime、endTime、totalSlots。时间为 HH:mm，科室由医生查出。默认启用，余量等于总量，返回 201 和新排班详情。 |
| PATCH /admin/schedules/{id} | 管理员 | 接收 totalSlots 或 enabled，返回更新后的排班。启用前检查时间重叠。 |
| GET /admin/appointment-stats | 管理员 | 参数 startDate、endDate，可选 departmentId。返回 weekStart、departmentId、departmentName、totalCount、cancelledCount、cancelRate。 |

新建排班请求示例：

~~~json
{"doctorId":"7","date":"2026-12-25","startTime":"09:00","endTime":"10:00","totalSlots":10}
~~~

失败响应示例：

~~~json
{"code":"NO_SLOTS","message":"该排班号源已满"}
~~~

| HTTP 状态 | 错误码 |
| --- | --- |
| 400 | INVALID_INPUT |
| 401 | UNAUTHENTICATED、INVALID_CREDENTIALS |
| 403 | FORBIDDEN、PENDING、REJECTED、DISABLED |
| 404 | NOT_FOUND |
| 409 | NO_SLOTS、DUPLICATE_APPOINTMENT、INVALID_STATE、SCHEDULE_CONFLICT、USERNAME_TAKEN、LICENSE_TAKEN、ALREADY_REVIEWED |
| 503 | DATABASE_UNAVAILABLE |

## 联调验收

使用新账号验证患者注册与登录。医生提交申请后先验证待审登录提示，再由管理员驳回并核对驳回原因。换账号复用原执业证号重申，批准后验证医生登录和排班候选列表。每步执行第五项档案核查，预期无违规账号。

管理员新增排班 → 患者查号并预约 → 医生查看接诊清单 → 医生完成接诊并保存记录 → 患者查看本人记录 → 管理员核对预约统计。

另外验证取消后恢复号源、最后一个号源并发、越权访问、排班重叠，以及预约存在但未填写记录。
