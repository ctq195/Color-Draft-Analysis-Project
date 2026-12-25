import json
import re
import sys
from datetime import date, datetime
from decimal import Decimal as D
from fractions import Fraction as F
from pathlib import Path

HEADER_FIELDS = ('project', 'taskId', 'revision', 'knowledgeVersion', 'pages', 'mode')
JOB_FIELDS = ('header', 'id', 'owner', 'attempt', 'total', 'method', 'inputs', 'context', 'supersedes')
RECEIPT_FIELDS = ('header', 'id', 'owner', 'attempt', 'total', 'part', 'status', 'output',
                  'issues', 'finalDecision', 'nextActionForHuman', 'end')
ISSUE_CLASSES = ('missing', 'unchecked', 'business', 'approval', 'technical', 'review')
ISSUE_RE = re.compile(r'^(?:' + '|'.join(ISSUE_CLASSES) + r') \S')
RULE_RE = re.compile(r'^(?:K1-(?:0[1-9]|10)|K2-(?:0[1-9]|1[0-4])|K3-(?:0[1-9]|1[0-3]))$')
PLACEHOLDER_RE = re.compile(r'待确认|(?<![A-Za-z0-9])(?:TBD|X{3,}|FPO)(?![A-Za-z0-9])', re.I)
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
SIZE_TOLERANCE = D('0.005')


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def inch(raw):
    need(isinstance(raw, str), '尺寸或单位待确认')
    m = re.fullmatch(r'(\d+(?:[.,]\d+)?|(?:\d+ )?\d+/[1-9]\d*)\s*(mm|cm|in|inch|inches|″|")', raw.strip(), re.I)
    need(m, '尺寸或单位待确认')
    v = sum(F(x.replace(',', '.')) for x in m[1].split())
    need(0 < v < 10000, '尺寸范围')
    return v / {'mm': F('25.4'), 'cm': F('2.54')}.get(m[2].lower(), 1)


def as_decimal(v):
    need(isinstance(v, (int, float)) and not isinstance(v, bool), '数值类型')
    try:
        return D(str(v))
    except Exception:
        raise ValueError('数值格式')


def size(w, h):
    x, y = inch(w), inch(h)
    return dict(width=float(x), height=float(y), unit='inch',
                approvalRequired=x > 3 or y > F('1.75'))


def filled(*items):
    for v in items:
        need(isinstance(v, str) and v.strip() and not PLACEHOLDER_RE.search(v), '核心缺失或占位')


def present(*items):
    for v in items:
        need(isinstance(v, str) and v.strip(), '字段缺失或非字符串')


def placeholder(v):
    return isinstance(v, str) and bool(PLACEHOLDER_RE.search(v))


def type_keys(x, allowed, required, where):
    need(isinstance(x, dict), where + ' 须为对象')
    extra = set(x) - set(allowed)
    need(not extra, where + ' 未知字段 ' + ','.join(sorted(extra)))
    miss = set(required) - set(x)
    need(not miss, where + ' 缺字段 ' + ','.join(sorted(miss)))


def ref_list(v, where):
    need(isinstance(v, list) and v and all(isinstance(x, str) and x.strip() for x in v), where)


def check_size(logo):
    x, y = inch(logo.get('rawWidth')), inch(logo.get('rawHeight'))
    wx, wy = as_decimal(logo.get('width')), as_decimal(logo.get('height'))
    need(logo.get('unit') == 'inch', 'unit')
    # K1-04: approval is judged on unrounded inches; stored display value may be rounded.
    need(wx > 0 and wy > 0, '尺寸必须为正')
    tol = SIZE_TOLERANCE
    for value, exact, name in ((wx,x,'width'),(wy,y,'height')):
        need(value == D(str(float(exact))) or (value.as_tuple().exponent <= 0 and
             abs(F(value)-exact) <= min(F(tol), F(1,2*10**(-value.as_tuple().exponent)))), name)
    need(logo.get('approvalRequired') is (x > 3 or y > F('1.75')), 'approvalRequired')


def check_issues(issues, where=''):
    need(isinstance(issues, list), where + '问题列表')
    for s in issues:
        need(isinstance(s, str) and ISSUE_RE.match(s), where + '问题须以分类加空格开头')


OUT_CONTRACT = {
    'A': (['itemNumber', 'styleName', 'plan', 'refs', 'rules', 'notes'], ['itemNumber', 'styleName', 'plan']),
    'B': (['groups', 'refs', 'rules', 'notes'], ['groups']),
    'C': (['logos', 'refs', 'rules', 'notes'], ['logos']),
    'D': (['construction', 'brim', 'materials', 'stitching', 'packaging', 'quality', 'refs', 'rules', 'notes'],
          ['construction', 'brim', 'materials']),
    'Q': (['checks', 'discrepancies', 'target', 'refs', 'rules', 'notes'], ['checks', 'discrepancies']),
}
ROW_KEYS = ['part', 'position', 'colorName', 'colorCode', 'material', 'matchCap', 'refs', 'notes']
LOGO_KEYS = ['position', 'logoId', 'process', 'colors', 'rawWidth', 'rawHeight', 'width', 'height',
             'unit', 'approvalRequired', 'notes', 'refs']
MAT_KEYS = ['category', 'name', 'rowKey', 'materialCode', 'colorCode', 'consumption', 'unit', 'supplier',
            'refs', 'notes', 'note']
CONSTRUCTION_KEYS = ['silhouette', 'closure', 'sweatband', 'panelCount', 'notes']


def check(role, o, final=False):
    need(role in list('ABCDQ'), '岗位')
    need(isinstance(o, dict), '输出对象')
    allowed, required = OUT_CONTRACT[role]
    type_keys(o, allowed, required, '输出')
    if 'notes' in o:
        need(isinstance(o['notes'], str), '输出 notes 类型')
    f = filled if final else present
    if role == 'A':
        f(o.get('itemNumber'), o.get('styleName'))
        plan = o.get('plan')
        need(isinstance(plan, dict) and set(plan) == set('BCD'), '计划分支')
        for key in 'BCD':
            v = plan[key]
            need(isinstance(v, list) and v and all(type(x) == int and x >= 1 for x in v), '缺分支')
    if role == 'B':
        groups = o.get('groups')
        need(isinstance(groups, list) and groups, '无配色')
        names = []
        for g in groups:
            type_keys(g, ['name', 'rows', 'notes'], ['name', 'rows'], '配色组')
            names.append(g.get('name'))
            need(isinstance(g.get('rows'), list) and g['rows'], '无部位')
            pairs = []
            for r in g['rows']:
                type_keys(r, ROW_KEYS, ['part', 'position', 'colorName', 'colorCode', 'refs'], '配色行')
                f(r.get('part'), r.get('position'), r.get('colorName'), r.get('colorCode'))
                need(r.get('part') == r.get('position'), '部位与位置不一致')
                for k in ('material', 'matchCap'):
                    if k in r:
                        f(r[k])
                ref_list(r['refs'], '配色行 refs')
                pairs.append((r.get('part'), r.get('position')))
            need(len(pairs) == len(set(pairs)), '组内部位重复')
        f(*names)
        need(len(names) == len(set(names)), '配色组重名')
    if role == 'C':
        logos = o.get('logos')
        need(isinstance(logos, list) and logos, '无图案')
        for l in logos:
            type_keys(l, LOGO_KEYS, [k for k in LOGO_KEYS if k != 'notes'], '图案')
            need(isinstance(l.get('colors'), list) and l['colors'], '图案颜色')
            f(l.get('position'), l.get('process'), *l['colors'])
            need(l['position'].strip().upper() != 'ARTWORK', '位置或颜色')
            check_size(l)
        f(*(l.get('logoId') for l in logos))
        ids = [(l.get('logoId'), l.get('position')) for l in logos]
        need(len(ids) == len(set(ids)), '图案编号重复')
    if role == 'D':
        c = o.get('construction')
        type_keys(c, CONSTRUCTION_KEYS, ['silhouette', 'closure', 'sweatband'], '结构')
        f(c.get('silhouette'), c.get('closure'), c.get('sweatband'))
        if 'panelCount' in c:
            need(type(c['panelCount']) == int and 0 < c['panelCount'] < 100, 'panelCount 类型')
        brim = o.get('brim')
        type_keys(brim, ['type'], ['type'], '帽檐')
        f(brim.get('type'))
        materials = o.get('materials')
        need(isinstance(materials, list) and materials, '无物料')
        for m in materials:
            type_keys(m, MAT_KEYS, ['category', 'name', 'refs'], '物料')
            f(m.get('category'), m.get('name'))
            for k in ('rowKey', 'materialCode', 'colorCode', 'unit', 'supplier', 'note'):
                if k in m:
                    need(isinstance(m[k], str), '物料 ' + k + ' 类型')
            if 'consumption' in m:
                need(isinstance(m['consumption'], (str, int, float))
                     and not isinstance(m['consumption'], bool), '物料 consumption 类型')
            ref_list(m['refs'], '物料 refs')
            code = m.get('rowKey') or m.get('materialCode')
            if code:
                need(str(code) in m['name'], '料号与成分')
        if 'stitching' in o:
            need(isinstance(o['stitching'], list), 'stitching 须为数组')
        for key in ('packaging', 'quality'):
            if key in o:
                need(isinstance(o[key], dict), key + ' 须为对象')
    if role == 'Q':
        checks = o.get('checks')
        need(isinstance(checks, list) and checks and all(isinstance(s, str) and s.strip() for s in checks), '质检缺项')
        d = o.get('discrepancies')
        need(isinstance(d, list) and all(isinstance(s, str) and s.strip() for s in d), '差异列表')
        if d:
            need(o.get('target') in ('B', 'C', 'D'), '退回目标')
        else:
            need(o.get('target') is None, '退回目标无差异')


PLACEHOLDER_PATHS = {
    'A': lambda o: [('itemNumber', o.get('itemNumber')), ('styleName', o.get('styleName'))],
    'B': lambda o: [(f'groups.{gi}.name', g.get('name')) for gi, g in enumerate(o.get('groups') or [])]
        + [(f'groups.{gi}.rows.{ri}.{k}', r.get(k)) for gi, g in enumerate(o.get('groups') or [])
           for ri, r in enumerate(g.get('rows') or []) for k in ('part', 'position', 'colorName', 'colorCode')],
    'C': lambda o: [(f'logos.{li}.{k}', l.get(k)) for li, l in enumerate(o.get('logos') or [])
                    for k in ('logoId', 'position', 'process')]
        + [(f'logos.{li}.colors.{ci}', c) for li, l in enumerate(o.get('logos') or [])
           for ci, c in enumerate(l.get('colors') or [])],
    'D': lambda o: [(f'construction.{k}', (o.get('construction') or {}).get(k))
                    for k in ('silhouette', 'closure', 'sweatband')]
        + [('brim.type', (o.get('brim') or {}).get('type'))]
        + [(f'materials.{mi}.{k}', m.get(k)) for mi, m in enumerate(o.get('materials') or [])
           for k in ('category', 'name')],
    'Q': lambda o: [],
}


def placeholder_paths(role, o):
    return [p for p, v in PLACEHOLDER_PATHS[role](o) if placeholder(v)]


def header_ok(h):
    need(isinstance(h, dict) and set(h) == set(HEADER_FIELDS), 'header字段')
    filled(h['project'], h['taskId'], h['mode'])
    need(h['knowledgeVersion'] == 'K1.0' and type(h['revision']) == int and h['revision'] > 0, '版本')
    pages = h['pages']
    need(isinstance(pages, list) and pages and all(type(x) == int and x >= 1 for x in pages)
         and len(pages) == len(set(pages)), '页域')


def accept(job, b, archived=False):
    need(isinstance(job, dict) and all(k in job for k in JOB_FIELDS), '工作单字段')
    h = job['header']
    header_ok(h)
    filled(job['id'], job['method'])
    need(isinstance(b, dict), '回执对象')
    missing = [k for k in RECEIPT_FIELDS if k not in b]
    need(not missing, f"{job['id']} 补发段 {b.get('part','?')} 缺字段 {missing}")
    header_ok(b['header'])
    for key in ('header','owner','id','attempt','total'):
        need(job[key] == b[key] and type(job[key]) == type(b[key]), '迟到或错岗 '+key)
    p, r = b['part'], b['owner']
    need(all(type(b[k]) == int and b[k] > 0 for k in ('attempt','total','part'))
         and p <= b['total'] and b['end'] is True, '段号或回执断尾')
    if not archived:
        need('part' in job, '缺分派段号')
        need(type(job['part']) == int and job['part'] == p, '错段')
        present(job.get('scope'))
    present(b['nextActionForHuman'])
    check_issues(b['issues'])
    has_unchecked = any(s.startswith('unchecked ') for s in b['issues'])
    o = b['output']
    need(isinstance(o, dict), '输出结构')
    if b['status'] == 'return':
        need(r == 'Q' and p == b['total'] and b['finalDecision'] == 'RETURN'
             and o.get('discrepancies') and o.get('target') in list('BCD'), '退回不完整')
        need(not has_unchecked, '系统未查，应 partial/HOLD，禁止入稿')
    else:
        need(b['status'] == 'done' and b['finalDecision'] == 'REVIEW' and not o.get('discrepancies'), '交接未完成')
        need(not has_unchecked, '系统未查，应 partial/HOLD，禁止入稿')
    check(r, o)
    ph = placeholder_paths(r, o)
    if ph:
        need(any(s.startswith('missing ') for s in b['issues']), '核心字段待确认须记 missing: ' + ','.join(ph))
    inp, ctx = job['inputs'], job['context']
    need(isinstance(inp,list) and isinstance(ctx,list) and len(inp)==len(ctx)==len(set(inp)), '输入缺漏或重复')
    pages = {}
    for eid, e in zip(inp, ctx):
        filled(eid)
        need(not eid.lower().startswith('header:') and '#' not in eid and not RULE_RE.fullmatch(eid), '非法证据标识')
        if isinstance(e,list):
            need(r != 'A' and e and all(isinstance(x,dict) for x in e), '前序结果不完整')
            continue
        need(isinstance(e,dict) and e.get('id') == eid and type(e.get('page')) == int and e['page'] in h['pages'], '证据错位或越界')
        present(e.get('text'))
        filled(e.get('region'), e.get('method'))
        pages[eid] = e['page']
    refs, rules = o.get('refs'), o.get('rules')
    need(isinstance(refs,list) and refs and all(isinstance(x,str) and x.strip() for x in refs)
         and set(refs) <= set(pages), '缺证据或非法引用')
    need(isinstance(rules,list) and rules and all(isinstance(c,str) and RULE_RE.fullmatch(c) for c in rules), '无有效规则片号')
    required = {'A':['K1-01'],'B':['K1-02'],'C':['K1-04','K1-06'],'D':['K1-03'],'Q':[]}[r]
    need(set(required) <= set(rules), '岗位缺适用条款 '+str(required))
    if r == 'Q' and any(l.get('approvalRequired') for entry in ctx if isinstance(entry,list) for part in entry for l in part.get('logos', [])):
        need('K1-04' in rules and 'K1-06' in rules and any(t.startswith('approval ') for t in b['issues']), '质检缺超限或换算条款')
    if r == 'A':
        cited = {pages[e] for e in refs}
        need(cited == set(h['pages']), '跟单页索引或逐页引用不全')
        for dest, plan in o['plan'].items():
            need(len(set(plan)) == len(plan) and set(plan) <= cited, dest+' 重复页或越界页')
    if r == 'C' and any(l['approvalRequired'] for l in o['logos']):
        need(any(s.startswith('approval ') for s in b['issues']), '缺超限提醒')
    rows = o.get('logos', []) + o.get('materials', []) + [x for g in o.get('groups', []) for x in g['rows']]
    for row in rows:
        ref_list(row.get('refs'), '行证据缺失或超范围')
        need(set(row['refs']) <= set(refs), '行证据缺失或超范围')




def merge(data):
    h = data['header']
    header_ok(h)
    seen, active, jobs, rounds, initial, returned = {}, {}, {}, {}, {}, None
    for e in data['evidence']:
        need(isinstance(e, dict), '证据对象')
        filled(e.get('id'), e.get('region'), e.get('method'))
        present(e.get('text'))
        need(type(e.get('page')) == int and e['page'] in h['pages'] and e['id'] not in seen, '页域或重复证据')
        seen[e['id']] = e
    need(isinstance(data['jobs'], list) and data['jobs'] and data['jobs'][0].get('owner') == 'A', '缺首岗A')
    for job in data['jobs']:
        need(isinstance(job, dict) and all(k in job for k in JOB_FIELDS), '工作单字段')
        i, r = job['id'], job['owner']
        filled(i, job['method'])
        need(job['header'] == h and r in list('ABCDQ') and i not in jobs and i not in seen, '工作单')
        old = active.get(r)
        need(old == job.get('supersedes') and (not old or returned == r or r == 'Q'), '替代关系')
        if r == 'A':
            need(job['total'] == 1, '路由用一份完整索引')
        if returned:
            need(returned == r, '退回岗位')
        deps = [] if r == 'A' else [active[x] for x in ('ABCD' if r == 'Q' else 'A')]
        if old:
            deps.append(old)
        if returned:
            deps.append(active['Q'])
        inp = job['inputs']
        need(isinstance(inp, list) and inp and all(isinstance(x, str) and x for x in inp), '输入清单')
        ids = {x for x in inp if x in seen}
        need(ids and set(inp) == ids.union(deps), '过期或悬空输入')
        need(isinstance(job['context'], list) and job['context'] == [seen[x] if x in seen else jobs[x] for x in inp],
             '上下文缺失')
        if old and r != 'Q':
            need((tuple(sorted(ids)), job['method']) != initial[r], '原样重试')
            t = rounds.setdefault(r, [])
            key = (tuple(sorted(ids)), job['method'])
            need(len(t) < 2 and key not in t and (not t or key[1] != t[-1][1]), '重复取证或超轮')
            t.append(key)
        if not old:
            initial[r] = (tuple(sorted(ids)), job['method'])
        n = job['total']
        parts = {}
        need(type(n) == int and n > 0 and type(job['attempt']) == int and job['attempt'] > 0, '段数或尝试号')
        need(isinstance(job['receipts'], list), '回执列表')
        for b in job['receipts']:
            accept(job, b, archived=True)
            p = b['part']
            need(p not in parts or parts[p] == b, '同键异文')
            parts[p] = b
        need(len(parts) == n, i + ' 补发段 ' + str(sorted(set(range(1, n + 1)) - parts.keys())))
        outs = []
        returned = None
        for p in range(1, n + 1):
            b = parts[p]
            o = b['output']
            if b['status'] == 'return':
                returned = o['target']
            outs.append(o)
        if r in 'BCD':
            plan = jobs[active['A']][0]['plan'][r]
            need({seen[k]['page'] for k in ids} == set(plan), '岗位页域与A计划不符')
        if r == 'B':
            check('B',dict(groups=[g for part in outs for g in part['groups']]))
        jobs[i] = outs
        active[r] = i
    need(set(active) == set('ABCDQ') and not returned and data['jobs'][-1]['owner'] == 'Q', '未复核')
    for o in jobs[active['Q']]:
        need(not o['discrepancies'], '仍有差异')
    return {r: jobs[i] for r, i in active.items()}


def resolve(root, path):
    cur = root
    for token in path.split('.'):
        if isinstance(cur, list):
            need(token.isdigit() and int(token) < len(cur), '路径不存在')
            cur = cur[int(token)]
        elif isinstance(cur, dict):
            need(token in cur, '路径不存在')
            cur = cur[token]
        else:
            need(False, '路径不存在')
    return cur


def order(x):
    from jsonschema import validate
    need(isinstance(x, dict), '订单对象')
    validate(x, json.loads(Path(__file__).with_name('order.schema.json').read_text('utf8')))
    need(len(json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False).encode()) <= 2000000, '大小')
    filled(x['sourceTaskId'], x['parsedAt'])
    try:
        datetime.fromisoformat(x['parsedAt'])
    except Exception:
        raise ValueError('parsedAt')
    b = x['order']
    t = x.get('rawPayload')
    need(isinstance(t, dict), 'rawPayload')
    need(t.get('checked') is True and isinstance(t.get('manualOverrideFields'), list)
         and t['manualOverrideFields'], '人工确认')
    need(all(isinstance(p, str) and p.startswith('order.') for p in t['manualOverrideFields']), '修订路径')
    for p in t['manualOverrideFields']:
        resolve(x, p)
    filled(b.get('sourceOrderNo'), b.get('customerPoNumber'), b.get('customerName'))
    for key in ('orderDate', 'requestedShipDate'):
        need(isinstance(b.get(key), str) and DATE_RE.fullmatch(b[key]), '日期格式')
    need(date.fromisoformat(b['requestedShipDate']) >= date.fromisoformat(b['orderDate']), '日期')
    ev = t.get('evidence')
    need(isinstance(ev, dict) and ev, '证据')
    for eid, e in ev.items():
        need(isinstance(e, dict) and e.get('id') == eid and type(e.get('page')) == int and e['page'] >= 1, '证据ID')
        present(e.get('text'))
        filled(e.get('region'), e.get('method'))
    lines = b['lines']
    required_manual = {'order.sourceOrderNo', 'order.customerPoNumber', 'order.customerName',
                       'order.orderDate', 'order.requestedShipDate'}
    q = 0
    amt = D(0)
    for idx, l in enumerate(lines):
        for key in ('quantity', 'unitPrice', 'uom', 'colorway'):
            required_manual.add(f'order.lines.{idx}.{key}')
        need('confidence' in l and isinstance(l['confidence'], dict), '置信度')
        filled(l.get('lineNumber'), l.get('itemNumber'), l.get('styleName'), l.get('colorway'))
        need(l.get('uom') in ['EA', 'PCS', 'DOZ'] and type(l.get('quantity')) == int
             and 0 < l['quantity'] < 10 ** 8
             and isinstance(l.get('unitPrice'), (int, float)) and not isinstance(l.get('unitPrice'), bool)
             and re.fullmatch(r'\d{1,8}(?:\.\d{1,2})?', str(l['unitPrice'])), '商务')
        need(isinstance(l.get('logos'), list) and isinstance(l.get('colors'), list)
             and isinstance(l.get('materials'), list) and isinstance(l.get('stitching'), list), '行数组类型')
        need(all(isinstance(y.get('colors'), list) for y in l['logos']), '图案颜色类型')
        q += l['quantity']
        amt += D(str(l['unitPrice'])) * l['quantity']
        check('C', dict(logos=l['logos']), True)
        dline = {k: l[k] for k in ('materials', 'construction', 'brim')}
        for k in ('stitching', 'packaging', 'quality'):
            if k in l:
                dline[k] = l[k]
        check('D', dline, True)
        check('B', dict(groups=[dict(name=l['colorway'], rows=l['colors'])]), True)
        for row in l['colors'] + l['materials'] + l['logos']:
            need(isinstance(row.get('refs'), list) and row['refs'] and set(row['refs']) <= set(ev), '订单行证据')
        if any(y.get('approvalRequired') for y in l['logos']):
            need(t.get('approved') is True and any('超限' in z for z in x['warnings']), '超限')
        c = l['confidence']
        need(isinstance(c.get('fields'), list) and c['fields'], '置信证据')
        vals = [c.get('overall')]
        for f in c['fields']:
            need(isinstance(f, dict) and isinstance(f.get('field'), str), '置信字段')
            resolve(b, f['field'])
            vals.append(f.get('confidence'))
        for v in vals:
            need(isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1, '置信范围')
            need(v >= .85 or any('低' in z for z in x['warnings']), '低置信')
    need(required_manual <= set(t['manualOverrideFields']), '人工字段未记录')
    need(b['totalQty'] == q and as_decimal(b.get('totalAmount')) == amt, '总计')
    if 'selectedColor' in t:
        need(type(t['selectedColor']) == int and t['selectedColor'] >= 0, '选组')


def run(data):
    if 'jobs' in data:
        active = merge(data)
        if 'downstream' in data:
            for z in {j['owner']: j for j in data['jobs']}.values():
                need(all(all(t.startswith('approval ') for t in b['issues']) for b in z['receipts']), '未结问题')
            x = data['downstream']
            order(x)
            l = x['order']['lines'][0]
            need(x['sourceTaskId'] == data['header']['taskId'] and len(x['order']['lines']) == 1, '订单绑定')
            wf_ev = {e['id']: e for e in data['evidence']}
            raw_ev = x['rawPayload']['evidence']
            for eid, e in raw_ev.items():
                need(eid in wf_ev and e == wf_ev[eid], '订单证据未回查工作流')
            g = [g for o in active['B'] for g in o['groups']]
            idx = x['rawPayload'].get('selectedColor')
            need(type(idx) == int and 0 <= idx < len(g), '选组')
            need(l['colorway'] == g[idx]['name'] and l['colors'] == g[idx]['rows'], '串组')
            for role, keys in [('A', ['itemNumber', 'styleName']), ('C', ['logos']),
                               ('D', ['materials', 'construction', 'brim'])]:
                for key in keys:
                    vals = [o[key] for o in active[role]]
                    need(l[key] == (sum(vals, []) if isinstance(vals[0], list) else vals[0]), key)
    elif 'schemaVersion' in data:
        order(data)
    else:
        need('dispatch' in data and 'receipt' in data, '请配对原分派与回执，禁止裸回执通过')
        accept(data['dispatch'], data['receipt'])


if __name__ == '__main__':
    def read_json(name):
        return json.loads(Path(name).read_text('utf-8-sig'))
    try:
        if len(sys.argv) == 4 and sys.argv[1] == '--pair':
            run(dict(dispatch=read_json(sys.argv[2]), receipt=read_json(sys.argv[3])))
        elif len(sys.argv) == 3:
            print(json.dumps(size(*sys.argv[1:])))
            sys.exit(0)
        else:
            run(read_json(sys.argv[1]))
        print('PASS: local preflight only')
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        sys.exit('REJECT: '+str(exc))
