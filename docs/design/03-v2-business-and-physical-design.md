# v2 业务约束与物理设计

## 迭代目的

在 v1 的规范化结构上加入业务不变量、事务边界和物理设计。v2 是进入编码前的候选最终方案。

## 1. 预约状态机

```text
未创建
  │ 患者预约成功
  ▼
BOOKED
  ├── 患者在排班开始前取消 ──> CANCELLED
  └── 负责医生在排班开始后完成接诊 ──> COMPLETED
```

`CANCELLED` 和 `COMPLETED` 是终态。

### 业务不变量

```text
remaining_slots >= 0
remaining_slots <= total_slots
CANCELLED 预约不能再次恢复号源
COMPLETED 预约不能取消
患者只能操作自己的预约
医生只能操作自己负责的预约
停用排班不能创建新预约
```

## 2. 受控冗余字段 remaining_slots

理论上，剩余号源可以通过预约数量计算：

```text
remaining_slots = total_slots - 有效预约数量
```

系统保留 `remaining_slots`，原因是患者查询号源是高频操作，而且创建预约需要锁定和扣减最后一个号源。这个字段属于受控冗余，维护规则如下。

- 创建 `BOOKED` 预约时减 1。
- `BOOKED` 预约取消时加 1。
- `BOOKED` 变为 `COMPLETED` 时不改变余量。
- `CANCELLED` 不得再次执行恢复操作。
- 所有改变预约状态和余量的操作必须在同一事务内完成。

## 3. 有效预约唯一性

同一患者对同一排班只能有一条未取消预约。为了保留取消历史并允许取消后重新预约，可以使用 MySQL 生成列表达有效预约键。

逻辑约束可以表示为：

```text
active_schedule_id = schedule_id, 当 status 为 BOOKED 或 COMPLETED
active_schedule_id = NULL, 当 status 为 CANCELLED
```

再建立唯一约束：

```text
UNIQUE(patient_id, active_schedule_id)
```

如果实现阶段希望降低数据库版本依赖，也可以使用事务内的 `SELECT ... FOR UPDATE` 检查。最终实现必须选择一种方案并在报告中说明。

## 4. 排班时间重叠

同一医生、同一天的启用排班不能重叠。两个区间重叠的条件是：

```text
old_start < new_end
AND old_end > new_start
```

以下情况允许：

```text
09:00–10:00
10:00–11:00
```

以下情况必须拒绝：

```text
09:00–10:00
09:30–10:30
```

新增排班或重新启用排班时，在事务中锁定同一医生同一天的启用排班，再检查重叠。

## 5. 逻辑删除

排班存在预约历史时不物理删除。管理员的删除语义是：

```text
enabled = false
```

停用后：

- 不能创建新预约；
- 已有预约仍保留；
- 患者仍可以在规则允许时取消；
- 医生仍可以完成已有接诊；
- 统计仍然可以读取历史记录。

## 6. 索引和业务查询的对应关系

| 业务路径 | 主要条件 | 候选索引 |
| --- | --- | --- |
| 查询可预约号源 | 日期、启用状态、医生 | `schedules(schedule_date, enabled, doctor_id, start_time)` |
| 医生接诊清单 | 医生、日期、开始时间 | `schedules(doctor_id, schedule_date, start_time)` |
| 患者预约列表 | 患者、状态、创建时间 | `appointments(patient_id, status, created_at)` |
| 预约统计 | 排班、状态 | `appointments(schedule_id, status)` |
| 排班重叠校验 | 医生、日期、启用状态 | `schedules(doctor_id, schedule_date, enabled)` |

最终索引以实际 SQL 和 `EXPLAIN` 结果为准，避免为了展示技术而添加无收益索引。

## 7. 创建预约事务

```text
BEGIN
  锁定目标排班行
  检查排班存在、启用、未开始且有余量
  检查患者是否存在有效预约
  remaining_slots 减 1
  插入 BOOKED 预约
COMMIT
```

最后一个号源并发测试的预期结果是多个请求中只有一个成功，最终余量为 0。

## 8. 取消预约事务

```text
BEGIN
  锁定预约行
  校验预约归属和状态
  校验排班尚未开始
  修改状态为 CANCELLED
  锁定排班行并恢复 1 个号源
COMMIT
```

## 9. v2 需要在最终版前确认的两个实现选择

1. 是否使用 MySQL 生成列实现“取消后允许重新预约”的唯一约束，还是只使用事务检查。
2. 管理员排班删除接口是直接提供 `DELETE`，还是使用现有 `PATCH enabled=false` 表达逻辑删除。

这两个选择不会改变核心 E-R 图，但会影响建表 SQL 和接口契约。建议最终采用生成列唯一约束，并使用 `PATCH enabled=false` 保持 API 简洁。

