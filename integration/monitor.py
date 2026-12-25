"""监控只读总览、10 类确定性异常健康检查与脱敏事件服务。"""
from __future__ import annotations
import json
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .store import connect, latest_run, redact

HEALTH_DEFS = [
    ('missing_receipt_timeout', '缺回执 / 超时未回执', 'warning'),
    ('verify_failed', '--pair 校验失败', 'error'),
    ('refs_invalid', '引用不在证据集', 'error'),
    ('duplicate_receipt', '重复回执', 'warning'),
    ('late_revision', '迟到旧版回执', 'warning'),
    ('attempts_exhausted', '退回轮次耗尽', 'error'),
    ('partial_hold_unchecked', 'partial / HOLD / 未查即入稿', 'error'),
    ('placeholder_without_missing', '占位值未记 missing issue', 'warning'),
    ('status_decision_conflict', 'status 与 finalDecision 矛盾', 'error'),
    ('stalled_run', '运行停滞', 'warning'),
]


def parse_ts(value):
    try:
        return datetime.fromisoformat(str(value)).replace(tzinfo=timezone.utc) if str(value).endswith('+00:00') else datetime.fromisoformat(str(value))
    except Exception:
        return None


def mode_info(mode):
    return dict(mode=mode, label=config.MODE_LABELS.get(mode, mode),
                synthetic=(mode == config.MODE_MOCK), liveVerified=False)


def _run_root(con, run, data_dir):
    return Path(data_dir) / run['task_id'] / 'integration' / f"rev{run['revision']}" / run['id']


def _receipt_payload(row):
    raw = row.get('raw')
    try:
        raw_obj = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except Exception:
        raw_obj = {}
    out = raw_obj.get('output') if isinstance(raw_obj, dict) else {}
    return dict(id=row['receipt_id'], workOrderId=row['work_order_id'], owner=row['owner'],
                attempt=row['attempt'], part=row['part'], status=row['status'],
                finalDecision=row['final_decision'], target=row['target'],
                verifyExit=row['verify_exit'], verifyStderr=(row.get('verify_stderr') or '')[:400],
                issues=raw_obj.get('issues') if isinstance(raw_obj, dict) else [],
                nextActionForHuman=raw_obj.get('nextActionForHuman') if isinstance(raw_obj, dict) else '',
                output=redact(out) if isinstance(out, dict) else {})


def _load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf8')) if Path(path).is_file() else None
    except Exception:
        return None


def _health(con, task_id, run, work_orders, receipts, rejected, events, data_dir, now=None):
    now = now or datetime.now(timezone.utc)
    findings = {k: [] for k, _, _ in HEALTH_DEFS}

    # 1) 缺回执 / 超时：非人工交接的待执行单超过 10 分钟仍停在 dispatched/running。
    for w in work_orders:
        if w['status'] in ('dispatched', 'running'):
            ts = parse_ts(w.get('updated_at') or w.get('created_at'))
            age = (now - ts).total_seconds() if ts else 0
            if age > 600:
                findings['missing_receipt_timeout'].append(dict(workOrderId=w['id'], owner=w['owner'], ageSeconds=int(age)))

    # 2) verify 失败：工作单状态、rejected_receipts 或事件。
    for w in work_orders:
        if w['status'] == 'verify_failed':
            findings['verify_failed'].append(dict(workOrderId=w['id'], owner=w['owner'], error=(w.get('error') or '')[:300]))
    for r in rejected:
        if r['reason'] == 'verify_failed':
            findings['verify_failed'].append(dict(reason='verify_failed', detail=(r.get('detail') or '')[:300]))

    # 3) 引用不在证据集：读运行根目录 evidence.json，核对已接收回执 output refs。
    ev = _load_json(_run_root(con, run, data_dir) / 'evidence.json') if run else None
    if run and isinstance(ev, list):
        ev_ids = {e.get('id') for e in ev if isinstance(e, dict)}
        for r in receipts:
            if r['verify_exit'] != 0:
                continue
            raw = _load_json_obj(r.get('raw'))
            out = raw.get('output') if isinstance(raw, dict) else None
            refs = out.get('refs') if isinstance(out, dict) else None
            if isinstance(refs, list):
                bad = [x for x in refs if isinstance(x, str) and x not in ev_ids and not x.startswith('WO-')]
                if bad:
                    findings['refs_invalid'].append(dict(receiptId=r['receipt_id'], owner=r['owner'], refs=bad[:20]))

    # 4) 重复回执
    for r in rejected:
        if r['reason'] == 'duplicate_receipt':
            findings['duplicate_receipt'].append(dict(detail=(r.get('detail') or '')[:200]))
    for e in events:
        if e['type'] == 'duplicate_receipt':
            findings['duplicate_receipt'].append(dict(seq=e['seq'], owner=e.get('owner'), workOrderId=e.get('work_order_id')))

    # 5) 迟到旧版
    for r in rejected:
        if r['reason'] == 'late_revision':
            findings['late_revision'].append(dict(detail=(r.get('detail') or '')[:200]))
    for e in events:
        if e['type'] == 'late_receipt_rejected':
            findings['late_revision'].append(dict(seq=e['seq'], detail=(e.get('detail') or '')[:200]))

    # 6) 轮次耗尽
    if run and (run.get('error') or '').startswith('attempts_exhausted'):
        findings['attempts_exhausted'].append(dict(error=run['error']))
    for e in events:
        if e['type'] == 'run_blocked':
            try:
                d = json.loads(e.get('detail') or '{}')
            except Exception:
                d = {}
            if d.get('reason') == 'attempts_exhausted':
                findings['attempts_exhausted'].append(dict(seq=e['seq'], detail=d))

    # 7) partial / HOLD / 未查即入稿
    for w in work_orders:
        if w['status'] in ('partial', 'hold', 'hold_manual'):
            findings['partial_hold_unchecked'].append(dict(workOrderId=w['id'], owner=w['owner'], status=w['status']))
    for r in receipts:
        if (r.get('final_decision') or '').upper() in ('HOLD', 'PARTIAL'):
            findings['partial_hold_unchecked'].append(dict(receiptId=r['receipt_id'], owner=r['owner'], finalDecision=r.get('final_decision')))
        raw = _load_json_obj(r.get('raw'))
        out = raw.get('output') if isinstance(raw, dict) else None
        if isinstance(out, dict) and out.get('unchecked') is True:
            findings['partial_hold_unchecked'].append(dict(receiptId=r['receipt_id'], owner=r['owner'], unchecked=True))
        if isinstance(out, dict) and isinstance(out.get('checks'), list) and not out['checks']:
            findings['partial_hold_unchecked'].append(dict(receiptId=r['receipt_id'], owner=r['owner'], emptyChecks=True))

    # 8) 核心字段出现占位值但 issues 没有 missing 记录
    for r in receipts:
        raw = _load_json_obj(r.get('raw'))
        if not isinstance(raw, dict) or r['status'] == 'return':
            continue
        out = raw.get('output') or {}
        issues = [str(x) for x in (raw.get('issues') or [])]
        placeholders = []
        def walk(v, path=''):
            if isinstance(v, dict):
                for k, x in v.items():
                    walk(x, path + ('.' if path else '') + str(k))
            elif isinstance(v, list):
                for i, x in enumerate(v):
                    walk(x, path + f'.{i}')
            elif isinstance(v, str) and ('待确认' in v or v.strip().upper() in ('TBD', 'TBC', 'FPO', 'TODO')):
                placeholders.append(path)
        walk(out)
        if placeholders and not any(s.startswith('missing ') for s in issues):
            findings['placeholder_without_missing'].append(dict(receiptId=r['receipt_id'], owner=r['owner'], fields=placeholders[:12]))

    # 9) status 与 finalDecision 矛盾（含 receipt 与 work order 回执不一致）
    for r in receipts:
        st = r['status']; fd = (r.get('final_decision') or '').upper()
        if st == 'done' and fd != 'REVIEW':
            findings['status_decision_conflict'].append(dict(receiptId=r['receipt_id'], owner=r['owner'], status=st, finalDecision=fd))
        elif st == 'return' and fd != 'RETURN':
            findings['status_decision_conflict'].append(dict(receiptId=r['receipt_id'], owner=r['owner'], status=st, finalDecision=fd))
        elif st not in ('done', 'return'):
            findings['status_decision_conflict'].append(dict(receiptId=r['receipt_id'], owner=r['owner'], status=st, finalDecision=fd))

    # 10) 停滞：非人工等待的运行长时间没有新事件。
    if run and run['status'] not in ('human_review', 'blocked', 'failed', 'cancelled', 'waiting_human'):
        last_at = events[-1]['at'] if events else run.get('updated_at')
        ts = parse_ts(last_at)
        age = (now - ts).total_seconds() if ts else 0
        if age > 900:
            findings['stalled_run'].append(dict(runId=run['id'], status=run['status'], ageSeconds=int(age)))
    if run and run['status'] == 'waiting_human':
        for w in work_orders:
            if w['status'] == 'waiting_human':
                ts = parse_ts(w.get('updated_at') or w.get('created_at'))
                age = (now - ts).total_seconds() if ts else 0
                if age > 3600:
                    findings['stalled_run'].append(dict(workOrderId=w['id'], owner=w['owner'], waitingHuman=True, ageSeconds=int(age)))

    out = []
    for code, label, severity in HEALTH_DEFS:
        items = findings[code]
        out.append(dict(code=code, label=label, severity=severity, ok=(len(items) == 0),
                        count=len(items), items=items[:5]))
    return out


def _load_json_obj(raw):
    try:
        return json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        return None


def monitor_config():
    cfg = config.live_config()
    return dict(enabled=config.monitor_enabled(), queryParam='monitor=1',
                defaultMode=config.default_mode(),
                modes=[dict(mode=m, label=config.MODE_LABELS[m],
                            synthetic=(m == config.MODE_MOCK)) for m in config.MODES],
                live=dict(configured=bool(cfg['url'] and cfg['token']), verified=bool(cfg['enabled']),
                          status='unavailable_controlled_placeholder' if not cfg['enabled'] else 'configured_unverified'),
                readOnly=True,
                boundaries=dict(agentWritesOrders=False, agentLocks=False, agentApproves=False,
                                monitorReadOnly=True, syntheticOnly=True))


def overview(task_id, db_path, data_dir):
    with _open(db_path) as con:
        job_row = con.execute('select id,name,count,status,rev from jobs where id=?', (task_id,)).fetchone()
        if not job_row:
            return None
        job = dict(job_row)
        run = latest_run(con, task_id)
        base = dict(task=job, config=monitor_config(), readOnly=True)
        if not run:
            base.update(run=None, modeInfo=None, workOrders=[], receipts=[], rejected=[], events=[],
                        health=[dict(code=c, label=l, severity=s, ok=True, count=0, items=[]) for c, l, s in HEALTH_DEFS],
                        workflow=None, platform=None, latestEventSeq=0)
            return base
        work_orders = [dict(r) for r in con.execute('select * from work_orders where run_id=? order by rowid', (run['id'],))]
        receipt_rows = [dict(r) for r in con.execute('select * from receipts where run_id=? order by id', (run['id'],))]
        rejected = [dict(r) for r in con.execute('select reason,detail,received_at from rejected_receipts where run_id=? order by id', (run['id'],))]
        events = [dict(r) for r in con.execute('select seq,at,type,severity,owner,work_order_id,detail from monitor_events where run_id=? order by seq', (run['id'],))]
        root = _run_root(con, run, data_dir)
        mapping = _load_json(root / 'evidence-map.json') or {}
        evidence = _load_json(root / 'evidence.json') or []
        workflow_verify = _load_json(root / 'verify-workflow.json')
        platform = _load_json(root / 'platform.json')
        # work order 视图携带派发/回执摘要（不含受限原文以外的秘密）。
        rec_by_wo = {}
        for r in receipt_rows:
            rec_by_wo.setdefault(r['work_order_id'], []).append(_receipt_payload(r))
        wo_view = []
        for w in work_orders:
            wo_view.append(dict(id=w['id'], owner=w['owner'], attempt=w['attempt'], part=w['part'], total=w['total'],
                                round=w['round'], status=w['status'], method=w['method'], scope=w['scope'],
                                supersedes=w['supersedes'], error=redact(w.get('error')),
                                inputCount=len(json.loads(w['inputs'] or '[]')),
                                inputIds=json.loads(w['inputs'] or '[]'),
                                createdAt=w['created_at'], updatedAt=w['updated_at'],
                                receipts=rec_by_wo.get(w['id'], [])))
        health = _health(con, task_id, run, work_orders, receipt_rows, rejected, events, data_dir)
        # 映射只用于“定位原稿”，限制在前端可安全展示的本地 refs。
        mapping_public = {eid: dict(localRefs=(m or {}).get('localRefs', []), page=(m or {}).get('page'),
                                   kind=(m or {}).get('kind')) for eid, m in mapping.items() if isinstance(m, dict)}
        base.update(
            run=dict(id=run['id'], revision=run['revision'], mode=run['mode'], status=run['status'],
                     currentRound=run['current_round'], error=redact(run.get('error')),
                     createdAt=run['created_at'], updatedAt=run['updated_at'], applied=bool(run.get('applied')),
                     modeLabel=config.MODE_LABELS.get(run['mode'], run['mode'])),
            modeInfo=mode_info(run['mode']),
            workOrders=wo_view,
            receipts=[_receipt_payload(r) for r in receipt_rows],
            rejected=[dict(reason=r['reason'], detail=redact((r.get('detail') or '')[:500]), receivedAt=r['received_at']) for r in rejected],
            events=[dict(seq=e['seq'], at=e['at'], type=e['type'], severity=e['severity'], owner=e['owner'],
                         workOrderId=e['work_order_id'], detail=redact(json.loads(e['detail'] or '{}'))) for e in events],
            latestEventSeq=events[-1]['seq'] if events else 0,
            health=health,
            evidenceCount=len(evidence),
            mapping=mapping_public,
            workflow=dict(exists=bool(workflow_verify), **({k: workflow_verify.get(k) for k in ('exit', 'stdout', 'stderr')} if workflow_verify else {})),
            platform=dict(exists=bool(platform)),
            taskStatus=job, readOnly=True,
        )
        return base


class _open:
    def __init__(self, db_path):
        self.db_path = db_path
        self.con = None
    def __enter__(self):
        self.con = connect(self.db_path)
        return self.con
    def __exit__(self, *exc):
        if self.con:
            self.con.close()
        return False


def list_events(task_id, db_path, after=0, run_id=None, limit=500):
    with _open(db_path) as con:
        if not run_id:
            r = latest_run(con, task_id)
            if not r:
                return dict(runId=None, events=[], lastSeq=int(after or 0))
            run_id = r['id']
        rows = con.execute('select seq,at,type,severity,owner,work_order_id,detail from monitor_events where run_id=? and seq>? order by seq limit ?',
                           (run_id, int(after or 0), int(limit))).fetchall()
        evs = []
        last = int(after or 0)
        for r in rows:
            d = dict(r)
            try:
                d['detail'] = redact(json.loads(d['detail'] or '{}'))
            except Exception:
                d['detail'] = {}
            d['workOrderId'] = d.pop('work_order_id')
            evs.append(d)
            last = max(last, int(d['seq']))
        return dict(runId=run_id, events=evs, lastSeq=last)
