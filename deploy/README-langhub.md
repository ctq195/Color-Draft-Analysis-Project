# CapSpec｜帽款彩稿智能解析平台 — LangHub 轻系统部署说明（Phase 5 · 形态 B · v3.3）

> From Artwork to Order. · 从一张彩稿，到一份生产订单。
> 形态 B：LangHub 轻系统承载**静态固定入口**（产品封面滚动叙事落地页 → 工作台：新建合成任务 / 任务列表 / 轻量任务页 / 只读监控 / 连接设置；点击任务行在自托管/普通浏览器中当前窗口直接跳转完整复核台，在 LangHub 嵌入式宿主中由平台桥 `openExternal` 立即打开）；解析、五岗 mock 协作、复核、锁定与导出由**本机/授权主机上的 FastAPI 服务**（`Color-Draft-Analysis-Project/app.py` + `web/`）完成。
> 仅合成数据；前端不含任何密钥、Token、硬编码主机或真实草稿路径。

---

## 0. 本次部署对象（2026-12-23）

| 字段 | 值 |
| --- | --- |
| 名称 | `CapSpec｜帽款彩稿智能解析平台` |
| lightSystemId | `8e0cdd7f-9ed8-4c5f-8ef4-5ba1720028ba` |
| slug | `ls-f1fec5ed2316a809d6ffd4029047d607` |
| appUrl | `https://www.langhub.cn/light-systems/ls-f1fec5ed2316a809d6ffd4029047d607/` |
| 可见范围 | `PRIVATE`（未设密码） |
| 状态 | `active`，`archived: false`，`passwordProtected: false` |
| currentVersion | `commit-724391eb0afdb0039c9f6d864095a75328d9a06f`（`updatedAt 2026-12-23T14:20:09.136Z`） |
| 历史版本 | `commit-50100b41679d2ff8448ff82a538641bbda67da89`（v1，08:11:24Z）→ `commit-e80924bf1e4b5f61c7471a3c0c4385ce2d0198df`（v2，12:23:44Z）→ v3 滚动叙事（13:25:32Z / 13:27:31Z / 13:29:58Z 修正）→ v3.1 `commit-1b3eb5270449c999b0a7a2342873c03dac8cd8fb`（13:45:35Z）→ v3.2 `commit-6f78a0885b319cb6a45cb8a0d0f8e16e540b79af`（14:07:45Z）→ v3.3 见 currentVersion） |
| 创建时间 | `2026-12-23T07:15:51.133Z` |
| 发布方式 | `light_systems_dispatch`（v3.3 `dispatchId 60bcea6f-e135-4f61-8e55-f21d764930e6`；v3.2 `dispatchId f5067eb7-0973-4648-b9cd-b1972614a04e`，跟进 `ba5e7af7-c5cc-4890-abb1-194088a72659`；v3.1 `7785bc38-6e86-446b-9754-a13d69e019e7`；v3 首轮 `ffd0b6f1-23c7-44a7-a951-96acbabe3060`、openExternal 修正 `795a1ccc-9e1a-4df2-b592-4947677ccf91`；v2 `e6894308-afc3-4747-9c9b-e372039088e1`）；原始记录：`artifacts/phase5-r3/probe/dispatch-v3.json`、`artifacts/phase5-r2/probe/`、`artifacts/phase5/probe/dispatch-record.json` |
| 交付包 | `deploy/langhub-light-system/`（= `deploy/langhub-light-system.zip`，15 个文件，约 109 KB，sha256 `9bb491634c9b29a6e713fa7cf13a73bb8562fffa62791eeb4fab61901973628b`，111882 字节；与已发布轻系统同构但**不是同一份代码**：已发布版由平台 Authoring 生成并持久化在 `NoumiBridge.db` 的 `nc_tasks/nc_events/nc_handoffs`） |
| 品牌 | CapSpec（NovaCrest 旗下独立 AI 产品品牌）；Logo：`brand/capspec.svg`、`brand/capspec.png`、`brand/capspec-icon.svg` |
| 旧系统 | `664c6177-0865-44c2-b4f5-1ff6a1f07367` **未复用、未修改** |

> 状态说明：**本地闭环（Phase 4，11/11）已通过** 与 **LangHub 轻系统部署状态（本文件 §0）** 是两件事，分开报告。v2 登录态实测与原始记录见 `artifacts/phase5-r2/probe/langhub-authenticated-v2.md`。

### v3.3.3 修订摘要（2026-12-24，第七轮用户反馈）

用户原话：“点击链接后，跳到 http://127.0.0.1:8732/?from=capspec... 还是 qwen”

| 问题 | 根因 | v3.3.3 处理 |
| --- | --- | --- |
| 从 CapSpec 点击任务进入 127.0.0.1:8732 后，顶栏仍是 `NovaCrest 彩稿复核台`，点击上传仍进入旧上传/Qwen 流程 | 本机页面实际加载的仍是旧版 `/ui/app.js`（旧脚本不认识 `from=capspec`，顶栏和按钮保持 NovaCrest 逻辑）；本机后端进程较旧或浏览器缓存了旧静态脚本 | `web/index.html` 与 `console/index.html` 的样式/脚本 URL 追加版本参数 `?v=20261224a`；CapSpec 入口生成任务链接时追加 `&v=20261224a` 绕过旧 HTML 缓存；同步更新 `hub.js` 与 `deploy/langhub-light-system/`，确保加载新版脚本后默认 CapSpec 模式、隐藏 Qwen 选项并把上传/任务记录交还 CapSpec 工作台 |

### v3.3.2 修订摘要（2026-12-23，第六轮用户反馈）

用户原话：“监控不了。修复”

| 问题 | 根因 | v3.3.2 处理 |
| --- | --- | --- |
| 只读监控抽屉报 `读取只读监控失败：后端返回 HTTP 404：Not Found` | 用户本机正在运行的后端进程缺少 `/api/tasks/{id}/monitor` 集成路由（旧代码或修改后未重启）；当前仓库代码已包含该路由并随 `app.py` 挂载 | 监控读取遇到 404 `Not Found`（接口缺失）时，自动回退到旧后端同样提供的只读 `GET /jobs/{backendJobId}`，展示真实任务状态与事件，并注明这是旧后端的降级视图；不再让只读监控完全不可用。重启后端后自动恢复完整监控视图；若 404 为“无此任务”则仍按任务缺失提示，不误回退 |

### v3.3.1 修订摘要（2026-12-23，第五轮用户反馈）

用户原话：“在解析过的内容里面点击上传，会跳到 NovaCrest 彩稿解析复核台，能选择什么 qwen。不是 CapSpec 里面的内容。”

| 问题 | 根因 | v3.3.1 处理 |
| --- | --- | --- |
| 在已解析复核页点击“＋ 上传彩稿”落入 NovaCrest 本地上传流，并出现 Qwen3-VL 模型下拉与 NovaCrest 任务首页 | CapSpec 打开完整复核台时复用本机 `web/` 页面，该页面默认执行 NovaCrest 本地上传/任务列表逻辑 | CapSpec 任务链接追加 `?from=capspec&back=<CapSpec 入口>`；复核台默认按 CapSpec 模式运行（仅 `?from=novacrest` 显式保留旧 NovaCrest 行为），把“＋ 上传彩稿”“任务记录”和首页入口交还 CapSpec 工作台（`?view=workbench#workbench`），隐藏 Qwen 模型下拉，仅保留复核功能；CapSpec `boot()` 支持 `view=workbench`/`#workbench` 深链直达新建任务表单 |
| 返回 CapSpec 后停在落地页 | CapSpec 只有 `#task=` 深链，没有工作台深链 | `boot()` 识别 `view=workbench` 或 `#workbench` 直接调用 `enterWorkbench('home')`，清理地址栏参数/哈希；保留既有任务存储与 `#task=` 深链 |

### v3.3 修订摘要（2026-12-23，第四轮用户反馈）

用户原话：“信息密度太高了，这一页换成怎么运行（01 上传…05 复核）。“怎么设计……仅合成数据……”删除”

| 问题 | 根因 | v3.3 处理 |
| --- | --- | --- |
| 五岗大卡片页信息密度太高 | v3.2 的 `#roles` 版块用 5 张大卡片逐岗罗列职责、只读检查/输出回执/不做，视觉与信息都过密，且与用户要的“简洁介绍”不符 | 删除整个五岗卡片页（`#roles`、`.cd-role-*`）；五岗仅在第二幕「五岗协作」中保留 5 条简明标签。叙事之后改为独立的「怎么运行」五步页（`#run`：01 上传 / 02 解析 / 03 协作 / 04 校验 / 05 复核），大编号 + 单行说明、虚线分隔的疏朗排版 |
| 删除「怎么设计」5 点与长说明 | 用户明确要求删除「怎么设计」整块及“唯一数据源”长说明 | 删除「怎么设计」5 点与左栏说明文字；简介收束为「简易介绍 · 轻入口，重后端，决定留给人。」+「进入工作台 →」+「仅合成数据 · 不写订单库 · 不替代人工确认」 |
| 刷新后回到顶部（v3.2 遗留） | LangHub 沙箱 iframe 中浏览器原生滚动恢复不生效 | 新增 `localStorage: cd.scroll.v1` 记录滚动位置与时间戳（滚动停止 220ms 后写入）；15 秒内刷新按记录恢复并重算当前幕；点击「进入工作台」时将该记录归零；自托管同时保留原生恢复 |
| 已发布版任务链接仍会出现宿主 CSP 错误页（v3.2 遗留） | v3.2 的 700ms/`pagehide` 兜底在实际被拦截的导航中不会执行：`<a href>` 触发导航 → 外层 `frame-src 'self'` 拦截 → iframe 被替换为 `chrome-error://chromewebdata/` 并触发 `beforeunload/pagehide`，定时器随文档销毁 | 在点击阶段判定：仅当嵌入式（`window.self !== window.top`）且存在 `NoumiBridge.navigation.openExternal` 时 `preventDefault()` 并立即调用 `openExternal(href)`，应用 iframe 保持存活；自托管/顶层窗口仍为普通 `<a href>` 当前窗口直接跳转（不拦截、不新开窗口）。LangHub 宿主可能弹出自身的打开确认框或在新浏览器标签打开完整复核台，属平台对外链的策略 |
| 代码与轻系统同步 | — | 静态包 `deploy/langhub-light-system/`（v3.3 `3.3.0-phase5-r6`）与已发布轻系统均按上述规格更新；既有 `nc_tasks/nc_events/nc_handoffs` 数据保留 |

### v3.2 修订摘要（2026-12-23，第三轮用户反馈）

用户原话：“页码对不上。不写页码。还有，要一直往下翻。不是直接改原来的·页面，简介也是。而且内容有点少，尤其是对于5个岗位相关内容。”

| 问题 | 根因 | v3.2 处理 |
| --- | --- | --- |
| 页码对不上，要求不写页码 | 场景编号与吸顶舞台的计数分离（`01 / 04` 由当前幕索引算出），且用户不希望出现页码概念 | 删除全部页码/计数/场景数字前缀（`#narrCount`、`.cd-narr-meta`、`01 ·` 等）；顶部只保留一条无文字进度细线 `#landingBar`；场景小标题只写“读懂彩稿 / 五岗协作 / 人工复核” |
| “要一直往下翻”，不要在原页面原地替换，简介也一样 | 旧版用 340vh 滚动轨道 + 吸顶舞台（`.cd-narr-sticky`）在同一屏切换 4 幕，简介也紧跟其后 | 落地页改为正常文档流连续向下滚动：四幕各自是 `position: relative` 的 `<article>`，按顺序垂直排布，滚动到哪一幕就显现哪一幕并做轻微视差/扫描动效；不再使用吸顶舞台或定高滚动容器；支持向上回看、刷新随原生滚动位置恢复；减少动态效果时四幕全部静态可读；吸顶头部保持常驻 |
| 内容偏少，尤其 5 个岗位 | 五岗只在叙事插画里以 5 个小标签出现，没有职责说明 | 叙事后新增独立「五个岗位」版块（`#roles`，位于简介之前）：跟单审稿员 / 图案工艺员 / 配色核对员 / 物料结构员 / 订单质检员 5 张卡片，逐岗列出职责、“只读检查 / 输出回执 / 不做”边界 |
| 简介内容偏少 | 旧「怎么运行」4 步、「怎么设计」3 点 | 「怎么运行」扩为 5 步（上传 / 解析 / 协作 / 校验 / 复核，补充五岗并行只读检查与确定性校验兜底）；「怎么设计」扩为 5 点（轻入口·重后端、五岗只读·回执说话、机器整理·人做决定、只读可追溯、仅合成数据） |
| 任务直链与宿主限制 | 普通同窗口 `<a href>` 在静态/普通托管下可直接跳转；但已发布 LangHub 外层页面 CSP 为 `frame-src 'self'`，会拦截 iframe 同窗口导航到本机后端，点击表现为“无反应” | 保留普通同窗口 `<a href>`（不设 `target`）；增加兜底：点击后 700ms 内页面仍在当前文档（仅用 `pagehide` 判定离开，不用可能被拦截导航触发的 `beforeunload`）且存在 `NoumiBridge.navigation.openExternal` 时，由平台桥打开完整复核台；平台可能弹出宿主确认框，属宿主 CSP 策略而非入口新开窗口 |
| 代码与轻系统同步 | — | 静态包 `deploy/langhub-light-system/`（v3.2 `3.2.0-phase5-r5`）与已发布轻系统均按上述规格更新；既有 `nc_tasks/nc_events/nc_handoffs` 数据保留 |

### v3.1 修订摘要（2026-12-23，第二轮用户反馈）

| 问题 | 根因 | v3.1 处理 |
| --- | --- | --- |
| 点击任务弹出平台确认框/跳转失败，要求直接跳转 | LangHub 沙箱 iframe 无 `allow-popups`，`target="_blank"` 被拦截；v3 修正改走 `NoumiBridge.navigation.openExternal` 又会触发宿主确认框并返回 `NOUMI_BROWSER_CANCELLED` | 删除所有 `openExternal` 调用与 `target="_blank"`；任务行主体与任务详情“打开完整复核台”改为普通同窗口 `<a href>`（无 target、不拦截点击），点击后当前窗口/iframe 直接导航到 `{CONSOLE_BASE}/#{backendJobId}`；不弹确认框、不提示失败、不新开窗口 |
| 封面还有空白 | 已发布版叙事舞台未铺满头部以下视口，进度条下方留大片空白；简易介绍区上方间距过大 | 叙事 sticky 舞台精确铺满 `视口高 - 头部高`，内容垂直居中、进度条贴底；滚动轨道与 4 幕切换匹配；简易介绍紧接叙事区、收紧上下内边距；桌面 1440 与移动 375 均无空白块、无横向溢出 |
| 右上角信息和“进入工作台”滚动时消失 | 落地页头部未固定 | 头部（品牌 / 连接设置 / 进入工作台）改为吸顶/固定，带背景与边框、`z-index` 置顶；叙事舞台与简易介绍顶部预留头部高度，滚动 4 幕直至简介区按钮始终可见可用 |
| 封面简介要写清产品怎么运行、怎么设计 | 原简介只列 3 条泛化步骤 | 简易介绍改写为「怎么运行」（上传→解析→五岗协作回执→人工复核）与「怎么设计」（轻入口·重后端 / 机器整理·人做决定 / 只读可追溯）两块，保留「进入工作台 →」与边界提示 |
| “新建任务 / 任务”左短右长且一起滚动 | 工作台沿用页面级滚动，两栏高度不一致 | 桌面端工作台锁到视口高度、主体不表单页滚动；两栏等高对齐；右栏任务列表 `overflow-y:auto; flex:1; min-height:0` 独立滚动，左栏卡片不随列表滚动（内容超出时卡片内部独立滚动）；移动端恢复单列自然滚动 |

### v3 修订摘要（2026-12-23）

用户反馈与对应改动：

| 问题 | 根因 | v3 处理 |
| --- | --- | --- |
| 落地页需要产品封面滚动叙事与简易介绍 | 旧落地页仅首屏品牌 + 按钮，缺少产品叙事 | 参考 `scroll-web-skills`（`scroll-product-website` / `product-motion-prompts`）方法：真实滚动位置驱动 4 幕（封面 / 读懂彩稿 / 五岗协作 / 人工复核）、进度条与 01/04 计数、上下回看可逆、中途刷新按滚动位置恢复、`prefers-reduced-motion` 静态可读、375px 无横向溢出；末尾“简易介绍”区 + 「进入工作台 →」CTA。无视频素材，使用轻量 SVG/CSS 插画，不宣称视频分镜 |
| 任务详情内嵌复核台不可用，希望直接点击 task 跳转 | 沙箱 iframe 内嵌受限且信息层级冗余 | 删除任务详情 iframe、`#taskConsole`、连接设置“是否内嵌复核台”与 `EMBED_CONSOLE`；任务列表中已有后端任务号的行主体改为普通 `<a target="_blank" rel="noopener">` 直链 `{CONSOLE_BASE}/#{backendJobId}`（v3.1 已改为同窗口直接跳转，见上）；行内保留小型「监控」与条件「解析」按钮。未连接/无后端任务号的行仍进入轻量离线操作页与低频“离线交接包”弹窗 |
| 代码与轻系统同步 | — | 静态包 `deploy/langhub-light-system/`（v3.1 `3.1.0-phase5-r4`）与已发布轻系统均按同一规格更新；既有 `nc_tasks/nc_events/nc_handoffs` 数据保留 |

### v2 修订摘要（2026-12-23）

用户反馈与对应改动：

| 问题 | 根因 | v2 处理 |
| --- | --- | --- |
| 内嵌复核台空白，仅新窗口可用 | `start.ps1` 未设置 LangHub 跨域与嵌入环境，后端默认 CSP `frame-ancestors 'none'` 拒绝沙箱 iframe（无 `allow-same-origin`，来源为不透明） | `start.ps1` 默认 `NOVA_FRAME_ANCESTORS=off`、`NOVA_ALLOWED_ORIGINS` 含 LangHub/会话预览壳/`null`、`MONITOR_ENABLED=1`；“新窗口打开”改为普通 `<a target="_blank">`，不再调用平台 `openExternal`（避免 `NOUMI_BROWSER_CANCELLED`） |
| 只读监控报 `HTTP 404: Not Found` | 用户本机运行的后端进程缺少 `/api/tasks/{id}/monitor` 集成路由（旧代码或未重启）；当前代码在临时后端实测返回 200 | 更新 `start.ps1` 并提醒重启后端；前端继续以 `backend_job_id` 请求 `/monitor` 与 `/events`；404 提示区分“接口缺失（旧后端，需重启）”与“无此任务”，并提供重试 |
| “解析服务已连接”绿色大横幅 | 旧入口页顶部占满宽度的 `.cd-conn` 横幅 | 改为顶部右侧小圆点状态胶囊（已连接/未连接/检测中），点击进入连接设置 |
| 主界面应为“登录/进入”后再显示工作台 | 旧版直接进入工作台 | 默认首屏为落地页（品牌 + 标语 +「进入工作台 →」），点击后才显示工作台；平台登录由 LangHub 宿主负责 |
| 任务字段表、事件时间线、MANUAL HANDOFF / 人工交接区冗杂 | 旧版信息过载 | 全部删除；仅保留任务操作、简短状态提示与完整复核台；离线交接降级为断连/无后端任务时的低频弹窗 |
| 代码与轻系统同步 | — | 静态包 `deploy/langhub-light-system/`（v2）与已发布轻系统均按同一 v2 规格更新；既有 `nc_tasks/nc_events/nc_handoffs` 数据保留 |

---

## 1. 包内文件与职责

```
deploy/langhub-light-system/
├── index.html            连续向下滚动落地页（四幕 + 怎么运行五步 + 简介）+ 工作台（任务/设置）+ 轻量任务页 + 监控抽屉 + 离线交接包弹窗
├── hub.css / hub.js      入口样式与逻辑（滚动叙事编排、连接探测、任务登记、列表轮询、任务直链跳转、只读监控）
├── config.js             运行时配置（默认全空：API_BASE=''、CONSOLE_URL=''、MONITOR_ENABLED=false）
├── config.example.js     配置模板
├── manifest.json         包元数据（version 3.3.0-phase5-r6、backendContract、handoffSchema、secrets:none）
├── README.md             包内说明 + 接口约定 + 启动环境
├── brand/
│   ├── capspec.svg       完整 Logo（SVG）
│   ├── capspec.png       完整 Logo（PNG，50 KB）
│   └── capspec-icon.svg  独立帽子图标（favicon）
└── console/              复用现有 web/，仅部署适配，默认布局与本地一致
    ├── index.html        相对资源路径；加载 ../config.js 与 monitor.css/js
    ├── app.js            API_BASE 可配置；服务不可达显示未连接，无假数据
    ├── style.css         原样未改
    ├── monitor.js        API_BASE 可配置；?monitor=1 或 NOVA_CONFIG.MONITOR_ENABLED=true 才启用；默认关闭
    └── monitor.css       原样未改
```

- **工作区 `web/` 未被修改**；`console/` 仅保留部署适配点，`monitor.js/monitor.css` 保持 `.nc-monitor` 作用域与只读语义。
- 完整复核台顶部标题沿用 `NovaCrest · 彩稿复核台`（布局红线：不可改现有 `web/` 布局/文案结构）；CapSpec 品牌体现在轻系统名称、入口页、favicon、Logo 与标语。
- 无构建步骤、无依赖、无外部 CDN；`config.js` 为空配置也可运行。v3、v2 与 v1 的 `localStorage` 键（`cd.settings.v1` / `cd.tasks.v1` / `cd.handoff.v1` / `cd.scroll.v1`）数据结构兼容。

---

## 2. 使用流程（v3.3）

1. **进入入口**：浏览器登录 `https://www.langhub.cn` → 左侧「Light System」→「All Light Systems」→ 打开 `CapSpec｜帽款彩稿智能解析平台`；或直接访问 appUrl。平台把轻系统加载在 `sandbox="allow-scripts allow-forms allow-downloads allow-modals"` 的 iframe 中；右上角显示当前登录成员标签。未登录访问返回 404（不泄露内容）。
2. **连续向下滚动落地页**：首屏为 CapSpec 产品封面（Logo、品牌名、slogan、“连接设置”、“进入工作台 →”）。继续向下滚动依次经过四幕（封面 → 读懂彩稿 → 五岗协作 → 人工复核）；每一幕都是正常文档流中的独立段落，滚动驱动顶部无文字进度线与逐幕显现（轻量 SVG/CSS 彩稿插画：款式结构、配色归组、图案/Logo、物料清单；五岗标签；人工确认），支持向上回看；刷新后在 15 秒内恢复滚动位置与当前幕（`cd.scroll.v1`）；页面不显示任何页码/计数。四幕之后是独立的「怎么运行」五步页（01 上传 / 02 解析 / 03 协作 / 04 校验 / 05 复核，单行说明），最后是「简易介绍」区（品牌主张 +「进入工作台 →」）。（v3.2 的五岗大卡片页与「怎么设计」已在 v3.3 删除。）`prefers-reduced-motion: reduce` 时四幕全部静态可读、无位移动画、隐藏进度线；375px 移动端单列无横向溢出。
3. **工作台首页**：顶部品牌（点击返回落地页）、导航「任务 / 连接设置」、右侧小状态胶囊（未连接 / 检测中… / 解析服务已连接）。左侧「新建任务」：合成彩稿 PDF（≤50 MB，`%PDF-` 头校验）、任务类型（彩稿解析复核 / 五岗协作（mock）/ 仅人工交接）、合成数据确认勾选、开始解析。右侧任务列表、搜索框与提示“点击任务直接打开完整复核台”；桌面双栏等高，任务列表在卡片内部独立滚动。
4. **提交任务**：
   - 未连接解析服务时：只登记文件名、大小、SHA-256、类型与时间，状态 `待连接解析服务`，原稿不上传、不保留，不显示假进度；提交后留在任务列表，该行为按钮，点击进入轻量任务页（重新检测 / 连接设置 / 离线交接包）。
   - 已连接时：`POST {API_BASE}/jobs`（`X-Desk: 1`）取得后端 `AI-…` 任务号 → 读取页数后自动 `POST /jobs/{id}/parse`（`{pages:[1..n], ocr:true}`）→ 提交后留在任务列表；列表每 2.5 秒轮询 `GET /jobs/{id}` 并同步状态（`待复核 / 已确认 / 已导入 / 需平台复核 / 解析失败`）。
   - 不调用平台 `NoumiBridge.appStorage.uploadFile` 保存原稿（后端为唯一事实源）。
5. **任务列表直链**：已有后端任务号的任务行主体为普通 `<a class="tr-main" href="{CONSOLE_BASE}/#{backendJobId}">`（无 target），显示文件名、编号 · 类型 · 时间 · “打开复核台 ↗”、状态胶囊。自托管/普通浏览器点击即在当前窗口直接跳转完整复核台；在 LangHub 嵌入式宿主中（`window.self !== window.top` 且平台提供 `NoumiBridge.navigation.openExternal`）于点击阶段拦截并立即调用 `openExternal`，由宿主打开完整复核台（宿主可能显示确认框或新标签，属平台外链策略），应用 iframe 不再被 CSP 替换为错误页。已连接时行内另有小型「监控」按钮（打开只读监控抽屉，不触发跳转）；待解析/解析失败任务另有「解析」按钮。
6. **轻量任务页**：仅显示文件名、状态、一行元信息（编号 · 类型 · 时间 · 后端任务号）、轻量操作与提示。已连接且有后端任务号：`打开完整复核台 ↗`（普通同窗口 `<a href>`）、开始解析/重试解析、刷新状态、只读监控；未连接或无后端任务号：重新检测、连接设置、离线交接包。无 iframe、无“任务字段/事件时间线/人工交接”长面板。
7. **只读监控**：从任务列表行内「监控」或轻量任务页「只读监控」打开抽屉；选择任务、刷新、导出只读快照。读取 `GET {API_BASE}/api/tasks/{backendJobId}/monitor` 与 `/events`，以 `backend_job_id`（不是任务编号）为键；显示模式徽标（MOCK/MANUAL/LIVE，来自后端 `run.mode` / `modeInfo.mode` / `config.defaultMode`，无运行记录时注明“尚未产生运行记录（无模拟进度）”）、状态/阶段/轮次/更新时间、最近 30 条事件与可选岗位摘要；无任何写入控件。错误时显示“读取只读监控失败：后端返回 HTTP {status}：{detail}”+重试；404 区分“接口缺失（旧后端需重启）”与“无此任务”。导出 `capspec.monitor-snapshot.v1`（`readOnly: true`、`syntheticData: true`）。
8. **离线交接包（低频）**：仅断连/无后端任务的轻量任务页出现「离线交接包」按钮：导出 `capspec.handoff.v1` JSON；入档派工单/回执原文（仅保存原文与 SHA-256，不执行校验、不写订单库、不锁定、不审批）。
9. **连接设置**：授权解析服务地址、完整复核台地址（可选，默认同服务地址）、保存并检测、清除配置（不再有“是否内嵌复核台”选项）；仅当 `GET {API_BASE}/jobs` 真实返回 200 且为 JSON 数组时显示已连接。

---

## 3. 配置项（`config.js`）

```js
window.NOVA_CONFIG = {
  API_BASE: '',            // 授权解析服务根地址；留空 = 未连接。禁止写死 IP/密钥
  CONSOLE_URL: '',         // 完整复核台地址；留空取 API_BASE 根路径
  MONITOR_ENABLED: false,  // true 等价于复核台 URL 追加 ?monitor=1（强制注入只读监控）
  DATA_SCOPE: 'synthetic-only'
};
```

浏览器「连接设置」可覆盖（`localStorage: cd.settings.v1`），优先级高于 `config.js`；`config.js` 与 `config.example.js` 同结构且均为空配置。

---

## 4. 后端启动与 URL

后端源码：`Color-Draft-Analysis-Project/app.py`（FastAPI + SQLite，数据目录 `.local/orders/desk.sqlite`，不入包、不入库、不上传）。

**Windows 启动（推荐）**：运行 `Color-Draft-Analysis-Project/start.ps1`。该脚本现默认设置：

```powershell
$env:NOVA_ALLOWED_ORIGINS='https://www.langhub.cn,http://neo-noumi-agent.internal,null'
$env:NOVA_FRAME_ANCESTORS='off'
$env:MONITOR_ENABLED='1'
# 仍只监听 127.0.0.1:8732
```

外部已有同名环境变量时脚本不会覆盖。修改代码或 `start.ps1` 后**必须重启后端进程**；旧进程缺少集成路由时监控会显示 404 `Not Found`。

手动/非 Windows 等价命令：

```bash
cd Color-Draft-Analysis-Project
NOVA_ALLOWED_ORIGINS="https://www.langhub.cn,http://neo-noumi-agent.internal,null" \
NOVA_FRAME_ANCESTORS="off" \
NOVA_ALLOWED_HOSTS="<授权主机名，例如 capspec-api.example.com>" \
NOVA_PROTOCOL_DIR="<项目>/NovaCrest-LangHub-定稿交付-20261223/04_联合协议与校验工具" \
NOVA_SKILLS_DIR="<项目>/vendor/langhub-final-20261223/skills" \
MONITOR_ENABLED=1 \
python3 -m uvicorn app:app --host 127.0.0.1 --port 8732
```

> **`NOVA_FRAME_ANCESTORS=off` 的说明（v2 遗留兼容设置）**：v3.1 不再内嵌复核台，任务行以当前窗口直链直接跳转；`start.ps1` 保留 v2 环境仅为兼容。其背景：LangHub 已发布轻系统运行在无 `allow-same-origin` 的 sandbox iframe 中（不透明来源），其祖先来源无法被 `frame-ancestors` 任何来源（`'self'`、枚举域名、`*`）匹配（本机复现：`artifacts/phase5/raw/langhub-csp-nested-test.json`）。`off` 只省略 `frame-ancestors` 指令，其余 CSP 与 `no-store/nosniff/no-referrer` 保留；代价是失去 CSP 点击劫持防护，必须仅监听本机回环/内网 + `NOVA_ALLOWED_HOSTS` + 最小化 `NOVA_ALLOWED_ORIGINS` + 不暴露公网（公网请用 HTTPS 反代并加登录）。`app.py` 默认仍为 `'none'`；纯静态托管（非 LangHub 沙箱）请使用枚举来源。
>
> **`NOVA_ALLOWED_ORIGINS` 中的 `null`**：沙箱 iframe（不透明来源）发出的跨域请求 `Origin: null`，需要显式允许；该值是宽松项（所有 `null` 来源），仅在确有必要时使用，且后端只监听本机/内网。

### 环境变量表

| 变量 | 默认 | 作用 |
| --- | --- | --- |
| `NOVA_ALLOWED_ORIGINS` | 空（不启用 CORS） | 逗号分隔的跨域来源白名单；`start.ps1` 默认含 LangHub、会话预览壳与 `null` |
| `NOVA_FRAME_ANCESTORS` | `'none'` | CSP `frame-ancestors` 值；v2 内嵌时需要 `off`（省略指令，其余 CSP 保留）；v3.1 不内嵌复核台，保留仅为兼容 |
| `NOVA_ALLOWED_HOSTS` | 仅 `127.0.0.1,localhost,testserver` | TrustedHost 额外允许的授权主机名；不匹配返回 `400` |
| `MONITOR_ENABLED` | 未设置（等同 0） | `1` 开启复核台只读监控（等价 `?monitor=1`）；只读，不改数据 |
| `NOVA_PROTOCOL_DIR` | — | `verify.py`/订单契约校验协议目录（锁定双校验用） |
| `NOVA_SKILLS_DIR` | — | 五岗技能目录（mock/live 协作用） |

### 访问控制（后端已实现并实测，见 `artifacts/phase5/raw/security/`）

- 所有 `POST` 必须同时满足：`X-Desk: 1` 请求头 + `Origin` 同源或在 `NOVA_ALLOWED_ORIGINS` 内，否则 `403`；`Content-Length > 51 MB` 返回 `413`；业务校验非法 PDF 返回 `422`。
- `GET` 对不在白名单的 `Origin` 不返回 `Access-Control-Allow-Origin`；未配置白名单时不启用 CORS。
- 响应头：`Cache-Control: no-store`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、CSP（默认 `frame-ancestors 'none'`；`off` 时省略 `frame-ancestors`）。
- `GET` 本身不鉴权（与 Phase 4 本地复核台一致），因此后端只能通过“本机/内网/授权反代 + Host 白名单 + 不暴露公网”约束；公网访问请在反代层加登录/内网限制。

---

## 5. mock / manual / live 与只读监控

- 模式徽标取后端返回的 `run.mode` / `modeInfo.mode` / `config.defaultMode`；无运行记录时显示默认模式并标注“尚未产生运行记录（无模拟进度）”。前端不编造模式或进度。
- 切换由后端 `POST /api/tasks/{id}/orchestrate {"mode":"mock"|"manual"|"live"}`（需 `X-Desk: 1` + 白名单 Origin）或运维配置默认模式。`mock` 为合成模拟（默认）；`manual` 为人工交接；`live` 在未显式配置并实测通过前为受控占位。
- 复核台监控：`MONITOR_ENABLED=1`（`start.ps1` 默认）或 `?monitor=1`；默认关闭时复核台与本地版像素级一致。
- 入口监控：仅从任务详情进入，数据只读自后端 `/api/tasks/{backendJobId}/monitor` 与 `/events`；未连接或无后端任务号时不显示数据。

---

## 6. 回滚方案

1. **轻系统版本回滚**：在 LangHub「Light System → 版本/发布记录」回退到上一发布版本（历史：v3.3 `commit-724391eb0afdb0039c9f6d864095a75328d9a06f` → v3.2 `commit-6f78a0885b319cb6a45cb8a0d0f8e16e540b79af` → v3.1 `commit-1b3eb5270449c999b0a7a2342873c03dac8cd8fb` → v3 滚动叙事（13:25–13:29Z 三个版本）→ `commit-e80924bf1e4b5f61c7471a3c0c4385ce2d0198df` v2 → `commit-50100b4…` v1；旧系统 `664c…` 未改动、未复用）。平台没有直接改源码/重传 zip 的接口，后续修订仍需 `light_systems_dispatch`。
2. **配置回滚（无需回代码）**：工作台「连接设置」→「清除配置」回到默认断连形态；或清空 `config.js` 后由 Authoring 重新发布。
3. **后端回滚**：停止 uvicorn；前端自动转为未连接、无假数据。清除 `NOVA_FRAME_ANCESTORS`/`NOVA_ALLOWED_ORIGINS` 后重启即回到 `frame-ancestors 'none'`、不开放 CORS 的 Phase 4 行为。
4. **数据回滚**：后端数据在 `.local/orders/`；入口本地存储在浏览器/平台沙箱 `localStorage`，清除条目即可重置。平台 `nc_tasks/nc_events/nc_handoffs` 保留既有数据，v3/v3.1/v3.2/v3.3 不做删除迁移。

---

## 7. 权限与数据边界

- **可见性**：轻系统 `active` + `PRIVATE`，无密码；未登录访问 404 且无数据（`artifacts/phase5/probe/new-ls-anon-final.json`）。数字员工未绑定到轻系统（平台无此接口），工作台不宣称自动派发；数字员工只返回工作单回执，不写订单库、不锁定、不审批、不提交平台。
- **已发布轻系统数据**：任务/事件/交接原文存平台 `NoumiBridge.db`（`nc_tasks`、`nc_events`、`nc_handoffs`），v3 保留既有行（含合成冒烟行与用户任务）；不再把原稿 PDF 写入平台 App Storage。
- **旧系统**：`664c6177-0865-44c2-b4f5-1ff6a1f07367` 未复用、未修改；本交付不复制其内容。
- **凭证**：前端/包内无任何 Token、API Key、Cookie、密码；`X-Desk: 1` 仅为防误触标记，不是凭证。后端密钥/协议目录只通过环境变量注入。
- **仅合成数据**：只上传自制合成彩稿 PDF 与合成派工单/回执；禁止真实客户/课程彩稿、个人信息、真实教学订单。未连接时前端只保存文件名/大小/SHA-256；连接后原稿只上传到授权后端。**如果截图中出现疑似真实文件名，请不要上传到平台或后端，使用 `artifacts/synthetic/` 合成样稿。**
- **唯一事实源**：授权解析服务（FastAPI + SQLite）；入口本地历史是辅助登记。最终确认、选配色、商务补录、超限知悉、导入平台与回执均由人工/下游完成。
- **打包卫生**：交付包不含 `.local/`、模型缓存、venv、原始截图、真实草稿、私有路径或本机端口；`artifacts/phase5-r3/scan/bundle-scan-v3.json` 扫描 15 个文件（运行文件 13 个）与 zip 15 个文件条目（共 18 条目含目录，sha256 `9bb49163…`，111882 字节），禁用模式命中 0；`ok: true`。

---

## 8. 验证与证据索引（v3.3）

| 证据 | 路径 |
| --- | --- |
| 静态承载端到端 v3.3（39 项全过：A 断连——4 幕连续滚动/回看、无页码/计数/吸顶、五岗仅标签、`#run` 五步与简介、刷新 15 秒恢复、375px；B 连接——双栏等高独立滚动、同窗口直链、解析轮询、监控与导出；C 减少动态；D 真实 CSP `frame-src 'self'` + 沙箱 iframe 模拟 LangHub：点击任务立即 `openExternal`、iframe 存活、无 CSP 错误页） | `artifacts/phase5-r3/tests/static-v5-test.mjs`、`tests/static-v5.json`、`tests/static-v5.out`（`ok: true, total: 39`） |
| 静态截图（v5：四幕、怎么运行、简易介绍、工作台、监控、复核台、375、减少动态） | `artifacts/phase5-r3/screens/v5/` |
| 导出样例（v5 交接包、监控快照） | `artifacts/phase5-r3/raw/v5/` |
| 交付包敏感信息扫描（v3.3） | `artifacts/phase5-r3/scan/bundle-scan-v3.json`、`tests/scan-bundle-v3.py` |
| LangHub 发布状态与登录态实测（v3.3） | `artifacts/phase5-r3/probe/`（`dispatch-v3.json`、`langhub-v7.json`、`new-ls-get-final-v3.json`、`langhub-authenticated-v3.md` 等） |
| 已发布页面源码扫描（v3.3） | `artifacts/phase5-r3/scan/langhub-page-source-scan-v3.json` |
| 本地单元测试（v3 复跑；v3.3 未改后端代码，未重跑） | 23 tests OK（skipped=6），`artifacts/phase5-r3/tests/unit-tests-v3.out` |
| 交付包 | `deploy/langhub-light-system.zip`（15 个文件，sha256 `9bb491634c9b29a6e713fa7cf13a73bb8562fffa62791eeb4fab61901973628b`，111882 字节） |

### v3.2 / v3.1 历史证据索引

| 证据 | 路径 |
| --- | --- |
| 静态承载端到端 v3.2 / v3.1 | `artifacts/phase5-r3/tests/static-v4-test.mjs`、`static-v4.json`、`static-v3-test.mjs`、`static-v3.json`、`static-v3-bridge.json` |
| 历史截图（v3.1 / v3.2） | `artifacts/phase5-r3/screens/v4/`、`artifacts/phase5-r3/screens/`（早期） |
| 已发布轻系统登录态实测（历史 v3） | `artifacts/phase5-r3/probe/`（v3.3 的 `langhub-v7.json`/`langhub-v7.out` 为当前；更早的 v3.1/v3.2 未在本目录保留 JSON） |

### v2 历史证据索引

| 证据 | 路径 |
| --- | --- |
| 静态承载端到端（断连 A + 连接 B，含内嵌复核台、监控 200、404 提示、375） | `artifacts/phase5-r2/tests/static-v2.json`、`tests/static-v2-test.mjs` |
| 静态截图（落地页/工作台/任务/监控/交接弹窗，1440 与 375） | `artifacts/phase5-r2/screens/` |
| 导出样例（交接包、监控快照） | `artifacts/phase5-r2/raw/` |
| 交付包敏感信息扫描（v2） | `artifacts/phase5-r2/scan/bundle-scan-v2.json`（运行文件与 zip 禁用命中 0） |
| 已发布页面源码扫描（v2） | `artifacts/phase5-r2/scan/langhub-page-source-scan-v2.json` |
| LangHub 发布状态与登录态实测（v2） | `artifacts/phase5-r2/probe/`（`langhub-authenticated-v2.md`、`langhub-v2.json`、`new-ls-get-final-v2.json`） |
| 本地单元测试 | 23 tests OK（skipped=6），`artifacts/phase5-r2/tests/unit-tests-v2.out` |
| v1 历史证据（界面/版本/实测） | `artifacts/phase5/`、`artifacts/phase5/probe/langhub-authenticated.md` |
| 后端访问控制原始响应、CSP 沙箱复现 | `artifacts/phase5/raw/security/`、`artifacts/phase5/raw/langhub-csp-nested-test.json` |
