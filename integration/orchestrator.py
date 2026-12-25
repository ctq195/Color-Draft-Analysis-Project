"""五岗编排状态机：A → B/C/D → Q，Q 定向退回、幂等、恢复、旧版隔离与同事务监控事件。"""
from __future__ import annotations
import json
import re
import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from . import config
from .store import (connect, init_db, emit, now, new_id, get_run, latest_run,
                    add_artifact, redact)
from .evidence import evidence_from_parser, write_evidence_bundle
from .protocol import (header, make_dispatch, make_receipt, validate_schema,
                       verify_pair, verify_workflow, build_workflow, verify_order_platform)
from .mock_agents import AGENTS

TERMINAL = {'human_review', 'blocked', 'failed', 'partial', 'cancelled'}
ROLE_ORDER = ['A', 'B', 'C', 'D', 'Q']
_locks_guard = threading.Lock()
_run_locks = {}


def _lock(run_id):
    with _locks_guard:
        lk = _run_locks.get(run_id)
        if lk is None:
            lk = threading.Lock()
            _run_locks[run_id] = lk
        return lk


def _dumps(x):
    return json.dumps(x, ensure_ascii=False)


def _loads(x, default=None):
    if x is None:
        return default
    if isinstance(x, (dict, list)):
        return x
    try:
        return json.loads(x)
    except Exception:
        return default


def _run_dir(data_dir, task_id, revision, run_id):
    return Path(data_dir) / task_id / 'integration' / f'rev{revision}' / run_id


def _job_row(con, task_id):
    r = con.execute('select * from jobs where id=?', (task_id,)).fetchone()
    return dict(r) if r else None


def _wo_dict(row):
    if not row:
        return None
    d = dict(row)
    for k in ('inputs', 'context', 'dispatch'):
        d[k] = _loads(d[k], [] if k != 'dispatch' else {})
    return d


def _run_work_orders(con, run_id):
    return [dict(r) for r in con.execute('select * from work_orders where run_id=? order by rowid', (run_id,))]


def _run_receipts(con, run_id):
    return [dict(r) for r in con.execute('select * from receipts where run_id=? order by id', (run_id,))]


_CURRENT_DATA_DIR = None


def _register_ctx(db_path, data_dir):
    _register_data_dir(db_path, data_dir)


def _artifact_path(con, run, kind):
    row = con.execute('select path from artifacts where run_id=? and kind=? order by id desc limit 1', (run['id'], kind)).fetchone()
    if not row:
        return None
    p = Path(row['path'])
    if not p.is_absolute():
        p = _run_root(con, run, _data_dir_for(con, run)) / p
    return p


def _run_root(con, run, data_dir):
    return Path(data_dir) / run['task_id'] / 'integration' / f"rev{run['revision']}" / run['id']


def _load_header(con, run):
    # dispatch 的 header 为可信主控生成值，直接重构更稳妥
    p = _artifact_path(con, run, 'header')
    if p:
        return json.loads(Path(p).read_text(encoding='utf8'))
    # 从任意 work_order dispatch 取 header
    row = con.execute('select dispatch from work_orders where run_id=? order by rowid limit 1', (run['id'],)).fetchone()
    if row:
        return json.loads(row['dispatch'])['header']
    return header(run['task_id'], run['revision'], [1], run['mode'])


def _save_artifact(con, run, data_dir, kind, rel_name, obj):
    root = _run_root(con, run, data_dir)
    root.mkdir(parents=True, exist_ok=True)
    path = root / rel_name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(obj, str):
        path.write_text(obj, encoding='utf8')
    else:
        path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf8')
    add_artifact(con, run['id'], run['task_id'], kind, path, root)
    return path


# ---------------------------------------------------------------------------
# 启动与证据转换


def start_run(task_id, db_path, data_dir, mode=None, options=None, force_new=False):
    """创建/幂等返回一次集成运行。重复启动同一最新运行直接返回，不重复消耗。"""
    db_path = Path(db_path); data_dir = Path(data_dir)
    _register_ctx(db_path, data_dir)
    init_db(db_path)
    mode = (mode or config.default_mode()).lower()
    if mode not in config.MODES:
        raise ValueError('适配模式必须是 mock/manual/live')
    options = options or {}
    with closing(connect(db_path)) as con:
        con.execute('begin immediate')
        job = _job_row(con, task_id)
        if not job:
            con.rollback(); raise ValueError('任务不存在')
        latest = latest_run(con, task_id)
        if latest and not force_new:
            if latest['status'] not in TERMINAL:
                con.commit()
                return latest
            # 同一任务已完成过且未要求新版本：幂等返回，不重复调用。
            if latest['status'] == 'human_review':
                con.commit()
                return latest
            # blocked/failed 必须走受控重试接口，直接启动也幂等返回现状。
            con.commit()
            return latest
        if job['status'] != '待复核':
            con.rollback(); raise ValueError('任务尚未解析完成或当前状态不可启动协作')
        meta = _loads(job['meta'], {})
        if not meta.get('draft'):
            con.rollback(); raise ValueError('缺少解析草稿')
        revision = (latest['revision'] + 1) if latest else 1
        if force_new and latest and latest['revision'] != revision:
            revision = latest['revision'] + 1
        run_id = new_id('RUN')
        stamp = now()
        con.execute('insert into runs(id,task_id,revision,mode,status,current_round,options,created_at,updated_at,error,applied) values(?,?,?,?,?,?,?,?,?,?,?)',
                    (run_id, task_id, revision, mode, 'evidence_ready', 0, _dumps(options), stamp, stamp, None, 0))
        emit(con, run_id, task_id, revision, 'run_created', dict(mode=mode, modeLabel=config.MODE_LABELS[mode],
                                                                 options={k: v for k, v in options.items() if k != 'token'}), severity='info')
        con.commit()
        run = get_run(con, run_id)
    # 证据转换在事务外读取页面文件；失败标记 blocked。
    try:
        with closing(connect(db_path)) as con:
            run = get_run(con, run_id)
            meta = _loads(_job_row(con, task_id)['meta'], {})
            evidence, mapping, pages, pages_meta = evidence_from_parser(task_id, meta, Path(data_dir) / task_id)
            if not evidence:
                raise ValueError('未提取到任何证据')
            root = _run_root(con, run, data_dir)
            root.mkdir(parents=True, exist_ok=True)
            write_evidence_bundle(root, evidence, mapping, pages, pages_meta)
            hdr = header(task_id, revision, pages, mode)
            _save_artifact(con, run, data_dir, 'header', 'header.json', hdr)
            _save_artifact(con, run, data_dir, 'evidence', 'evidence.json', evidence)
            _save_artifact(con, run, data_dir, 'mapping', 'evidence-map.json', mapping)
            con.executemany('insert into mapping(run_id,task_id,revision,role,work_order_id,evidence_id,local_refs,created_at) values(?,?,?,?,?,?,?,?)',
                            [(run_id, task_id, revision, None, None, eid, _dumps(m['localRefs']), now()) for eid, m in mapping.items()])
            if mode == config.MODE_MANUAL:
                scope = '全页款式索引与页域路由（人工交接）'
            else:
                scope = '全页款式索引与页域路由'
            all_ids = [e['id'] for e in evidence]
            method = 'a-page-index-full'
            dispatch = make_dispatch(hdr, 'A', 1, 1, 1, scope, all_ids, evidence, method, None)
            validate_schema('dispatch', dispatch)
            # 保存初始 A 派工单原始文件（与其他岗位一致，供 manual 交接/审计取用）。
            _save_artifact(con, run, data_dir, 'dispatch', f"dispatches/{dispatch['id']}.json", dispatch)
            # 前面写入 evidence/mapping/artifacts 后已处于同一隐式事务，不再 begin（否则 nested transaction 报错）。
            con.execute('insert into work_orders(id,run_id,task_id,revision,owner,attempt,part,total,scope,inputs,context,method,supersedes,dispatch,status,round,created_at,updated_at,error) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                        (dispatch['id'], run_id, task_id, revision, 'A', 1, 1, 1, scope, _dumps(all_ids), _dumps(evidence), method,
                         None, _dumps(dispatch), 'dispatched', 0, now(), now(), None))
            emit(con, run_id, task_id, revision, 'evidence_converted',
                 dict(evidenceCount=len(evidence), pages=pages, mappingCount=len(mapping)), owner=None)
            emit(con, run_id, task_id, revision, 'dispatch_created',
                 dict(workOrderId=dispatch['id'], owner='A', attempt=1, method=method, inputCount=len(all_ids)), owner='A', work_order_id=dispatch['id'])
            con.execute('update runs set status=?,updated_at=? where id=?', ('dispatched', now(), run_id))
            con.commit()
    except Exception as exc:
        with closing(connect(db_path)) as con:
            con.execute('begin immediate')
            run = get_run(con, run_id)
            if run:
                con.execute('update runs set status=?,error=?,updated_at=? where id=?', ('blocked', f'证据转换失败: {type(exc).__name__} {exc}'[:400], now(), run_id))
                emit(con, run_id, task_id, run['revision'], 'run_blocked', dict(reason='evidence_conversion_failed', error=str(exc)[:300]), severity='error')
                con.commit()
        raise
    return get_run_with_ctx(task_id, db_path)


def hydrate_meta(meta, task_id, db_path, data_dir):
    """把主控台账里的证据/映射/协作产物水合到任务 meta['_integration']，供 contract.export 使用。"""
    db_path = Path(db_path); data_dir = Path(data_dir)
    with closing(connect(db_path)) as con:
        run = latest_run(con, task_id)
        if not run:
            return meta
        root = _run_root(con, run, data_dir)
        integ = dict(runId=run['id'], revision=run['revision'], mode=run['mode'],
                     status=run['status'], applied=bool(run.get('applied')))
        for key, name in [('evidence', 'evidence.json'), ('mapping', 'evidence-map.json'),
                          ('platform', 'platform.json')]:
            path = root / name
            if path.is_file():
                integ[key] = json.loads(path.read_text(encoding='utf8'))
        meta['_integration'] = integ
    return meta


def get_run_with_ctx(task_id, db_path):
    with closing(connect(db_path)) as con:
        return latest_run(con, task_id)


# ---------------------------------------------------------------------------
# 证据选择、派工创建


def _evidence_and_kinds(con, run, data_dir):
    root = _run_root(con, run, data_dir)
    ev = json.loads((root / 'evidence.json').read_text(encoding='utf8'))
    mp = json.loads((root / 'evidence-map.json').read_text(encoding='utf8'))
    return ev, mp


def _latest_accepted(con, run_id, owner):
    rows = con.execute("select w.* from work_orders w join receipts r on r.work_order_id=w.id where w.run_id=? and w.owner=? and w.status='accepted' and r.status!='return' order by w.rowid desc limit 1", (run_id, owner)).fetchall()
    if not rows:
        rows = con.execute("select w.* from work_orders w join receipts r on r.work_order_id=w.id where w.run_id=? and w.owner=? and w.status='accepted' order by w.rowid desc limit 1", (run_id, owner)).fetchall()
    return dict(rows[0]) if rows else None


def _latest_work_order(con, run_id, owner):
    r = con.execute('select * from work_orders where run_id=? and owner=? order by rowid desc limit 1', (run_id, owner)).fetchone()
    return _wo_dict(r)


def _latest_receipt_for_wo(con, wo_id):
    r = con.execute('select * from receipts where work_order_id=? order by id desc limit 1', (wo_id,)).fetchone()
    return dict(r) if r else None


def _active_plan(con, run):
    a = _latest_accepted(con, run['id'], 'A')
    if not a:
        return None
    rec = _latest_receipt_for_wo(con, a['id'])
    if not rec:
        return None
    return _loads(rec['raw'], {}).get('output', {})


def _role_initial_inputs(role, ev, mp, plan, pages):
    def on_pages(e):
        return e['page'] in pages
    if role == 'B':
        ids = [e['id'] for e in ev if on_pages(e) and mp.get(e['id'], {}).get('kind') in ('color_row', 'color_group')]
    elif role == 'C':
        ids = [e['id'] for e in ev if on_pages(e) and mp.get(e['id'], {}).get('kind') == 'logo']
    elif role == 'D':
        ids = [e['id'] for e in ev if on_pages(e) and mp.get(e['id'], {}).get('kind') in ('bom', 'field')]
    else:
        ids = [e['id'] for e in ev if on_pages(e)]
    if not ids:
        ids = [e['id'] for e in ev if on_pages(e)]
    # 联合协议 workflow 校验要求 B/C/D 输入证据的页集合与 A 计划页域完全一致：
    # 某类证据未覆盖计划内全部页面时（真实彩稿常见：如某页无图案行），补该页页级证据，
    # 保证派工输入页域 = 计划页域，同时不丢计划内任何页面。
    page_of = {e['id']: e['page'] for e in ev}
    covered = {page_of.get(i) for i in ids}
    for p in sorted(set(pages) - covered):
        extra = next((e['id'] for e in ev if e['page'] == p), None)
        if extra:
            ids.append(extra)
    return list(dict.fromkeys(ids))


def _retry_inputs(role, prev_wo, ev, mp, plan, pages):
    # 仅沿用上一轮证据 ID；前序工作单 ID 由 include_ids 统一重建，避免把已替代旧单当作证据。
    ev_ids = {e['id'] for e in ev}
    prev = [i for i in _loads(prev_wo['inputs'], []) if i in ev_ids]
    # 先换证据：优先加入同页域内尚未纳入的页级/其他证据。
    extra = [e['id'] for e in ev if e['page'] in pages and e['id'] not in prev]
    if extra:
        return list(dict.fromkeys(prev + extra)), 'expanded-evidence'
    # 再换方法时保持原证据集合（method 必变）。
    return list(prev), 'alternate-method'


RETRY_METHODS = {
    'B': ['b-colorway-expanded-evidence-row-recheck', 'b-colorway-alternate-method-crosscheck'],
    'C': ['c-artwork-expanded-evidence-recheck', 'c-artwork-alternate-method-independent-size'],
    'D': ['d-bom-expanded-evidence-row-recheck', 'd-bom-alternate-method-bom-vs-field'],
    'A': ['a-page-index-expanded-recheck', 'a-page-index-alternate-method'],
}


def _create_wo(con, run, hdr, owner, attempt, inputs, context, method, scope, supersedes=None, round_no=0):
    dispatch = make_dispatch(hdr, owner, attempt, 1, 1, scope, inputs, context, method, supersedes)
    validate_schema('dispatch', dispatch)
    data_dir = _data_dir_for(con, run)
    root = _run_root(con, run, data_dir)
    ddir = root / 'dispatches'; ddir.mkdir(parents=True, exist_ok=True)
    (ddir / f"{dispatch['id']}.json").write_text(json.dumps(dispatch, ensure_ascii=False, indent=2), encoding='utf8')
    add_artifact(con, run['id'], run['task_id'], 'dispatch', ddir / f"{dispatch['id']}.json", root)
    con.execute('insert into work_orders(id,run_id,task_id,revision,owner,attempt,part,total,scope,inputs,context,method,supersedes,dispatch,status,round,created_at,updated_at,error) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (dispatch['id'], run['id'], run['task_id'], run['revision'], owner, attempt, 1, 1, scope,
                 _dumps(inputs), _dumps(context), method, supersedes, _dumps(dispatch), 'dispatched', round_no, now(), now(), None))
    emit(con, run['id'], run['task_id'], run['revision'], 'dispatch_created',
         dict(workOrderId=dispatch['id'], owner=owner, attempt=attempt, method=method,
              inputCount=len(inputs), supersedes=supersedes), owner=owner, work_order_id=dispatch['id'])
    return dispatch


_DATA_DIR_REGISTRY = {}


def _register_data_dir(db_path, data_dir):
    global _CURRENT_DATA_DIR
    d = Path(data_dir).resolve()
    _DATA_DIR_REGISTRY[str(Path(db_path).resolve())] = d
    _CURRENT_DATA_DIR = d


def _data_dir_for(con, run):
    if _CURRENT_DATA_DIR is None:
        raise RuntimeError('data_dir 未注册')
    return _CURRENT_DATA_DIR


def _build_context(inputs, ev_by_id, outputs_by_id):
    out = []
    for i in inputs:
        if i in ev_by_id:
            out.append(ev_by_id[i])
        elif i in outputs_by_id:
            out.append(outputs_by_id[i])
        else:
            raise ValueError('悬空输入 ' + i)
    return out


def _dispatch_for_role(con, run, role, attempt, inputs, method, scope, supersedes=None,
                       include_ids=None, round_no=1):
    hdr = _load_header(con, run)
    data_dir = _data_dir_for(con, run)
    ev, mp = _evidence_and_kinds(con, run, data_dir)
    ev_by_id = {e['id']: e for e in ev}
    outputs = {}
    active = {}
    for x in ROLE_ORDER:
        w = _latest_accepted(con, run['id'], x)
        if w:
            active[x] = w['id']
    # 所有已接收（含被替代/退回）的工作单输出均可作为前序上下文引用，避免多轮退回后历史 ID 失效。
    for row in con.execute("select w.id, r.raw from work_orders w join receipts r on r.work_order_id=w.id where w.run_id=? and w.status='accepted' order by w.rowid", (run['id'],)).fetchall():
        raw = _loads(row['raw'], {})
        outputs[row['id']] = [raw.get('output', {})]
    all_inputs = list(dict.fromkeys(list(inputs) + list(include_ids or [])))
    # 去重并核验所有 id 可用
    for i in all_inputs:
        if i not in ev_by_id and i not in outputs:
            raise ValueError('派工输入不存在: ' + i)
    ctx = [ev_by_id[i] if i in ev_by_id else outputs[i] for i in all_inputs]
    return _create_wo(con, run, hdr, role, attempt, all_inputs, ctx, method, scope, supersedes, round_no)


def _create_followups(con, run, data_dir, plan):
    """A 完成后按 plan 生成 B/C/D 初始分派。"""
    ev, mp = _evidence_and_kinds(con, run, data_dir)
    a = _latest_accepted(con, run['id'], 'A')
    for role, method, scope in [
        ('B', 'b-colorway-standard', '按 A 计划页域核对全部配色组与逐行部位/色号'),
        ('C', 'c-artwork-standard', '按 A 计划页域核对图案位置/工艺/原始尺寸与颜色'),
        ('D', 'd-bom-standard', '按 A 计划页域核对结构、帽檐与 BOM 物料'),
    ]:
        pages = plan[role]
        inputs = _role_initial_inputs(role, ev, mp, plan, pages)
        _dispatch_for_role(con, run, role, 1, inputs, method, f"{scope}（页域 {pages}）",
                           include_ids=[a['id']] if a else None, round_no=1)


def _create_q(con, run, supersedes=None, round_no=1):
    data_dir = _data_dir_for(con, run)
    ev, mp = _evidence_and_kinds(con, run, data_dir)
    inputs = [e['id'] for e in ev]
    include = []
    for role in ['A', 'B', 'C', 'D']:
        w = _latest_accepted(con, run['id'], role)
        if not w:
            return None
        include.append(w['id'])
    if supersedes:
        include.append(supersedes)
    method = 'q-cross-review-standard' if not supersedes else 'q-cross-review-rerun'
    return _dispatch_for_role(con, run, 'Q', (round_no + 1) if supersedes else 1, inputs, method,
                              '全页证据与 A/B/C/D 前序结果交叉质检；仅输出差异/退回目标', supersedes,
                              include_ids=include, round_no=round_no)


def _create_retry(con, run, target, q_wo_id, round_no):
    data_dir = _data_dir_for(con, run)
    ev, mp = _evidence_and_kinds(con, run, data_dir)
    plan = _active_plan(con, run)
    pages = plan.get(target, plan.get('B', [])) if target in ('B', 'C', 'D') else [e['page'] for e in ev]
    prev_wo = _latest_work_order(con, run['id'], target)
    if not prev_wo:
        raise RuntimeError('缺少可替代工作单')
    inputs, mode = _retry_inputs(target, prev_wo, ev, mp, plan, pages)
    methods = RETRY_METHODS.get(target, ['retry-method'])
    method = methods[min(round_no - 1, len(methods) - 1)] + f'-r{round_no}'
    include = []
    a = _latest_accepted(con, run['id'], 'A')
    if a:
        include.append(a['id'])
    include.append(prev_wo['id'])
    include.append(q_wo_id)
    scope = f"Q 定向退回补查（{mode}，第{round_no}轮，替代 {prev_wo['id']}，页域 {pages}）"
    return _dispatch_for_role(con, run, target, int(prev_wo['attempt']) + 1, inputs, method, scope,
                              prev_wo['id'], include_ids=include, round_no=round_no)


# ---------------------------------------------------------------------------
# 回执处理与推进


def _record_agent(con, run, wo, status, adapter, started, error=None, meta=None):
    seconds = round(time.monotonic() - started, 4) if started else None
    con.execute('insert into agent_runs(run_id,work_order_id,owner,attempt,mode,status,adapter,started_at,ended_at,seconds,error,meta) values(?,?,?,?,?,?,?,?,?,?,?,?)',
                (run['id'], wo.get('id') if wo else None, (wo or {}).get('owner', '?'), (wo or {}).get('attempt'),
                 run['mode'], status, adapter, now(), now(), seconds, error, _dumps(meta or {})))


def _save_receipt_and_accept(con, run, wo, dispatch, receipt, verify_res):
    root = _run_root(con, run, _data_dir_for(con, run))
    rdir = root / 'receipts'; rdir.mkdir(parents=True, exist_ok=True)
    rpath = rdir / f"{wo['id']}.json"
    rpath.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf8')
    add_artifact(con, run['id'], run['task_id'], 'receipt', rpath, root)
    output = receipt.get('output') or {}
    target = output.get('target') if isinstance(output, dict) else None
    con.execute('insert into receipts(run_id,task_id,revision,work_order_id,receipt_id,owner,attempt,part,status,final_decision,target,raw,verify_exit,verify_stdout,verify_stderr,received_at) values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (run['id'], run['task_id'], run['revision'], wo['id'], receipt['id'], receipt['owner'],
                 receipt['attempt'], receipt['part'], receipt['status'], receipt['finalDecision'],
                 target if receipt['status'] == 'return' else None, _dumps(receipt), verify_res['exit'],
                 verify_res.get('stdout') or '', verify_res.get('stderr') or '', now()))
    con.execute('update work_orders set status=?,updated_at=? where id=?', ('accepted', now(), wo['id']))
    emit(con, run['id'], run['task_id'], run['revision'], 'receipt_accepted',
         dict(workOrderId=wo['id'], owner=receipt['owner'], attempt=receipt['attempt'],
              status=receipt['status'], finalDecision=receipt['finalDecision'],
              verifyExit=verify_res['exit'], verifyStdout=(verify_res.get('stdout') or '').strip()[:200],
              issues=receipt.get('issues') or [], target=target if receipt['status'] == 'return' else None),
         severity='warning' if receipt['status'] == 'return' else 'info', owner=receipt['owner'], work_order_id=wo['id'])
    return target


def _reject(con, run, wo, reason, detail, raw=None, severity='error', event_type='receipt_rejected'):
    con.execute('insert into rejected_receipts(task_id,run_id,reason,detail,raw,received_at) values(?,?,?,?,?,?)',
                (run['task_id'], run['id'], reason, _dumps(detail if not isinstance(detail, str) else {'message': detail}),
                 _dumps(raw) if raw is not None else None, now()))
    emit(con, run['id'], run['task_id'], run['revision'], event_type, detail, severity=severity,
         owner=(wo or {}).get('owner'), work_order_id=(wo or {}).get('id'))
    if wo:
        con.execute('update work_orders set status=?,error=?,updated_at=? where id=?',
                    ('duplicate' if reason == 'duplicate_receipt' else ('late' if reason == 'late_revision' else 'rejected'),
                     _dumps(detail)[:500], now(), wo['id']))
    con.execute('update runs set status=?,error=?,updated_at=? where id=?',
                ('blocked', reason + ': ' + str(detail.get('message') if isinstance(detail, dict) else detail)[:300], now(), run['id']))


def _handle_valid_receipt(con, run, wo, dispatch, receipt, verify_res, started):
    target = _save_receipt_and_accept(con, run, wo, dispatch, receipt, verify_res)
    _record_agent(con, run, wo, 'succeeded', run['mode'], started,
                  meta=dict(verifyExit=verify_res['exit'], synthetic=(run['mode'] == 'mock'),
                           credits=None, tokens=None))
    owner = receipt['owner']
    if owner == 'A' and receipt['status'] == 'done':
        plan = (receipt.get('output') or {}).get('plan') or {}
        if not con.execute("select 1 from work_orders where run_id=? and owner in ('B','C','D') limit 1", (run['id'],)).fetchone():
            _create_followups(con, run, _data_dir_for(con, run), plan)
        return
    if owner == 'Q' and receipt['status'] == 'return':
        target = target or (receipt.get('output') or {}).get('target')
        if target not in ('B', 'C', 'D'):
            _reject(con, run, wo, 'invalid_target', dict(message='Q 退回目标非法', target=target), receipt)
            return
        count = con.execute("select count(*) c from receipts where run_id=? and owner='Q' and status='return' and target=?", (run['id'], target)).fetchone()['c']
        emit(con, run['id'], run['task_id'], run['revision'], 'q_return',
             dict(target=target, round=count, discrepancies=(receipt.get('output') or {}).get('discrepancies', []),
                  message=f'Q 定向退回 {target}（第 {count} 轮）'), severity='warning', owner='Q', work_order_id=wo['id'])
        if count > 2:
            con.execute('update runs set status=?,error=?,updated_at=? where id=?',
                        ('blocked', 'attempts_exhausted: 同一岗位退回超过两轮', now(), run['id']))
            emit(con, run['id'], run['task_id'], run['revision'], 'run_blocked',
                 dict(reason='attempts_exhausted', target=target, rounds=count), severity='error')
            return
        rd = _create_retry(con, run, target, wo['id'], count)
        emit(con, run['id'], run['task_id'], run['revision'], 'retry_dispatched',
             dict(target=target, workOrderId=rd['id'], supersedes=rd['supersedes'], attempt=rd['attempt'], method=rd['method']),
             severity='warning', owner=target, work_order_id=rd['id'])
        return
    if owner == 'Q' and receipt['status'] == 'done':
        # 汇总归档并跑联合协议 verify.py（硬闸门）
        hdr, ev, wos, recs = _workflow_parts_for(con, run)
        wf = build_workflow(hdr, ev, wos, recs)
        wv = verify_workflow(wf)
        save_wf = dict(wf)
        save_wf['_localVerify'] = dict(exit=wv['exit'], stdout=wv.get('stdout', ''), stderr=wv.get('stderr', ''))
        _save_artifact(con, run, _data_dir_for(con, run), 'workflow', 'workflow.json', wf)
        _save_artifact(con, run, _data_dir_for(con, run), 'workflow-verify', 'verify-workflow.json',
                       dict(exit=wv['exit'], stdout=wv.get('stdout', ''), stderr=wv.get('stderr', '')))
        if not wv['ok']:
            con.execute('update runs set status=?,error=?,updated_at=? where id=?',
                        ('blocked', 'workflow_verify_failed: ' + (wv.get('stderr') or '')[:200], now(), run['id']))
            emit(con, run['id'], run['task_id'], run['revision'], 'workflow_verify_failed',
                 dict(exit=wv['exit'], stderr=wv.get('stderr', '')[:400]), severity='error')
            return
        emit(con, run['id'], run['task_id'], run['revision'], 'workflow_verified',
             dict(exit=wv['exit'], stdout=wv.get('stdout', '').strip()), severity='info')
        emit(con, run['id'], run['task_id'], run['revision'], 'q_approved',
             dict(message='Q 岗复核完成，无差异；等待人工确认/锁定'), owner='Q', work_order_id=wo['id'])
        _finalize_to_job(con, run)
        return
    # 非 Q 或 Q done 已处理；检查是否可派 Q
    _maybe_create_q(con, run)


def _workflow_parts_for(con, run):
    data_dir = _data_dir_for(con, run)
    hdr = _load_header(con, run)
    root = _run_root(con, run, data_dir)
    ev = json.loads((root / 'evidence.json').read_text(encoding='utf8'))
    return hdr, ev, _run_work_orders(con, run['id']), _run_receipts(con, run['id'])


def _maybe_create_q(con, run):
    accepted = {}
    for role in ['A', 'B', 'C', 'D']:
        w = _latest_work_order(con, run['id'], role)
        if not w or w['status'] != 'accepted':
            return None
        rec = _latest_receipt_for_wo(con, w['id'])
        if not rec or rec['status'] == 'return':
            return None
        accepted[role] = w
    q = _latest_work_order(con, run['id'], 'Q')
    need = False
    supersedes = None
    round_no = 1
    if not q:
        need = True
    else:
        qrec = _latest_receipt_for_wo(con, q['id'])
        if q['status'] == 'accepted' and qrec and qrec['status'] == 'return':
            need = True
            supersedes = q['id']
            round_no = int(q.get('round') or 1) + 1
        elif q['status'] not in ('dispatched', 'running', 'waiting_human', 'accepted'):
            need = True
    if not need:
        return None
    # 若已有排队中的 Q 分派则不重复创建
    pending = con.execute("select count(*) c from work_orders where run_id=? and owner='Q' and status in ('dispatched','running','waiting_human')", (run['id'],)).fetchone()['c']
    if pending:
        return None
    if supersedes is None and q and q['status'] == 'accepted' and (rec := _latest_receipt_for_wo(con, q['id'])) and rec['status'] == 'done':
        return None
    w = _create_q(con, run, supersedes=supersedes, round_no=round_no)
    return w


def _finalize_to_job(con, run):
    """把通过 Q 的结果映射进本地复核台；人工值优先，不自动确认/锁定。"""
    job = _job_row(con, run['task_id'])
    if not job:
        con.execute('update runs set status=?,error=?,updated_at=? where id=?', ('blocked', 'task_missing', now(), run['id']))
        emit(con, run['id'], run['task_id'], run['revision'], 'run_blocked', dict(reason='task_missing'), severity='error')
        return
    if job['status'] != '待复核':
        con.execute('update runs set status=?,error=?,updated_at=? where id=?', ('blocked', 'task_state_changed: 当前任务已不在待复核状态', now(), run['id']))
        emit(con, run['id'], run['task_id'], run['revision'], 'run_blocked', dict(reason='task_state_changed', jobStatus=job['status']), severity='error')
        return
    data_dir = _data_dir_for(con, run)
    root = _run_root(con, run, data_dir)
    mapping = json.loads((root / 'evidence-map.json').read_text(encoding='utf8'))
    hdr, ev, wos, recs = _workflow_parts_for(con, run)
    # 取每岗最新有效回执输出
    outputs = {}
    for role in ROLE_ORDER:
        w = _latest_accepted(con, run['id'], role)
        if w:
            rec = _latest_receipt_for_wo(con, w['id'])
            outputs[role] = _loads(rec['raw'], {}).get('output', {})
    if not all(k in outputs for k in ('A', 'B', 'C', 'D', 'Q')):
        con.execute('update runs set status=?,error=?,updated_at=? where id=?', ('blocked', 'missing_role_output', now(), run['id']))
        return
    meta = _loads(job['meta'], {})
    old_draft = meta.get('draft') or {}
    old_edit = _loads(job['edit'], {})
    import copy as _copy
    new_draft = json.loads(json.dumps(old_draft, ensure_ascii=False))
    fields = new_draft.setdefault('fields', {})

    def setfield(key, value, score=0.99):
        f = fields.setdefault(key, dict(value='', refs=[], state='尚未检测', score=0))
        f['value'] = value
        f['score'] = max(float(f.get('score') or 0), score)
        f['state'] = '待确认' if value in ('', '待确认', None) else '已识别'

    a = outputs['A']; b = outputs['B']; c = outputs['C']; d = outputs['D']
    # 合成 mock 在证据缺失时会给出占位项（尺寸/配色待确认）：占位结果只用于回执校验与监控展示，
    # 不写入复核台草稿，避免用占位值覆盖原稿解析值或凭空生成图案/配色行。
    c_logos = c.get('logos') or []
    placeholder_logos = bool(c_logos) and any('合成 mock 占位' in str(l.get('notes') or '') for l in c_logos)
    b_groups = b.get('groups') or []
    placeholder_colors = (not b_groups) or all(str(g.get('name') or '') in ('', '待确认') for g in b_groups)
    setfield('itemNumber', a.get('itemNumber', '待确认'))
    setfield('styleName', a.get('styleName', '待确认'))
    cons = d.get('construction') or {}
    for k in ('silhouette', 'closure', 'sweatband'):
        if k in cons:
            setfield(k, cons.get(k))
    if isinstance(d.get('brim'), dict) and 'type' in d['brim']:
        setfield('brim', d['brim'].get('type'))
    mats = d.get('materials') or []
    if mats:
        setfield('material', mats[0].get('name', '待确认'))
    if isinstance(d.get('stitching'), list) and d['stitching']:
        note = d['stitching'][0].get('note') if isinstance(d['stitching'][0], dict) else str(d['stitching'][0])
        if note:
            setfield('stitching', note)
    if isinstance(d.get('packaging'), dict) and d['packaging'].get('method'):
        setfield('packaging', d['packaging'].get('method'))
    if isinstance(d.get('quality'), dict) and d['quality'].get('standard'):
        setfield('quality', d['quality'].get('standard'))
    if c_logos and not placeholder_logos:
        setfield('decoration', '、'.join(dict.fromkeys(str(l.get('process')) for l in c_logos if l.get('process'))))

    def local_ids(eids):
        out = []
        for eid in eids or []:
            out += mapping.get(eid, {}).get('localRefs', [])
        return list(dict.fromkeys(out))

    # 配色：从 B 输出重建本地 draft.colors；保留原 swatch 以便界面继续可点选。
    old_colors = old_draft.get('colors') or []
    colors = []
    for gi, g in enumerate(b_groups):
        rows = []
        for ri, r in enumerate(g.get('rows') or []):
            rows.append(dict(part=r.get('part'), value=f"{r.get('colorName')} {r.get('colorCode')}",
                             colorCode=r.get('colorCode'), refs=local_ids(r.get('refs'))))
        entry = dict(name=g.get('name'), ref=rows[0]['refs'][0] if rows and rows[0]['refs'] else '',
                     rows=rows)
        if gi < len(old_colors) and old_colors[gi].get('swatch'):
            entry['swatch'] = old_colors[gi]['swatch']
        colors.append(entry)
    if placeholder_colors:
        colors = json.loads(json.dumps(old_colors, ensure_ascii=False))
    new_draft['colors'] = colors
    if placeholder_logos:
        logos = json.loads(json.dumps(old_draft.get('logos') or [], ensure_ascii=False))
    else:
        logos = []
        for l in c_logos:
            logos.append(dict(position=l.get('position'), process=l.get('process'), logoId=l.get('logoId'),
                              width=l.get('rawWidth'), height=l.get('rawHeight'),
                              rawWidth=l.get('rawWidth'), rawHeight=l.get('rawHeight'),
                              colors='、'.join(l.get('colors') or []), refs=local_ids(l.get('refs'))))
    new_draft['logos'] = logos
    new_draft['notes'] = old_draft.get('notes') or []
    meta['draft'] = new_draft
    alerts = list(meta.get('alerts') or [])
    from contract import initial
    new_edit = initial(new_draft)
    if colors:
        new_edit['choice'] = 0
        new_edit['colorway'] = colors[0]['name']
    new_edit['business'] = dict(old_edit.get('business') or new_edit['business'])
    new_edit['images'] = dict(old_edit.get('images') or {})
    # 人工值优先：若复核台已有修改，保留人工值并提示冲突，不静默覆盖。
    conflict = []
    old_initial = initial(old_draft) if old_draft else new_edit
    if old_edit:
        for k, val in (old_edit.get('values') or {}).items():
            if k in old_initial.get('values', {}) and val != old_initial['values'].get(k):
                if new_edit['values'].get(k) != val:
                    conflict.append(f'字段 {k} 保留人工修改，协作建议值为 {new_edit["values"].get(k)}')
                new_edit['values'][k] = val
        for key, label in [('colors', '配色'), ('logos', '图案')]:
            if old_edit.get(key) != old_initial.get(key):
                new_edit[key] = old_edit[key]
                conflict.append(f'{label} 保留原有修改，未按协作结果覆盖，请人工复核')
    if conflict:
        alerts.append('五岗协作结果与人工修改并存：' + '；'.join(conflict))
    meta['alerts'] = list(dict.fromkeys(alerts))
    meta['integration'] = dict(runId=run['id'], revision=run['revision'], mode=run['mode'],
                               status='human_review', appliedAt=now())
    # 平台输出快照（供 hydrate 后 contract.export 与 workflow 下游校验精确对齐）
    platform = dict(values={k: new_edit['values'].get(k) for k in
                           ['itemNumber', 'styleName', 'silhouette', 'closure', 'sweatband', 'brim', 'material', 'decoration']},
                    materialValue=new_edit['values'].get('material'),
                    materials=mats, construction=cons, brim=d.get('brim') or {},
                    logos=c.get('logos') or [], groups=b.get('groups') or [],
                    evidence=hdr, conflict=conflict)
    _save_artifact(con, run, data_dir, 'platform', 'platform.json', platform)
    cur_rev = job['rev']
    con.execute("update jobs set rev=rev+1,meta=?,edit=?,status='待复核' where id=? and rev=?", (_dumps(meta), _dumps(new_edit), run['task_id'], cur_rev))
    if con.total_changes == 0:
        con.execute('update runs set status=?,error=?,updated_at=? where id=?', ('blocked', 'apply_conflict', now(), run['id']))
        emit(con, run['id'], run['task_id'], run['revision'], 'apply_conflict', dict(message='任务并发修改，未写入复核台'), severity='error')
        return
    con.execute('update runs set status=?,applied=1,error=?,updated_at=? where id=?', ('human_review', None, now(), run['id']))
    emit(con, run['id'], run['task_id'], run['revision'], 'job_updated',
         dict(revision=run['revision'], fieldConflicts=conflict, message='结果已映射到复核台，待人工确认/选配色/补商务/锁定'),
         severity='warning' if conflict else 'info')
    emit(con, run['id'], run['task_id'], run['revision'], 'run_human_review',
         dict(message='五岗协作完成并通过本地预检；未写订单库、未锁定、未审批。'), owner='Q')
    # 现有 UI 任务事件时间线也记一条（同事务）
    con.execute('insert into events(id,at,status,detail) values(?,?,?,?)',
                (run['task_id'], now(), '五岗协作完成', _dumps(dict(runId=run['id'], mode=run['mode'], conflicts=len(conflict), synthetic=(run['mode'] == 'mock')))))


def _execute_live(dispatch):
    cfg = config.live_config()
    if not cfg['enabled']:
        raise RuntimeError('live_unavailable：LangHub 在线适配未配置/未完成实测（需 NOVA_LANGHUB_LIVE_URL、NOVA_LANGHUB_LIVE_TOKEN 且 NOVA_LANGHUB_LIVE_VERIFIED=1）；请使用 mock 或 manual。')
    import requests
    headers = {'Authorization': 'Bearer ' + cfg['token'], 'Content-Type': 'application/json'}
    res = requests.post(cfg['url'].rstrip('/') + '/dispatch', json=dispatch, headers=headers, timeout=cfg['timeout'])
    if res.status_code >= 300:
        raise RuntimeError(f'live_http_{res.status_code}: {res.text[:200]}')
    return res.json()


def _advance_locked(run_id, db_path, data_dir):
    db_path = Path(db_path); data_dir = Path(data_dir)
    _register_data_dir(db_path, data_dir)
    while True:
        with closing(connect(db_path)) as con:
            con.execute('begin immediate')
            run = get_run(con, run_id)
            if not run:
                con.rollback(); return None
            if run['status'] in ('blocked', 'failed', 'partial', 'cancelled', 'human_review'):
                con.commit(); return get_run(con, run_id)
            wo_row = con.execute("select * from work_orders where run_id=? and status in ('dispatched','running') order by rowid limit 1", (run_id,)).fetchone()
            if not wo_row:
                # 若没有任何待执行单，检查是否等待人工或可创建 Q
                _maybe_create_q(con, run)
                wo_row = con.execute("select * from work_orders where run_id=? and status in ('dispatched','running') order by rowid limit 1", (run_id,)).fetchone()
                if not wo_row:
                    waiting = con.execute("select count(*) c from work_orders where run_id=? and status='waiting_human'", (run_id,)).fetchone()['c']
                    if waiting:
                        con.execute('update runs set status=?,updated_at=? where id=?', ('waiting_human', now(), run_id))
                    con.commit(); return get_run(con, run_id)
            wo = _wo_dict(wo_row)
            run = get_run(con, run_id)
            con.commit()
        if run['mode'] == config.MODE_MANUAL:
            with closing(connect(db_path)) as con:
                con.execute('begin immediate')
                con.execute("update work_orders set status='waiting_human',updated_at=? where id=?", (now(), wo['id']))
                con.execute('update runs set status=?,updated_at=? where id=?', ('waiting_human', now(), run_id))
                emit(con, run_id, run['task_id'], run['revision'], 'run_waiting_human',
                     dict(workOrderId=wo['id'], owner=wo['owner'], attempt=wo['attempt'],
                          message='人工交接：请人工/真实员工按派工单返回回执'), owner=wo['owner'], work_order_id=wo['id'])
                con.commit()
            with closing(connect(db_path)) as c_ret:
                return get_run(c_ret, run_id)
        if run['mode'] == config.MODE_LIVE:
            started = time.monotonic()
            try:
                result = _execute_live(wo['dispatch'])
                receipt = result
                if not isinstance(receipt, dict):
                    raise ValueError('live 响应非回执对象')
            except Exception as exc:
                with closing(connect(db_path)) as con:
                    con.execute('begin immediate')
                    con.execute("update work_orders set status='failed',error=?,updated_at=? where id=?", (str(exc)[:400], now(), wo['id']))
                    _record_agent(con, run, wo, 'failed', 'live', started, error=str(exc)[:400],
                                  meta=dict(credits=None, tokens=None, verified=False))
                    con.execute('update runs set status=?,error=?,updated_at=? where id=?', ('blocked', str(exc)[:400], now(), run_id))
                    emit(con, run_id, run['task_id'], run['revision'], 'live_unavailable',
                         dict(workOrderId=wo['id'], error=str(exc)[:400],
                              message='live 未配置或调用失败；已停止，不重复消耗/重试'), severity='error',
                         owner=wo['owner'], work_order_id=wo['id'])
                    con.commit()
                with closing(connect(db_path)) as c_ret:
                    return get_run(c_ret, run_id)
            return _process_receipt(run_id, db_path, data_dir, wo, receipt, started)
        # mock
        started = time.monotonic()
        try:
            agent = AGENTS.get(wo['owner'])
            if not agent:
                raise ValueError('未知岗位 ' + wo['owner'])
            dispatch = _loads(wo['dispatch'], {})
            result = agent(dispatch, _loads(run.get('options'), {}))
            receipt = make_receipt(dispatch, result)
            validate_schema('receipt', receipt)
        except Exception as exc:
            with closing(connect(db_path)) as con:
                con.execute('begin immediate')
                con.execute("update work_orders set status='failed',error=?,updated_at=? where id=?", (str(exc)[:400], now(), wo['id']))
                _record_agent(con, run, wo, 'failed', 'mock', started, error=str(exc)[:400], meta=dict(synthetic=True))
                con.execute('update runs set status=?,error=?,updated_at=? where id=?', ('blocked', 'mock_agent_failed: ' + str(exc)[:300], now(), run_id))
                emit(con, run_id, run['task_id'], run['revision'], 'run_blocked',
                     dict(reason='mock_agent_failed', owner=wo['owner'], error=str(exc)[:300]), severity='error',
                     owner=wo['owner'], work_order_id=wo['id'])
                con.commit()
            with closing(connect(db_path)) as c_ret:
                return get_run(c_ret, run_id)
        _process_receipt(run_id, db_path, data_dir, wo, receipt, started, verify_input_dispatch=_loads(wo['dispatch'], {}))


def _process_receipt(run_id, db_path, data_dir, wo, receipt, started, verify_input_dispatch=None):
    db_path = Path(db_path); data_dir = Path(data_dir)
    _register_data_dir(db_path, data_dir)
    return _process_receipt_locked(run_id, db_path, data_dir, wo, receipt, started, verify_input_dispatch)


def _process_receipt_locked(run_id, db_path, data_dir, wo, receipt, started, verify_input_dispatch=None):
    # 获取运行锁：外层调用者可能已持有；统一由 advance_run 调用此函数。
    with closing(connect(db_path)) as con:
        con.execute('begin immediate')
        run = get_run(con, run_id)
        if not run:
            con.rollback(); return None
        if run['status'] in ('blocked', 'failed', 'cancelled', 'human_review'):
            con.commit(); return run
        wo_cur = _wo_dict(con.execute('select * from work_orders where id=?', (wo['id'],)).fetchone())
        if not wo_cur or wo_cur['status'] not in ('dispatched', 'running'):
            con.rollback(); return run
        con.execute("update work_orders set status='running',updated_at=? where id=?", (now(), wo['id']))
        con.execute('update runs set status=?,updated_at=? where id=?', ('running', now(), run_id))
        con.commit()
    dispatch = _loads(wo['dispatch'], {})
    # 校验 --pair
    root = _run_root(None, run, data_dir)
    vr = verify_pair(dispatch, receipt, wo['owner'], root / 'verify')
    vdir = root / 'verify'; vdir.mkdir(parents=True, exist_ok=True)
    (vdir / f"{wo['id']}-stdout.txt").write_text((vr.get('stdout') or ''), encoding='utf8')
    (vdir / f"{wo['id']}-stderr.txt").write_text((vr.get('stderr') or ''), encoding='utf8')
    (vdir / f"{wo['id']}-exit.txt").write_text(str(vr['exit']), encoding='utf8')
    with closing(connect(db_path)) as con:
        con.execute('begin immediate')
        run = get_run(con, run_id)
        if not vr['ok']:
            con.execute("update work_orders set status='verify_failed',error=?,updated_at=? where id=?",
                        ((vr.get('stderr') or '')[:500], now(), wo['id']))
            _record_agent(con, run, wo, 'failed', run['mode'], started, error=(vr.get('stderr') or '')[:400],
                          meta=dict(verifyExit=vr['exit'], verified=False, synthetic=(run['mode'] == 'mock')))
            con.execute('insert into rejected_receipts(task_id,run_id,reason,detail,raw,received_at) values(?,?,?,?,?,?)',
                        (run['task_id'], run['id'], 'verify_failed', _dumps(dict(exit=vr['exit'], stderr=vr.get('stderr', '')[:400])),
                         _dumps(receipt), now()))
            con.execute('update runs set status=?,error=?,updated_at=? where id=?',
                        ('blocked', 'verify_failed: ' + (vr.get('stderr') or '')[:250], now(), run_id))
            emit(con, run_id, run['task_id'], run['revision'], 'receipt_rejected',
                 dict(workOrderId=wo['id'], owner=wo['owner'], attempt=wo['attempt'], reason='verify_failed',
                      verifyExit=vr['exit'], stderr=(vr.get('stderr') or '')[:400]),
                 severity='error', owner=wo['owner'], work_order_id=wo['id'])
            emit(con, run_id, run['task_id'], run['revision'], 'run_blocked',
                 dict(reason='verify_failed', workOrderId=wo['id'], stderr=(vr.get('stderr') or '')[:400]),
                 severity='error', owner=wo['owner'], work_order_id=wo['id'])
            con.commit()
            return get_run(con, run_id)
        _handle_valid_receipt(con, run, wo, dispatch, receipt, vr, started)
        con.commit()
    if run['mode'] == config.MODE_MOCK or receive_continues(run_id, db_path):
        _advance_locked(run_id, db_path, data_dir)
    with closing(connect(db_path)) as con:
        return get_run(con, run_id)


def receive_continues(run_id, db_path):
    with closing(connect(db_path)) as con:
        run = get_run(con, run_id)
        return bool(run and run['status'] not in ('blocked', 'failed', 'cancelled', 'human_review') and run['mode'] == config.MODE_MANUAL)


def advance_run(run_id, db_path, data_dir):
    """推进一次运行（mock 同步循环 / manual 停在等待回执）。"""
    db_path = Path(db_path); data_dir = Path(data_dir)
    _register_data_dir(db_path, data_dir)
    with _lock(run_id):
        return _advance_locked(run_id, db_path, data_dir)


def advance_task(task_id, db_path, data_dir):
    with closing(connect(db_path)) as con:
        run = latest_run(con, task_id)
    if not run:
        return None
    return advance_run(run['id'], db_path, data_dir)


def start_and_run(task_id, db_path, data_dir, mode=None, options=None, force_new=False):
    run = start_run(task_id, db_path, data_dir, mode=mode, options=options, force_new=force_new)
    if not run:
        return None
    if run['status'] in TERMINAL:
        return run
    return advance_run(run['id'], db_path, data_dir)


# ---------------------------------------------------------------------------
# 人工/迟到/重复回执接入


def ingest_receipt(task_id, work_order_id, receipt, db_path, data_dir, receipt_raw=None):
    """接入人工/外部回执。校验 revision、重复、旧版与 --pair；返回 dict。"""
    db_path = Path(db_path); data_dir = Path(data_dir)
    _register_data_dir(db_path, data_dir)
    with closing(connect(db_path)) as con:
        latest = latest_run(con, task_id)
        wo = _wo_dict(con.execute('select * from work_orders where id=?', (work_order_id,)).fetchone())
        if not latest:
            return dict(ok=False, code='no_run', message='任务尚未启动协作')
        if not wo or wo['task_id'] != task_id:
            return dict(ok=False, code='unknown_work_order', message='派工单不存在')
        run = get_run(con, wo['run_id'])
        # 迟到旧版：工作单属于旧 revision 或当前任务最新 revision 更大
        if run['revision'] < latest['revision'] or wo['revision'] < latest['revision']:
            con.execute('begin immediate')
            con.execute('insert into rejected_receipts(task_id,run_id,reason,detail,raw,received_at) values(?,?,?,?,?,?)',
                        (task_id, latest['id'], 'late_revision',
                         _dumps(dict(oldRevision=run['revision'], currentRevision=latest['revision'], workOrderId=work_order_id)),
                         _dumps(receipt), now()))
            emit(con, latest['id'], task_id, latest['revision'], 'late_receipt_rejected',
                 dict(workOrderId=work_order_id, owner=wo['owner'], oldRevision=run['revision'],
                      currentRevision=latest['revision'], message='迟到旧版回执已拒绝，不改变当前版本'),
                 severity='warning', owner=wo['owner'], work_order_id=work_order_id)
            con.commit()
            return dict(ok=False, code='late_revision', message='迟到旧版回执已拒绝')
        with _lock(run['id']):
            with closing(connect(db_path)) as c2:
                c2.execute('begin immediate')
                wo_now = _wo_dict(c2.execute('select * from work_orders where id=?', (work_order_id,)).fetchone())
                if wo_now['status'] == 'accepted':
                    dup = c2.execute('select * from receipts where work_order_id=? order by id limit 1', (work_order_id,)).fetchone()
                    c2.execute('insert into rejected_receipts(task_id,run_id,reason,detail,raw,received_at) values(?,?,?,?,?,?)',
                               (task_id, run['id'], 'duplicate_receipt',
                                _dumps(dict(workOrderId=work_order_id, receiptId=(receipt or {}).get('id'))),
                                _dumps(receipt), now()))
                    emit(c2, run['id'], task_id, run['revision'], 'duplicate_receipt',
                         dict(workOrderId=work_order_id, owner=wo_now['owner'], message='重复回执只记一次，状态不变'),
                         severity='warning', owner=wo_now['owner'], work_order_id=work_order_id)
                    c2.commit()
                    return dict(ok=True, duplicate=True, code='duplicate_receipt', message='重复回执已去重')
                if wo_now['status'] not in ('waiting_human', 'dispatched', 'running'):
                    c2.rollback()
                    return dict(ok=False, code='work_order_closed', message='该派工单已关闭或失败，请走受控重试')
                c2.commit()
            if not isinstance(receipt, dict):
                return dict(ok=False, code='invalid_receipt', message='回执必须为 JSON 对象')
            # 校验 header 身份与当前版本，不接受重放文件自证。
            h = receipt.get('header') or {}
            if h.get('taskId') != task_id or h.get('revision') != run['revision']:
                with closing(connect(db_path)) as c3:
                    c3.execute('begin immediate')
                    c3.execute('insert into rejected_receipts(task_id,run_id,reason,detail,raw,received_at) values(?,?,?,?,?,?)',
                               (task_id, run['id'], 'late_revision',
                                _dumps(dict(message='回执 header 与当前任务/版本不一致', headerTaskId=h.get('taskId'), headerRevision=h.get('revision'), currentRevision=run['revision'])),
                                _dumps(receipt), now()))
                    emit(c3, run['id'], task_id, run['revision'], 'late_receipt_rejected',
                         dict(headerTaskId=h.get('taskId'), headerRevision=h.get('revision'), currentRevision=run['revision'],
                              message='header 不代表最新版本，已拒绝'), severity='warning', owner=wo_now['owner'], work_order_id=work_order_id)
                    c3.commit()
                return dict(ok=False, code='late_revision', message='回执版本与当前任务不符')
            try:
                validate_schema('receipt', receipt)
            except Exception as exc:
                return dict(ok=False, code='schema_invalid', message='回执 schema 不通过: ' + str(exc)[:200])
            # 校验配对并处理（直接调用 locked 处理路径）
            with closing(connect(db_path)) as c4:
                c4.execute("update work_orders set status='dispatched',updated_at=? where id=?", (now(), work_order_id))
                c4.commit()
            vr = verify_pair(_loads(wo_now['dispatch'], {}), receipt, wo_now['owner'], _run_root(con, run, data_dir) / 'verify')
            if not vr['ok']:
                with closing(connect(db_path)) as c5:
                    c5.execute('begin immediate')
                    c5.execute("update work_orders set status='verify_failed',error=?,updated_at=? where id=?",
                               ((vr.get('stderr') or '')[:500], now(), work_order_id))
                    c5.execute('insert into rejected_receipts(task_id,run_id,reason,detail,raw,received_at) values(?,?,?,?,?,?)',
                               (task_id, run['id'], 'verify_failed', _dumps(dict(exit=vr['exit'], stderr=vr.get('stderr', '')[:400])), _dumps(receipt), now()))
                    c5.execute('update runs set status=?,error=?,updated_at=? where id=?',
                               ('blocked', 'verify_failed: ' + (vr.get('stderr') or '')[:250], now(), run['id']))
                    emit(c5, run['id'], task_id, run['revision'], 'receipt_rejected',
                         dict(workOrderId=work_order_id, owner=wo_now['owner'], attempt=wo_now['attempt'], reason='verify_failed',
                              verifyExit=vr['exit'], stderr=(vr.get('stderr') or '')[:400]),
                         severity='error', owner=wo_now['owner'], work_order_id=work_order_id)
                    emit(c5, run['id'], task_id, run['revision'], 'run_blocked',
                         dict(reason='verify_failed', stderr=(vr.get('stderr') or '')[:400]), severity='error',
                         owner=wo_now['owner'], work_order_id=work_order_id)
                    c5.commit()
                return dict(ok=False, code='verify_failed', message='回执未通过 --pair 预检', verify=vr)
            with closing(connect(db_path)) as c6:
                c6.execute('begin immediate')
                run2 = get_run(c6, run['id'])
                # 保存人工/外部带回的原始回执文本（未重排），与规范化回执并存供审计。
                root_raw = _run_root(c6, run2, data_dir)
                rdir_raw = root_raw / 'receipts'
                rdir_raw.mkdir(parents=True, exist_ok=True)
                raw_path = rdir_raw / f"{work_order_id}.raw.json"
                raw_text = receipt_raw if isinstance(receipt_raw, str) and receipt_raw else _dumps(receipt)
                raw_path.write_text(raw_text, encoding='utf8')
                add_artifact(c6, run2['id'], task_id, 'receipt_raw', raw_path, root_raw)
                _handle_valid_receipt(c6, run2, wo_now, _loads(wo_now['dispatch'], {}), receipt, vr, None)
                c6.commit()
            if run['mode'] == config.MODE_MANUAL:
                _advance_locked(run['id'], db_path, data_dir)
            with closing(connect(db_path)) as c7:
                return dict(ok=True, code='accepted', run=get_run(c7, run['id'], ), message='回执已接收')


# ---------------------------------------------------------------------------
# 受控重试（独立操作：需要权限、二次确认、审计、受停止规则约束）


def controlled_retry(task_id, db_path, data_dir, confirm=False, role=None, actor='human', reason=''):
    """仅人工显式二次确认后允许：为 blocked/failed 的任务以新 revision 重新运行。
    不复用失败回执、不自动重试同一输入；mock/manual 按当前模式重走。"""
    db_path = Path(db_path); data_dir = Path(data_dir)
    if confirm is not True:
        return dict(ok=False, code='confirmation_required', message='需要二次确认 confirm=true')
    if role and role not in ROLE_ORDER:
        return dict(ok=False, code='invalid_role', message='岗位无效')
    with closing(connect(db_path)) as con:
        run = latest_run(con, task_id)
        if not run:
            return dict(ok=False, code='no_run', message='无运行记录')
        if run['status'] not in ('blocked', 'failed'):
            return dict(ok=False, code='not_retryable', message='仅 blocked/failed 可受控重试')
        # 消耗规则：同一任务最多 2 次受控重试；记录审计事件
        retries = con.execute("select count(*) c from monitor_events where task_id=? and type='controlled_retry'", (task_id,)).fetchone()['c']
        if retries >= 2:
            return dict(ok=False, code='quota_exhausted', message='受控重试已达上限（2 次），请人工处理')
        con.execute('begin immediate')
        emit(con, run['id'], task_id, run['revision'], 'controlled_retry',
             dict(actor=actor, role=role, reason=reason[:200], confirm=True, retryIndex=retries + 1,
                  message='受控重试：不复用失败回执，以新 revision 重新取证'),
             severity='warning', owner=role)
        con.commit()
        mode = run['mode']
        options = _loads(run.get('options'), {})
    # 重新走证据转换与派工（新 revision）；人工值保持由 _finalize_to_job 处理
    try:
        new_run = start_and_run(task_id, db_path, data_dir, mode=mode, options=options, force_new=True)
        return dict(ok=True, code='restarted', run=new_run)
    except Exception as exc:
        return dict(ok=False, code='restart_failed', message=str(exc)[:250])


__all__ = ['start_run', 'start_and_run', 'advance_run', 'advance_task', 'ingest_receipt',
           'controlled_retry', 'get_run_with_ctx']
