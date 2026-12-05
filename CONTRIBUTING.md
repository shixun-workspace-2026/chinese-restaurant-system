# 贡献指南 (Contributing)

欢迎为 **中餐厅智能点餐与供餐协同系统** 提交改进与 PR。

## 开发与验证流程

1. **后端 (`backend/`)**：
   - Python 3.11+，安装 `requirements.txt`（推荐同步运行 `ruff check`）。
   - 修改路由或 Agent 逻辑时保持 `backend/app/routers/` 与 `backend/app/services/agent/` 职责边界清晰。
   - 涉及数据库结构变更时在 `database/` 按序号新增幂等 SQL 文件并在 `schema_migration` 登记版本号。
   - 提交前须通过：`tests/test_billing_math.py`、`tests/verify_recommendation.py`、`tests/verify_flow.py`、`tests/verify_agent_meal.py` 及 `tests/eval_agent_scenarios.py`。

2. **前端 (`frontend/`)**：
   - 使用 Vue 3 `<script setup lang="ts">` + Pinia + TypeScript strict 模式。
   - 保持 `GuestView.vue`、`StaffView.vue` 与抽离组件的单一职责；SSE 连接统一经由 `openAuthorizedEventSource` 申请短效票据。
   - 提交前须通过：`npm run build`（`vue-tsc --noEmit && vite build`）及 `frontend/tests/verify_browser.cjs`。

3. **安全原则**：
   - 严禁在 URL 查询参数中透传长效 Bearer Token，严禁提交 `.env` 与任何真实 API Key / 数据库密码。
