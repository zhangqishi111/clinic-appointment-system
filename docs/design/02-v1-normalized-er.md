# v1 规范化概念结构设计

## 迭代目的

在 v0 的基础上补充账号身份、规范化边界和两类数据库之间的关联。v1 解决“谁登录了系统”和“谁拥有预约”是同一事实还是不同事实的问题。

## v1 E-R 图

```mermaid
erDiagram
    accTitle: 门诊预约 v1 概念模型
    accDescr: 账号分离出患者或医生档案，预约关联独立的就诊记录。
    USER_ACCOUNT ||--o| PATIENT : has_profile
    USER_ACCOUNT ||--o| DOCTOR : has_profile
    DEPARTMENT ||--o{ DOCTOR : employs
    DOCTOR ||--o{ SCHEDULE : publishes
    PATIENT ||--o{ APPOINTMENT : makes
    SCHEDULE ||--o{ APPOINTMENT : contains
    APPOINTMENT ||--o| VISIT_RECORD : has_external_record

    USER_ACCOUNT {
        bigint id PK
        varchar username UK
        varchar password_hash
        varchar role
        varchar display_name
    }
    PATIENT {
        bigint id PK
        bigint user_id FK, UK
        varchar phone
    }
    DOCTOR {
        bigint id PK
        bigint user_id FK, UK
        bigint department_id FK
        varchar license_no UK
        varchar title
    }
    DEPARTMENT {
        bigint id PK
        varchar name UK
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
        varchar status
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

`VISIT_RECORD` 是 MongoDB 中的文档集合，不是 MySQL 关系表。它在系统级设计图中出现，是为了说明跨数据库的业务关联。关系数据库的 E-R 图可以只画到 `APPOINTMENT` 为止，并在图注中说明 MongoDB 通过 `appointmentId` 关联。

## v1 关系模式

```text
UserAccount(
    id, username, password_hash, role, display_name
)

Patient(
    id, user_id, phone
)

Department(
    id, name
)

Doctor(
    id, user_id, department_id, license_no, title
)

Schedule(
    id, doctor_id, schedule_date, start_time, end_time,
    total_slots, remaining_slots, enabled
)

Appointment(
    id, patient_id, schedule_id, status,
    created_at, cancelled_at, completed_at
)
```

## v1 的设计理由

### 账号和业务角色分离

`UserAccount` 表负责登录和公共身份字段。`Patient`、`Doctor` 负责业务属性。这样管理员只需要存在于 `UserAccount` 中，不必强行创建一个没有医疗属性的管理员业务表。

### 医生和患者使用独立业务 ID

API 中可以同时返回：

```json
{
  "userId": "2",
  "doctorId": "7",
  "patientId": null,
  "role": "DOCTOR"
}
```

这与仓库 README 已有的身份约定保持一致。

### 预约作为独立实体

预约不是 Patient 和 Schedule 之间的简单连接，因为预约本身具有状态和生命周期。`status`、时间戳和取消原因都属于预约事实。

### MongoDB 只保存就诊记录正文

主预约事实仍然在 MySQL。MongoDB 文档使用字符串形式的 `appointmentId`，避免把患者身份、医生身份和排班事实复制到文档中。

## v1 仍需补强的部分

- 有效预约的唯一性需要进一步设计。
- 号源缓存字段需要明确维护规则。
- 排班删除和停用需要区分。
- 排班时间重叠需要事务内校验。
- 索引需要和实际查询对应。

