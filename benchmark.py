"""Local classroom benchmark. No cloud calls. Never use labels as parser input."""
from verify import FILES
from engine import *
import sys,hashlib
# Expected visible substrings, no unit conversion in the scoring function.
GOLD={
'AS26CCLSP017':dict(itemNumber='AS26CCLSP017',styleName='U UBSP BUCKET',silhouette='bucket',closure='closure',sweatband='62584799',material='nylon',decoration='screen print'),
'RAM4004F26':dict(itemNumber='RAM4004F26',styleName='COMMUTER CAP1',silhouette='cap',closure='hook/ loop',sweatband='62714503',material='70041114',decoration='embroidery',stitching='seam tape'),
'FW26AOCA802':dict(itemNumber='FW26AOCA802',styleName='BUCKET HAT CARE BEARS',silhouette='bucket',closure='velcro',material='twill',decoration='embroidered')}
COLOR={'AS26CCLSP017':['AF45','095A'],'RAM4004F26':['095A','AETE'],'FW26AOCA802':['A0TF']}
def norm(s):return re.sub(r'\s+','',str(s).lower())
def test(key,mode,model):
    path=next(p for p in FILES if p.name.startswith(key))
    start=time.monotonic()
    with pdf.open(path) as doc:
        original=' '.join(p.get_text() for p in doc)
        if mode=='whole':
            calls=[];values={}
            for p in doc:
                answer,usage=infer(render(p,side=1080),model)
                calls.append(dict(tokens=usage,answer=answer))
                for k,v in answer.items():
                    if v and k not in values:values[k]=v
            colors=None
        else:
            data=parse(path,range(1,len(doc)+1),True,model)
            calls=data['calls']
            if model and (len(calls)!=min(2,len(doc))):raise RuntimeError(str([p['alerts'] for p in data['pages']]))
            values={k:f['value'] for k,f in data['draft']['fields'].items()}
            colors=[c['rows'][0]['value'] if c['rows'] else '' for c in data['draft']['colors']]
    gold=GOLD[key]
    found=[k for k in gold if values.get(k)]
    correct=[k for k in found if norm(gold[k]) in norm(values[k])]
    unsupported=[k for k in found if norm(values[k]) not in norm(original)]
    return dict(sample=key,mode=mode,model=model,seconds=round(time.monotonic()-start,2),expected=len(gold),
        filled=len(found),correct=len(correct),unsupported=len(unsupported),values=values,missing=[k for k in gold if k not in correct],
        evidenceHits=sum(norm(g) in norm(original) for g in gold.values()),associations=None if colors is None else
        sum(i<len(colors) and c in colors[i] for i,c in enumerate(COLOR[key])),expectedLinks=len(COLOR[key]),
        tokens=[sum(c['tokens'][i] for c in calls) for i in (0,1)],apiCostCNY=0,calls=calls)

if __name__=='__main__':
    for size in sys.argv[1:] or ['native']:
        for mode in (['structured'] if size=='native' else ['whole','structured']):
            for key in GOLD:
                out=Path(f'.local/bench-{size}-{mode}-{key}.json')
                if out.exists():continue
                r=test(key,mode,'' if size=='native' else 'qwen3-vl:'+size)
                out.write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
                print(size,mode,key,r['seconds'],r['correct'],r['expected'],flush=True)

