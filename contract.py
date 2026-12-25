import re,json
from datetime import date
from decimal import Decimal as D
from jsonschema import validate
from engine import UNKNOWN, KEYS

def clean(v):
    s=str(v or '').strip()
    return UNKNOWN if not s or re.search(r'(?i)\b(?:X{3,}|TBD|FPO)\b',s) else s

def inches(raw):
    if clean(raw)==UNKNOWN:return None
    m=re.fullmatch(r'(?:(\d+)\s+)?(\d+(?:[.,]\d+)?)(?:/([1-9]\d*))?\s*(mm|cm|inch(?:es)?|in|["″])',raw.strip(),re.I)
    if not m or (m[1] and not m[3]): raise ValueError('尺寸请注明 mm、cm 或 in，包括分数英寸')
    v=D(m[1] or 0)+D(m[2].replace(',','.'))/D(m[3] or 1)
    if not 0<v<10000: raise ValueError('尺寸超出有效范围')
    return v/{'mm':D('25.4'),'cm':D('2.54')}.get(m[4].lower(),D(1))

def thousands(raw):
    """把逗号读作千分位时的英寸值，用于识别 1,000 mm 这类歧义写法；非歧义返回 None。"""
    if not isinstance(raw,str):return None
    m=re.fullmatch(r'\s*(\d{1,3}),(\d{3})\s*(mm|cm|inch(?:es)?|in|["″])\s*',raw,re.I)
    if not m:return None
    return D(m[1]+m[2])/{'mm':D('25.4'),'cm':D('2.54')}.get(m[3].lower(),D(1))

def logo(raw):
    w,h=map(inches,[raw['width'],raw['height']])
    position=clean(raw['position'])
    if position.upper() in ('ARTWORK','EXECUTION'): position=UNKNOWN
    alt=[thousands(raw.get(k)) for k in ('width','height')]
    # K1-06：长度 token 的逗号按欧式小数读（如 14,481 mm = 14.481 mm；49,085 mm = 49.085 mm）。
    # K1-04：approvalRequired 只按未舍入英寸「宽 > 3.00 或 高 > 1.75」判定（等号不触发）。
    # 千分位歧义只在 notes / 待核对提示里提醒复核，不改变 approvalRequired（平台订单契约校验同此口径）。
    raw_w=raw.get('rawWidth') or raw['width'] or UNKNOWN
    raw_h=raw.get('rawHeight') or raw['height'] or UNKNOWN
    notes=f"原稿 {raw_w or UNKNOWN} × {raw_h or UNKNOWN}，方向须复核"
    if any(a is not None for a in alt):notes+='；含逗号数值已按欧式小数解析，若为千分位请改为规范写法'
    raw_colors=raw.get('colors','')
    if isinstance(raw_colors,list):
        colors=[clean(c) for c in raw_colors if str(c).strip()]
    else:
        colors=[clean(c) for c in re.split('[，,、]',str(raw_colors)) if c.strip()]
    return dict(position=position,process=clean(raw['process']),logoId=clean(raw.get('logoId')),
                rawWidth=raw_w,rawHeight=raw_h,width=float(w) if w else None,height=float(h) if h else None,unit='inch',
                colors=colors,approvalRequired=bool((w and w>3) or (h and h>D('1.75'))),
                refs=list(raw.get('refs') or []),notes=notes)

BIZ=['sourceOrderNo','customerPoNumber','customerName','quantity','unitPrice','requestedShipDate','uom','orderDate']
PATHS=dict(silhouette='construction.silhouette',closure='construction.closure',sweatband='construction.sweatband',
           brim='brim.type',material='materials',decoration='logos',packaging='packaging.method',quality='quality.standard')

def initial(d):
    return dict(values={k:v['value'] for k,v in d['fields'].items()},choice=0,colorway='',logos=d['logos'],
                colors=[c['rows'] for c in d['colors']],business={k:'' for k in BIZ},approved=False,checked=False,images={})

def issues(d,edit):
    result=[]
    for k,f in d['fields'].items():
        if clean(edit['values'][k])==UNKNOWN:result.append(k+' 待确认')
        elif f['score']<.85 and edit['values'][k]==f['value']:result.append(k+' '+f['state']+'，置信度低于 0.85')
    result += ['第'+i.split('.')[0]+'页 疑似笔误或占位符 '+s for i,s in d['notes']]
    if not edit['logos']: result.append('Logo 未核明')
    for i,l in enumerate(edit['logos'],1):
        g=logo(l)
        for key,label in [('position','部位'),('process','工艺'),('logoId','图案编号'),('colors','颜色')]:
            if not g[key] or g[key]==UNKNOWN or UNKNOWN in g[key]: result.append(f'Logo {i} {label}待确认')
        if g['approvalRequired']:result.append(f'Logo {i} 超限，需审批')
        if '逗号' in g['notes']:result.append(f'Logo {i} 尺寸含逗号，已按欧式小数解析，请复核')
        if None in (g['width'],g['height']):result.append(f'Logo {i} 尺寸不完整')
    return result

string={'type':'string','minLength':1}
line_schema={'type':'object','required':['lineNumber','itemNumber','styleName','quantity','uom','colorway','unitPrice','logos','colors','materials','stitching'],
 'properties':{**{k:string for k in ['lineNumber','itemNumber','styleName','colorway','uom']},'quantity':{'type':'integer','minimum':1},
 'unitPrice':{'type':'number','minimum':0},**{k:{'type':'array'} for k in ['logos','colors','materials','stitching']}}}
SCHEMA={'type':'object','required':['schemaVersion','sourceSystem','sourceTaskId','order','warnings','parsedAt'],
 'properties':{'schemaVersion':{'const':'1.0'},'sourceSystem':{'const':'ai-colorway-parser'},'sourceTaskId':string,
 'warnings':{'type':'array','items':string},'parsedAt':string,'order':{'type':'object','required':['sourceOrderNo','lines'],
 'properties':{'sourceOrderNo':string,'lines':{'type':'array','minItems':1,'maxItems':200,'items':line_schema}}}}}

def _fallback_evidence(d):
    """无集成台账时，由本地 draft 生成最小可追溯证据，保证平台契约可独立校验。"""
    ev=[];localmap={}
    def add(eid,refs,text):
        page=1
        for r in refs or []:
            p=str(r).split('.')[0]
            if p.isdigit():page=int(p);break
        for r in refs or []:localmap.setdefault(r,[]).append(eid)
        ev.append(dict(id=eid,page=page,region='draft '+eid,text=str(text or '').strip() or '（无文本）',method='text'))
    for k,f in (d.get('fields') or {}).items():
        if f.get('value') or f.get('refs'):add('EF-'+k,f.get('refs'),f.get('value') or k)
    for gi,g in enumerate(d.get('colors') or [],1):
        for ri,row in enumerate(g.get('rows') or [],1):
            add(f'EC{gi}-{ri}',row.get('refs'),f"{row.get('part','')}: {row.get('value','')}")
    for li,l in enumerate(d.get('logos') or [],1):
        add(f'EL{li}',l.get('refs'),f"{l.get('position','')} {l.get('process','')} {l.get('width','')} {l.get('height','')}")
    if not ev:add('EF-page1',[], 'draft')
    return ev,localmap

def _evidence_ctx(task,d):
    integ=task.get('_integration') or {}
    evlist=integ.get('evidence')
    if isinstance(evlist,list) and evlist:
        clean_ev=[];evdict={}
        for e in evlist:
            if not isinstance(e,dict):continue
            item={k:e.get(k) for k in ('id','page','region','text','method')}
            if not item['id'] or item['id'] in evdict:continue
            clean_ev.append(item);evdict[item['id']]=item
        if evdict:
            localmap={}
            for eid,m in (integ.get('mapping') or {}).items():
                if eid not in evdict or not isinstance(m,dict):continue
                for r in m.get('localRefs') or []:
                    localmap.setdefault(r,[]).append(eid)
            return clean_ev,evdict,localmap
    evlist,localmap=_fallback_evidence(d)
    return evlist,{e['id']:e for e in evlist},localmap

def _pick_refs(local_refs,localmap,evdict,pred=None,fallback=None):
    picked=[]
    for r in local_refs or []:
        for eid in localmap.get(r,[]):
            if eid in evdict and (pred is None or pred(eid)) and eid not in picked:picked.append(eid)
    if not picked:
        for r in local_refs or []:
            for eid in localmap.get(r,[]):
                if eid in evdict and eid not in picked:picked.append(eid)
    if not picked and fallback in evdict:picked=[fallback]
    return picked

def export(task,edit):
    d=task['draft'];b=edit['business'];v={k:clean(edit['values'][k]) for k in KEYS}
    integ=task.get('_integration') or {};plat=integ.get('platform') or {}
    evlist,evdict,localmap=_evidence_ctx(task,d)
    if not evdict:raise ValueError('缺少可追溯证据')
    first_eid=next(iter(evdict))
    if UNKNOWN in (v['itemNumber'],v['styleName'],clean(edit['colorway'])):raise ValueError('请补全款号、款式名与目标配色')
    if any(clean(b[k])==UNKNOWN for k in BIZ):raise ValueError('请补全商务信息')
    if not re.fullmatch(r'[1-9]\d{0,7}',b['quantity']):raise ValueError('数量应为正整数')
    if not re.fullmatch(r'\d{1,8}(?:\.\d{1,2})?',b['unitPrice']):raise ValueError('单价应为非负数，最多两位小数')
    if date.fromisoformat(b['requestedShipDate'])<date.fromisoformat(b['orderDate']):raise ValueError('交期不能早于下单日期')
    if b['uom'] not in ['EA','PCS','DOZ']:raise ValueError('请核对数量单位')
    if d['colors'] and any(clean(c['value'])==clean(edit['colorway']) for i,rows in enumerate(edit['colors']) if i!=edit['choice'] for c in rows[:1]) and edit['colorway']!=next((c['value'] for c in edit['colors'][edit['choice']]),''):raise ValueError('目标配色和选中分组不一致')
    if not edit['checked']:raise ValueError('请完成原稿对照复核')
    warnings=issues(d,edit)+task.get('alerts',[])
    # 图案：保留原始尺寸 string、协议证据 refs 与说明，便于平台契约与主控归档逐项一致。
    logos=[]
    for i,l in enumerate(edit['logos']):
        g=logo(l)
        prefix_pred=lambda eid:bool(re.fullmatch(r'L\d+',eid) or re.fullmatch(r'EL\d+',eid))
        g['refs']=_pick_refs(l.get('refs'),localmap,evdict,prefix_pred,f'F-{k}' if False else ('F-decoration' if 'F-decoration' in evdict else ('EF-decoration' if 'EF-decoration' in evdict else first_eid)))
        if not g['refs']:g['refs']=[first_eid]
        logos.append(g)
    if any(l['approvalRequired'] for l in logos) and not edit['approved']:raise ValueError('尺寸超限，须勾选已复核并保留审批提示')
    choice=edit['choice']
    if not 0<=choice<max(1,len(d['colors'])): raise ValueError('配色索引无效')
    if d['colors'] and any(i!=choice and c.get('swatch') and clean(edit['colorway'])==c['name'] for i,c in enumerate(d['colors'])):
        raise ValueError('请点击对应的原稿配色，避免混用部位明细')
    colors=[]
    color_rows=edit['colors'][choice] if d['colors'] else edit.get('manualColors',[])
    for row in color_rows:
        m=re.fullmatch(r'(.+?)\s+([A-Z0-9]{4})(?:\s+\(.*\))?',row['value'].strip())
        part=clean(row['part'])
        name=clean(m[1] if m and ('colorCode' not in row or m[2]==row['colorCode']) else row.get('colorName',row['value']))
        code=clean(row.get('colorCode',m[2] if m else ''))
        if UNKNOWN in (part,name,code):warnings.append(f'配色第 {len(colors)+1} 行部位、颜色或色号待确认')
        pred=lambda eid:bool(re.fullmatch(r'C\d+-R\d+',eid) or re.fullmatch(r'EC\d+-\d+',eid))
        refs=_pick_refs(row.get('refs'),localmap,evdict,pred,None)
        if not refs:
            group_refs=row.get('refs') or []
            refs=_pick_refs(group_refs,localmap,evdict,None,None)
        if not refs:refs=[first_eid]
        item=dict(position=part,part=part,colorName=name,colorCode=code,refs=refs)
        mat=clean(row.get('material'))
        if mat!=UNKNOWN:item['material']=mat
        colors.append(item)
    if not colors:warnings.append('缺少部位配色')
    q=int(b['quantity']);price=D(b['unitPrice'])
    # 物料：协作结果优先原样保留；人工修改主面料时重建首行，不静默沿用旧物料。
    mapped_material=(plat.get('values') or {}).get('material')
    if isinstance(plat.get('materials'),list) and plat['materials'] and edit['values'].get('material')==mapped_material:
        materials=json.loads(json.dumps(plat['materials'],ensure_ascii=False))
    else:
        if isinstance(plat.get('materials'),list) and plat['materials'] and mapped_material is not None:
            materials=json.loads(json.dumps(plat['materials'],ensure_ascii=False))
            for item in materials:
                if item.get('rowKey')=='M1' or item.get('category','').lower().startswith('main'):
                    old_code=item.get('rowKey')
                    item.pop('rowKey',None)
                    item['name']=(old_code+' · '+v['material']) if old_code and old_code not in v['material'] else v['material']
                    break
        else:
            labels={'material':'Main Fabric','sweatband':'Sweatband','closure':'Closure'}
            materials=[]
            for k in ['material','sweatband','closure']:
                if v[k]==UNKNOWN:continue
                pred=lambda eid,k=k:bool(eid in ('F-'+k,'EF-'+k) or eid.startswith('BOM-'))
                refs=_pick_refs((d.get('fields') or {}).get(k,{}).get('refs'),localmap,evdict,pred,('F-'+k if 'F-'+k in evdict else ('EF-'+k if 'EF-'+k in evdict else first_eid)))
                materials.append(dict(category=labels[k],name=v[k],refs=refs or [first_eid]))
    # 结构/帽檐/缝制：平台协作产出未被人为修改时保持与 D 岗输出逐字段一致。
    pv=plat.get('values') or {}
    same_struct=isinstance(plat.get('construction'),dict) and isinstance(plat.get('brim'),dict) and all(
        edit['values'].get(k)==pv.get(k) for k in ['silhouette','closure','sweatband','brim'])
    if same_struct:
        construction=json.loads(json.dumps(plat['construction'],ensure_ascii=False))
        brim=json.loads(json.dumps(plat['brim'],ensure_ascii=False))
    else:
        construction={k:v[k] for k in ['silhouette','closure','sweatband']}
        brim=dict(type=v['brim'])
    manual=['order.'+('lines.0.' if k in ['quantity','unitPrice','uom'] else '')+k for k in BIZ]
    manual.append('order.lines.0.colorway')
    for k in KEYS:
        if edit['values'][k]!=d['fields'][k]['value']:
            manual.append('order.lines.0.'+PATHS.get(k,k))
    for key in ['colors','logos']:
        if edit[key]!=initial(d)[key] or (key=='colors' and edit.get('manualColors')):
            if 'order.lines.0.'+key not in manual:manual.append('order.lines.0.'+key)
    manual=list(dict.fromkeys(manual))
    conf=[dict(field='lines.0.'+PATHS.get(k,k),confidence=f['score']) for k,f in d['fields'].items()]
    low=[c['field'] for c in conf if c['confidence']<.85]
    if low and not any('低' in z for z in warnings):
        warnings.append('低置信字段：'+','.join(low))
    score=round(sum(f['confidence'] for f in conf)/len(conf),3) if conf else 0
    line=dict(lineNumber='00010',itemNumber=v['itemNumber'],styleName=v['styleName'],colorway=clean(edit['colorway']),
        quantity=q,uom=b['uom'],unitPrice=float(price),sizes=[],colors=colors,logos=logos,
        construction=construction,brim=brim,materials=materials,
        stitching=[] if v['stitching']==UNKNOWN else [dict(note=v['stitching'])],packaging=dict(method=v['packaging']),
        quality=dict(standard=v['quality']),confidence=dict(overall=score,fields=conf),attachments=[])
    order={k:b[k] for k in BIZ if k not in ['quantity','unitPrice','uom']}
    order.update(lines=[line],totalQty=q,totalAmount=float(price*q))
    field_evidence={k:dict(refs=f['refs'],original=f['value'],state=f['state']) for k,f in d['fields'].items()}
    out=dict(schemaVersion='1.0',sourceSystem='ai-colorway-parser',sourceTaskId=task['id'],parsedAt=task['parsedAt'],
             confidence=score,warnings=warnings,order=order,rawPayload=dict(
             checked=True,approved=bool(edit['approved']),manualOverrideFields=manual,evidence=evdict,
             selectedColor=choice,decoration=v['decoration'],imageReview=edit['images'],logoEvidence=d['logos'],
             colorEvidence=d['colors'][choice]['rows'] if d['colors'] else [],fieldEvidence=field_evidence))
    if d['colors'] and d['colors'][choice].get('swatch'):
        out['rawPayload']['originalColorway']=d['colors'][choice]['name']
    validate(out,SCHEMA)
    if len(json.dumps(out,ensure_ascii=False,indent=2).encode())>2000000:raise ValueError('超过平台 2 MB 限制')
    return out
