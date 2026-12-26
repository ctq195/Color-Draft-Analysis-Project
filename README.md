# CapSpec｜帽款彩稿智能解析平台（LangHub 轻系统 + 本地后端）

**线上入口（LangHub 轻系统工作台）**：<https://www.langhub.cn/light-systems/ls-f1fec5ed2316a809d6ffd4029047d607/#/workspace>

本项目采用 **LangHub 轻系统 + 本地解析后端** 的混合形态：工作台、注册登记、人工交接与回执留存在 LangHub 私有轻系统内；彩稿解析、五岗协作监控、复核台、锁定与订单 JSON 导出由本机（或授权内网主机）上的 FastAPI 后端 `app.py` + `web/` 完成。

| 层级 | 位置 | 职责 |
| --- | --- | --- |
| 平台层 | LangHub 轻系统 `ls-f1fec5ed2316a809d6ffd4029047d607`（PRIVATE） | 固定入口、CapSpec 工作台：新建合成任务、任务列表、任务详情、人工交接与回执登记、只读监控、连接设置（后端根地址） |
| 解析层 | 本机 `http://127.0.0.1:8732`（`app.py`，仅回环监听） | PDF 解析、字段/配色/Logo/图片证据、五岗协作（mock/manual）、只读监控、复核台、锁定与导出 |
| 存储层 | 平台轻库 + 本地 `.local/orders/` | 平台侧存任务登记与交接记录；本地存 SQLite、原稿 PDF 与每页证据 JSON，二者通过连接设置关联 |

> 默认断连形态也可用（纯人工交接：登记任务 → 人工粘贴派单与回执 → 导出交接包）；填上后端根地址后接入本机解析与完整复核台，详见 [`deploy/README-langhub.md`](deploy/README-langhub.md)。

把帽子生产彩稿（Tech Pack）PDF 解析成可核对的订单草稿：**上传 → 选页解析 → 对照原稿逐项复核 → 商务补录 → 锁定导出订单 JSON → 人工回填平台回执**。

- 默认**离线、确定性优先**：只读取本次上传 PDF 的原生文字、矢量与图片对象；本地视觉模型（Qwen3-VL，经 Ollama）是可选增强。
- 每个字段、配色行、Logo 都保留指向原文对象的引用，点击即可在原稿上自动翻页、缩放并高亮。
- 机器不替人拍板：低置信度、占位符、超限尺寸都会进入待核对/阻断清单，确认后才能锁定导出。

## 快速开始

Windows（自带脚本，创建 `.venv` 并启动）：

```powershell
.\start.ps1
```

通用方式：

```bash
python -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8732 --no-access-log
```

打开 <http://127.0.0.1:8732>。服务只监听本机，任务数据与上传文件保存在 `.local/orders/`（SQLite + 原始 PDF + 每页证据 JSON）。

### 可选：本地视觉模型

`start.ps1` 会尝试启动本地 Ollama（默认 `http://127.0.0.1:11549`，模型 `qwen3-vl:2b` / `qwen3-vl:4b`）。服务地址可用环境变量覆盖：

```bash
NOVA_MODEL_URL=http://127.0.0.1:11549
```

视觉模型只解析前两页、只作为候选来源；回答必须能在同字段角色的原文对象里找到才被采纳，否则丢弃，原回答仍保存在任务留痕中。

## 使用流程

1. **上传彩稿**：只接受 50 MB 以内、120 页以内的未加密 PDF；长文档默认预选前 3 页，可勾选其他核心页。
2. **解析**：生成字段、配色分组、Logo、图片角色与页面告警；可选开启 OCR（纯图页或整页大图时触发）。
3. **复核**（六个页签）：
   - 款式结构 / 配色 / Logo / 材料 / 包装质检 / 订单交接；
   - 右侧顶部“锁定前处理 / 待核对”可点击跳转；点击字段或“定位”会在左侧原稿高亮对应对象；
   - 配色页签点击原稿配色会填入本单目标配色（有图片色块用色块名，否则取该组第一行的“颜色 色号”），只导出选中的一组；
   - Logo 尺寸宽 > 3 in 或高 > 1.75 in 触发“超限审批”勾选；尺寸缺单位或数值异常会阻断；
   - 原稿图片可在“归属待核对”里改分类与状态。
4. **订单交接**：人工填写来源单号、客户 PO、客户名称、数量、单价、单位、日期与目标配色；勾选“已对照原稿复核”。
5. **锁定导出**：服务端用 JSON Schema 校验后生成 `schemaVersion: "1.0"` 订单 JSON，可复制或下载。
6. **回执回填**：在外部平台完成导入后，把批次号、订单号和平台回执状态回填：
   - `imported` → 任务状态“已导入”；
   - `needs_review` → 任务状态“需平台复核”（不等于已导入），可稍后回填 `imported` 更新；
   - `duplicate` / `rejected` → 只记录回执。
   - 已锁定任务可“解锁修改”，解锁会保留版本留痕。

## 目录结构

```
app.py           FastAPI 接口：上传/解析任务/复核保存/锁定导出/解锁/回执，SQLite 持久化与 CORS/CSP/Host 守卫
engine.py        PDF 证据扫描（文字/图像/矢量/OCR）、字段/配色/Logo 规则解析、可选视觉模型候选合并
layout.py        版式规则：标签字段、配色色块与表格、图片角色分类
contract.py      导出契约：单位换算、超限与警告、人工修改留痕、JSON Schema 校验（K1-04 / K1-06）
integration/     五岗协作与只读监控：orchestrate / monitor / events / receipts / retry（mock / manual / live）
web/             零依赖单页应用：index.html / app.js / monitor.js / monitor.css / style.css
deploy/          LangHub 轻系统静态包（langhub-light-system/）与 README-langhub.md 部署说明
docs/            架构 ADR、边界声明、契约映射、演示脚本、运维与风险登记
scripts/         合成样例生成与界面截图脚本
vendor/          联合协议与校验技能（order-contract / artwork-check 等 verify）
start.ps1        本地启动；start-langhub.ps1 为接入 LangHub 轻系统的启动（跨源白名单 + 嵌入）
verify.py        真实彩稿目录批量上传/锁定/导出的验收脚本（需要 ../彩稿/*.pdf）
benchmark.py     3 个真实样例的结构化解析基准
test_layout.py   合成 PDF 版式单测（7 项）
test_rules.py    规则单测；依赖 ../彩稿 样例的 6 项在缺少样例时自动跳过
test_fixes.py    缺陷回归测试（7 项，合成 PDF）
ui_test.py       Playwright 界面端到端脚本（需 Windows Edge + 本地服务）
platform_test.py 线上平台导入联调脚本（需 ids.json 与网络）
中文技术说明与文件树/技术说明.md         精简版：架构、数据流、规则与变更记录
中文技术说明与文件树/中文技术说明与文件树.md  完整版：启动、文件树、字段、接口与排查
```

## 测试

```bash
python -m unittest test_layout test_fixes -v   # 不需要样例 PDF，应全部通过
python -m unittest test_rules -v               # 无 ../彩稿/*.pdf 时 3 项通过、6 项跳过
python -m unittest verify                      # 需要真实样例 PDF 与已启动的服务
```

`benchmark.py` 需要 `../彩稿/` 下对应样例 PDF，输出写入 `.local/bench-*.json`。

## 解析规则要点

| 规则 | 行为 |
|---|---|
| Logo 超限 | 宽 > 3 in 或高 > 1.75 in（等号不超）；须勾选“已核对超限尺寸”，导出仍带 `approvalRequired: true` |
| 尺寸单位 | 支持 mm / cm / inch / in / `"` / `″` 与分数英寸；缺单位、负值或超出范围报错 |
| 逗号数值 | 按欧式小数解析（44,966 mm = 44.966 mm、14,481 mm = 14.481 mm）；approvalRequired 只按未舍入英寸 宽 > 3 in 或高 > 1.75 in 判定，含逗号数值仅在 notes 与“待核对”提示复核（与平台订单契约校验一致） |
| 占位符 | `TBD / XXXX / FPO` 清洗为“待确认”或告警，不猜测 |
| 低置信度 | 字段分数 < 0.85 且未被人工修改时提示“需核对” |
| 配色分组 | 每个分组只取本组部位行；`COLOUR WAY N` 标题只管到自己下方、下一个同列标题之前 |
| 款号款名 | `STYLE #: 款号 \| 款名` 精确拆分，优先于通用标签规则 |
| Logo 位置 | 取标注上方的部位文字，排除 `ARTWORK / EXECUTION` 泳道标题；取不到则“待确认” |
| 重新解析 | “更新当前任务”保留人工修改与商务信息；配色/图案结构变化时提示核对并保留旧内容留痕；“新建任务”保持原任务不变 |

## 已知限制

- 真实彩稿目录 `../彩稿/` 在本仓库为空，未对真实 PDF 给出准确率结论；`test_rules.py` 中依赖样例的 6 项会跳过。
- OCR 依赖 `rapidocr-onnxruntime`，仅在首次触发时加载；本机未安装时将报错并进入“解析失败”，可重试或关闭 OCR。
- 视觉模型只处理前两页，且只接受与原文精确匹配的候选。
- 预览页每次按需渲染 1900px PNG，未做磁盘缓存；多页反复定位会有延迟。
- 下游平台为外部系统，本项目只生成并校验导出 JSON，回执为人工回填，不调用平台接口。
- `ui_test.py` / `platform_test.py` 硬编码了 Windows Edge 与线上平台地址，换环境需调整。
- PyMuPDF 为 AGPL-3.0 或商业许可，闭源分发前需评估许可义务。


6. `GET /jobs/{id}` 对旧任务的补全结果写回数据库（带 `rev` 条件）；锁定/保存时用本次提交的 `edit` 做补全，保证 meta 与导出同源。
7. 逗号数值增加千分位歧义检测：可能掩盖超限时强制审批并给出告警；`NOVA_MODEL_URL` 支持配置模型服务地址。
8. 新增 `test_fixes.py` 回归测试；`test_rules.py` 在缺少样例 PDF 时跳过而不是报错；补齐本说明与技术文档。
