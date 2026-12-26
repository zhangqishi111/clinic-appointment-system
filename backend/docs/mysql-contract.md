# MySQL 与后端接口契约

本文档是组员 2 的冻结交付物。开发时以本文档和 `backend/sql/schema.sql` 为准；`docs/design/01` 至 `03` 只用于报告中的设计迭代说明。

## 1. 全局约定

- 数据库：MySQL 8.0.16+，存储引擎 InnoDB，字符集 `utf8mb4`。新库导入步骤见 [README](../../README.md)。
- 时间：业务时区为 `Asia/Shanghai`，数据库连接设置 `time_zone = '+08:00'`。
- API 前缀：所有路径加 `/api`。
- ID：MySQL 主外键为 `BIGINT UNSIGNED`。将 `appointments.id` 转为十进制字符串，API 和 MongoDB 都使用 `appointmentId`；所有 JSON ID 都是字符串。
- 日期：`YYYY-MM-DD`；时间：`HH:mm`；时间区间包含开始日期，不包含结束日期。
- 常见响应：成功为 `{"data": ...}`；失败为 `{"code": "...", "message": "..."}`。

## 2. 表字段契约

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
| phone | VARCHAR(32) | 可为空 |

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
| enabled | BOOLEAN | 是否允许新建排班 |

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
| 404 | `NOT_FOUND` | 排班、预约或医生不存在 |
| 409 | `NO_SLOTS` | 排班已满 |
| 409 | `DUPLICATE_APPOINTMENT` | 已存在有效预约 |
| 409 | `INVALID_STATE` | 排班停用或已开始、总量小于已占号源、医生停用或状态流转不允许 |
| 409 | `SCHEDULE_CONFLICT` | 医生排班时间重叠 |
| 503 | `DATABASE_UNAVAILABLE` | 数据库操作失败 |

## 6. 跨组联调约定

- 组员 3 的 MongoDB 文档使用 `appointmentId`、`chiefComplaint`、`examItems`（字符串数组）、`followUpNotes`。示例 `"1003"` 已完成接诊，医生 `"7"` 可写，患者 `"3"`（`patient_demo_3`）可读；尚未填写时返回 `{"data":null}`。
- MongoDB 对 `appointmentId` 建立唯一索引，每个预约最多一份就诊记录。
- 访问就诊记录前，先用 MySQL 校验预约存在、患者/医生归属和预约状态，再访问 MongoDB。
- 组员 4 只依赖本文件中的接口字段，不直接依赖 MySQL 表名。
