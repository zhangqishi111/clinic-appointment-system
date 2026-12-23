# 组员 3 接口与联调说明

接口沿用项目的[登录与会话约定](../../README.md#登录与会话)和 [MySQL 接口契约](mysql-contract.md#4-api-交付边界)。通过 `POST /api/auth/login` 登录后，调用以下接口时带上同一会话的 Cookie。后端从会话获取患者或医生身份。

## 接口一览

| 方法与路径 | 角色 | 请求参数 | 成功响应 |
| --- | --- | --- | --- |
| `GET /api/doctor/appointments` | 医生 | `date` 必填，`status` 可选 | HTTP 200，`data` 为当前医生的接诊清单 |
| `GET /api/appointments/{id}/record` | 本人预约的患者、负责该预约的医生 | 路径参数 `id` 为预约 ID | HTTP 200，`data` 为记录对象或 `null` |
| `PUT /api/appointments/{id}/record` | 负责该预约的医生 | 路径参数 `id`、JSON 请求体 | HTTP 200，`data` 为保存后的记录对象 |

### 查询医生接诊清单

`GET /api/doctor/appointments?date=2026-12-25&status=COMPLETED`

| 查询参数 | 必填 | 说明 |
| --- | --- | --- |
| `date` | 是 | 排班日期，格式为 `YYYY-MM-DD`，业务时区为 `Asia/Shanghai` |
| `status` | 否 | `BOOKED`、`CANCELLED` 或 `COMPLETED`。省略时返回该日期的所有状态 |

查询范围由会话中的 `doctorId` 决定。结果按排班开始时间、预约 ID 升序排列。预约 ID 返回十进制字符串，排班时间格式为 `HH:mm`。无匹配结果时返回 `{"data":[]}`。

以下以预约 1003 展示一条清单数据。

```json
{
  "data": [
    {
      "appointmentId": "1003",
      "patientName": "王患者",
      "date": "2026-12-25",
      "startTime": "11:00",
      "endTime": "11:30",
      "status": "COMPLETED"
    }
  ]
}
```

### 读取就诊记录

`GET /api/appointments/1003/record`

路径中的 `id` 是预约 ID 的十进制字符串。后端先在 MySQL 校验预约存在和归属。预约已完成时，再按 `appointmentId` 从 MongoDB 读取记录。授权范围内的预约尚未完成或没有就诊记录时，返回 HTTP 200 和 `{"data":null}`。

### 新增或修改就诊记录

`PUT /api/appointments/1003/record`

负责该预约的医生可以为状态为 `COMPLETED` 的预约保存记录。首次保存新增文档，再次保存更新同一文档，两种操作均返回 HTTP 200。请求体使用 `Content-Type: application/json`。

| JSON 字段 | 类型 | 必填 | 说明 |
| --- | --- | --- | --- |
| `chiefComplaint` | 字符串 | 是 | 去除首尾空白后须有内容 |
| `examItems` | 字符串数组 | 否 | 每项须有内容。允许空数组，省略时保存为 `[]` |
| `followUpNotes` | 字符串 | 否 | 随访备注，省略时保存为空字符串 |

```json
{
  "chiefComplaint": "咳嗽减轻",
  "examItems": [],
  "followUpNotes": "继续观察"
}
```

保存后返回以下结构。读取已填写记录时也返回相同结构。

```json
{
  "data": {
    "appointmentId": "1003",
    "chiefComplaint": "咳嗽减轻",
    "examItems": [],
    "followUpNotes": "继续观察"
  }
}
```

### 错误码

错误响应格式为 `{"code":"FORBIDDEN","message":"无权访问该预约的就诊记录"}`。

| HTTP 状态 | 错误码 | 使用场景 |
| --- | --- | --- |
| 400 | `INVALID_INPUT` | 日期缺失或格式不合法、状态无效、预约 ID 无效或保存请求体不符合字段要求 |
| 401 | `UNAUTHENTICATED` | 未登录或会话已过期 |
| 403 | `FORBIDDEN` | 角色或预约归属不匹配，或当前医生身份未关联医生 |
| 404 | `NOT_FOUND` | 请求的预约不存在 |
| 409 | `INVALID_STATE` | 医生尝试对 `BOOKED` 或 `CANCELLED` 预约保存记录 |
| 503 | `DATABASE_UNAVAILABLE` | 访问所需的数据库失败 |

## 初始化

1. 使用组员 2 已初始化的项目 MySQL 数据库，确认存在[样例数据](../sql/seed.sql)中的预约 1003。后端连接账号需要能查询 `appointments`、`schedules`、`patients` 和 `users`。从空库开始时，请先与组员 2 确认建表版本。当前[建表脚本](../sql/schema.sql)在 MySQL 8.0.45 上实测报错 1215，原因是预约表的生成列依赖了配置级联更新的外键列。
2. 按[项目启动说明](../../README.md)安装后端依赖并创建 `backend/.env`。填入实际的 `MYSQL_*`、`MONGODB_URI` 和 `MONGODB_DATABASE`。本机 MongoDB 的默认地址为 `mongodb://127.0.0.1:27017`。MongoDB 账号需要有权为 `medical_records` 创建索引并读写文档。
3. 在 `backend` 目录运行下面两条命令。初始化会核对 MySQL 中已完成的模拟预约 1003，为 `appointmentId` 创建唯一索引，并导入对应的模拟就诊记录。重复运行会保留已有记录。

```powershell
.\.venv\Scripts\python.exe -m flask --app app visits init-db
.\.venv\Scripts\python.exe -m flask --app app run --debug
```

## 联调验收

启用演示登录后，分别使用医生会话和患者会话执行下面的用例。

| 操作 | 预期结果 |
| --- | --- |
| `doctor_demo` 查询 `2026-12-25` 的 `COMPLETED` 接诊清单 | 列表包含预约 `1003` |
| `doctor_demo` 查询 `2026-12-28` 的清单 | 样例数据返回预约 `1008` |
| `doctor_demo` 查询 `2026-12-25` 的 `CANCELLED` 清单 | 样例数据返回预约 `1004` |
| 患者调用医生接诊清单 | HTTP 403 |
| 医生为本人负责且尚未填写记录的已完成预约首次保存，再用同一预约 ID 修改 | 两次均返回 HTTP 200，同一预约仅保留一份记录 |
| `patient_demo_3` 查看预约 1003 | HTTP 200，返回 `appointmentId` 为 `"1003"` 的记录 |
| 有权限的用户查看尚未填写的记录 | HTTP 200，返回 `{"data":null}` |
| `patient_demo` 查看预约 1003 的记录 | HTTP 403 |
| `doctor_demo` 向仍为 `BOOKED` 的预约 1001 写记录 | HTTP 409 |
