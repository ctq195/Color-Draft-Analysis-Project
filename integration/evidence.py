"""把 engine.parse 的页面对象转换为联合协议证据，并保留协议 ID ↔ 本地对象 ID 双映射。"""
from __future__ import annotations
import json
from pathlib import Path

FIELD_LABELS = {
    'itemNumber': '款号', 'styleName': '款式名称', 'silhouette': '帽型', 'closure': '后扣',
    'sweatband': '汗带', 'brim': '帽檐类型', 'material': '主面料', 'decoration': '装饰工艺',
    'packaging': '包装方式', 'stitching': '车缝工艺', 'quality': '质检标准',
}


def _box_union(objs):
    if not objs:
        return None
    return [min(o['box'][0] for o in objs), min(o['box'][1] for o in objs),
            max(o['box'][2] for o in objs), max(o['box'][3] for o in objs)]


def evidence_from_parser(task_id, meta, data_dir):
    """读取已保存页面证据。返回 (protocol_evidence, mapping, page_numbers)。

    protocol_evidence 每项严格只有 id/page/region/text/method 五个字段，可直接进入
    dispatch/context 与 workflow/evidence；本地映射单独保存，避免把内部 id 泄漏进协议。
    """
    data_dir = Path(data_dir)
    folder = data_dir / (meta.get('evidenceDir') or '')
    pages = []
    for summary in meta.get('overview', []):
        path = folder / f"{summary['page']}.json"
        if path.is_file():
            pages.append(json.loads(path.read_text(encoding='utf8')))
    pages.sort(key=lambda p: p['page'])
    if not pages:
        raise ValueError('尚无页面证据，请先完成解析')
    obj_by_id = {}
    for p in pages:
        for o in p.get('objects', []):
            obj_by_id[o['id']] = o

    evidence = []
    mapping = {}
    used = set()

    def add(eid, page, region, text, local_refs, kind, method='text', box=None):
        if eid in used:
            raise ValueError('证据 ID 重复: ' + eid)
        used.add(eid)
        text = str(text or '').strip() or '（该对象无可用文本，需人工核对原稿）'
        evidence.append(dict(id=eid, page=int(page), region=region, text=text, method=method))
        mapping[eid] = dict(localRefs=list(local_refs), box=box, kind=kind, page=int(page))

    # 1) 页级索引：A 岗必须逐页引用；也作为重取证时新增的证据粒度。
    for p in pages:
        texts = [o for o in p.get('objects', []) if o['kind'] == 'text' and o.get('text')]
        page_text = '\n'.join(o['text'] for o in texts) or '该页无文本层；图像内容未作可见性判断，需人工核对。'
        add(f"P{p['page']}", p['page'], f"第{p['page']}页 全页文本索引",
            page_text, [o['id'] for o in texts], 'page',
            'ocr' if texts and all(o.get('source') == 'OCR' for o in texts) else 'text')

    # 2) 结构化字段证据（保留原对象文本，供各岗独立判断）。
    d = meta.get('draft') or {}
    for key, f in (d.get('fields') or {}).items():
        refs = list(f.get('refs') or [])
        objs = [obj_by_id[r] for r in refs if r in obj_by_id]
        value = (f.get('value') or '').strip()
        if not objs and not value:
            continue
        text = '\n'.join(o['text'] for o in objs if o.get('text')) or value
        page = objs[0]['page'] if objs else int(refs[0].split('.')[0]) if refs and refs[0].split('.')[0].isdigit() else pages[0]['page']
        add(f"F-{key}", page, f"字段 · {FIELD_LABELS.get(key, key)}",
            text, [o['id'] for o in objs], 'field',
            'ocr' if objs and all(o.get('source') == 'OCR' for o in objs) else 'text',
            _box_union(objs))

    # 3) 配色组与逐行证据。
    for gi, group in enumerate(d.get('colors') or [], 1):
        rows = group.get('rows') or []
        for ri, row in enumerate(rows, 1):
            refs = list(row.get('refs') or [])
            objs = [obj_by_id[r] for r in refs if r in obj_by_id]
            page = objs[0]['page'] if objs else int(refs[0].split('.')[0]) if refs else pages[0]['page']
            add(f"C{gi}-R{ri}", page, f"配色组 {gi} 第{ri}行 · {row.get('part', '')}",
                f"{row.get('part', '')}: {row.get('value', '')}", [o['id'] for o in objs], 'color_row',
                'text', _box_union(objs))
        grefs = []
        for row in rows:
            grefs += list(row.get('refs') or [])
        if group.get('ref'):
            grefs.insert(0, group['ref'])
        gobjs = [obj_by_id[r] for r in grefs if r in obj_by_id]
        page = gobjs[0]['page'] if gobjs else pages[0]['page']
        lines = [str(group.get('name', '配色'))] + [f"{r.get('part', '')}: {r.get('value', '')}" for r in rows]
        add(f"C{gi}", page, f"配色组 {gi} · {group.get('name', '')}",
            '\n'.join(lines), [o['id'] for o in gobjs], 'color_group', 'text', _box_union(gobjs))

    # 4) 图案证据。
    for li, logo in enumerate(d.get('logos') or [], 1):
        refs = list(logo.get('refs') or [])
        objs = [obj_by_id[r] for r in refs if r in obj_by_id]
        page = objs[0]['page'] if objs else pages[0]['page']
        extra = []
        if objs:
            page_obj = next((p for p in pages if p['page'] == page), None)
            # 吸附锚点用图案本体（排除可能已被 hydration 并入 refs 的 Logo ID/Colors 注解行），
            # 再统一吸附同列附近的注解行，避免注解在 refs 中时文本丢失或吸附窗口漂移。
            base_objs = [o for o in objs if not (o.get('text') or '').strip().startswith(('Logo ID:', 'Colors:'))]
            bx = _box_union(base_objs) or _box_union(objs)
            if page_obj and bx:
                seen = set()
                for o in page_obj.get('objects', []):
                    if o['kind'] != 'text' or o['id'] in seen:
                        continue
                    s = (o.get('text') or '').strip()
                    if not (s.startswith('Logo ID:') or s.startswith('Colors:')):
                        continue
                    ox0, oy0, ox1, oy1 = o['box']
                    # 只吸附本图案框附近（同列/同排）的 Logo ID/Colors 行，避免把相邻图案的标注混入。
                    if bx[0] - 60 <= ox0 and ox1 <= bx[2] + 60 and bx[1] - 10 <= oy0 and oy1 <= bx[3] + 100:
                        seen.add(o['id'])
                        extra.append(o)
        all_objs = list(objs) + [o for o in extra if o['id'] not in refs]
        text = f"{logo.get('position') or '待定位'} | {logo.get('process') or '待确认'} | {logo.get('width') or '待确认'} | {logo.get('height') or '待确认'}"
        if extra:
            text += '\n' + '\n'.join(o['text'].strip() for o in extra)
        add(f"L{li}", page, f"图案 {li} · {logo.get('position') or '待定位'}",
            text, [o['id'] for o in all_objs], 'logo', 'text', _box_union(all_objs))

    # 5) BOM 逐行证据（合成/真实文本表中的原始行）。
    bom_no = 0
    for p in pages:
        for o in p.get('objects', []):
            if o['kind'] != 'text':
                continue
            s = (o.get('text') or '').strip()
            if s.startswith('BOM ') and '|' in s:
                bom_no += 1
                parts = [x.strip() for x in s.split('|')]
                code = s.split()[1] if len(s.split()) > 1 else f'R{bom_no}'
                add(f"BOM-{bom_no}", p['page'], f"BOM 行 {code}",
                    s, [o['id']], 'bom', 'text', o.get('box'))

    pages_meta = [dict(page=p['page'], objects=len(p.get('objects', [])),
                       alerts=p.get('alerts', [])) for p in pages]
    return evidence, mapping, [p['page'] for p in pages], pages_meta


def write_evidence_bundle(run_dir, evidence, mapping, pages, pages_meta=None):
    run_dir = Path(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / 'evidence.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf8')
    (run_dir / 'evidence-map.json').write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding='utf8')
    return dict(evidence='evidence.json', mapping='evidence-map.json', pages=pages, pagesMeta=pages_meta or [])
