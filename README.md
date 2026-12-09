# 中餐厅智能点餐与供餐协同系统

单店堂食项目。包含 Vue 3 顾客、前厅和后厨三端，FastAPI 接口，MySQL 业务数据和 CP-SAT 整桌搭配。详细需求以 [V2.0 评审稿](docs/项目计划书（V2.0评审稿）.docx) 和 [项目细则执行书](docs/中餐厅智能点餐与供餐协同系统项目细则执行书.docx) 为准。

## 本机演示

从本机运行后打开 `http://127.0.0.1:5178`。首页可浏览特色菜、九大菜系和主题餐桌。点餐助手在 `/order`，菜单在 `/menu`，会员登录在 `/login`。员工登录支持角色分权：前厅主管 `staff`（全权限）、前厅协作岗 `staff2`（仅限开台接待、二维码、已出菜送达与桌边服务，无权修改库存、看账单、改 AI 配置或关台，服务端统一返回 `403`）、后厨账号 `kitchen`，演示员工密码由 `DEMO_ACCOUNT_PASSWORD` 配置，默认 `table-demo-2026`。演示会员使用手机号 `13800001101` 或 `13800001102` 登录，初始密码为各自手机号后六位。

顾客可直接开始点餐，由系统分配空桌。已开台的同桌可扫该餐桌二维码加入。普通顾客可选填手机号，仅关联本餐。会员登录后可选择沿用已保存的口味。

[点餐演示走查](docs/点餐演示走查.md)包含顾客演示空桌、前厅待收款示例和三个后厨出菜阶段的准备方式。

### Docker Compose

1. 复制 `.env.example` 到 `.env`，填写独立数据库密码与随机 `APP_SECRET`。
2. 在项目根目录执行 `docker compose up --build`。初始化 SQL 由 MySQL 在新数据卷中按顺序执行。
3. 打开 `http://127.0.0.1:5178`。演示种子由后台在 `DEMO_MODE=1` 时导入。另建 Compose 项目及端口可准备一套独立验收数据。

已有库升级时，依序执行尚未应用的 `003_app.sql` 至 `010_modifiers_seed.sql`。`008` 在原有服务记录中增加结账通知；`009`–`010` 增加加密持久化的运行期大模型配置表与结构化规格种子数据。员工现场收款后，在前厅核对整桌实收再关台。普通顾客的对话、手机号和本餐偏好随关台清理，餐厅账单独立保留。会员授权保存的长期口味独立保留。

### 已有本机 MySQL

新建项目空库和独立账号。依次执行 `database/001_schema.sql` 至 `010_modifiers_seed.sql`。设定后端的 `DB_HOST`、`DB_PORT`、`DB_NAME`、`DB_USER`、`DB_PASSWORD`、`APP_SECRET`。应用运行时可在 PowerShell 用 `$env:变量名='...'` 赋值。

在 `backend` 下安装 `requirements.txt`。使用 `DEMO_MODE=1` 时先执行 `python -m app.bootstrap`，再执行 `python -m uvicorn app.main:app --host 127.0.0.1 --port 18090`。在 `frontend` 下执行 `npm ci` 和 `npm run dev -- --port 5178`。Vite 默认代理到 `18090`，可用 `VITE_API_TARGET` 指定另一地址。

## 模型与业务口径

后端读取 `MODEL_BASE_URL`、`MODEL_NAME`、`MODEL_API_KEY`。首选 DeepSeek 的 OpenAI 兼容接口。点餐会话保存最近记录，工具结果回传模型生成答复，回复经 SSE 传到顾客端。配置缺失或接口失效时可用本地点餐或菜单。CookAgent 提供设计参考，餐厅 API、工具及事务由本项目实现。

金额存整数分，按营业日计算整桌实收。普通顾客周二 9 折，其余日期原价。会员周二 7.9 折，其余日期 8.8 折。折扣按整桌原价计算一次，四舍五入到分。已收款订单保留当时的实收记录。

对话助手遵循「以问答为主，提醒后照常推荐」原则：支持单菜系切换、多菜系自由混搭或恢复不限菜系，支持在对话卡片与草稿胶囊条内直选微调备注；当询问或点选含本桌过敏原/忌口或偏辣菜品时，系统会给出醒目安全提醒并仍支持在确认提醒后加菜附带分开盛放备注。口味用清淡、咸鲜、香辣、酸甜、酱香、甜口、清香七组展示，新增同桌口味默认兼顾保留。后厨看板支持按制作档口（热菜炉灶、凉菜拼盘、汤羹煲仔、饮品茶吧、主食点心）筛选与出菜耗时 SLA 预警。

未核实的配料仍需向门店核对。价格、余量、批次和后厨进度由数据库读取。采用搭配、多菜带备注点单、歧义菜品澄清、核对订单、查进度和统一结算均可由顾客在对话内发起，订单、前厅与后厨共用同一份事务数据并通过短效单次 SSE 票据实时同步。导入数据中的定价、配方、批次和库存为演示样例，线上使用图片前请按两份图片来源表核实许可。

## 开发与验收

- Vue 前端在 `frontend/`（路由懒加载与分包构建），FastAPI 后端按 `routers/`、`services/agent/` 与连接池模块化组织。接口前缀 `/api/v1`，业务字段使用 `snake_case`。
- 首页和未入桌菜单通过 `GET /api/v1/catalog` 读取上架菜品。桌边餐单、配方与批次详情继续使用本餐授权接口，SSE 长连接经 `POST /api/v1/auth/sse-ticket` 换取单次短效票据。
- Apifox 可导入 [随项目附的 OpenAPI](docs/openapi.json)，或从本机 FastAPI 地址 `http://127.0.0.1:18090/openapi.json` 获取。顾客与员工凭证通过 `Authorization: Bearer` 发送，关联会员补充 `X-Member-Token`。
- `backend/tests/verify_flow.py` 用独立演示库检查下单、并发、`staff`/`staff2` 权限拦截、退菜库存回补、溯源、过敏约束、关台 AI 脱敏审计轨迹与对话原文清理。用 `TEST_BASE_URL` 指向测试 API。
- `backend/tests/verify_agent_meal.py`、`eval_agent_scenarios.py` 与 `eval_human_variability.py` 覆盖多口味、跨菜系混搭、分菜备注点单、歧义澄清、清空草稿二次确认、边界转人工/拒答、Prompt 注入防护、SSRF/SSE 防重放、出菜与统一结算。
- 在 `backend` 目录执行 `python -m unittest discover -s tests` 与 `python tests/verify_recommendation.py` 进行无数据库单元测试和 30 组推荐约束验证。多轮模拟 DeepSeek 协议检查由 `verify_flow.py` 在流程中调用。
- `frontend/tests/verify_browser.cjs` 用独立演示桌复跑三端界面。运行方法、已测用例及截图见 [改版验收](docs/改版联调验收.md)。初版记录见 [联调验收记录](docs/联调验收.md)。
- [数据库设计](docs/数据库设计.md) · [本次改版方案](docs/Agent主导点餐改版执行方案.md) · [改版验收](docs/改版联调验收.md) · [新版界面验收](docs/新版界面验收.md)
