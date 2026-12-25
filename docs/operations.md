# 启动、部署、迁移与排障说明

## 1. 目录与依赖

- 项目根：`Color-Draft-Analysis-Project/`；SQLite 默认 `.local/orders/desk.sqlite`，任务文件默认 `.local/orders/<taskId>/`（`DATA`/`DB` 定义在 `app.py`）。
- 现有链路保持不变：`start.ps1 + app.py + engine.py + contract.py + web/{index.html,style.css,app.js}`；集成层新增在 `integration/`、`vendor/langhub-final-20261223/skills/`、`web/monitor.js`、`web/monitor.css`，无需构建步骤或新框架。
- Python 依赖见 `requirements.txt`（fastapi、uvicorn、python-multipart、pymupdf、jsonschema、requests 等）。RapidOCR/Ollama 仅扫描件/视觉解析需要，合成文本 PDF 闭环不需要。

## 2. 运行前准备（定稿资产）

1. 工作区已解压定稿包：`../NovaCrest-LangHub-定稿交付-20261223/`，其中 `04_联合协议与校验工具/` 为协议与校验器。
2. 六个技能 zip 已解出到项目 `vendor/langhub-final-20261223/skills/{draft-route,colorway-check,artwork-check,bom-check,cross-review,order-contract}/`。如需从定稿包重建：
   ```bash
   mkdir -p vendor/langhub-final-20261223/skills
   for z in ../NovaCrest-LangHub-定稿交付-20261223/01_上传用_六个技能包/*-root.zip; do
     name=$(basename "$z" -root.zip)
     rm -rf "vendor/langhub-final-20261223/skills/$name"
     unzip -q "$z" -d /tmp/nc-skill-unzip
     cp -r "/tmp/nc-skill-unzip/$name-root" "vendor/langhub-final-20261223/skills/$name"
   done
   sha256sum vendor/langhub-final-20261223/skills/*/scripts/verify.py
   ```
   六岗哈希应与 `docs/adr-001-fusion-architecture.md` 第 1 节一致（A `5263505f…`、B `4e8cef0e…`、C `5587cb63…`、D `dc4cde83…`、Q `21cda53d…`、order `c5e50130…`）。
3. `.claude/skills` 为只读挂载且 A 岗是旧 15,649 B 快照，**不要**把它作为默认运行时目录；`integration/config.py` 已优先读取 `vendor/langhub-final-20261223/skills/`。

## 3. 环境变量

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `NOVA_PROTOCOL_DIR` | `<workspace>/NovaCrest-LangHub-定稿交付-20261223/04_联合协议与校验工具` | 定稿协议与 `verify.py` 目录；旧 `NovaCrest-LangHub优化交付/...` 不再回退 |
| `NOVA_SKILLS_DIR` | `<project>/vendor/langhub-final-20261223/skills` | 六岗 `scripts/verify.py` 所在根目录（按技能名分目录） |
| `NOVA_AGENT_MODE` | `mock` | 默认适配 `mock` / `manual` / `live` |
| `MONITOR_ENABLED` | 关闭 | `1/true/yes/on` 时默认启用监控入口；也可用 URL `?monitor=1` 单次启用 |
| `NOVA_LANGHUB_LIVE_URL` / `NOVA_LANGHUB_LIVE_TOKEN` / `NOVA_LANGHUB_LIVE_VERIFIED` | 空/关闭 | live 受控占位；三项全部配置且 `VERIFIED=1` 才会尝试 HTTP，否则 `live_unavailable` 直接 blocked，不消耗积分 |

## 4. 启动方式

### Windows 本地（保留原链路）

```powershell
./start.ps1
# 等价：.venv\Scripts\python -m uvicorn app:app --host 127.0.0.1 --port 8732 --no-access-log
```

`app.py` 启动时调用 `integration.store.init_db(DB)` 自动建表（`create table if not exists`），并把 `integration.api` 接到 `/api/*`。

### Linux 沙箱/服务器（本工作区实测方式）

工作区 `/spaces` 为 FUSE/VFS 挂载，SQLite 写事务可能失败，故运行时复制到本地 `/tmp/nc-run`：

```bash
ROOT="/spaces/shnu-edu/上师大FDO-彩稿解析项目"
PROJ="$ROOT/Color-Draft-Analysis-Project"
cp -r "$PROJ/integration/." /tmp/nc-run/integration/
mkdir -p /tmp/nc-run/vendor/langhub-final-20261223
cp -r "$PROJ/vendor/langhub-final-20261223/skills" /tmp/nc-run/vendor/langhub-final-20261223/
cp "$PROJ/app.py" "$PROJ/contract.py" /tmp/nc-run/
cp -r "$PROJ/web/." /tmp/nc-run/web/
kill $(cat /tmp/nc-server.pid) 2>/dev/null || true
cd /tmp/nc-run
env NOVA_PROTOCOL_DIR="$ROOT/NovaCrest-LangHub-定稿交付-20261223/04_联合协议与校验工具" \
    NOVA_SKILLS_DIR="/tmp/nc-run/vendor/langhub-final-20261223/skills" \
    nohup python3 -m uvicorn app:app --host 127.0.0.1 --port 8732 > /tmp/nc-server.log 2>&1 &
echo $! > /tmp/nc-server.pid
```

验证：`curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8732/` 应返回 200；`GET /api/monitor/config` 返回监控开关与模式配置。

## 5. 数据库迁移

- 迁移版本：`schema_migrations.version=1`，由 `integration.store.init_db` 幂等执行；仅新增表，不改 `jobs` 既有列结构。
- 新增表：`runs`、`work_orders`、`receipts`、`rejected_receipts`、`agent_runs`、`artifacts`、`mapping`、`monitor_events`；索引见 `integration/store.py`。
- 保持 DELETE journal，不启用 WAL（避免 FUSE 上 `-shm` mmap 导致 `SQLite disk I/O error`）。
- 备份：停服后复制 `.local/orders/desk.sqlite` 与任务目录；恢复时同路径覆盖。
- 清洁切换：删除 `.local/orders/desk.sqlite` 与 `.local/orders/AI-*` 后重启会重新建空库（仅用于合成演示环境，真实数据不得如此操作）。

## 6. 集成 API

| 方法与路径 | 用途 |
| --- | --- |
| `POST /api/tasks/{id}/orchestrate` | `{mode:'mock'|'manual'|'live', options, forceNew}` 启动/重新编排 |
| `GET /api/tasks/{id}/monitor` | 只读监控总览（运行、模式标识、五岗工作单、健康检查、脱敏事件） |
| `GET /api/tasks/{id}/events?after=&runId=&limit=` | 事件增量查询（游标 `seq`） |
| `GET /api/tasks/{id}/events/stream` | SSE，支持 `Last-Event-ID` 与 `after` 续传，`retry: 2000` |
| `POST /api/tasks/{id}/receipts` | 人工/真实员工回执 ingest（`workOrderId`、`receipt` 或 `rawReceipt`） |
| `POST /api/tasks/{id}/retry` | 受控重试（需 `confirm:true`、权限头、人因/理由，最多 2 次并写审计事件） |
| `GET /api/monitor/config` | 监控前后端配置（只读） |

所有 `/api` 请求沿用现有本机防护（`X-Desk: 1`、Origin 校验）。

## 7. 监控前端开关

- 默认关闭：`web/index.html` 不直接加载 `monitor.js`/`monitor.css`；由 `app.js` 既有加载逻辑按 `/api/monitor/config` 与 `?monitor=1` 动态注入。关闭时不产生 `.nc-monitor` 节点与 SSE 请求，1440×900/375×812 与接入前像素差 0。
- 启用：右下角悬浮入口（短标记 `MOCK`/`MANUAL`/`LIVE`）→ 右侧抽屉（窄屏全屏 sheet），仅查看/筛选/定位/导出只读快照。
- 样式全部收敛在 `.nc-monitor` 作用域内；不改全局 CSS 变量、字体、栅格、页签结构。

## 8. 排障

- **`Read-only file system` 改脚本**：`.claude/skills` 是只读挂载，改 `vendor/langhub-final-20261223/skills/`。
- **`SQLite disk I/O error` / database locked**：确认 `DB` 在本地磁盘而非 `/spaces`；保留 DELETE journal。
- **`verify.py` 报 `REJECT: …`**：查看 `receipts/*.raw.json`、`verify/*.stderr.txt` 与 `monitor_events`；同一输入不要反复重试，按证据/方法更换或转人工。
- **SSE 断开**：前端自动进入“轮询补齐中”，随后按退避重连；可查 `/events?after=<lastSeq>`。
- **断网**：本地复核/保存/锁定/导出可用；生产平台外链不可达时，平台导入与回执留待联网后人工操作并在本地面板回填 `OFFLINE-PENDING` 等占位记录。
- **人工回执 500**：确认 `app.py` 的 `change()` 已初始化 `meta_json`（本次已修复 `receipt`/`unlock` 分支）。
