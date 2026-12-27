# MySQL 与后端接口契约

本文档对应含医生申请的七表版本。新库执行 [schema.sql](../sql/schema.sql)，已有完整六表的库先选中业务库，再执行 [registration.sql](../sql/registration.sql)。普通账号登录和第五项验收都需要申请表。设计迭代稿 01 至 03 留作报告资料。

## 1. 全局约定

- 数据库：MySQL 8.0.16+，存储引擎 InnoDB，字符集 `utf8mb4`。新库导入步骤见 [README](../../README.md)。
- 时间：业务时区为 `Asia/Shanghai`，数据库连接设置 `time_zone = '+08:00'`。
- API 前缀：所有路径加 `/api`。
- ID：MySQL 主外键为 `BIGINT UNSIGNED`。将 `appointments.id` 转为十进制字符串，API 和 MongoDB 都使用 `appointmentId`；所有 JSON ID 都是字符串。
- 日期：`YYYY-MM-DD`；时间：`HH:mm`；时间区间包含开始日期，不包含结束日期。
- 常见响应：成功为 `{"data": ...}`；失败为 `{"code": "...", "message": "..."}`。

## 2. 表字段契约

除申请表外，六张表均以 `id` 为自增主键，含非空的 `created_at DATETIME(6)`。排班表另有自动更新的 `updated_at DATETIME(6)`。申请表以账号编号作为主键，使用 `applied_at` 记录申请时间。表中所有 ID 均为无符号整数。

医生名：`doctors.user_id → users.id → users.display_name`，返回 `doctorName`。接诊清单里的患者名同理，经 `patients.user_id` 取显示名。会话中的 `doctorId`、`patientId` 是档案 ID，不要用 `userId` 替代。

### users

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | BIGINT | 用户账号主键 |
| username | VARCHAR(64) | 登录名，唯一 |
| password_hash | VARCHAR(255) | Werkzeug 等兼容的密码哈希 |
| role | ENUM | `PATIENT`、`DOCTOR`、`ADMIN` |
| display_name | VARCHAR(100) | 页面展示名 |

### patients

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | BIGINT | 患者主键 |
| user_id | BIGINT | 唯一关联 `users.id` |
| phone | VARCHAR(32) | 非空，去除首尾空格后长度大于零。注册接口校验 11 位手机号，不同患者可共用号码 |

### departments

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | BIGINT | 科室主键 |
| name | VARCHAR(100) | 科室名，唯一 |

### doctors

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | BIGINT | 医生主键 |
| user_id | BIGINT | 唯一关联 `users.id` |
| department_id | BIGINT | 所属科室 |
| license_no | VARCHAR(64) | 执业证号，唯一 |
| title | VARCHAR(64) | 职称 |
| enabled | BOOLEAN | 普通医生登录、新建及重新启用排班时检查。已有排班单独维护启用状态 |

### doctor_applications

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| user_id | BIGINT UNSIGNED | 申请人主键，外键引用 `users.id`，每个账号至多一份申请 |
| department_id | BIGINT UNSIGNED | 申请科室，引用 `departments.id` |
| license_no | VARCHAR(64) | 原始执业证号，驳回后仍保留 |
| title | VARCHAR(64) | 申请时填写的职称 |
| status | ENUM | 默认 `PENDING`，审核后为 `APPROVED` 或 `REJECTED` |
| applied_at | DATETIME(6) | 默认当前时间 |
| reviewed_by | BIGINT UNSIGNED | 审核人账号，引用 `users.id`，由管理员会话提供 |
| reviewed_at | DATETIME(6) | 审核时间，由审核事务写入 |
| reason | VARCHAR(200) | 驳回时必填，其他状态为 NULL |
| active_license | VARCHAR(64) | 存储生成列，驳回后为 NULL，其他状态取原执业证号，具有唯一索引 |

`chk_review` 要求待审时审核人、审核时间、原因均为空。通过时只填写审核人和时间，驳回时三项均填写。`idx_application_status(status, applied_at)` 对应审核列表的状态筛选与申请时间排序。

### schedules

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | BIGINT | 排班主键 |
| doctor_id | BIGINT | 负责医生 |
| schedule_date | DATE | 排班日期 |
| start_time/end_time | TIME | 时段，必须开始早于结束 |
| total_slots | INT | 总号源，必须大于 0 |
| remaining_slots | INT | 剩余号源，必须不超过总号源 |
| enabled | BOOLEAN | 停用后不接受新预约，但保留历史 |

### appointments

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | BIGINT | 预约主键 |
| patient_id | BIGINT | 预约患者 |
| schedule_id | BIGINT | 目标排班 |
| status | ENUM | `BOOKED`、`CANCELLED`、`COMPLETED` |
| created_at | DATETIME(6) | 创建时间 |
| cancelled_at | DATETIME(6) | 取消时间，仅取消状态非空 |
| completed_at | DATETIME(6) | 完成时间，仅完成状态非空 |
| active_schedule_id | BIGINT UNSIGNED | 只读生成列，取消后为 NULL，否则为 schedule_id |

唯一键 `(patient_id, active_schedule_id)` 限制同一患者同一排班最多一条未取消预约。仅在尚可预约时允许取消后重约，旧记录保留。`BOOKED` 和 `COMPLETED` 都占号，完成接诊不恢复号源。

## 3. 状态和事务规则

### 注册、审核与登录

1. 患者在同一事务内创建账号和患者档案。医生在同一事务内创建账号及待审申请，提交时核对科室及医生表中的执业证号，申请表通过 `uk_application_license` 防止有效证号重复。
2. 管理员按申请人 `userId` 锁定申请行。只有 `PENDING` 可以转为 `APPROVED` 或 `REJECTED`。通过时插入医生档案并更新审核信息，两步一并提交。驳回时保留原申请与原因，允许用新账号和原证号重申。并发审核中，后取得锁的请求读到终态后返回 `409 ALREADY_REVIEWED`。
3. 普通账号按 `users.password_hash` 验证口令。患者须有患者档案，医生须有已启用的医生档案，待审或已驳回的申请人不能登录。预置演示身份沿用 `DEMO_AUTH` 和 `DEMO_PASSWORD`。

### 账号与档案验收

[verify.sql](../sql/verify.sql) 的第五项按 `users.id` 核对下列组合。申请列只统计本人提交的申请，管理员审核他人的申请不占本人的申请名额。

| 账号角色 | 本人申请 | 患者档案数 | 医生档案数 |
| --- | --- | ---: | ---: |
| PATIENT | 无 | 1 | 0 |
| ADMIN | 无 | 0 | 0 |
| DOCTOR | 无申请的既有医生或 APPROVED | 0 | 1 |
| DOCTOR | PENDING 或 REJECTED | 0 | 0 |

结果中 `roleProfileMismatches` 是违规账号数，`violatingUserIds` 是这些账号的编号数组，每个账号只计一次。审核人必须是管理员。若角色不符，查询返回该申请的申请人账号编号，可据此查 `reviewed_by`。正常结果为 `0` 和 `[]`。见[跨流程测试](../tests/test_registration_audit.py)。

### 预约状态

```text
BOOKED -> CANCELLED   患者本人、排班尚未开始
BOOKED -> COMPLETED   负责医生、排班已经开始
CANCELLED / COMPLETED 为终态
```

### 创建预约

必须在一个事务中完成：

1. `SELECT ... FROM schedules WHERE id = ? FOR UPDATE` 锁定排班。
2. 检查 `enabled = true`、排班尚未开始、`remaining_slots > 0`。
3. 检查患者对该排班没有未取消预约。
4. `UPDATE schedules SET remaining_slots = remaining_slots - 1`。
5. 插入 `appointments(status='BOOKED')`。
6. 提交事务。

号源不足返回 `409 NO_SLOTS`；有效预约唯一键冲突返回 `409 DUPLICATE_APPOINTMENT`。任何一步失败都要回滚整个事务，包括已经执行的号源扣减。

### 取消预约

必须在一个事务中完成：

1. 按预约 ID 定位排班，先锁排班，再锁预约并检查当前患者归属，与创建预约保持同一锁顺序。
2. 已取消则直接返回当前状态，已完成则拒绝；只有 `BOOKED` 且排班尚未开始才继续。
3. 更新预约为 `CANCELLED` 并写入 `cancelled_at`。
4. `remaining_slots = remaining_slots + 1`，但不得超过 `total_slots`。
5. 提交事务。

重复取消不再次增加号源；完成后的预约不能取消。

### 调整排班总号源

管理员提交 `totalSlots` 时，事务依次锁定医生和排班，按该排班的预约明细计算已占号数。新总量小于已占号数时，返回 409 和 `INVALID_STATE`。校验通过后同时更新总量和余量。仅切换启用状态时保留原容量和余量。

```text
occupied_slots = COUNT(*) WHERE schedule_id = 当前排班 AND status IN ('BOOKED', 'COMPLETED')
new_remaining_slots = new_total_slots - occupied_slots
```

排班写事务先锁医生行，让同一医生的操作依次执行（包括当天还没有排班的情况）。新增或重新启用时，拒绝同日已启用且满足 `原开始 < 新结束 AND 原结束 > 新开始` 的其他排班，允许首尾相接。停用不影响原预约取消和接诊。写事务显式采用 `READ COMMITTED`，业务时间在取得相应行锁后判断。

## 4. API 交付边界

| 方法 | 路径 | 角色 | 请求 | 成功返回 |
| --- | --- | --- | --- | --- |
| GET | `/auth/departments` | 公开 | 无 | 科室列表，含 `departmentId, name` |
| POST | `/auth/register` | 公开 | 仅 PATIENT 或 DOCTOR，字段见下文 | HTTP 201，`username, role, status` |
| POST | `/auth/login` | 公开 | `username, password` | `userId, displayName, role, patientId, doctorId`，并设置会话 Cookie |
| GET | `/admin/doctor-applications` | ADMIN | 可选 `status`，空值查询全部 | 申请列表，字段见下文 |
| POST | `/admin/doctor-applications/{userId}/review` | ADMIN | `status` 为 APPROVED 或 REJECTED，驳回需 `reason` | `userId, status` |
| GET | `/departments` | PATIENT/ADMIN | 无 | `departmentId, name` |
| GET | `/doctors?departmentId=3` | ADMIN | 科室 ID | `doctorId, doctorName` |
| GET | `/schedules/available?departmentId=3&date=2026-12-25` | PATIENT | 科室、日期 | 排班、医生、余量 |
| POST | `/appointments` | PATIENT | `{"scheduleId":"101"}` | HTTP 201，`appointmentId, status` |
| GET | `/appointments/me?status=BOOKED` | PATIENT | 可选状态 | 本人预约详情 |
| POST | `/appointments/{id}/cancel` | PATIENT | 无 | `appointmentId, status` |
| GET | `/doctor/appointments?date=2026-12-25` | DOCTOR | 日期、可选状态 | 本人接诊清单 |
| POST | `/appointments/{id}/complete` | DOCTOR | 无 | `appointmentId, status` |
| GET | `/admin/schedules` | ADMIN | 可选筛选条件 | 排班列表 |
| POST | `/admin/schedules` | ADMIN | 医生、日期、时间、总号源 | 新排班，HTTP 201 |
| PATCH | `/admin/schedules/{id}` | ADMIN | `totalSlots` 或 `enabled` | 更新后的排班 |
| GET | `/admin/appointment-stats` | ADMIN | `startDate, endDate` | 周、科室、预约统计 |

注册公共字段为 `username, password, displayName, role`。用户名限 3 至 32 位英文字母、数字或下划线，演示账号名保留。密码限 8 至 128 个字符，不能全为空白。姓名最长 100 个字符。患者另传 `phone`，医生另传字符串 `departmentId`、`title`、`licenseNo`。注册成功时返回的 `status` 对患者为 `ACTIVE`，对医生为 `PENDING`。`ACTIVE` 是患者注册响应值，账号表只保存角色。

申请列表字段为 `userId, username, displayName, departmentName, licenseNo, title, status, appliedAt, reviewedAt, reason, reviewer`。`reviewer` 为审核人显示名称。结果先按状态枚举顺序排列，状态相同时依次按申请时间和账号编号降序。审核路径用申请人的 `userId`，通过后排班使用新建档案的 `doctorId`。

患者预约与管理排班列表均返回：`scheduleId, departmentId, departmentName, doctorId, doctorName, date, startTime, endTime`。患者列表另含 `appointmentId, status`；排班详情另含 `totalSlots, remainingSlots, enabled`。新增和更新排班都返回单个排班详情。

管理列表可组合筛选 `departmentId, doctorId, date, enabled`，查询参数 `enabled` 接受 `true/false` 或 `1/0`。PATCH 仅接受 `totalSlots`（正整数）与 `enabled`（JSON 布尔值）中的一个或两个。POST 预约只接受字符串 `scheduleId`，不得传入患者 ID。

可预约号源列表中至少返回：`scheduleId, doctorName, startTime, endTime, remainingSlots`。

## 5. 错误码

| HTTP | code | 使用场景 |
| --- | --- | --- |
| 400 | `INVALID_INPUT` | 参数格式、缺失或数值非法 |
| 401 | `UNAUTHENTICATED` | 未登录或会话过期 |
| 401 | `INVALID_CREDENTIALS` | 账号或密码错误 |
| 403 | `FORBIDDEN` | 角色或资源归属不匹配 |
| 403 | `PENDING`、`REJECTED` | 医生待审或已驳回，驳回提示含原因 |
| 403 | `DISABLED` | 登录时缺少所需档案或医生未启用 |
| 404 | `NOT_FOUND` | 申请、排班、预约或医生不存在 |
| 409 | `USERNAME_TAKEN`、`LICENSE_TAKEN` | 用户名已占用，或执业证号已登记、正在审核。审核建档发生唯一键冲突时也返回 `LICENSE_TAKEN` |
| 409 | `ALREADY_REVIEWED` | 申请已处理 |
| 409 | `NO_SLOTS` | 排班已满 |
| 409 | `DUPLICATE_APPOINTMENT` | 已存在有效预约 |
| 409 | `INVALID_STATE` | 排班停用或已开始、总量小于已占号源、医生停用或状态流转不允许 |
| 409 | `SCHEDULE_CONFLICT` | 医生排班时间重叠 |
| 503 | `DATABASE_UNAVAILABLE` | 数据库操作失败 |

## 6. 跨组联调约定

- 组员 3 的 MongoDB 文档使用 `appointmentId`、`chiefComplaint`、`examItems`（字符串数组）、`followUpNotes`。示例 `"1003"` 已完成接诊，医生 `"7"` 可写，患者 `"3"`（`patient_demo_3`）可读；尚未填写时返回 `{"data":null}`。
- MongoDB 对 `appointmentId` 建立唯一索引，每个预约最多一份就诊记录。
- 访问就诊记录前，先用 MySQL 校验预约存在、患者/医生归属和预约状态，再访问 MongoDB。
- 组员 4 维护[注册及审核接口](../app/registration.py)和[数据库登录](../app/auth.py)。前端按响应字段展示审核状态和驳回原因。
