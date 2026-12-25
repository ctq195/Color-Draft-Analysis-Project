# 能力主张与边界（claims & boundaries）

证据分级：**已实测**＝本机本次运行保存了请求/响应/文件/截图；**历史实测**＝用户提供的平台探针记录；**界面/文档有入口**＝不视为已跑通；**未验证**＝不宣称可用。

## 1. 可以主张（已实测，合成数据）

| 主张 | 证据 |
| --- | --- |
| 本地 `start.ps1 + FastAPI + SQLite` 复核台原有上传/解析/复核/409/锁定/导出/人工回执链路未被破坏，新增集成层自动迁移不修改 `jobs` 既有列 | `test_rules/test_fixes/test_layout` 17 项通过；Phase 4 (a)(e)(k)；离线回退 |
| 五岗 `mock` 闭环 A→B/C/D→Q 可离线运行，逐回执调用定稿角色 `verify.py --pair`，Q 汇总通过定稿协议 `verify.py` | `phase4-report.json` (a)(c)(d)；`contract-tests-report.json` 40/40 |
| Q 可定向退回 B/C/D，最多两轮；第二轮必须更换证据或方法；超过进入 blocked | (d) 一次退回后重审通过；(f) B 三次尝试后 `attempts_exhausted` |
| 重复回执只记一次并留审计 warning；旧 revision 回执 409；同任务幂等 | (e) duplicate； (h) late_revision 409；验收 (e) 5 收据 |
| 人工交接 `manual` 模式会暂停等待真实员工/人工回执，保存原始派发与原始回执并校验后推进 | (e) `rawReceiptPath=receipts/WO-91fe9de126824514.raw.json`、5 收据、workflow 0 |
| 最终订单通过 `contract.py` 导出 + 定稿 `order-contract/scripts/verify.py` 双校验后才锁定（失败 422） | (a)(c) platformVerify exit 0； (b) TBD 占位 422；离线导出 |
| 90mm 超限必须人工勾选知悉，保留 `approvalRequired=true` 与警告；未被员工审批 | (c) 未勾选 422 / 勾选后 200 / warnings |
| 监控面板默认关闭时布局逐像素不变；只读、无写订单/锁定/审批/代签按钮；SSE 断线轮询补齐与自动重连；mock/manual/live 标识 | `monitor-ui-report.json` 9/9；`layout-freeze-report.json` 0 diff；`ui/*.png` |
| 断网时本地复核/保存/锁定/导出仍可用，平台导入留待联网后人工操作 | `offline/offline-report.json`；`offline-locked-1440.png` |
| `live` 未配置/未实测时 blocked `live_unavailable`，不调用外部、不消耗积分 | (j) workOrders 1、agentRuns 0、credits-and-timings.json externalCredits=0 |

## 2. 不能主张 / 未验证

- **不能主张 LangHub 五岗真实员工在线自动协作已打通**：历史探针仅验证单员工内联合成文本 dispatch 可异步返回；五员工自动协作/交接、工作台自动触发、关闭页面后台续跑、员工互调均未验证。
- **不能主张本地后端可直连 LangHub 五岗 HTTP API**：本账号未取得受权端点与 token；`live` 适配器只是显式配置后的通用 HTTP 占位，默认阻断，状态标注“未验证”。
- **不能主张平台已能读取 PDF 文件本体**：历史两次转发合成 PDF 返回 `DISPATCH_CONTEXT_UNAVAILABLE`；本方案证据文本来自本地解析合成 PDF，不冒充平台读 PDF。
- **不能主张真实 OCR/视觉模型质量**：未安装 RapidOCR/onnxruntime，Ollama 模型未在本次闭环调用；只用文本型合成 PDF。
- **不能主张扫描件/真实客户彩稿/真实教学订单已验证**：数据边界内未使用真实资料，相关 `test_rules` 6 项因缺 `../彩稿` 样例跳过。
- **不能主张云端部署、多实例并发、HTTPS 反向代理已验证**：仅本地 127.0.0.1:8732 单实例。
- **不能主张 D6 占位会在协议阶段被拦截**：定稿协议下 D 岗按规则记 `missing` 放行至人工复核台，由 `order-contract` 在锁定时 422 拦截；协议单独校验并不替代订单契约。
- **不能主张人工在平台点击“导入并校验”的重试/失败路径已覆盖**：平台导入与回执由人工联网操作；本地面板仅记录人工回填结果。

## 3. 权限与数据边界（持续生效）

- 只用自制合成彩稿与合成回执；未上传真实客户/课程彩稿到公共模型或未授权环境；未提交 `.local/`、真实教学订单、模型缓存、venv、含原稿截图。
- 数字员工只能返回工作单回执；不能写订单库、锁定、审批、提交生产平台或代签。最终确认、选订购配色、补商务、超限知悉、锁定、导入与回执均为人工/下游平台动作。
- 后端 SQLite 是任务状态、revision、派工单、原始回执、人工修改、订单导出与回执的唯一事实源；人工确认值优先，重解析不静默覆盖。
- 监控只读；受控重试/取消等为独立 API，需权限、`confirm:true`、审计与配额限制（2 次上限）。
- 确定性校验兜底：尺寸换算/超限、占位、日期、金额、证据引用由规则与 `verify.py` 校验，不用 LLM 代替。
