"""SQLite 迁移与集成台账访问。业务状态与监控事件同一事务写入。"""
from __future__ import annotations
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

SCHEMA_VERSION = 1

DDL = [
    """create table if not exists schema_migrations(
        version integer primary key, applied_at text not null, note text)""",
    """create table if not exists runs(
        id text primary key, task_id text not null, revision integer not null,
        mode text not null, status text not null, current_round integer not null default 0,
        options text not null default '{}', created_at text not null, updated_at text not null,
        error text, applied integer not null default 0)""",
    "create index if not exists idx_runs_task on runs(task_id, revision desc)",
    """create table if not exists work_orders(
        id text primary key, run_id text not null, task_id text not null, revision integer not null,
        owner text not null, attempt integer not null, part integer not null, total integer not null,
        scope text not null, inputs text not null, context text not null, method text not null,
        supersedes text, dispatch text not null, status text not null, round integer not null default 0,
        created_at text not null, updated_at text not null, error text)""",
    "create index if not exists idx_wo_run on work_orders(run_id, created_at)",
    """create table if not exists receipts(
        id integer primary key autoincrement, run_id text not null, task_id text not null,
        revision integer not null, work_order_id text not null, receipt_id text not null,
        owner text not null, attempt integer not null, part integer not null,
        status text not null, final_decision text, target text, raw text not null,
        verify_exit integer not null, verify_stdout text, verify_stderr text,
        received_at text not null, unique(task_id, revision, work_order_id, receipt_id))""",
    """create table if not exists rejected_receipts(
        id integer primary key autoincrement, task_id text not null, run_id text,
        reason text not null, detail text, raw text, received_at text not null)""",
    """create table if not exists agent_runs(
        id integer primary key autoincrement, run_id text not null, work_order_id text,
        owner text not null, attempt integer, mode text not null, status text not null,
        adapter text not null, started_at text not null, ended_at text,
        seconds real, error text, meta text not null default '{}')""",
    """create table if not exists artifacts(
        id integer primary key autoincrement, run_id text not null, task_id text not null,
        kind text not null, path text not null, sha256 text, created_at text not null)""",
    """create table if not exists mapping(
        id integer primary key autoincrement, run_id text not null, task_id text not null,
        revision integer not null, role text, work_order_id text, evidence_id text not null,
        local_refs text not null, created_at text not null)""",
    """create table if not exists monitor_events(
        id integer primary key autoincrement, run_id text not null, task_id text not null,
        revision integer not null, seq integer not null, at text not null,
        type text not null, severity text not null, owner text, work_order_id text,
        detail text not null, unique(run_id, seq))""",
    "create index if not exists idx_events_run_seq on monitor_events(run_id, seq)",
]


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def new_id(prefix):
    return prefix + '-' + uuid4().hex[:16]


def connect(db_path):
    con = sqlite3.connect(str(db_path), timeout=15)
    con.row_factory = sqlite3.Row
    con.execute('pragma busy_timeout=15000')
    return con


def init_db(db_path):
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    from contextlib import closing
    # 不使用 WAL：本工作区挂载上 -shm 内存映射会触发 SQLite disk I/O error，
    # 保持与现有 app.py 一致的 DELETE journal，兼容 127.0.0.1 + SQLite 本地链路。
    with closing(connect(db_path)) as con, con:
        for sql in DDL:
            con.execute(sql)
        row = con.execute('select version from schema_migrations order by version desc limit 1').fetchone()
        if not row or row['version'] < SCHEMA_VERSION:
            con.execute('insert or ignore into schema_migrations(version,applied_at,note) values(?,?,?)',
                        (SCHEMA_VERSION, now(), 'integration Phase 1 migration'))
        con.commit()
    return db_path


SECRET_KEY = re.compile(r'(token|secret|password|passwd|authorization|api[_-]?key|cookie|session)', re.I)


def redact(value, depth=0, max_len=6000):
    """监控/事件输出脱敏：屏蔽密钥、令牌类字段并截断超长文本。"""
    if depth > 8:
        return '…'
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if SECRET_KEY.search(str(k)):
                out[k] = '[REDACTED]'
            else:
                out[k] = redact(v, depth + 1, max_len)
        return out
    if isinstance(value, list):
        return [redact(v, depth + 1, max_len) for v in value[:500]]
    if isinstance(value, str):
        return value if len(value) <= max_len else value[:max_len] + '…[truncated]'
    return value


def emit(con, run_id, task_id, revision, type_, detail=None, severity='info', owner=None, work_order_id=None):
    """在调用方事务内追加 monitor 事件，保证与业务状态同事务提交。"""
    row = con.execute('select coalesce(max(seq),0) as m from monitor_events where run_id=?', (run_id,)).fetchone()
    seq = int(row['m'] or 0) + 1
    con.execute(
        'insert into monitor_events(run_id,task_id,revision,seq,at,type,severity,owner,work_order_id,detail) values(?,?,?,?,?,?,?,?,?,?)',
        (run_id, task_id, revision, seq, now(), type_, severity, owner, work_order_id,
         json.dumps(redact(detail if detail is not None else {}), ensure_ascii=False)))


def get_run(con, run_id):
    r = con.execute('select * from runs where id=?', (run_id,)).fetchone()
    return dict(r) if r else None


def latest_run(con, task_id):
    r = con.execute('select * from runs where task_id=? order by revision desc, rowid desc limit 1', (task_id,)).fetchone()
    return dict(r) if r else None


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def add_artifact(con, run_id, task_id, kind, path, run_dir):
    path = Path(path)
    rel = str(path.relative_to(run_dir)) if path.is_relative_to(run_dir) else str(path)
    sha = sha256_file(path) if path.is_file() else None
    con.execute('insert into artifacts(run_id,task_id,kind,path,sha256,created_at) values(?,?,?,?,?,?)',
                (run_id, task_id, kind, rel, sha, now()))
    return rel
