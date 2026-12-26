# 组员 2 交付清单

这份清单用于最终设计审核通过后的单次交付，避免队友依据中间版本开发。

## 交付前必须有

- [ ] `docs/design/04-final-design.md` 已审核
- [ ] `docs/design/01-v0-minimal-er.md`、`02-v1-normalized-er.md`、`03-v2-business-and-physical-design.md` 保留为设计过程
- [x] E-R 图最终版本源文件：`docs/design/06-final-er.mmd`（可导出为 PNG/PDF 放入报告）
- [ ] 关系模式表确认无歧义
- [x] `backend/sql/schema.sql`
- [x] `backend/sql/seed.sql`
- [x] `backend/sql/verify.sql`：固定时钟查号源、周统计、余量核账、就诊关联及账号角色与档案核对
- [x] `backend/docs/mysql-contract.md`
- [x] API 错误码与 README 一致
- [ ] MySQL 和 MongoDB 的 `appointmentId` 约定已发给组员 3
- [ ] 前端需要的响应字段已发给组员 4

## 先交付给队友的内容

1. 最终 E-R 图
2. 最终关系模式
3. 表和字段契约
4. 状态流转规则
5. 预约和排班接口契约
6. 可执行的建表 SQL
7. 可重复执行的初始化数据

## 后续补充内容

- 并发预约测试
- 排班重叠测试
- 取消恢复号源测试
- `EXPLAIN` 优化前后截图
- 报告中的设计取舍说明
- 联调记录

## 交付消息建议

```text
组员 2 的 MySQL 设计已经冻结，当前请以 docs/design/04-final-design.md、
docs/design/06-final-er.mmd、docs/design/05-team-handoff.md、
backend/sql/schema.sql、backend/sql/seed.sql、backend/sql/verify.sql 和 backend/docs/mysql-contract.md 为准。
中间版本只用于报告中的设计过程，不要根据中间版本开发。

核心约定如下：
1. 预约状态为 BOOKED、CANCELLED、COMPLETED。
2. appointmentId 在 API 和 MongoDB 中统一使用十进制字符串。
3. remaining_slots 由预约事务维护。
4. 停用排班保留历史预约。
5. 具体接口字段和错误码以 mysql-contract.md 为准。
```

