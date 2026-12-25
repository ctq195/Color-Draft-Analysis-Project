"""联合协议派工/回执构造与本地只读校验调用。"""
from __future__ import annotations
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from .config import role_verify_script, protocol_dir
from .store import new_id

PROJECT = 'NovaCrest'
KNOWLEDGE = 'K1.0'


def header(task_id, revision, pages, mode):
    return dict(project=PROJECT, taskId=task_id, revision=int(revision),
                knowledgeVersion=KNOWLEDGE, pages=[int(p) for p in pages], mode=mode)


def make_dispatch(hdr, owner, attempt, part, total, scope, inputs, context, method,
                  supersedes=None, wo_id=None):
    return dict(header=hdr, id=wo_id or new_id('WO'), owner=owner, attempt=int(attempt),
                part=int(part), total=int(total), scope=scope, inputs=list(inputs),
                context=list(context), method=method, supersedes=supersedes)


def make_receipt(dispatch, result):
    return dict(header=dispatch['header'], id=dispatch['id'], owner=dispatch['owner'],
                attempt=dispatch['attempt'], total=dispatch['total'], part=dispatch['part'],
                status=result['status'], output=result['output'], issues=list(result.get('issues') or []),
                finalDecision=result['finalDecision'],
                nextActionForHuman=result.get('nextActionForHuman') or '请人工核对回执。',
                end=True)


def _schema(name):
    base = protocol_dir()
    if base and (base / name).is_file():
        return json.loads((base / name).read_text(encoding='utf8'))
    return None


def validate_schema(kind, obj):
    """可选 schema 预检；缺 jsonschema 或协议目录时不阻断语义校验。"""
    try:
        from jsonschema import validate
    except Exception:
        return
    schema = _schema('dispatch.schema.json' if kind == 'dispatch' else 'receipt.schema.json')
    if schema:
        validate(obj, schema)


def _run(cmd, timeout=25):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return dict(exit=p.returncode, stdout=p.stdout, stderr=p.stderr)
    except subprocess.TimeoutExpired as exc:
        return dict(exit=124, stdout=(exc.stdout or '') if isinstance(exc.stdout, str) else '',
                    stderr='timeout after %ss' % timeout)
    except OSError as exc:
        return dict(exit=127, stdout='', stderr=str(exc))


def verify_pair(dispatch, receipt, role, work_dir):
    """调用挂载角色校验器 --pair，保存原始 stdout/stderr/exit 与输入快照。"""
    script = role_verify_script(role)
    if not script:
        return dict(exit=127, stdout='', stderr='角色校验器未找到；无法通过本地预检', ok=False,
                    dispatchPath=None, receiptPath=None)
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    stamp = re.sub(r'[^A-Za-z0-9_.-]', '_', f"{dispatch['id']}-r{receipt.get('attempt')}-p{receipt.get('part')}")
    dp = work_dir / f'{stamp}.dispatch.json'
    rp = work_dir / f'{stamp}.receipt.json'
    dp.write_text(json.dumps(dispatch, ensure_ascii=False, indent=2), encoding='utf8')
    rp.write_text(json.dumps(receipt, ensure_ascii=False, indent=2), encoding='utf8')
    res = _run([sys.executable, str(script), '--pair', str(dp), str(rp)])
    res.update(ok=res['exit'] == 0, dispatchPath=str(dp), receiptPath=str(rp), script=str(script))
    return res


def verify_workflow(workflow_dict):
    base = protocol_dir()
    if not base or not (base / 'verify.py').is_file():
        return dict(exit=127, stdout='', stderr='联合协议 verify.py 未找到', ok=False)
    with tempfile.TemporaryDirectory(prefix='nc-wf-') as td:
        p = Path(td) / 'workflow.json'
        p.write_text(json.dumps(workflow_dict, ensure_ascii=False, indent=2), encoding='utf8')
        res = _run([sys.executable, str(base / 'verify.py'), str(p)], timeout=30)
    res['ok'] = res['exit'] == 0
    return res


def verify_order_platform(order_dict, work_dir=None):
    """平台 order-contract 订单校验（非工作流联动模式）。"""
    script = role_verify_script('order')
    if not script:
        return dict(exit=127, stdout='', stderr='order-contract 校验器未找到', ok=False)
    td = None
    if work_dir:
        path = Path(work_dir) / 'order-for-platform-verify.json'
    else:
        td = tempfile.TemporaryDirectory(prefix='nc-order-')
        path = Path(td.name) / 'order.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(order_dict, ensure_ascii=False, indent=2), encoding='utf8')
    res = _run([sys.executable, str(script), str(path)], timeout=30)
    res['ok'] = res['exit'] == 0
    res['orderPath'] = str(path)
    if td:
        td.cleanup()
    return res


def build_workflow(header_, evidence, work_orders, receipts, downstream=None):
    """主控归档：按时间顺序合并分派属性与已接收回执。"""
    jobs = []
    for wo in work_orders:
        job = dict(header=header_, id=wo['id'], owner=wo['owner'], attempt=wo['attempt'],
                   part=wo['part'], total=wo['total'], scope=wo['scope'],
                   inputs=json.loads(wo['inputs']) if isinstance(wo['inputs'], str) else wo['inputs'],
                   context=json.loads(wo['context']) if isinstance(wo['context'], str) else wo['context'],
                   method=wo['method'], supersedes=wo['supersedes'], receipts=[])
        for r in receipts:
            if r['work_order_id'] == wo['id']:
                raw = json.loads(r['raw']) if isinstance(r['raw'], str) else r['raw']
                job['receipts'].append(raw)
        jobs.append(job)
    wf = dict(header=header_, evidence=evidence, jobs=jobs)
    if downstream is not None:
        wf['downstream'] = downstream
    return wf
