# CapSpec｜帽款彩稿智能解析平台 · LangHub 轻系统部署包（形态 B · v3.3）

> From Artwork to Order. · 从一张彩稿，到一份生产订单。
> CapSpec 是 NovaCrest 旗下的帽款彩稿智能解析平台；本目录是它在 LangHub 账号内的**固定入口轻系统**（静态 HTML/CSS/JS，无构建步骤、无依赖、无密钥）。

## 1. v3.3 改版要点（2026-12-23 第四轮反馈修订）

- **用「怎么运行」替换密集五岗卡片页**：删除原来的五岗大卡片版块（职责/只读检查/输出回执/不做逐项罗列）；叙事之后改为独立的「怎么运行」五步页（01 上传 / 02 解析 / 03 协作 / 04 校验 / 05 复核），采用大编号 + 单行说明的疏朗排版。五岗仍在第二幕「五岗协作」中以 5 条简明说明保留。
- **精简简介**：删除「怎么设计」5 点与左栏长说明，只保留品牌主张「轻入口，重后端，决定留给人。」与「进入工作台」按钮（面向简洁收束）。
- **沿用 v3.2 的封面叙事**：连续向下滚动的正常文档流、无页码/计数/吸顶舞台；四幕顺序向下、支持反向回看、减少动态时全部静态可读；顶部细线只反映滚动进度、不含文字。
- **刷新恢复滚动位置**：在 15 秒内刷新时，按 `localStorage: cd.scroll.v1` 恢复落地页滚动位置与当前幕（针对 LangHub 嵌入式 iframe 刷新后回到顶部）；进入工作台会将该记录归零。自托管下同时保留浏览器原生滚动恢复。
- **任务链接直链修正**：自托管/普通浏览器中任务行是普通 `<a href>`，点击在当前窗口直接跳转完整复核台。LangHub 以沙箱 iframe 承载且外层 `frame-src 'self'` 会拦截子框架跳转（直接点击会把应用 iframe 变成错误页），因此在嵌入式宿主（`window.self !== window.top`）且提供 `NoumiBridge.navigation.openExternal` 时，在点击阶段拦截并立即调用平台桥打开完整复核台（宿主可能显示自身确认框，这是平台策略而非入口新开窗口）。
- **沿用 v3.1 的布局修正**：头部（品牌/连接设置/进入工作台）始终吸顶可见；工作台“新建任务 / 任务”双栏等高对齐、各自在卡片内部滚动；移动端 375px 单列无横向溢出。
- **其余沿用 v2/v3.1**：默认落地页点「进入工作台」才显示工作台；顶部小型连接状态胶囊；任务行小型「监控」按钮打开只读监控抽屉；新建任务后留在任务列表；离线操作页与低频“离线交接包”弹窗；不内嵌 iframe。

## 2. 文件清单

| 文件 | 作用 |
| --- | --- |
| `index.html` | 滚动叙事落地页 + 工作台 + 轻量任务页 + 设置 + 监控抽屉 + 离线交接包弹窗 |
| `hub.css` / `hub.js` | 入口样式与逻辑（叙事滚动、连接探测、任务登记、列表轮询、任务直链跳转、只读监控） |
| `config.js` | 运行时配置（默认全空，不含任何主机/密钥） |
| `config.example.js` | 配置模板（与 `config.js` 同结构） |
| `console/index.html` `app.js` `style.css` `monitor.js` `monitor.css` | 复用自 `web/` 的完整复核台，仅做部署适配；`web/` 未被修改 |
| `brand/capspec.svg` `capspec.png` `capspec-icon.svg` | CapSpec Logo |
| `manifest.json` | 包元数据、版本（`3.3.0-phase5-r6`）、后端契约 |
| `README.md` | 本文件 |

## 3. 配置（`config.js`）

```js
window.NOVA_CONFIG = {
  API_BASE: '',            // 授权解析服务地址，如 https://capspec-api.example.com；留空=未连接
  CONSOLE_URL: '',         // 完整复核台地址；留空时取 API_BASE 根路径；任务点击后在当前窗口直接打开
  MONITOR_ENABLED: false,  // true 等价于在复核台 URL 上加 ?monitor=1
  DATA_SCOPE: 'synthetic-only'
};
```

- **不写死任何 IP 或域名、不含任何凭证**。默认 `API_BASE=''`，显示“解析服务未连接”。
- 浏览器「连接设置」可覆盖 `API_BASE` / `CONSOLE_URL`（保存在 `localStorage: cd.settings.v1`），优先级高于 `config.js`。
- 只有 `GET {API_BASE}/jobs` 真实返回 `200` 且为 JSON 数组时才显示已连接。
- `config.js` 也被 `console/index.html` 读取。

## 4. 后端接口约定（入口 ↔ 授权解析服务）

写请求必须带 `X-Desk: 1`，`Origin` 同源或位于 `NOVA_ALLOWED_ORIGINS` 白名单内，否则 `403`；上传上限 50 MB（`413`）。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| GET | `/jobs` | 连接探测 + 后端任务列表 |
| POST | `/jobs` | 上传合成 PDF 创建后端任务（`multipart/form-data` `file`） |
| GET | `/jobs/{id}` | 任务真实状态（`status/rev/count`…） |
| POST | `/jobs/{id}/parse` | 触发解析（JSON `{pages:[1..n], ocr:true}`） |
| GET | `/api/tasks/{id}/monitor` | 只读监控视图（`{run, modeInfo, config, roles, …}`） |
| GET | `/api/tasks/{id}/events?after=N` | 增量事件 |
| POST | `/api/tasks/{id}/orchestrate` | 发起 mock/manual/live 协作（运维/测试用） |
| GET | `/#{id}` | 完整复核台（`web/` 页面），由任务行当前窗口链接直接打开 |

**入口本地存储**（不含原稿）：`cd.settings.v1`（连接设置）、`cd.tasks.v1`（合成任务登记与事件）、`cd.handoff.v1`（入档原文与 SHA-256）、`cd.scroll.v1`（仅 15 秒内的刷新恢复滚动位置）。v2/v1 与 v3/v3.1/v3.2/v3.3 的数据结构兼容，既有浏览器记录可直接读取。

**离线交接包**：`capspec-handoff-<任务编号>.json`，schema `capspec.handoff.v1`，`syntheticData: true`；导入的派工单/回执仅保存原文与哈希，不执行 `verify.py`、不写订单库、不锁定、不审批、不代替人工确认。

## 5. 后端启动（Windows `start.ps1` 已内置）

`Color-Draft-Analysis-Project/start.ps1` 现默认设置：

```powershell
$env:NOVA_ALLOWED_ORIGINS = '<LangHub 平台来源，含平台页面与沙箱 null，详见部署说明>'
$env:NOVA_FRAME_ANCESTORS  = 'off'
$env:MONITOR_ENABLED       = '1'
# 仍只监听本机回环地址 8732
```

- `NOVA_ALLOWED_ORIGINS`：允许 LangHub 页面（及会话预览壳、沙箱 `Origin: null`）跨域读取；外部已配置同名变量时以外部为准。
- `NOVA_FRAME_ANCESTORS=off`：沿用 v2 的 `start.ps1` 默认环境（v3.3 不需要内嵌复核台，保留该兼容设置不影响自托管直接跳转或平台桥打开复核台）；其余 CSP 与 `no-store/nosniff/no-referrer` 保留。后端只能监听本机回环/内网，不要暴露公网；公网请用 HTTPS 反代并加登录。
- `MONITOR_ENABLED=1`：开启复核台只读监控。
- 修改代码/`start.ps1` 后**必须重启后端进程**；旧进程没有 `/api/tasks/{id}/monitor` 等集成路由时，前端会显示 404 `Not Found`。

## 6. 权限与数据边界

- 仅合成数据：只上传自制合成彩稿 PDF 与合成回执；禁止上传真实客户/课程资料、个人信息、密钥。
- 前端/包内不含任何 Token、API Key、Cookie、密码；`X-Desk: 1` 是防误触标记而非凭证。
- 数字员工只返回工作单回执，不写订单库、不锁定、不审批、不提交平台；最终确认、选色、补录、超限知悉、导入与回执由人工/下游完成。
- 授权解析服务是唯一事实源；入口本地存储是辅助登记。
- 交付包不含本地运行目录、模型缓存、venv、原始截图、真实草稿、私有路径或本机端口。
