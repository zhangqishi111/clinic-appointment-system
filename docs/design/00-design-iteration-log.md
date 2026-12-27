# 数据库设计迭代记录

本目录用于记录门诊预约与就诊记录管理系统从概念设计到逻辑结构冻结的过程。这里的版本是组员 2 的内部设计稿，最终版经过审核后再交给其他成员作为接口和建表依据。

## 设计原则

1. 先从业务事实识别实体和关系，再推导关系模式。
2. 账号身份、医疗业务对象、排班和预约分别表达，避免把不同事实塞进一张宽表。
3. 预约号源的一致性由 MySQL 事务保证，`remaining_slots` 作为受控缓存字段维护。
4. 排班和预约历史可追溯。停用排班采用逻辑删除，保留已有预约。
5. MySQL 负责结构化业务事实，MongoDB 负责就诊记录正文，两库通过 `appointmentId` 关联。
6. 每个索引都对应至少一个实际查询或事务路径，并通过执行计划或测试验证。

## 迭代结论

| 版本 | 主要做法 | 结论 |
| --- | --- | --- |
| v0 | 用 `patients`、`doctors`、`departments`、`schedules`、`appointments` 表达最小业务闭环 | 能支持开发，但缺少跨库边界、状态约束和优化说明 |
| v1 | 明确账号与业务角色的一对零或一关系，明确预约是独立业务实体，补充 MongoDB 记录边界 | 结构清晰，适合作为逻辑设计基础 |
| v2 | 加入预约状态机、受控号源缓存、排班重叠校验、逻辑停用、有效预约唯一性策略和索引映射 | 适合进入实现和联调 |
| final | 明确六张表的字段、接口契约、事务边界和测试矩阵 | 支持预置账号下的预约与接诊 |
| 注册与审核接入 | 新增 `doctor_applications`，按审核状态决定建档时点，以有效证号唯一键支持驳回后重申 | 七表结构见[最终设计](04-final-design.md)，验收覆盖整个申请流程 |

## 交付策略

中间版本只留档，不交给队友开发。最终版审核通过后统一交付以下内容。

- `docs/design/04-final-design.md`
- `docs/design/05-team-handoff.md`
- `docs/design/06-final-er.mmd`
- `backend/docs/mysql-contract.md`
- `backend/sql/schema.sql`
- `backend/sql/registration.sql`
- `backend/sql/seed.sql`
- `backend/sql/verify.sql`
- 注册、审核、预约和排班接口代码
- 测试结果与执行计划截图

