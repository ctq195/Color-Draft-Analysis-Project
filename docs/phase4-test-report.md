# Phase 4 验收测试报告（定稿协议基线）

日期：2026-12-23（UTC）　运行环境：本地 `/tmp/nc-run`，FastAPI 127.0.0.1:8732，SQLite `/tmp/nc-run/.local/orders/desk.sqlite`
协议基线：`NovaCrest-LangHub-定稿交付-20261223/04_联合协议与校验工具/`（`verify.py` 25445 B `c5e50130…`）
六岗校验器：`vendor/langhub-final-20261223/skills/`（A `5263505f…` 等六岗均与定稿包一致）
数据：全部为 `scripts/make_synthetic.py` 生成的合成 PDF 与合成回执；未使用真实客户/课程彩稿。

## 1. 汇总

| 验收项 | 结果 | 证据 |
| --- | --- | --- |
| Phase 4 HTTP 验收（a–k 共 11 场景） | **11/11 通过** | `artifacts/phase4/phase4-report.json`，用时约 65 秒 |
| 合同/合成回执负向测试 | **40/40 通过** | `artifacts/phase4/contract-tests-report.json` |
| 监控 UI Playwright（9 组） | **9/9 通过** | `artifacts/phase4/ui/monitor-ui-report.json` |
| 布局冻结像素对比（1440×900、375×812） | **0 像素差异，SHA 相同** | `artifacts/phase4/ui/layout-freeze-report.json` |
| 断网回退（拦截全部非本机请求） | **通过** | `artifacts/phase4/offline/offline-report.json` |
| 既有单元测试 `test_rules/test_fixes/test_layout` | **23 项运行：17 通过、6 跳过**（跳过项需 `../彩稿` 真实样例 PDF，数据边界内未使用） | `/tmp/unit.log` 摘要见 §5 |
| 外部积分消耗 | **0** | `artifacts/phase4/credits-and-timings.json` |

## 2. Phase 4 HTTP 验收（定稿协议重跑）

| 场景 | 断言要点 | 实测结果 |
| --- | --- | --- |
| (a) 正常：双配色多 Logo BOM 续表 | 5 份逐岗 `--pair`、workflow、双校验、锁定、导出 | 5 份回执 verifyExit 全 0；workflow exit 0；platformVerify exit 0（`PASS: local preflight only`）；锁定 200；过期 rev 409；导出 `schemaVersion=1.0`、`sourceSystem=ai-colorway-parser`；2 Logos、3 配色行；上传 9,924 B / 解析 0.29 s |
| (b) D6 占位（TBD） | 定稿协议 + 平台订单契约拦截 | 定稿协议要求 D 岗记 `missing materials.0.name`，run 到 `human_review`；锁定请求 422 `平台订单契约校验失败 REJECT: 核心缺失或占位`；仅占位订单单独校验 exit 1 同错误 |
| (c) 90mm 超限 | 未勾选知悉 422，勾选后 200，`approvalRequired=true` 与警告保留 | 未勾选 422 `尺寸超限，须勾选已复核并保留审批提示`；勾选后 200；LG-02 rawWidth `90 mm`、width 3.5433 in、approvalRequired true；warnings `["Logo 2 超限，需审批"]`；platformVerify exit 0 |
| (d) Q 只退回 B | Q status=return、target=B；B attempt 2 换 method/supersedes；Q 重审通过 | Q 退回 1 次 → B attempt 1/2 → workflow exit 0；Q 工作单 attempt 1/3（重审）；无 C/D 重派 |
| (e) manual 人工交接 | 原始回执逐字保存、重复去重、5 收据、workflow 0 | `rawReceiptPath=receipts/WO-91fe9de126824514.raw.json`；重复 ingest 返回 `duplicate:true` 且仅 `duplicate_receipt` warning；receiptCount 5；workflow exit 0 |
| (f) 两轮后耗尽 | 同一岗位 B 最多 3 次尝试/2 轮退回 | Q return 3 次；B attempt 1/2/3（expanded-evidence → alternate-method）；run blocked `attempts_exhausted: 同一岗位退回超过两轮` |
| (g) 失败受控重试 | 无 confirm 422；两次成功；第三次 409；审计事件 | 初始坏回执 422；无 confirm 422；两次受控重试产生 revision 2、3；第 3 次 409 `quota_exhausted`；审计 `controlled_retry` 事件 2 条 |
| (h) 迟到旧版隔离 | 旧 revision 回执 409 `late_revision` | HTTP 409，code `late_revision`，事件 1 条；当前 run 仍 `human_review` |
| (i) SSE 断线续传 | `Last-Event-ID` 与 `after=` 一致 | 总事件 16；midSeq 9；两者均返回 seq 10–16；`retry: 2000` 与 `id:` 帧头存在 |
| (j) live 受控占位 | 不配置即 blocked `live_unavailable`，0 员工运行、0 积分 | status blocked，error `live_unavailable…`；workOrders 1（仅保留 A 派工记录）；agentRuns 0；modeInfo liveVerified false |
| (k) ≥30MB PDF | 上传/解析可用 | 32,505,889 B 上传 1.44 s，解析总耗时 0.42 s，5 页，状态 待复核 |

样本目录：`artifacts/phase4/samples/{a-normal,b-d6,c-overlimit,d-q-return-b,e-manual-happy,f-attempts-exhausted,g-retry,h-late-revision}/`，含 `order-export.json`、`events.json`、`monitor-overview.json`、`verify/` 原始派发/回执/校验输出。

## 3. 合同与负向测试（40 项）

覆盖：五岗 `--pair` 正向（协议校验器 + 各自角色校验器）、错岗 owner、done/RETURN 决策不一致、裸回执、B 部位/位置不一致、B 占位无 `missing` 被拒而有 `missing` 通过、Q 有差异却无 target、C 缺必需条款、参考 workflow 正/负向、`duplicate-ok.json`、参考订单正向、TBD 占位拒绝、totalQty 不一致拒绝、交期早于下单日拒绝、未勾选人工确认拒绝、本次导出正常订单通过平台订单契约。详见 `artifacts/phase4/contract-tests-report.json`。

## 4. 监控 UI、布局冻结与断网回退

- 监控 UI（9/9）：默认关闭无 `.nc-monitor` 节点且无 SSE 请求；打开后 SSE 已连接、徽标 `MOCK 合成`、五岗工作单 + 10 类健康检查 + 只读声明；按钮中无 `锁定|审批|代签|写订单|提交生产|保存修改|解锁`；筛选空态/等级筛选；证据 chip 点击调用 `window.locate(localId)` 并关闭抽屉；导出只读快照 `readOnly:true`；503 模拟断线显示 `SSE 断开 · 轮询补齐中` 并恢复后自动重连 `SSE 已连接`；manual 任务显示 `MANUAL 人工交接`；live 任务显示 `LIVE 未验证` 与 `live_unavailable`；375×812 抽屉全屏 `x=0,w=375,h=812` 且无横向溢出。截图：`artifacts/phase4/ui/monitor-*.png`。
- 布局冻结：阻断 monitor.css/js（before）与启用前默认状态（after）在 1440×900、375×812 的 PNG SHA256 完全相同，像素差 0；`enabled` 态保留独立截图。对比文件：`before/after-{1440x900,375x812}.png` 与 `layout-freeze-report.json`。
- 离线：阻断全部非 `http://127.0.0.1:8732` 请求后，任务 `#AI-9f4906…` 正常打开（待复核），填写教学示例、勾选对照、锁定成功，导出 JSON 校验 `schemaVersion=1.0` / `sourceSystem=ai-colorway-parser`；尝试访问生产平台外链失败（`Failed to fetch`）；本地回填离线占位回执成功且无页面错误。截图 `artifacts/phase4/offline/offline-locked-1440.png`。

## 5. 既有单元测试

命令：`cd /tmp/nc-run && python3 -m unittest -v test_rules test_fixes test_layout` → `Ran 23 tests … OK (skipped=6)`。
跳过 6 项均为需要 `../彩稿` 下真实样例 PDF 的用例（`test_bom_material/test_cover_colors/test_decimal/test_five/test_image/test_partial_draft`），按数据边界未引入真实彩稿；其余 17 项（缺省值、阈值、单位、多行配色、短款号、中文字段、布局冲突等）通过。

## 6. 发现并修复的集成缺陷（复测后保留）

1. mock 异常分支在已关闭 SQLite 连接上 `get_run` → 改为独立新连接读取。
2. 多轮退回时 `_retry_inputs` 把工作单 ID 当证据沿用、历史工作单 ID 无输出上下文 → 过滤证据 ID 并保留全部已接收工作单输出。
3. 重复回执应记 warning：验收断言从“健康检查全 ok”改为“仅 error 级必须 ok 且 duplicate_receipt 计数≥1”。
4. Logo 证据 hydration 后二次解析丢失 `Logo ID`/`Colors` 注解行（影响迟到旧版场景新 revision）→ 以图案本体为锚点吸附注解行。
5. `app.py` 的 `meta_json` 仅在 save/lock 分支赋值，人工回执/解锁分支 `UnboundLocalError` → 在 `change()` 入口初始化 `meta_json=j['meta']`；离线回执记录复测通过。
6. 定稿协议切换适配：`integration/config.py` 默认协议目录改为定稿包、默认技能目录改为从定稿六技能 zip 解出的 `vendor/langhub-final-20261223/skills/`；D6 验收语义按定稿规则更新。
