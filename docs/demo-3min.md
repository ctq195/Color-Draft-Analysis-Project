# 3–5 分钟演示脚本（全合成数据，可离线）

前置：服务器运行在 `http://127.0.0.1:8732`（见 `docs/operations.md`）；使用 `artifacts/synthetic/synthetic-normal.pdf`、`synthetic-overlimit.pdf`。全程不连接生产平台、不调用外部模型；mock 不消耗积分。

| 时间 | 步骤 | 画面/要点 | 证据对应 |
| --- | --- | --- | --- |
| 0:00–0:30 | 打开 `http://127.0.0.1:8732/`，说明布局与接入前一致（监控默认关闭）；上传 `artifacts/synthetic/synthetic-normal.pdf` 并开始解析 | 复核台既有双栏布局、页签、原稿定位不变；顶部/悬浮入口默认不显示 `.nc-monitor` | 布局冻结 1440/375 像素差 0 |
| 0:30–1:00 | 进入任务后调用 `POST /api/tasks/{id}/orchestrate {"mode":"mock"}`（或演示脚本/按钮），刷新任务 | 后端生成 A 派工单 → 五岗顺序协作 → Q 复核通过；每岗回执均过定稿 `verify.py --pair`，Q 汇总过工作流校验 | `phase4-report` (a) 5 份 verifyExit 0、workflow 0 |
| 1:00–1:40 | 点击右下角悬浮入口（或 `?monitor=1`）打开只读监控抽屉 | 徽标 `MOCK 合成`；SSE 已连接；五岗工作单、10 类健康检查、事件时间线；按钮只有查看/筛选/定位/导出，没有锁定/审批/代签；点击证据 chip 可定位原稿并关闭抽屉 | `ui/monitor-ui-report.json`、`ui/monitor-mock-open-1440.png` |
| 1:40–2:10 | 切到“订单交接”页签，点击“填入教学示例”，勾选人工对照确认，点击“确认并生成导入 JSON” | 双校验通过后锁定，显示“确认稿已锁定”；点“下载 JSON”，说明 `schemaVersion=1.0`、`sourceSystem=ai-colorway-parser`；强调锁定、选配色、商务补录均为人工 | (a) platformVerify exit 0、导出字段 |
| 2:10–2:40 | 演示超限：上传 `synthetic-overlimit.pdf` → mock 编排 → 不勾选超限知悉直接锁定 | 返回 422“尺寸超限，须勾选已复核并保留审批提示”；勾选后再锁定成功，警告保留 `Logo 2 超限，需审批`，`approvalRequired=true`；员工从未审批 | `phase4-report` (c) |
| 2:40–3:20 | 演示定向退回与占位拦截（可二选一/口述）：① 正常稿注入 `b_miss_row` 故障 → Q 仅退回 B，B attempt2 换证据/方法后通过；② `synthetic-d6.pdf` mock 编排后锁定 | ① Q return target=B、工作流最终 0；② 定稿协议要求 D 记 `missing`，人工锁定被 `order-contract` 422 拒绝“核心缺失或占位” | (d)(b) |
| 3:20–3:50 | 断网/异常：说明离线时本地复核/锁定/导出可用，平台外链不可达；SSE 503 时显示“轮询补齐中”并自动重连；重复回执只记一次、旧版本 409、受控重试最多 2 次 | 可展示 `offline/offline-report.json` 与健康检查 duplicate 警告 | (e)(g)(h)(i)、`offline-report.json` |
| 3:50–4:10 | 收尾边界声明 | mock 是确定性合成员工；manual 需真实 LangHub 员工/人工回填；live 未验证默认 blocked `live_unavailable`，不消耗积分；全程只用合成数据 | `docs/claims-and-boundaries.md` |

快捷复现命令（可选）：

```bash
cd Color-Draft-Analysis-Project
python3 artifacts/phase4/scripts/phase4_acceptance.py all       # 11 场景，约 65 秒
python3 artifacts/phase4/scripts/contract_tests.py              # 40 项合同测试
node /tmp/monitor_ui_check.js <mockId> <manualId> <liveId> artifacts/phase4/ui
node /tmp/layout_check.js <mockId> /tmp/nc-layout-final
node /tmp/offline_check.js <未锁定taskId> artifacts/phase4/offline
```
