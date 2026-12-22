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

def logo(raw):
    w,h=map(inches,[raw['width'],raw['height']])
    return dict(position=clean(raw['position']),process=clean(raw['process']),logoId=clean(raw.get('logoId')),
                width=float(w) if w else None,height=float(h) if h else None,unit='inch',colors=[clean(c) for c in re.split('[，,、]',raw.get('colors','')) if c.strip()],
                approvalRequired=bool((w and w>3) or (h and h>D('1.75'))),
                notes=f"原稿 {raw['width'] or UNKNOWN} × {raw['height'] or UNKNOWN}，方向须复核")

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

def export(task,edit):
    d=task['draft'];b=edit['business'];v={k:clean(edit['values'][k]) for k in KEYS}
    if UNKNOWN in (v['itemNumber'],v['styleName'],clean(edit['colorway'])):raise ValueError('请补全款号、款式名与目标配色')
    if any(clean(b[k])==UNKNOWN for k in BIZ):raise ValueError('请补全商务信息')
    if not re.fullmatch(r'[1-9]\d{0,7}',b['quantity']):raise ValueError('数量应为正整数')
    if not re.fullmatch(r'\d{1,8}(?:\.\d{1,2})?',b['unitPrice']):raise ValueError('单价应为非负数，最多两位小数')
    if date.fromisoformat(b['requestedShipDate'])<date.fromisoformat(b['orderDate']):raise ValueError('交期不能早于下单日期')
    if b['uom'] not in ['EA','PCS','DOZ']:raise ValueError('请核对数量单位')
    if d['colors'] and any(clean(c['value'])==clean(edit['colorway']) for i,rows in enumerate(edit['colors']) if i!=edit['choice'] for c in rows[:1]) and edit['colorway']!=next((c['value'] for c in edit['colors'][edit['choice']]),''):raise ValueError('目标配色和选中分组不一致')
    if not edit['checked']:raise ValueError('请完成原稿对照复核')
    warnings=issues(d,edit)+task.get('alerts',[])
    logos=[logo(l) for l in edit['logos']]
    if any(l['approvalRequired'] for l in logos) and not edit['approved']:raise ValueError('尺寸超限，须勾选已复核并保留审批提示')
    choice=edit['choice']
    if not 0<=choice<max(1,len(d['colors'])): raise ValueError('配色索引无效')
    if d['colors'] and any(i!=choice and c.get('swatch') and clean(edit['colorway'])==c['name'] for i,c in enumerate(d['colors'])):
        raise ValueError('请点击对应的原稿配色，避免混用部位明细')
    colors=[]
    for row in (edit['colors'][choice] if d['colors'] else edit.get('manualColors',[])):
        m=re.fullmatch(r'(.+?)\s+([A-Z0-9]{4})(?:\s+\(.*\))?',row['value'].strip())
        part=clean(row['part'])
        name=clean(m[1] if m and ('colorCode' not in row or m[2]==row['colorCode']) else row['value'])
        code=clean(row.get('colorCode',m[2] if m else ''))
        if UNKNOWN in (part,name,code):warnings.append(f'配色第 {len(colors)+1} 行部位、颜色或色号待确认')
        colors.append(dict(position=part,part=part,role='主色' if re.match(r'^(body( color)?\s*1?\s*(#10)?|main|crown)$',row['part'],re.I) else '配色',colorName=name,colorCode=code,material=clean(row.get('material'))))
    if not colors:warnings.append('缺少部位配色')
    q=int(b['quantity']);price=D(b['unitPrice'])
    evidence={k:dict(refs=f['refs'],original=f['value'],state=f['state']) for k,f in d['fields'].items()}
    manual=['order.'+('lines.0.' if k in ['quantity','unitPrice','uom'] else '')+k for k in BIZ]
    manual.append('order.lines.0.colorway')
    for k in KEYS:
        if edit['values'][k]!=d['fields'][k]['value']:
            manual.append('rawPayload.decoration' if k=='decoration' else 'order.lines.0.'+PATHS.get(k,k))
    for key in ['colors','logos']:
        if edit[key]!=initial(d)[key] or (key=='colors' and edit.get('manualColors')):
            if 'order.lines.0.'+key not in manual:manual.append('order.lines.0.'+key)
    conf=[dict(field='lines.0.'+PATHS.get(k,k),confidence=f['score']) for k,f in d['fields'].items()]
    score=round(sum(f['confidence'] for f in conf)/len(conf),3)
    line=dict(lineNumber='00010',itemNumber=v['itemNumber'],styleName=v['styleName'],colorway=clean(edit['colorway']),
        quantity=q,uom=b['uom'],unitPrice=float(price),sizes=[],colors=colors,logos=logos,
        construction={k:v[k] for k in ['silhouette','closure','sweatband']},brim=dict(type=v['brim']),
        materials=[dict(category=k,name=v[k]) for k in ['material','sweatband','closure'] if v[k]!=UNKNOWN],
        stitching=[] if v['stitching']==UNKNOWN else [dict(note=v['stitching'])],packaging=dict(method=v['packaging']),
        quality=dict(standard=v['quality']),confidence=dict(overall=score,fields=conf),attachments=[])
    order={k:b[k] for k in BIZ if k not in ['quantity','unitPrice','uom']}
    order.update(lines=[line],totalQty=q,totalAmount=float(q*price))
    out=dict(schemaVersion='1.0',sourceSystem='ai-colorway-parser',sourceTaskId=task['id'],parsedAt=task['parsedAt'],
             confidence=score,warnings=warnings,order=order,rawPayload=dict(manualOverrideFields=manual,evidence=evidence,
             selectedColor=choice,decoration=v['decoration'],imageReview=edit['images'],logoEvidence=d['logos'],
             colorEvidence=d['colors'][choice]['rows'] if d['colors'] else []))
    if d['colors'] and d['colors'][choice].get('swatch'):
        out['rawPayload']['originalColorway']=d['colors'][choice]['name']
    validate(out,SCHEMA)
    if len(json.dumps(out,ensure_ascii=False,indent=2).encode())>2000000:raise ValueError('超过平台 2 MB 限制')
    return out

