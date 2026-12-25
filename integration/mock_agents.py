"""确定性 mock 五岗员工（仅合成回执，不调用外部模型/平台）。
每个函数只读取派工单的 inputs/context 内联证据与前序结果，不读取隐藏 draft。
"""
from __future__ import annotations
import re


def _context_items(dispatch):
    return dispatch.get('context') or []


def _all_text(dispatch):
    parts = []
    for item in _context_items(dispatch):
        if isinstance(item, dict):
            parts.append(str(item.get('text') or ''))
    return '\n'.join(parts)


def _page_texts(dispatch):
    by_page = {}
    for item in _context_items(dispatch):
        if isinstance(item, dict):
            by_page.setdefault(int(item.get('page') or 0), []).append(str(item.get('text') or ''))
    return {p: '\n'.join(v) for p, v in by_page.items() if p}


def _evidence_ids(dispatch):
    return [x for x in dispatch.get('inputs', []) if isinstance(x, str)]


def _page_of(dispatch, eid):
    for item in _context_items(dispatch):
        if isinstance(item, dict) and item.get('id') == eid:
            return int(item.get('page'))
    return None


def _prior_outputs(dispatch):
    """从 context 的数组项中识别前序岗位输出（A/B/C/D）。"""
    found = {'A': [], 'B': [], 'C': [], 'D': []}
    for item in _context_items(dispatch):
        if not isinstance(item, list):
            continue
        for out in item:
            if not isinstance(out, dict):
                continue
            if 'plan' in out and 'itemNumber' in out:
                found['A'].append(out)
            elif 'groups' in out:
                found['B'].append(out)
            elif 'logos' in out and 'materials' not in out and 'construction' not in out:
                found['C'].append(out)
            elif 'materials' in out and 'construction' in out:
                found['D'].append(out)
    return found


def agent_a(dispatch, options=None):
    text = _all_text(dispatch)
    m = re.search(r'STYLE\s*#\s*:\s*([A-Za-z0-9-]+)\s*\|\s*(.+)', text, re.I)
    if not m:
        m = re.search(r'Style\s*(?:#|no\.?)\s*:\s*([A-Za-z0-9-]+)\s*\|\s*(.+)', text, re.I)
    item = m.group(1).strip() if m else '待确认'
    style = m.group(2).strip().splitlines()[0] if m else '待确认'
    pages = sorted({int(x.get('page')) for x in _context_items(dispatch) if isinstance(x, dict) and x.get('page')})
    by_page = _page_texts(dispatch)
    plan = {'B': [], 'C': [], 'D': []}
    for p in pages:
        t = by_page.get(p, '').upper()
        if 'COLOUR WAY' in t or 'COLORWAY' in t or '配色' in t:
            plan['B'].append(p)
        if 'ARTWORK' in t or 'LOGO ID' in t or 'EMBROIDERY' in t or 'SCREEN PRINT' in t:
            plan['C'].append(p)
        if 'BOM ' in t or 'SILHOUETTE' in t or 'MAIN FABRIC' in t:
            plan['D'].append(p)
    for k in plan:
        if not plan[k]:
            plan[k] = list(pages)
    issues = []
    if item == '待确认':
        issues.append('missing itemNumber 款式号待确认')
    if style == '待确认':
        issues.append('missing styleName 款式名待确认')
    out = dict(itemNumber=item, styleName=style, plan=plan, refs=list(_evidence_ids(dispatch)),
               rules=['K1-01'], notes='合成 mock A 岗：仅依据当前派工证据与 A 岗职责输出。')
    return dict(output=out, issues=issues, status='done', finalDecision='REVIEW',
                nextActionForHuman='A 岗索引完成（合成）；请下游按 plan 核对页域。')


def _parse_color_value(value):
    s = value.strip()
    m = re.match(r'^([A-Z0-9]{4,8})\s+(.+)$', s)
    if m:
        return m.group(2).strip(), m.group(1)
    m = re.match(r'^(.+?)\s+([A-Z0-9]{4,8})$', s)
    if m:
        return m.group(1).strip(), m.group(2)
    return s, '待确认'


def _color_rows_from_context(dispatch):
    rows = {}
    group_names = {}
    for item in _context_items(dispatch):
        if not isinstance(item, dict):
            continue
        eid = str(item.get('id') or '')
        text = str(item.get('text') or '')
        m = re.fullmatch(r'C(\d+)-R(\d+)', eid)
        if m:
            gi, ri = int(m.group(1)), int(m.group(2))
            part, value = '', ''
            for line in text.splitlines():
                if ':' in line:
                    part, value = line.split(':', 1)
                    break
            part, value = part.strip() or 'Main', value.strip()
            if not value:
                continue
            name, code = _parse_color_value(value)
            rows.setdefault(gi, []).append(dict(
                part=part, position=part, colorName=name, colorCode=code, refs=[eid]))
            continue
        g = re.fullmatch(r'C(\d+)', eid)
        if g:
            gi = int(g.group(1))
            first = text.splitlines()[0].strip() if text.strip() else ''
            if first:
                group_names[gi] = first
    return rows, group_names


def agent_b(dispatch, options=None):
    rows, names = _color_rows_from_context(dispatch)
    options = options or {}
    faults = set(options.get('faults') or [])
    attempt = int(dispatch.get('attempt') or 1)
    if 'b_miss_row' in faults and attempt == 1:
        for gi in sorted(rows):
            if len(rows[gi]) > 1:
                rows[gi] = rows[gi][:-1]
                break
    groups = []
    used = []
    for gi in sorted(rows):
        if not rows[gi]:
            continue
        for r in rows[gi]:
            used += [x for x in r['refs'] if x not in used]
        groups.append(dict(name=names.get(gi, f'COLOUR WAY {gi}'), rows=rows[gi]))
    issues = []
    if not groups:
        first = _evidence_ids(dispatch)[0] if _evidence_ids(dispatch) else 'P1'
        groups = [dict(name='待确认', rows=[dict(part='Main', position='Main', colorName='待确认', colorCode='待确认', refs=[first])])]
        issues.append('missing groups 配色数据待确认')
        used = [first]
    refs = used or list(_evidence_ids(dispatch))
    out = dict(groups=groups, refs=refs, rules=['K1-02'], notes='合成 mock B 岗：逐行解析配色证据并核对 part=position。')
    return dict(output=out, issues=issues, status='done', finalDecision='REVIEW',
                nextActionForHuman='B 岗配色核对完成（合成）；请人工选择订购配色并确认。')


def _logo_rows_from_context(dispatch):
    found = []
    for item in _context_items(dispatch):
        if not isinstance(item, dict):
            continue
        eid = str(item.get('id') or '')
        if not re.fullmatch(r'L\d+', eid):
            continue
        text = str(item.get('text') or '')
        lines = text.splitlines()
        head = lines[0].split('|') if lines else []
        position = head[0].strip() if len(head) > 0 else '待确认'
        process = head[1].strip() if len(head) > 1 else '待确认'
        width = head[2].strip() if len(head) > 2 else '待确认'
        height = head[3].strip() if len(head) > 3 else '待确认'
        logo_id, colors = '', []
        for line in lines[1:]:
            s = line.strip()
            if s.startswith('Logo ID:'):
                logo_id = s.split(':', 1)[1].strip()
            elif s.startswith('Colors:'):
                colors = [c.strip() for c in re.split('[,，、]', s.split(':', 1)[1]) if c.strip()]
        found.append(dict(evidence=eid, page=int(item.get('page') or 1),
                          position=position, process=process, width=width, height=height,
                          logoId=logo_id or '待确认', colors=colors or ['待确认']))
    return found


PLACEHOLDER_DIM_NOTE = '合成 mock 占位尺寸'
PLACEHOLDER_LOGO_NOTE = '合成 mock 占位 1 in'


def _dim_usable(raw):
    """原稿尺寸是否可换算（与定稿校验脚本 inch() 的接受范围一致）。"""
    raw = '' if raw is None else str(raw).strip()
    if not raw or raw == '待确认':
        return False
    try:
        from contract import inches
        return inches(raw) is not None
    except Exception:
        return False


def _placeholder_sizes(width, height):
    """任一维缺失/待确认时，用可解析的一维（或 1 in）作为合成占位尺寸，保证回执可校验。
    占位尺寸只在回执出现并由 notes 标注，映射到复核台时不会写入，不替代人工测量。"""
    w = width if _dim_usable(width) else None
    h = height if _dim_usable(height) else None
    if not w and not h:
        return '1 in', '1 in'
    return (w or h), (h or w)


def agent_c(dispatch, options=None):
    from contract import logo as normalize_logo
    options = options or {}
    faults = set(options.get('faults') or [])
    attempt = int(dispatch.get('attempt') or 1)
    rows = _logo_rows_from_context(dispatch)
    if 'c_miss_logo' in faults and attempt == 1 and len(rows) > 1:
        rows = rows[:-1]
    logos = []
    issues = []
    used = []
    for i, r in enumerate(rows, 1):
        raw = dict(position=r['position'], process=r['process'], logoId=r['logoId'],
                   width=r['width'], height=r['height'], rawWidth=r['width'], rawHeight=r['height'],
                   colors=r['colors'], refs=[r['evidence']])
        g = None
        try:
            g = normalize_logo(raw)
        except (ValueError, KeyError) as exc:
            issues.append('technical logo conversion failed: ' + str(exc)[:80])
        if g is None or g.get('width') is None or g.get('height') is None:
            # 定稿回执校验要求原始尺寸可解析；原稿尺寸缺失/待确认时，合成 mock 以占位尺寸保持回执可校验，
            # 并在 notes 标注占位；复核台映射会保留原稿/人工值，不写入占位尺寸。
            pw, ph = _placeholder_sizes(r['width'], r['height'])
            try:
                g = normalize_logo(dict(raw, width=pw, height=ph, rawWidth=pw, rawHeight=ph))
            except (ValueError, KeyError):
                g = None
            if g is None:
                g = dict(position=r['position'], process=r['process'], logoId=r['logoId'],
                         rawWidth=pw, rawHeight=ph, width=1.0, height=1.0, unit='inch',
                         colors=r['colors'], approvalRequired=False, refs=[r['evidence']],
                         notes='原稿尺寸无法换算，' + PLACEHOLDER_DIM_NOTE + ' ' + pw + ' × ' + ph)
            else:
                g['notes'] = ((g.get('notes') or '') + '；原稿尺寸缺失/待确认，' + PLACEHOLDER_DIM_NOTE +
                              ' ' + pw + ' × ' + ph + '（仅用于回执校验，不写入复核台）').lstrip('；')
            g['refs'] = [r['evidence']]
            if not _dim_usable(r['width']):
                issues.append(f'missing logos.{i-1}.width 尺寸待确认')
            if not _dim_usable(r['height']):
                issues.append(f'missing logos.{i-1}.height 尺寸待确认')
        for field in ('logoId', 'position', 'process'):
            if g.get(field) in ('', '待确认', None):
                issues.append(f'missing logos.{i-1}.{field} 待确认')
        if any(c == '待确认' for c in g.get('colors', [])):
            issues.append(f'missing logos.{i-1}.colors 待确认')
        if g.get('approvalRequired'):
            issues.append(f"approval 图案 {g.get('logoId')} 原始尺寸 {g.get('rawWidth')} × {g.get('rawHeight')} 超限，需人工知悉/审批提示")
        used += [r['evidence']]
        logos.append(g)
    if not logos:
        eid = _evidence_ids(dispatch)[0] if _evidence_ids(dispatch) else 'P1'
        issues.append('missing logos 图案证据待确认')
        logos = [dict(position='待确认', process='待确认', logoId='待确认', rawWidth='1 in', rawHeight='1 in',
                      width=1.0, height=1.0, unit='inch', colors=['待确认'], approvalRequired=False,
                      refs=[eid], notes='缺少图案证据；' + PLACEHOLDER_LOGO_NOTE + '（仅用于回执校验，不写入复核台）')]
        used = [eid]
    refs = list(dict.fromkeys(used + [x for x in _evidence_ids(dispatch) if x.startswith('L')]))
    out = dict(logos=logos, refs=refs, rules=['K1-04', 'K1-06'],
               notes='合成 mock C 岗：按 K1-04/K1-06 独立换算并标注超限，不替人工审批。')
    return dict(output=out, issues=issues, status='done', finalDecision='REVIEW',
                nextActionForHuman='C 岗图案核对完成（合成）；超限项须人工知悉，不得视为审批。')


def _field_lines(dispatch):
    values = {}
    for line in _all_text(dispatch).splitlines():
        s = line.strip()
        if ':' not in s:
            continue
        k, v = s.split(':', 1)
        values[k.strip().lower()] = v.strip()
    return values


def _bom_rows_from_context(dispatch):
    rows = []
    for item in _context_items(dispatch):
        if not isinstance(item, dict):
            continue
        eid = str(item.get('id') or '')
        text = str(item.get('text') or '').strip()
        if not eid.startswith('BOM-') or not text.startswith('BOM '):
            continue
        parts = [x.strip() for x in text.split('|')]
        if len(parts) < 4:
            continue
        code = parts[0].split()[1]
        rows.append(dict(evidence=eid, rowKey=code, category=parts[1], name=parts[2], composition=parts[3], page=item.get('page')))
    return rows


def expected_d(dispatch):
    f = _field_lines(dispatch)
    construction = dict(
        silhouette=f.get('silhouette', '待确认'),
        closure=f.get('closure', '待确认'),
        sweatband=f.get('sweatband', '待确认'))
    brim = dict(type=f.get('brim type', f.get('brim', '待确认')))
    rows = _bom_rows_from_context(dispatch)
    materials = []
    for r in rows:
        materials.append(dict(category=r['category'], name=f"{r['rowKey']} · {r['name']}",
                              rowKey=r['rowKey'], refs=[r['evidence']]))
    if not materials:
        material = f.get('main fabric', f.get('material', '待确认'))
        eid = next((x.get('id') for x in _context_items(dispatch) if isinstance(x, dict) and str(x.get('id', '')).startswith('F-material')), None) or (_evidence_ids(dispatch)[0] if _evidence_ids(dispatch) else 'P1')
        materials = [dict(category='Main Fabric', name=material, refs=[eid])]
    return construction, brim, materials, f


def agent_d(dispatch, options=None):
    construction, brim, materials, f = expected_d(dispatch)
    issues = []
    for key, value, label in [('silhouette', construction['silhouette'], 'construction.silhouette'),
                              ('closure', construction['closure'], 'construction.closure'),
                              ('sweatband', construction['sweatband'], 'construction.sweatband'),
                              ('brim', brim['type'], 'brim.type')]:
        if value in ('', '待确认', None):
            issues.append(f'missing {label} 待确认')
    for i, m in enumerate(materials):
        if not m['name'] or re.search(r'待确认|(?<![A-Za-z0-9])(?:TBD|X{3,}|FPO)(?![A-Za-z0-9])', str(m['name']), re.I):
            issues.append(f"missing materials.{i}.name 待确认（{m.get('rowKey') or m['category']}）")
    refs = []
    for item in _context_items(dispatch):
        if isinstance(item, dict) and item.get('id'):
            refs.append(item['id'])
    refs = refs or list(_evidence_ids(dispatch))
    out = dict(construction=construction, brim=brim, materials=materials, refs=refs, rules=['K1-03'],
               stitching=[dict(note=f['stitch type'])] if f.get('stitch type') else [],
               packaging=dict(method=f['packing method']) if f.get('packing method') else {},
               quality=dict(standard=f['quality standard']) if f.get('quality standard') else {},
               notes='合成 mock D 岗：仅从 BOM/结构证据汇总，占位值不补造合格值。')
    return dict(output=out, issues=issues, status='done', finalDecision='REVIEW',
                nextActionForHuman='D 岗结构物料核对完成（合成）；占位/缺失项须人工补齐。')


def agent_q(dispatch, options=None):
    prior = _prior_outputs(dispatch)
    rows, names = _color_rows_from_context(dispatch)
    expected_logos = _logo_rows_from_context(dispatch)
    expected_construction, expected_brim, expected_materials, _ = expected_d(dispatch)
    discrepancies = []
    target = None

    b_rows = {}
    for out in prior['B']:
        for g in out.get('groups', []):
            b_rows.setdefault(g.get('name'), set()).add(
                (g.get('rows') and g['rows'][0].get('part') if False else None))
    actual_b = {}
    for out in prior['B']:
        for g in out.get('groups', []):
            actual_b.setdefault(g.get('name'), []).extend(g.get('rows', []))
    for gi in sorted(rows):
        name = names.get(gi, f'COLOUR WAY {gi}')
        got = {(r.get('part'), r.get('colorName'), r.get('colorCode')) for r in actual_b.get(name, [])}
        want = {(r['part'], r['colorName'], r['colorCode']) for r in rows[gi]}
        missing = [r for r in rows[gi] if (r['part'], r['colorName'], r['colorCode']) not in got]
        extra = [r for r in actual_b.get(name, []) if (r.get('part'), r.get('colorName'), r.get('colorCode')) not in want]
        if missing:
            discrepancies.append('B 配色组 ' + name + ' 缺少行: ' + '; '.join(f"{r['part']} {r['colorName']} {r['colorCode']}" for r in missing))
            target = target or 'B'
        if extra:
            discrepancies.append('B 配色组 ' + name + ' 存在无法回查原稿的行')
            target = target or 'B'

    c_logos = []
    for out in prior['C']:
        c_logos += out.get('logos', [])
    if expected_logos:
        if len(c_logos) != len(expected_logos):
            discrepancies.append(f'C 图案数量不符: 期望 {len(expected_logos)}，回执 {len(c_logos)}')
            target = target or 'C'
        else:
            for want, got in zip(expected_logos, c_logos):
                # 原稿尺寸缺失/待确认时 C 岗会用合成占位尺寸参与校验，Q 只比对可解析的原稿尺寸。
                w_ok, h_ok = _dim_usable(want['width']), _dim_usable(want['height'])
                if (str(got.get('logoId')) != want['logoId'] or
                        str(got.get('position')) != want['position'] or
                        str(got.get('process')) != want['process'] or
                        (w_ok and str(got.get('rawWidth')) != want['width']) or
                        (h_ok and str(got.get('rawHeight')) != want['height'])):
                    discrepancies.append(f"C 图案 {want['logoId']} 与原稿证据不一致")
                    target = target or 'C'
                    break

    d_mats = []
    for out in prior['D']:
        d_mats += out.get('materials', [])
    expected_keys = [r['rowKey'] for r in _bom_rows_from_context(dispatch)]
    if expected_keys:
        got_keys = [str(m.get('rowKey') or '') for m in d_mats]
        if got_keys != expected_keys:
            discrepancies.append(f"D 物料行不符: 期望 {expected_keys}，回执 {got_keys}")
            target = target or 'D'
        for want, got in zip(_bom_rows_from_context(dispatch), d_mats):
            if '待确认' not in want['name'] and str(got.get('name')) != f"{want['rowKey']} · {want['name']}":
                discrepancies.append(f"D 物料 {want['rowKey']} 名称与原稿不一致")
                target = target or 'D'
                break

    issues = []
    checks = ['A 款式索引与页域', 'B 配色行覆盖与重复', 'C 图案数量/标注/尺寸换算', 'D BOM 与结构物料']
    all_logos = []
    for out in prior['C']:
        all_logos += out.get('logos', [])
    if any(l.get('approvalRequired') for l in all_logos):
        checks.append('C 超限尺寸独立复核')
        issues.append('approval 图案超限已保留警示，仅提示人工知悉，不代表审批通过')
    out_refs = []
    for item in _context_items(dispatch):
        if isinstance(item, dict) and item.get('id'):
            out_refs.append(item['id'])
    out_refs = list(dict.fromkeys(out_refs)) or ['P1']
    if discrepancies:
        issues.append(f"review Q 岗定向退回 {target}：{'；'.join(discrepancies)[:180]}")
        out = dict(checks=checks, discrepancies=discrepancies, target=target, refs=out_refs,
                   rules=['K1-01', 'K1-02', 'K1-03', 'K1-04', 'K1-06'],
                   notes='合成 mock Q 岗：发现差异仅定向退回，不代签/不审批/不写订单。')
        return dict(output=out, issues=issues, status='return', finalDecision='RETURN',
                    nextActionForHuman=f'Q 岗定向退回 {target}（合成）；请按差异补查后重新提交并由 Q 复核。')
    out = dict(checks=checks, discrepancies=[], target=None, refs=out_refs,
               rules=['K1-01', 'K1-02', 'K1-03', 'K1-04', 'K1-06'],
               notes='合成 mock Q 岗：未发现差异；仅表示岗位复核完成，最终确认/审批/锁库仍由人工执行。')
    return dict(output=out, issues=issues, status='done', finalDecision='REVIEW',
                nextActionForHuman='Q 岗复核通过（合成）；请进入人工复核台确认、补商务、锁定并导出。')


AGENTS = {'A': agent_a, 'B': agent_b, 'C': agent_c, 'D': agent_d, 'Q': agent_q}
