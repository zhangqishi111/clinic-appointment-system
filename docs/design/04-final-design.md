# 组员 2 数据库设计与关系模式

本稿在 v0、v1、v2 的基础上纳入患者注册与医生审核。MySQL 使用七张表共 48 列，MongoDB 保存就诊记录。字段类型与约束见[建表脚本](../../backend/sql/schema.sql)，接口见[字段契约](../../backend/docs/mysql-contract.md)。

## 一、关系数据库的职责

MySQL 保存结构化、需要事务和完整性约束的业务事实。

- 用户账号和角色
- 医生申请、审核结果与审核人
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

[图源文件](06-final-er.mmd)中，`submits` 按申请人账号关联，`reviews` 按审核人账号关联。每个账号至多提交一份申请，每份申请属于一个科室。每份申请在待审期间没有审核人，处理后对应一名管理员。同一管理员可审核多份申请。申请与医生档案通过同一账号对应。

实线表示申请表使用申请人的账号编号作为主键。虚线表示关联字段未构成被关联实体的主键。图中省略部分时间戳，下一节列出七张表的完整字段。

```mermaid
erDiagram
    accTitle: 门诊预约与就诊记录 E-R 图
    accDescr: 账号提交医生申请，管理员审核通过后建立医生档案。患者预约排班，每条预约至多对应一份就诊记录。
    USER_ACCOUNT ||..o| PATIENT : patient_profile
    USER_ACCOUNT ||..o| DOCTOR : doctor_profile
    USER_ACCOUNT ||--o| DOCTOR_APPLICATION : submits
    USER_ACCOUNT |o..o{ DOCTOR_APPLICATION : reviews
    DEPARTMENT ||..o{ DOCTOR_APPLICATION : requested_department
    DEPARTMENT ||..o{ DOCTOR : contains
    DOCTOR ||..o{ SCHEDULE : publishes
    PATIENT ||..o{ APPOINTMENT : creates
    SCHEDULE ||..o{ APPOINTMENT : accepts
    APPOINTMENT ||..o| VISIT_RECORD : references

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
    DOCTOR_APPLICATION {
        bigint user_id PK, FK
        bigint department_id FK
        varchar license_no
        varchar title
        enum status
        datetime applied_at
        bigint reviewed_by FK
        datetime reviewed_at
        varchar reason
        varchar active_license UK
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
        bigint active_schedule_id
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
    display_name NOT NULL,
    created_at NOT NULL
)

patients(
    id PK,
    user_id FK -> users.id UK NOT NULL,
    phone NOT NULL CHECK (CHAR_LENGTH(TRIM(phone)) > 0),
    created_at NOT NULL
)

departments(
    id PK,
    name UK NOT NULL,
    created_at NOT NULL
)

doctor_applications(
    user_id PK FK -> users.id,
    department_id FK -> departments.id NOT NULL,
    license_no NOT NULL,
    title NOT NULL,
    status NOT NULL,
    applied_at NOT NULL,
    reviewed_by FK -> users.id,
    reviewed_at,
    reason,
    active_license GENERATED UK
)

doctors(
    id PK,
    user_id FK -> users.id UK NOT NULL,
    department_id FK -> departments.id NOT NULL,
    license_no UK NOT NULL,
    title NOT NULL,
    enabled NOT NULL,
    created_at NOT NULL
)

schedules(
    id PK,
    doctor_id FK -> doctors.id NOT NULL,
    schedule_date NOT NULL,
    start_time NOT NULL,
    end_time NOT NULL,
    total_slots NOT NULL,
    remaining_slots NOT NULL,
    enabled NOT NULL,
    created_at NOT NULL,
    updated_at NOT NULL
)

appointments(
    id PK,
    patient_id FK -> patients.id NOT NULL,
    schedule_id FK -> schedules.id NOT NULL,
    status NOT NULL,
    created_at NOT NULL,
    cancelled_at,
    completed_at,
    active_schedule_id GENERATED,
    UNIQUE(patient_id, active_schedule_id)
)
```

## 四、关键约束

### 用户和角色

- `username` 唯一。
- `role` 只能取 `PATIENT`、`DOCTOR`、`ADMIN`。
- 每份档案通过非空唯一的 `user_id` 对应一个账号。患者注册时，账号与患者档案在同一事务内创建。管理员可以审核申请，个人账号不绑定患者或医生档案。

### 医生申请与建档

医生注册时，系统在同一事务内创建账号和申请，以申请人的 `user_id` 作为申请表主键。管理员审核时，事务按该主键执行 `SELECT … FOR UPDATE`。只有待审申请可以处理。通过时，事务按申请资料建立医生档案并更新审核结果。重复审核返回 `409 ALREADY_REVIEWED`。

| 医生账号 | 审核人和审核时间 | 驳回原因 | 医生档案 | 申请表有效证号 |
| --- | --- | --- | --- | --- |
| 预置或已有医生，无申请 | 不适用 | 不适用 | 一份 | 不适用 |
| PENDING 待审 | 均为空 | 空 | 无 | 原执业证号 |
| APPROVED 通过 | 均已填写 | 空 | 一份 | 原执业证号 |
| REJECTED 驳回 | 均已填写 | 已填写 | 无 | NULL |

`chk_review` 校验审核字段与状态的组合。注册时先查医生表是否已有同一执业证号，申请表再用 `uk_application_license` 限制有效证号唯一。驳回后保留原账号和申请，申请人可用新账号及原证号再次申请。建档时医生表的 `license_no` 唯一键再次校验。

[只读验收](../../backend/sql/verify.sql)第五项按账号核对两类档案、申请状态和审核人角色。档案互斥、角色匹配和审批顺序由注册及审核流程维护，验收查询用于发现跨表不一致。

### 科室和医生

- 医生必须属于一个科室。
- 医生档案和申请分别引用科室，保留申请时选择的科室和当前出诊科室。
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

预约业务按账号、患者、医生、科室、排班和预约拆分。另设 `doctor_applications` 保存申请时提交的资料与审核结果。申请人和审核人的显示名都从账号表取得。

- 患者和医生的显示名都只在 `users.display_name` 中维护，通过各自的 `user_id` 关联。
- 医生所属科室只在医生表中维护。
- 排班时间和号源只在排班表中维护。
- 预约表只保存预约事实和生命周期状态。

`active_license` 和 `active_schedule_id` 均由行内字段生成。申请驳回或预约取消时，相应生成列变为 NULL，唯一索引允许保留多条历史记录。`remaining_slots` 是受控冗余字段，创建和取消预约时由同一事务更新。调整容量时，事务锁定排班并按未取消的预约明细重算余量。

## 六、物理设计

下列六个显式普通业务索引随建表脚本创建。前五个用于原有预约业务，[第三阶段对照实验](07-optimization-study.md)的性能数据仅覆盖原查询。第六个用于审核列表。主键、唯一键和外键配套索引另计。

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

CREATE INDEX idx_application_status
    ON doctor_applications(status, applied_at);
```

索引和查询的对应关系：

| 查询 | 主要使用字段 |
| --- | --- |
| 患者按科室、日期查看号源 | `schedules.schedule_date`、`enabled`、`doctor_id` |
| 医生查看本人接诊清单 | `doctor_id`、`schedule_date`、`start_time` |
| 患者查看本人预约 | 按 `patient_id` 和可选的 `status` 筛选，按排班日期、时段和预约 ID 倒序，非创建时间 |
| 创建预约时查重 | 直接使用已有唯一键 `(patient_id, active_schedule_id)` |
| 管理员统计预约和取消率 | `schedule_id`、`status` |
| 管理员筛选医生申请 | 可按 `status` 筛选，按状态、申请时间降序及申请人编号降序排列。索引覆盖前两列，完整排序是否由索引完成取决于执行计划 |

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

组长负责登录基础功能、公共权限、可预约号源查询和预约统计。组员 3 负责 MongoDB 就诊记录和医生接诊清单。组员 4 负责前端、注册与审核接口、注册账号的数据库登录。组员 2 负责对接申请表与档案验收，具体接口见[字段契约第 4 节](../../backend/docs/mysql-contract.md)。

## 八、冻结条件

在交付给队友前，必须完成以下检查：

1. 队友确认字段名和 JSON 字段名。
2. 队友确认 `appointmentId` 的字符串表示方式。
3. 组长确认预约状态和统计口径。
4. 组员 3 确认 MongoDB 文档关联字段。
5. 组员 4 确认接口返回字段足够绘制页面。
6. `schema.sql` 和 `seed.sql` 能在空数据库中执行成功。
7. 正常预约、重复预约、号源已满和取消恢复测试通过。
8. 注册、驳回、重新申请及通过后核查均无误报，错配和缺档反例能定位到具体账号。

