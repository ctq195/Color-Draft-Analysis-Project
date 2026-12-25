"""FastAPI 集成路由：编排、监控、事件流、人工回执与受控重试。"""
from __future__ import annotations
import asyncio
import json
import threading
import time
from contextlib import closing
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Body
from fastapi.responses import StreamingResponse, JSONResponse

from . import config, monitor, orchestrator
from .store import connect, latest_run

router = APIRouter(prefix='/api')
_CTX = dict(db_path=None, data_dir=None)
_BG = set()
_BG_LOCK = threading.Lock()


def configure(db_path, data_dir):
    _CTX['db_path'] = Path(db_path)
    _CTX['data_dir'] = Path(data_dir)


def _ctx():
    if not _CTX['db_path'] or not _CTX['data_dir']:
        raise HTTPException(500, '集成层未初始化')
    return _CTX['db_path'], _CTX['data_dir']


def _task_exists(task_id):
    db_path, _ = _ctx()
    from .store import connect
    con = connect(db_path)
    try:
        return con.execute('select 1 from jobs where id=?', (task_id,)).fetchone() is not None
    finally:
        con.close()


def _bg(run_id, db_path, data_dir):
    with _BG_LOCK:
        if run_id in _BG:
            return
        _BG.add(run_id)

    def target():
        try:
            orchestrator.advance_run(run_id, db_path, data_dir)
        finally:
            with _BG_LOCK:
                _BG.discard(run_id)
    t = threading.Thread(target=target, name=f'nc-orch-{run_id[-6:]}', daemon=True)
    t.start()


def maybe_auto_start(task_id):
    """待复核且尚无协作运行的任务，自动启动默认 mock 五岗协作（幂等，可关闭）。

    由 monitor 读取兜底与解析完成回调触发：复核台/监控一打开就能看到五岗工作单与事件，
    而不是空白「尚未启动协作」。已有任何运行（含已结束/已阻断）或非待复核任务不做任何事。
    """
    if not config.auto_orchestrate():
        return None
    if config.default_mode() != config.MODE_MOCK:
        return None
    db_path, data_dir = _ctx()
    with closing(connect(db_path)) as con:
        row = con.execute('select status from jobs where id=?', (task_id,)).fetchone()
        if not row or row['status'] != '待复核':
            return None
        if latest_run(con, task_id):
            return None
    try:
        run = orchestrator.start_run(task_id, db_path, data_dir, mode=config.MODE_MOCK)
    except Exception:
        return None
    if run and run.get('status') not in orchestrator.TERMINAL:
        _bg(run['id'], db_path, data_dir)
    return run


def schedule_auto_start(task_id):
    """解析完成回调里异步触发自动协作，不阻塞解析回调线程。"""
    def target():
        try:
            maybe_auto_start(task_id)
        except Exception:
            pass
    threading.Thread(target=target, name='nc-auto-orch', daemon=True).start()


@router.get('/monitor/config')
def monitor_config():
    return monitor.monitor_config()


@router.post('/tasks/{task_id}/orchestrate')
def orchestrate(task_id: str, body: dict = Body(default={})):
    if not _task_exists(task_id):
        raise HTTPException(404, '无此任务')
    db_path, data_dir = _ctx()
    mode = (body.get('mode') or config.default_mode()).lower()
    if mode not in config.MODES:
        raise HTTPException(422, '适配模式必须是 mock/manual/live')
    if mode == config.MODE_LIVE and not config.live_config()['enabled']:
        # live 受控占位：不调用外部、不消耗积分；仍记录一条 blocked 运行以便审计。
        pass
    try:
        run = orchestrator.start_run(task_id, db_path, data_dir, mode=mode,
                                     options=body.get('options') or {}, force_new=bool(body.get('forceNew')))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    if run['status'] not in orchestrator.TERMINAL and not (mode == config.MODE_LIVE):
        _bg(run['id'], db_path, data_dir)
    elif mode == config.MODE_LIVE:
        run = orchestrator.advance_run(run['id'], db_path, data_dir)
    return dict(ok=True, accepted=True, run=run, modeInfo=monitor.mode_info(run['mode']),
                message='已受理并开始编排' if run['status'] not in orchestrator.TERMINAL else '运行已结束或等待人工')


@router.get('/tasks/{task_id}/monitor')
def task_monitor(task_id: str):
    if not _task_exists(task_id):
        raise HTTPException(404, '无此任务')
    db_path, data_dir = _ctx()
    try:
        maybe_auto_start(task_id)
    except Exception:
        pass
    view = monitor.overview(task_id, db_path, data_dir)
    if not view:
        raise HTTPException(404, '无此任务')
    return view


@router.get('/tasks/{task_id}/events')
def task_events(task_id: str, after: int = 0, runId: str = '', limit: int = 500):
    if not _task_exists(task_id):
        raise HTTPException(404, '无此任务')
    db_path, _ = _ctx()
    try:
        maybe_auto_start(task_id)
    except Exception:
        pass
    return monitor.list_events(task_id, db_path, after=after, run_id=runId or None, limit=min(max(limit, 1), 2000))


@router.get('/tasks/{task_id}/events/stream')
async def task_events_stream(task_id: str, request: Request, after: int = 0, runId: str = '', follow: int = 1):
    if not _task_exists(task_id):
        raise HTTPException(404, '无此任务')
    db_path, _ = _ctx()
    last_id = request.headers.get('last-event-id') or request.headers.get('Last-Event-ID')
    try:
        cursor = max(int(after or 0), int(last_id) if last_id else 0)
    except ValueError:
        cursor = int(after or 0)
    info = monitor.list_events(task_id, db_path, after=cursor, run_id=runId or None)
    run_id = info['runId']

    async def gen():
        nonlocal cursor, run_id
        yield 'retry: 2000\n\n'
        # 先发已有增量
        initial = monitor.list_events(task_id, db_path, after=cursor, run_id=run_id)
        for ev in initial['events']:
            cursor = max(cursor, int(ev['seq']))
            yield f"id: {ev['seq']}\nevent: monitor\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"
        if not follow:
            yield 'event: end\ndata: {}\n\n'
            return
        start = time.monotonic()
        last_beat = time.monotonic()
        while time.monotonic() - start < 300:
            if await request.is_disconnected():
                return
            batch = monitor.list_events(task_id, db_path, after=cursor, run_id=run_id or None)
            if not run_id and batch['runId']:
                run_id = batch['runId']
            for ev in batch['events']:
                cursor = max(cursor, int(ev['seq']))
                yield f"id: {ev['seq']}\nevent: monitor\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n"
            if time.monotonic() - last_beat > 15:
                yield f": keep-alive {int(time.time())}\n\n"
                last_beat = time.monotonic()
            await asyncio.sleep(0.4)

    return StreamingResponse(gen(), media_type='text/event-stream',
                             headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no',
                                      'Connection': 'keep-alive'})


@router.post('/tasks/{task_id}/receipts')
def ingest(task_id: str, body: dict = Body(default={})):
    db_path, data_dir = _ctx()
    work_order_id = body.get('workOrderId') or body.get('work_order_id')
    receipt = body.get('receipt')
    raw_receipt = body.get('rawReceipt')
    if isinstance(receipt, str):
        raw_receipt = raw_receipt if raw_receipt is not None else receipt
        try:
            receipt = json.loads(receipt)
        except Exception:
            raise HTTPException(422, '回执不是合法 JSON')
    if raw_receipt and receipt is None:
        try:
            receipt = json.loads(raw_receipt)
        except Exception:
            raise HTTPException(422, 'rawReceipt 不是合法 JSON')
    if not work_order_id or not isinstance(receipt, dict):
        raise HTTPException(422, '需要 workOrderId 与 receipt 对象')
    if raw_receipt is None:
        raw_receipt = json.dumps(receipt, ensure_ascii=False)
    res = orchestrator.ingest_receipt(task_id, work_order_id, receipt, db_path, data_dir, receipt_raw=raw_receipt)
    if not res.get('ok'):
        code = res.get('code')
        status = 409 if code in ('late_revision', 'work_order_closed') else 422
        return JSONResponse(res, status_code=status)
    return res


@router.post('/tasks/{task_id}/retry')
def retry(task_id: str, body: dict = Body(default={})):
    db_path, data_dir = _ctx()
    if body.get('confirm') is not True:
        raise HTTPException(422, '受控重试需要 confirm=true 二次确认')
    res = orchestrator.controlled_retry(task_id, db_path, data_dir, confirm=True,
                                        role=body.get('role'), actor=body.get('actor') or 'human',
                                        reason=body.get('reason') or '')
    if not res.get('ok'):
        code = res.get('code')
        status = 409 if code in ('not_retryable', 'quota_exhausted') else 422
        raise HTTPException(status, res.get('message') or code)
    return res
