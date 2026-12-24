# v0 最小概念结构设计

## 目标

先用最少的实体表达完整业务闭环，确保能够支持管理员维护排班、患者预约、医生接诊和患者查看就诊记录。

## v0 E-R 图

```mermaid
erDiagram
    DEPARTMENT ||--o{ DOCTOR : employs
    DOCTOR ||--o{ SCHEDULE : publishes
    PATIENT ||--o{ APPOINTMENT : makes
    SCHEDULE ||--o{ APPOINTMENT : contains

    DEPARTMENT {
        bigint id PK
        varchar name
    }
    DOCTOR {
        bigint id PK
        bigint department_id FK
        varchar name
    }
    PATIENT {
        bigint id PK
        varchar name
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
    }
```

## v0 关系模式

```text
Department(id, name)
Doctor(id, department_id, name)
Patient(id, name)
Schedule(id, doctor_id, schedule_date, start_time, end_time,
         total_slots, remaining_slots, enabled)
Appointment(id, patient_id, schedule_id, status)
```

## v0 的优点

- 能够覆盖核心预约流程。
- 表之间关系直观，队友容易理解。
- `Schedule` 和 `Appointment` 的拆分符合排班与预约事实的区别。

## v0 暂存问题

1. 没有表达登录账号和业务身份之间的关系。
2. `Patient` 和 `Doctor` 的姓名可能与登录账号重复保存。
3. 没有明确预约状态转换规则。
4. 没有说明 MongoDB 就诊记录如何关联预约。
5. 没有处理取消后再次预约的唯一性问题。
6. 没有说明排班时间重叠如何校验。
7. 没有说明 `remaining_slots` 如何和预约记录保持一致。

因此 v0 只作为内部起点，不直接交付开发。

