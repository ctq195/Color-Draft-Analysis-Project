# Phase 0：材料核对、能力探针与边界记录

日期：2026-12-23　范围：本地工作区；仅使用合成数据与既有只读记录。

## 1. 材料核对

| 材料 | 状态 | 说明 |
| --- | --- | --- |
| `Color-Draft-Analysis-Project/` 现有代码与测试 | 存在 | app/engine/contract/layout/web/test_* 已核对 |
| `NovaCrest-LangHub-定稿交付-20261223/04_联合协议与校验工具/` | 存在（13:07 定稿） | 协议、dispatch/receipt/order schema、verify.py（25445 B `c5e50130…`）、样例；`integration/config.py` 默认读取 |
| `Color-Draft-Analysis-Project/vendor/langhub-final-20261223/skills/{draft-route,colorway-check,artwork-check,bom-check,cross-review,order-contract}/scripts/verify.py` | 存在（由定稿包六技能 zip 解出） | 六岗 sha256 已核对；`.claude/skills` 只读挂载为旧快照（A 为 15649 B `be1e43a1…`，定稿为 15650 B `5263505f…`，仅 PASS 文案一行差异），不原地改写 |
| 第三至第七轮本地复核记录/任务/评审意见 | 用户附件提供 | 已阅读；13:07 版 D/Q 哈希与当前挂载一致 |
| `NovaCrest平台技术可行性实测报告.md` | 存在 | 能力探针证据来源 |
| `images/01-LangHub平台能力与边界/content.md` | **缺失（空目录）** | 未编造内容，以平台报告与历史记录为准 |
| `images/02-NovaCrest多Agent强化方案/content.md` | **缺失（空目录）** | 同上 |

## 2. 能力矩阵（已有证据 / 本次实测 / 未验证）

| 能力 | 结论 | 证据等级 |
| --- | --- | --- |
| 轻系统 SQLite 读写 | 历史实测可用（A） | 历史报告 |
| 轻系统上传/自动触发 | 历史实测部分可用（B/E） | 历史报告 |
| 轻系统读取原稿 | 历史实测可用（B） | 历史报告 |
| 单员工 `noumi_employee_dispatch` 合成文本异步回调 | 历史实测可用（A） | 历史报告 |
| 多员工自动协作/交接 | 未验证（B） | 历史报告 |
| 平台转发 PDF 文件本体 | 未打通：`DISPATCH_CONTEXT_UNAVAILABLE` | 历史报告 |
| 轻系统 Agent 触发/HTTP 通道 | 未验证 | 历史报告 |
| 员工互调 | 未验证（F） | 历史报告 |
| 轻系统关闭后台续跑 | 不可用（E） | 历史报告 |
| 本地 FastAPI + SQLite 复核/导出链路 | **本次回归通过** | 本地测试 |
| 联合协议 `verify.py --pair` + 五角色校验器 | **本次实测通过** | 本地验收 |
| 平台 `order-contract/scripts/verify.py` 订单校验 | **本次实测通过** | 本地验收 |
| 本地后端直连 LangHub live API | 未配置、未验证；默认阻断 | 不宣称可用 |

## 3. 探针方法（遵循停止规则）

- 未新增针对真实平台账号的积分消耗调用；复用历史已保存的请求/响应/错误结论与本机只读脚本实测。
- 本地只读探针仅执行角色校验器 `--pair`、平台/本地 `verify.py` 与合成 PDF 解析，不调用外部网络。
- live 模式在未配置 `NOVA_LANGHUB_LIVE_URL` 或未通过本地配置校验时直接记录 `live_unavailable`，不重试。

## 4. 本轮开始时的环境基线

- Python 3.13.5；已安装 fastapi、uvicorn、python-multipart、pymupdf 1.26.4、jsonschema、requests、playwright。
- 未安装 rapidocr/onnxruntime：合成 PDF 为文本型，解析使用 `ocr:false`；OCR 缺失不阻塞本闭环，但扫描件真实场景未验证。
- 未安装 Playwright 浏览器二进制时，截图像素对比降级为静态/同视口视觉核对或安装后补测，并在测试报告如实记录。
- 工作区不是 git 仓库；无 `.local` 历史产物污染。

## 5. 纠偏记录（2026-12-23）

- A 岗校验器：原记录来自只读挂载 `.claude/skills/draft-route/scripts/verify.py`（15,649 B，sha256 `be1e43a1…`，来源无法从现有 zip 追溯，本项目未改动）；定稿包 `draft-route-root.zip` 内为 15,650 B `5263505fc8cd572d217399ca6f9746e8e9158f2dadb7bca470a4774ad28706ea`，diff 仅 `PASS: role preflight only` → `PASS: local preflight only`。因挂载只读，运行时改为读取项目内 `vendor/langhub-final-20261223/skills/` 定稿副本，六岗哈希复核一致。
- 联合协议：全部改读 `NovaCrest-LangHub-定稿交付-20261223/04_联合协议与校验工具/`（`verify.py` 25445 B `c5e5013036b5d0371df6aa0816e999033d9d742588648286bc64e30127d0886a`；`receipt.schema.json` 5830 B `5c796e3d…`；`协议.md` 6042 B `d015c151…`；`order-contract/scripts/verify.py` 与协议 `verify.py` 同哈希）。
- 切换后在定稿协议下重跑 Phase 4 验收 11 场景全部通过；D6 场景语义更新为：定稿协议要求 D 岗把 TBD 显式记 `missing`，工作流放行到人工复核台，但平台 `order-contract` 在锁定时 422 拒绝（`REJECT: 核心缺失或占位`）。
