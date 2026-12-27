# 青禾门诊前端

使用 Vue 3、Vite、Pinia、Vue Router、Element Plus、Axios 和 ECharts。请仅录入模拟数据。

## 从仓库启动

1. 按仓库根目录 README 及 backend/docs/visit-records.md 初始化 MySQL 和 MongoDB。用 Python 虚拟环境进入 backend，设置好 .env 的 DEMO_AUTH、DEMO_PASSWORD、SECRET_KEY 和数据库连接。
2. 在 backend 运行 `python -m flask --app app visits init-db`，然后运行 `python -m flask --app app run --host 127.0.0.1 --port 5002`。
3. 安装 Node.js 22.12 以上的 22.x 版本。进入 frontend，首次执行 `npm ci`，以后执行 `npm run dev`。打开 http://127.0.0.1:5173/login 。前端把 /api 转发至本机 5002，若调整后端端口请同步修改 vite.config.js。
4. 登录页的身份按钮只切换选中状态。请手动输入账号，例如 patient_demo、doctor_demo、admin_demo 或 patient_demo_3。密码使用后端本地配置的 DEMO_PASSWORD。身份由后端会话确定。多个普通标签页共享 Cookie，演示时请退出后切换账号，或使用独立浏览器配置文件。

运行 `npm run build` 生成 dist。部署时将 /api 反向代理给 Flask，其他前端路由回退至 index.html。请勿打包 .env、node_modules、虚拟环境和本地数据库目录。

## 新账号

登录页点击「注册账号」，选择患者注册或医生申请。医生申请由管理员在「医生审核」处理。已有数据库升级步骤见仓库 README。注册账号使用本人设置的密码，不使用演示密码。

## 演示顺序

1. 管理员选择内科的演示医生，新增一个两三分钟后开始的排班。示例医生账号只能看到该医生负责的预约。
2. 患者选择同一天和内科，预约新时段。可先取消再预约，核对号源恢复。
3. 医生按日期查看接诊清单。排班开始后完成接诊，填写主诉、检查项目与随访备注并保存。检查项目用换行或逗号分隔。
4. 患者从就诊记录查看病历。也可用王患者账号查看样例预约 1003。
5. 管理员在预约统计选择包含该排班的日期范围，查看周统计与 CSV。界面包含结束日期，提交时将结束日加一天。总取消率按取消记录总数除以预约总数计算。

## 测试

- 在 frontend 执行 `node --test tests/summary.test.js`，验证聚合与导出。
- Windows 端到端测试使用 `python tests/run_windows.py`。需要已安装 Playwright 和 Chromium 的 Python、backend/.venv、已安装的前端依赖和 Windows 版 MySQL 8、MongoDB 8、Node.js。测试自动创建全新临时实例，无需手工修改已有数据库。
- 默认使用仓库同级 .clinic-local 下的 node/node.exe 和 mongodb/bin/mongod.exe，以及 D:/MySQL/bin。其他机器可设置环境变量 NODE_EXE、MONGOD_EXE、MYSQL_BIN、CLINIC_TEST_HOME。测试端口为 23306、27037、15002、15173。截图在 CLINIC_TEST_HOME/screens，服务日志在 lab.log。
- 测试按北京时间预约即将开始的时段，需预留数分钟。请避开午夜和种子数据的已有排班。
