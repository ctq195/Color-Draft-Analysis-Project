# ADR-001：NovaCrest 彩稿复核台与 LangHub 五岗员工融合架构

- 状态：已采纳（2026-12-23）
- 范围：`Color-Draft-Analysis-Project` 本地 FastAPI + SQLite 复核台，与 A/B/C/D/Q 五岗联合协议融合
- 数据边界：仅使用自制合成彩稿、合成回执和测试商务值；真实资料出域默认关闭

## 1. 背景与基线核对

已核对：

- 现有本地链路：`start.ps1 + app.py + engine.py + contract.py + web/{index.html,style.css,app.js}`，SQLite 位于 `.local/orders/desk.sqlite`，现有上传、解析、复核、409 乐观锁、锁定、导出、人工回填回执均可回归。
- 联合协议（13:07 定稿包）：`NovaCrest-LangHub-定稿交付-20261223/04_联合协议与校验工具/`，基线：
  - `协议.md` 6042 B sha256 `d015c151e06f0189cd3cf15bab081a74c94d95eafdd320dd40d027209f85473f`
  - `verify.py` 25445 B sha256 `c5e5013036b5d0371df6aa0816e999033d9d742588648286bc64e30127d0886a`
  - `receipt.schema.json` 5830 B sha256 `5c796e3daad21143353efddeecbec18c889be1a12babc995fde729eae64c1104`
  - `dispatch.schema.json` 1953 B sha256 `dc9ea952b7a16f18f0ab0d10bed1e84949cbd8010c932b3b0c1da3d7bf61247f`
  - `order.schema.json` 2509 B sha256 `c5b52a479e3f4c8d60b1a963979f92362bafccd2740235f50a7f2540a8553d15`
  - `order.json` 5541 B sha256 `da4cad4de038e7dc01d14e09f5516cd7c15e72a29f042e62c26813ffb45924a2`
  - `workflow.json` 45915 B sha256 `454cf9d299d5366a7f49dfc35533a2da465f055ab15c5cb1255e373cfa265b6a`
  - `duplicate-ok.json` 47222 B sha256 `05bb751a79d801c42a1626a4eab62925d227d53ba1ea476efd769574354be1d1`
- 六岗角色校验器（13:07 定稿包 `01_上传用_六个技能包/*-root.zip` 解出；`.claude/skills` 挂载为只读且 A 岗为旧快照，运行时默认读取 `Color-Draft-Analysis-Project/vendor/langhub-final-20261223/skills/` 的可写定稿副本）：
  - `draft-route`（A）15650 B sha256 `5263505fc8cd572d217399ca6f9746e8e9158f2dadb7bca470a4774ad28706ea`（来源 `draft-route-root.zip`；旧只读挂载为 15649 B `be1e43a10b65867d5e7268e632c4bb8c4eefc5b8b72c7a8eadb56b1c886b8b32`，仅 `PASS: role preflight only` → `PASS: local preflight only` 一行差异，本项目未改动旧文件）
  - `colorway-check`（B）15650 B sha256 `4e8cef0e47ce47bf888dfec65fc9cc537fc70a9cad2ad3d906a4201db033fe11`
  - `artwork-check`（C）15650 B sha256 `5587cb639e1578f37ef78c213c5b318c5f4a94eba4cc9ece04835716ef31f636`
  - `bom-check`（D）15650 B sha256 `dc4cde838e77a9d82c89c44564407ebb7628b3667239b9711f5fd71180089443`
  - `cross-review`（Q）15650 B sha256 `21cda53da9f767f5a05367a15db819f723cbc4e68dacdfa30c1567ffb31b661c`
  - `order-contract`（Q 订单契约）25445 B sha256 `c5e5013036b5d0371df6aa0816e999033d9d742588648286bc64e30127d0886a`（与定稿协议 `verify.py` 同哈希）
- 历史证据：平台技术可行性实测报告、第三至第七轮联合验收/回归/收口记录（用户附件已补齐）。
- 材料差异：工作区 `images/01-LangHub平台能力与边界/content.md` 与 `images/02-NovaCrest多Agent强化方案/content.md` 两个路径为空目录；本 ADR 以平台实测报告、历史复核记录、联合协议原文与挂载校验器为准，不补造缺失文档内容。

### 1.1 基线纠偏记录（2026-12-23，用户复核后）

- 问题 1：原 ADR 记录 A 岗 `be1e43a1…`，与 13:07 定稿包实际值 `5263505f…`（15,650 B）不符。实际读取路径为工作区只读挂载 `.claude/skills/draft-route/scripts/verify.py`（15,649 B，mtime 2026-12-23 13:35:31），未在任何现有交付 zip 中找到该哈希；本项目未改动该文件。定稿 `draft-route-root.zip` 内脚本与旧挂载的差异仅一行：`print('PASS: role preflight only')` → `print('PASS: local preflight only')`。由于 `.claude/skills` 为只读挂载（`cp` 报 `Read-only file system`），已从定稿包六个技能 zip 解出到项目内 `vendor/langhub-final-20261223/skills/`，`integration/config.py` 的 `skills_dir()` 默认读取该副本（`NOVA_SKILLS_DIR` 可覆盖），六岗哈希已重新核对全部与定稿包一致。
- 问题 2：原 ADR 引用旧版 `NovaCrest-LangHub优化交付/01_优化包/4联合协议/`。已全部改读定稿 `NovaCrest-LangHub-定稿交付-20261223/04_联合协议与校验工具/`，`integration/config.py` 的 `protocol_dir()` 默认指向定稿目录，旧路径不再作为回退；本 ADR 与 `docs/phase0-capabilities-and-boundaries.md`、`artifacts/phase0-evidence/README.md` 已同步基线与哈希。
- 切换后复测：Phase 4 11 类 HTTP 验收、监控 UI、布局冻结（1440/375 像素差 0）、离线回退、40 项合同/负向用例均在定稿协议与定稿六岗校验器下重新跑通（见 `artifacts/phase4/`）。

## 2. 方案选择

**选定：混合 / 降级架构（本地主控 + 受控适配器）。**

| 候选 | 结论 | 原因 |
| --- | --- | --- |
| 全云端自动化 | 不选 | 实测报告显示单员工 `noumi_employee_dispatch` 可受理合成文本并异步成功，但 PDF 文件本体转发报 `DISPATCH_CONTEXT_UNAVAILABLE`；五员工自动协作/交接、轻系统 Agent 触发、后台续跑、员工互调均未验证通过；本账号没有可被本地后端直接调用的五岗 OpenAPI 闭环。 |
| 纯本地 mock | 不选 | 可离线演示，但无法接入真实角色校验器与人工交接。 |
| **本地 FastAPI 主控 + mock/manual/live 适配** | **采纳** | 本地持有唯一事实源、证据、派工与回执台账；mock 用于可复测闭环，manual 用于真实员工/人工交接，live 仅在明确配置且实测通过后启用；当前无配置时 live 明确阻断，不伪装成功。 |

### 2.1 三种适配的边界

- **mock（默认可离线）**：`integration/mock_agents.py` 确定性合成员工，只读派工单 `inputs/context`，不调用 LLM、网络、平台或模型、不消耗积分；回执带合成标识，界面持续显示 `MOCK · 合成回执`。只使用只读挂载的真实角色校验器做 `--pair` 规则校验；结果仅映射到复核台草稿，不写订单、不锁定、不审批。
- **manual（人工/真实员工交接）**：系统生成并保存原始协议派工单后暂停；操作者将派工单与证据通过真实 LangHub 员工工作台/平台工具交给员工（或人工按证据填写），并将回执 JSON 交回 ingest API；后端保存原始派发与原始回执并执行 `--pair` 后推进。不会伪造“真实员工已执行”；五岗真实在线自动闭环与工作台自动触发仍未验证。
- **live（受控占位）**：仅在显式配置 URL、token 且 `NOVA_LANGHUB_LIVE_VERIFIED=1` 时尝试通用 HTTP POST；默认 `live_unavailable` 并停止，不反复重试消耗积分。

### 2.2 live 受控占位的具体依据（非“尚未尝试”）

1. **文件交接不可用（已实测失败）**：两次将 Agent 创建的合成 PDF 作为 `noumi_employee_dispatch` 材料转发均返回 `DISPATCH_CONTEXT_UNAVAILABLE`；员工未读取 PDF 文件本体（`artifacts/phase0-evidence/raw/WBTEST_dispatch_log.json`）。
2. **平台工具不是本地后端可用的 OpenAPI**：当前账号可见的是平台工具 `noumi_employee_dispatch`/`noumi_employee_topics_list`，本环境未取得可受权配置的五岗 HTTP 端点与 token；现有轻系统部署 bundle 中 `dispatch/employee/员工/Agent/fetch(` 命中数为 0（`raw/cloud_bundle_check.json`），没有服务端队列或 Agent 调用代码。
3. **单员工文本 dispatch 不能满足五岗协议闭环**：WBTEST-02 仅 1 个员工处理 1 段内联合成文本，不是 A/B/C/D/Q 协议回执；WBTEST-03 平台状态 SUCCEEDED 但回调在 DSC-03 截断；员工互调当前环境无工具（S17=F），五员工自动协作/自动交接未验证。
4. 因此 live 作为受控占位，不把“有工具入口”或文档描述当作已有 HTTP 能力；需要平台管理员提供受权端点/连接器并完成单稿容量、超时、失败重试验收后再启用。

证据包：`artifacts/phase0-evidence/README.md`、`langhub-probe-records.json`、`monitor-and-layout-plan.md` 与 `screenshots/before-1440x900.png`、`before-375x812.png`。

## 3. 数据流

```
合成 PDF
  └─ POST /jobs (现有上传，≤50MB/≤120页/只允许本机) 
      └─ POST /jobs/{id}/parse {ocr:false,...} (现有解析，可选)
          └─ engine.parse → 页面对象 JSON + draft
              └─ integration.evidence_from_parser
                  ├─ E/P/F/C/L/BOM 证据（联合协议 5 字段：id,page,region,text,method）
                  └─ 双映射：协议 evidence id ↔ 本地 object id / box / 页面
                      └─ integrate 状态机（SQLite 同库新表）
                          ├─ A 跟单审稿员：款式/款名 + 分岗页域 plan
                          ├─ B 配色核对员（独立工作单）
                          ├─ C 图案工艺员（独立工作单）
                          ├─ D 物料结构员（独立工作单）
                          └─ Q 订单质检员：checks/discrepancies/target
                              ├─ RETURN 定向退回 B/C/D，最多两轮，重发必须 supersedes 且更换 inputs 或 method
                              └─ REVIEW → 映射回本地 draft/edit（人工值优先，不自动确认/锁定）
                                  └─ 人工复核台（选配色、补商务、勾选对照、超限知悉、锁定）
                                      ├─ contract.export 本地规则
                                      ├─ order-contract/scripts/verify.py 平台契约
                                      └─ 人工导出/回填下游回执（人工或下游平台操作）
```

## 4. 信任边界

1. 主控后端 / SQLite 是任务状态、revision、派工单、原始回执、人工修改、订单导出与回执的唯一事实源；重放文件不能自证身份或最新版本。
2. 数字员工只能返回工作单回执；不能写订单库、锁定、审批、提交生产平台或代替跟单员签字。
3. 最终确认、订购配色、商务补录、超限知悉、导入与回执均为人工/下游平台动作，界面上不提供“代审批”或“员工直接写订单”。
4. `verify.py --pair` 只读预检是逐回执硬闸门；任一角色回执未通过则不得进入下一岗，不得把未通过回执写成完成。
5. 所有对外能力遵循数据边界：只处理合成数据；live 适配器默认关闭，未配置 `NOVA_LANGHUB_LIVE_URL/TOKEN` 时明确返回不可用；监控 API 对密钥/令牌字段脱敏。

## 5. 失败与降级

| 场景 | 行为 |
| --- | --- |
| 平台/网络不可用 | mock/manual 本地闭环不受影响；live 不重试轰炸，记录原始错误并中止等待人工处理 |
| 角色校验未过 | 原始 stdout/stderr/exit code 留存，任务进入 blocked/failed，显示健康告警；不自动重复同一输入 |
| Q 定向退回 | 仅重派 target；attempt+1、supersedes 旧单、method 或 inputs 改变；同一 target 最多两轮，超出进入 blocked |
| 重复回执 | 按 `(taskId, revision, workOrderId, part)` 去重，只记一次，记录重复事件，不改变状态 |
| 迟到旧版 | revision 小于当前任务版本或 supersedes 不是当前有效单的回执被拒绝，留原始留存与事件 |
| partial/HOLD/unchecked | 不当作 done；任务进入待人工/阻断，不进入订单候选 |
| 人工先改值后协作完成 | 映射时人工字段值优先，不静默覆盖；提示差异复核 |
| 断网 | 本地复核、导出、SSE 重连/轮询均可用；SSE 断线后按 `Last-Event-ID` 或 `after` 续传 |
| 已确认/已导入但订单契约未过 | 锁定前执行平台契约实测；D6 占位等直接 422，不进入已确认/已导入 |

## 6. 监控与界面约束

- 新增 `web/monitor.js`、`web/monitor.css`，所有新增样式作用域为 `.nc-monitor`。
- 默认关闭；仅当后端 `MONITOR_ENABLED=1` 或 URL `?monitor=1` 时注入固定悬浮入口与右侧抽屉；窄屏为全屏 sheet。
- 在关闭状态下，不改动现有 DOM 结构、id/class、事件绑定、全局 CSS 变量/字体/栅格/页签，不引入框架或构建步骤；1440/375 同视口截图需逐像素对比。
- 监控面板只读：无改值、锁定、审批、代签、写订单按钮；仅可查看、筛选、定位原稿证据、导出脱敏快照。
- mock/manual/live 模式在面板显著位置持续标识；重试/取消等受控操作只能走独立 API（需权限、二次确认、审计、受配额/停止规则约束），不放入只读面板。

## 7. 人工环节

- A/B/C/D/Q 协作完成后由人工在复核台确认字段、选择订购配色、补录商务信息、对照原稿、知悉超限审批提示并锁定；
- 下游平台导入与回执由人工或下游平台完成并回填；
- Q 退回超过轮次、partial/HOLD、占位字段、低置信度、超限等均由人判断，不由数字员工审批。

## 8. 未验证事项（截至 2026-12-23）

- LangHub 五员工在线自动协作、A→B/C/D→Q 自动交接、云端后台续跑与员工互调未验证，不作为默认可运行能力。
- 本地后端直连 LangHub 的正式 OpenAPI 端点在本次交付中未取得/未实测；live 适配器仅提供需显式配置的通用 HTTP 适配路径，默认关闭且状态标记为未验证。
- PDF 文件本体经平台转发未打通（历史实测返回 `DISPATCH_CONTEXT_UNAVAILABLE`）；本地方案使用协议证据文本（来自合成 PDF），不伪装成平台已能读取 PDF。
- 真实教学订单、真实客户彩稿未使用；全部验收使用自制合成数据。
- 云端部署（HTTPS、反向代理、多实例）不在本次本地闭环验证范围。
- 员工工作台 UI 手动上传 PDF 是否自动触发/员工能否读取文件本体、WBTEST-03 截断后的完整结果、五岗真实在线自动协作，均需人工在平台界面确认，未纳入通过项。
