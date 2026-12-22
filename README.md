# 门诊预约与就诊记录管理系统

数据库课程期末项目。患者预约门诊，医生完成接诊并填写就诊记录，患者查看本人记录，管理员维护排班及查看统计。开发和演示使用模拟数据。

## 数据分工

- MySQL 管理账号、患者、医生、科室、排班和预约，由组员 2 主负责。
- MongoDB 管理就诊记录，由组员 3 主负责。MySQL 预约主键在 API 和 MongoDB 中统一表示为十进制字符串，例如 "1024"。MongoDB 对 appointmentId 建立唯一索引，每个预约最多一份记录。
- 组长负责登录、公共权限校验、号源和预约统计查询。组员 3 负责接诊清单查询。组员 4 负责前端及联调。

## 业务规则

| 事项 | 约定 |
| --- | --- |
| 排班 | 每条排班属于一名医生，包含日期、起止时间、总号源、剩余号源和启停状态。仅启用、尚未开始且有剩余号源的排班可预约。同一医生的启用排班允许首尾相接。 |
| 创建预约 | 新预约状态为 BOOKED。同一患者对同一排班只能有一条有效预约。检查并扣减号源、写入预约在同一事务完成，最后一个号源只能被成功预约一次。 |
| 取消预约 | 患者在排班开始前取消本人的 BOOKED 预约，状态改为 CANCELLED，并在同一事务恢复一个号源。重复取消返回当前状态，号源只恢复一次。 |
| 完成接诊 | 排班开始后，负责该预约的医生可将 BOOKED 改为 COMPLETED。CANCELLED 与 COMPLETED 为终态。 |
| 就诊记录 | 医生只能为本人已完成的接诊新增或修改记录。患者可查看本人的记录。 |
| 排班维护 | 停用后停止新预约，已有预约仍可取消或接诊。有预约历史的排班保留。调整总号源时，新总数须覆盖已占用号源，剩余号源在同一事务内更新。 |
| 预约统计 | 按排班日期所在周和科室分组，周一为起点。预约量包含已取消记录。取消率为取消数除以预约量，返回 0 到 1 的小数。 |

## 角色权限与身份字段

| 角色 | 权限及范围 |
| --- | --- |
| PATIENT | 查号源、创建预约、取消本人预约、查看本人预约和就诊记录。 |
| DOCTOR | 查本人接诊清单、完成本人接诊、读取和填写本人负责的就诊记录。 |
| ADMIN | 查看及维护排班、查看预约汇总统计。 |

登录身份包含 userId（账号 ID）、role（角色）、displayName（显示名）、patientId 和 doctorId。患者只有 patientId，医生只有 doctorId，管理员两者均为空。身份字段由后端从已验证的会话中取得。前端按角色展示菜单。

公共校验顺序为验证登录 → 校验角色 → 查询预约归属 → 校验业务状态 → 执行操作。就诊记录接口先在 MySQL 校验预约，再使用 appointmentId 访问 MongoDB。组长提供公共校验，组员 2、3 在各自接口中接入。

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
| POST /appointments | 患者 | 请求体 scheduleId，返回 appointmentId、status。患者取自会话。 |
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
| 403 | FORBIDDEN |
| 404 | NOT_FOUND |
| 409 | NO_SLOTS、DUPLICATE_APPOINTMENT、INVALID_STATE、SCHEDULE_CONFLICT |

## 联调验收

管理员新增排班 → 患者查号并预约 → 医生查看接诊清单 → 医生完成接诊并保存记录 → 患者查看本人记录 → 管理员核对预约统计。

另外验证取消后恢复号源、最后一个号源并发、越权访问、排班重叠，以及预约存在但未填写记录。
