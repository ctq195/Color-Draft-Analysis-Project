# 联合协议 ↔ 本地复核台契约映射

范围：定稿包 `NovaCrest-LangHub-定稿交付-20261223/04_联合协议与校验工具/` 的 `dispatch.schema.json`、`receipt.schema.json`、`order.schema.json` 与 `Color-Draft-Analysis-Project` 的解析草稿/复核台字段。实现位于 `integration/{protocol,evidence,orchestrator,monitor}.py`。

## 1. 工作单/回执主链

- `integration.protocol.header` 生成固定六字段头：`project=NovaCrest`、`taskId`、`revision`、`knowledgeVersion=K1.0`、`pages`、`mode`（mock/manual/live）。
- `make_dispatch`：`id/owner/attempt/part/total/scope/inputs/context/method/supersedes`；`inputs` 为证据 ID 与依赖工作单 ID 的有序并集，`context` 按同一顺序放证据对象或前序回执 `output` 数组（供定稿 `verify.py` 的 `merge` 精确比对）。
- 依赖关系：B/C/D 依赖当前 A；Q 依赖当前 A/B/C/D；Q 退回后的重派依赖当前 A + 被替代旧单 + 当前 Q 退回单；新的 Q 依赖当前 A/B/C/D + 被替代旧 Q。退回后旧工作单 ID 仍可回查其历史输出。
- `make_receipt`：回执必含 `header,id,owner,attempt,total,part,status,output,issues,finalDecision,nextActionForHuman,end=true`。`done→REVIEW`；`return→RETURN` 且仅 Q 可退回、`output.discrepancies` 非空、`target∈{B,C,D}`。
- `issues` 必须以 `missing|unchecked|business|approval|technical|review` 加空格开头（定稿 `ISSUE_RE`）。核心字段含 `待确认/TBD/XXX/FPO` 等占位时，必须存在 `missing …` 问题记录，否则定稿 `verify.py` 拒绝该回执。
- 各岗 `rules` 必含：A `K1-01`；B `K1-02`；C `K1-04,K1-06`；D `K1-03`；Q 在存在超限图案时必含 `K1-04,K1-06` 且带 `approval …` 问题。行级 `refs` 必须是本回执 `refs` 子集，`refs ⊆ 本单证据 ID`。

## 2. 证据 ID 与本地定位映射

`integration/evidence.py` 将解析器对象转成协议证据（`{id,page,region,text,method}`），同时写 `evidence-map.json` 与 SQLite `mapping` 表，保存 `evidence_id ↔ local object id / page / box / role / work_order_id`。

| 证据 ID | 含义 | 本地草稿来源 |
| --- | --- | --- |
| `P{n}` | 第 n 页整页文本/摘要 | 页面对象 |
| `F-{field}` | 字段（itemNumber/styleName/silhouette/closure/sweatband/brim/material/…） | `meta.draft.fields[field]` |
| `C{g}` / `C{g}-R{r}` | 第 g 套配色组标题 / 第 r 条部位颜色行 | `meta.draft.colors[g]` 与 `rows[r]` |
| `L{n}` | 第 n 个 Logo 图案（位置/工艺/原始宽高/编号/颜色） | `meta.draft.logos` |
| `BOM-{n}` | BOM 行（料号/类别/成分） | `meta.draft.materials` 与字段 |
| `HDR`/元数据不进入 inputs | 头部不可作为证据 | 定稿校验显式拒绝 `header:` 前缀与 `#`、规则片号作为证据 ID |

Logo 证据在 hydration 后 `refs` 可能已包含 `Logo ID:`/`Colors:` 注解对象；`evidence.py` 以图案本体为锚点吸附同列注解行，保证重复解析（revision 2）不会丢失第二三行文本。该修复使迟到旧版隔离场景下新 revision 仍能通过定稿工作流校验。

## 3. 岗位输出 ↔ 本地草稿

| 协议输出 | 本地草稿/复核台字段 | 说明 |
| --- | --- | --- |
| A `itemNumber/styleName/plan` | `fields.itemNumber/styleName`；分岗页域 | A 的 `refs` 必须覆盖全部页；`plan.B/C/D` 页集合须与对应岗位证据页集合完全一致 |
| B `groups[].name/rows[]` | `colors[g].name/rows`（part/position/colorName/colorCode） | 订购配色由人工选择，B 不代选 |
| C `logos[]` | `logos[]`（position/logoId/process/colors/rawWidth/rawHeight/width/height/unit/approvalRequired） | 尺寸仅按 K1-04/K1-06 规则换算；超限只给提示，审批由人工知悉 |
| D `construction/brim/materials/stitching/packaging/quality` | `fields`、`materials[]`、包装质检字段 | 料号须出现在 `materials[].name` 中（如 `M1 · Cotton Twill`） |
| Q `checks/discrepancies/target` | 仅影响流转，不写入草稿字段 | 有差异仅定向退回 B/C/D；Q 不通过/不锁定/不写订单 |

## 4. 双校验与导出契约

1. **逐回执闸门**：每次接收回执均以定稿角色校验器 `vendor/langhub-final-20261223/skills/{skill}/scripts/verify.py --pair <dispatch> <receipt>` 实测；原始 stdout/stderr/exit、派发与回执文件保存于 `verify/` 与 `receipts/*.raw.json`。
2. **工作流闸门**：Q 通过后由定稿 `04_联合协议与校验工具/verify.py` 校验 `workflow.json`（时间顺序合并 jobs、evidence、receipts）。
3. **订单双校验**：人工锁定前，`app.py` 先调用 `contract.export(meta, edit)` 生成本地订单对象，再调用定稿 `order-contract/scripts/verify.py`（与协议 `verify.py` 同哈希 `c5e50130…`）实测；失败返回 422，不落锁定状态。输出记录在 `meta.integration.platformVerify`。
4. **导出字段**：保持 `schemaVersion:"1.0"`、`sourceSystem:"ai-colorway-parser"` 与既有 `contract.py` 结构；`rawPayload.checked/approved/evidence/manualOverrideFields/selectedColor` 与订单行一一对应。
5. **差异登记**：本次定稿协议切换后，`contract.py` 导出对象与平台 `order-contract` 校验在正常/超限/大 PDF/手动回填任务上差异为 0（Phase 4 报告 `a_normal_dual_verify`、`c_overlimit_90mm`、离线导出均 `exit 0`）；唯一语义变化是 D6 场景：定稿协议要求 D 岗将 `TBD` 记为 `missing`，工作流放行到人工复核台，但平台 `order-contract` 在锁定时 422 拒绝 `核心缺失或占位`。这与“占位由确定性订单契约拦截”的边界一致。

## 5. 幂等、去重与失败

- 唯一键 `(task_id, revision, work_order_id, receipt_id)` 保证重复回执只落库一次；重复到达记 `duplicate_receipt` warning 事件并返回 `duplicate:true`，不推进状态。
- 任务版本/revision 以数据库为准；旧 revision 回执、过期 supersedes 返回 409 `late_revision` 并记事件。
- 同一岗位退回重派最多两轮；每次重发必须替代旧单并更换 `inputs` 或 `method`。配额耗尽 blocked `attempts_exhausted`。
- 受控重试 API 需 `confirm:true`、记录审计事件、同一任务最多 2 次；第 3 次 409 `quota_exhausted`，不重复消耗外部积分。
