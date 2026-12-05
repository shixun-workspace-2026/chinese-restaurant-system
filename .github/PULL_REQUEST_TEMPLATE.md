## 变更说明
<!-- 简述本次修复或新增的功能模块 -->

## 检查清单
- [ ] 已在隔离测试库跑通 `verify_flow.py`、`verify_agent_meal.py` 与 `eval_agent_scenarios.py`
- [ ] 前端通过 `npm run build` (`vue-tsc --noEmit`) 与 Playwright `verify_browser.cjs`
- [ ] 涉及数据库表结构变更时已附带幂等迁移 SQL (`database/0XX_*.sql`)
- [ ] 无敏感密钥、真实 API Key 或 URL Token 明文泄露风险
