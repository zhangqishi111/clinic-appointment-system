# 组员 2 数据库设计与关系模式

本稿基于 v0、v1、v2 的内部比较。下图列出业务属性，审计字段、生成列和完整约束见 [建表脚本](../../backend/sql/schema.sql)，接口以 [字段契约](../../backend/docs/mysql-contract.md) 为准。

## 一、关系数据库的职责

MySQL 保存结构化、需要事务和完整性约束的业务事实。

- 用户账号和角色
- 患者和医生业务身份
- 科室
- 医生排班
- 患者预约
- 预约状态和时间戳

MongoDB 保存就诊记录正文。

- 主诉
- 检查项目数组
- 随访备注

MongoDB 文档通过字符串形式的 `appointmentId` 关联 MySQL 预约。就诊记录查询必须先在 MySQL 校验预约归属和医生权限，再访问 MongoDB。

## 二、最终 E-R 图

```mermaid
erDiagram
    accTitle: 门诊预约与就诊记录 E-R 图
    accDescr: 患者预约医生排班，每条预约通过字符串 appointmentId 关联至多一份就诊记录。
    USER_ACCOUNT ||--o| PATIENT : has_profile
    USER_ACCOUNT ||--o| DOCTOR : has_profile
    DEPARTMENT ||--o{ DOCTOR : contains
    DOCTOR ||--o{ SCHEDULE : publishes
    PATIENT ||--o{ APPOINTMENT : creates
    SCHEDULE ||--o{ APPOINTMENT : accepts
    APPOINTMENT ||--o| VISIT_RECORD : references

    USER_ACCOUNT {
        bigint id PK
        varchar username UK
        varchar password_hash
        enum role
        varchar display_name
    }
    PATIENT {
        bigint id PK
        bigint user_id FK, UK
        varchar phone
    }
    DEPARTMENT {
        bigint id PK
        varchar name UK
    }
    DOCTOR {
        bigint id PK
        bigint user_id FK, UK
        bigint department_id FK
        varchar license_no UK
        varchar title
        boolean enabled
    }
    SCHEDULE {
        bigint id PK
        bigint doctor_id FK
        date schedule_date
        time start_time
        time end_time
        int total_slots
        int remaining_slots
        boolean enabled
    }
    APPOINTMENT {
        bigint id PK
        bigint patient_id FK
        bigint schedule_id FK
        enum status
        datetime created_at
        datetime cancelled_at
        datetime completed_at
    }
    VISIT_RECORD {
        string appointmentId UK
        string chiefComplaint
        string[] examItems
        string followUpNotes
    }
```

## 三、最终关系模式

```text
users(
    id PK,
    username UK NOT NULL,
    password_hash NOT NULL,
    role NOT NULL,
    display_name NOT NULL
)

patients(
    id PK,
    user_id FK -> users.id UK NOT NULL,
    phone
)

departments(
    id PK,
    name UK NOT NULL
)

doctors(
    id PK,
    user_id FK -> users.id UK NOT NULL,
    department_id FK -> departments.id NOT NULL,
    license_no UK NOT NULL,
    title NOT NULL,
    enabled NOT NULL
)

schedules(
    id PK,
    doctor_id FK -> doctors.id NOT NULL,
    schedule_date NOT NULL,
    start_time NOT NULL,
    end_time NOT NULL,
    total_slots NOT NULL,
    remaining_slots NOT NULL,
    enabled NOT NULL
)

appointments(
    id PK,
    patient_id FK -> patients.id NOT NULL,
    schedule_id FK -> schedules.id NOT NULL,
    status NOT NULL,
    created_at NOT NULL,
    cancelled_at,
    completed_at
)
```

## 四、关键约束

### 用户和角色

- `username` 唯一。
- `role` 只能取 `PATIENT`、`DOCTOR`、`ADMIN`。
- 患者和医生各自最多对应一个用户账号。
- 管理员只需要用户账号，不需要患者或医生档案。

### 科室和医生

- 医生必须属于一个科室。
- 删除科室前必须处理其医生，避免孤立医生。
- 医生的排班和预约历史通过外键保留。

### 排班

- `start_time < end_time`。
- `total_slots > 0`。
- `0 <= remaining_slots <= total_slots`。
- 同一医生同一天的启用排班不能重叠。
- 停用排班不能产生新预约。
- 有预约历史的排班采用逻辑停用。

### 预约

- `status` 只能取 `BOOKED`、`CANCELLED`、`COMPLETED`。
- `BOOKED -> CANCELLED` 只允许本人患者在排班开始前执行。
- `BOOKED -> COMPLETED` 只允许负责医生在排班开始后执行。
- `CANCELLED` 和 `COMPLETED` 为终态。
- 同一患者对同一排班只能有一条未取消预约。`BOOKED` 和 `COMPLETED` 都占号，只有 `CANCELLED` 释放号源和唯一键。
- 预约 ID 作为两个数据库之间的业务关联键，对外统一输出十进制字符串。

## 五、模式优化说明

初始宽表可能把患者姓名、医生姓名、科室名称、排班时间和预约状态放在同一张表中。这会重复保存医生、科室和排班事实，并产生更新、插入和删除异常。

最终设计把事实拆分到 `users`、`patients`、`doctors`、`departments`、`schedules` 和 `appointments`。这样：

- 患者和医生的显示名都只在 `users.display_name` 中维护，通过各自的 `user_id` 关联。
- 医生所属科室只在医生表中维护。
- 排班时间和号源只在排班表中维护。
- 预约表只保存预约事实和生命周期状态。

`remaining_slots` 是为了高频号源查询和并发预约而保留的受控冗余字段。它不是任意重复字段，所有变更都必须和预约状态变化放在同一事务中。

## 六、物理设计

以下五个业务索引已经在[第三阶段对照实验](07-optimization-study.md)中验证。这里只展示定义，无需在已执行建表脚本的库中重复创建。

```sql
CREATE INDEX idx_doctors_department_enabled
    ON doctors(department_id, enabled, id);

CREATE INDEX idx_schedules_available
    ON schedules(schedule_date, enabled, doctor_id, start_time);

CREATE INDEX idx_schedules_doctor_date
    ON schedules(doctor_id, schedule_date, start_time);

CREATE INDEX idx_appointments_patient_status
    ON appointments(patient_id, status, created_at);

CREATE INDEX idx_appointments_schedule_status
    ON appointments(schedule_id, status);
```

索引和查询的对应关系：

| 查询 | 主要使用字段 |
| --- | --- |
| 患者按科室、日期查看号源 | `schedules.schedule_date`、`enabled`、`doctor_id` |
| 医生查看本人接诊清单 | `doctor_id`、`schedule_date`、`start_time` |
| 患者查看本人预约 | 按 `patient_id` 和可选的 `status` 筛选，按排班日期、时段和预约 ID 倒序，非创建时间 |
| 创建预约时查重 | 直接使用已有唯一键 `(patient_id, active_schedule_id)` |
| 管理员统计预约和取消率 | `schedule_id`、`status` |

## 七、最终接口交付边界

组员 2 负责 MySQL 基础业务接口：

```text
GET    /api/departments
GET    /api/doctors
POST   /api/appointments
GET    /api/appointments/me
POST   /api/appointments/{id}/cancel
GET    /api/admin/schedules
POST   /api/admin/schedules
PATCH  /api/admin/schedules/{id}
POST   /api/appointments/{id}/complete
```

组长负责登录、公共权限、可预约号源查询（`GET /api/schedules/available`）和预约统计查询。组员 3 负责 MongoDB 就诊记录和医生接诊清单查询。组员 4 根据这些接口开发页面。

## 八、冻结条件

在交付给队友前，必须完成以下检查：

1. 队友确认字段名和 JSON 字段名。
2. 队友确认 `appointmentId` 的字符串表示方式。
3. 组长确认预约状态和统计口径。
4. 组员 3 确认 MongoDB 文档关联字段。
5. 组员 4 确认接口返回字段足够绘制页面。
6. `schema.sql` 和 `seed.sql` 能在空数据库中执行成功。
7. 正常预约、重复预约、号源已满和取消恢复测试通过。

