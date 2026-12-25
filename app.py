from contextlib import asynccontextmanager,closing
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
from threading import BoundedSemaphore
import json,sqlite3,os
from fastapi import FastAPI,HTTPException,UploadFile,Request
from fastapi.responses import FileResponse,Response,JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from engine import merge_candidates,fields,bom_material,parse,render,pdf,SEEN,ABSENT,TEXT,CONFLICT
from contract import export,initial,issues
from integration import api as integration_api, orchestrator as integration_orchestrator, protocol as integration_protocol
from integration.store import init_db as integration_init_db

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'.local'/'orders'
DATA.mkdir(exist_ok=True,parents=True)
DB=DATA/'desk.sqlite'
def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def dump(x):return json.dumps(x,ensure_ascii=False)
def db():
    con=sqlite3.connect(DB,timeout=8)
    con.row_factory=sqlite3.Row
    return con

def event(c,id,status,detail):
    c.execute('insert into events values(?,?,?,?)',(id,now(),status,dump(detail)))

@asynccontextmanager
async def life(app):
    global cpu,gpu
    with closing(db()) as c,c:
        c.executescript('''
        create table if not exists jobs(id text primary key,name text,count integer,status text,rev integer,meta text,edit text,output text,receipt text);
        create table if not exists events(id text,at text,status text,detail text);
        ''')
        for r in c.execute("select id from jobs where status='解析中'").fetchall():
            parse_failed(c,r['id'],'进程中断，可重试')
    cpu=ThreadPoolExecutor(2);gpu=ThreadPoolExecutor(1)
    integration_init_db(DB)
    integration_api.configure(DB,DATA)
    yield
    cpu.shutdown();gpu.shutdown()

app=FastAPI(lifespan=life,docs_url=None,redoc_url=None)
app.include_router(integration_api.router)
def env_list(name):
    return [x.strip() for x in os.environ.get(name,'').split(',') if x.strip()]
ALLOWED_HOSTS=list(dict.fromkeys(['127.0.0.1','localhost','testserver']+env_list('NOVA_ALLOWED_HOSTS')))
ALLOWED_ORIGINS=env_list('NOVA_ALLOWED_ORIGINS')
FRAME_ANCESTORS=(os.environ.get('NOVA_FRAME_ANCESTORS') or "'none'").strip()
# LangHub 已发布轻系统运行在不带 allow-same-origin 的 sandbox iframe（不透明来源）；浏览器 CSP 规定
# frame-ancestors 的任何来源（含 *）都无法匹配不透明祖先，因此在该宿主内嵌完整复核台必须显式设
# NOVA_FRAME_ANCESTORS=off 省略 frame-ancestors 指令（其余 CSP 指令保留）。默认仍为 'none'（禁止任何嵌入）。
CSP_BASE="default-src 'self'; img-src 'self' blob:; style-src 'self' 'unsafe-inline'"
CSP_POLICY=CSP_BASE if FRAME_ANCESTORS.lower()=='off' else CSP_BASE+'; frame-ancestors '+FRAME_ANCESTORS
app.add_middleware(TrustedHostMiddleware,allowed_hosts=ALLOWED_HOSTS)
@app.middleware('http')
async def guard(req:Request,next):
    origin=req.headers.get('origin',str(req.base_url).rstrip('/'))
    same_origin=origin==str(req.base_url).rstrip('/')
    if req.method=='POST' and (req.headers.get('x-desk')!='1' or not (same_origin or origin in ALLOWED_ORIGINS)):
        return Response(status_code=403)
    if req.method=='POST' and (not req.headers.get('content-length','').isdigit() or int(req.headers['content-length'])>51*1024**2):
        return Response(status_code=413)
    res=await next(req)
    res.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
        'Content-Security-Policy':CSP_POLICY})
    return res
if ALLOWED_ORIGINS:
    # 仅在显式配置白名单来源时启用跨域（供授权静态托管/轻系统 iframe 调用同一后端）；默认不开放。
    app.add_middleware(CORSMiddleware,allow_origins=ALLOWED_ORIGINS,allow_methods=['GET','POST','OPTIONS'],
        allow_headers=['Content-Type','X-Desk','Accept'],allow_credentials=False,max_age=600)

@app.get('/')
def home():return FileResponse(ROOT/'web/index.html')
app.mount('/ui',StaticFiles(directory=ROOT/'web'),name='ui')

def job(c,id):
    row=c.execute('select * from jobs where id=?',(id,)).fetchone()
    if not row: raise HTTPException(404,'无此任务')
    return dict(row)
def check(ok,reason):
    if not ok:raise HTTPException(422,reason)

@app.get('/jobs')
def listing():
    with closing(db()) as c:return [dict(r) for r in c.execute('select id,name,count,status,rev from jobs order by rowid desc')]

@app.post('/jobs')
def upload(file:UploadFile):
    raw=file.file.read(50*1024**2+1)
    check(len(raw)<=50*1024**2 and raw.startswith(b'%PDF-') and file.filename.lower().endswith('.pdf'),'只接受 50 MB 以内的 PDF')
    try:
        with pdf.open(stream=raw,filetype='pdf') as doc:
            check(not doc.needs_pass and 0<len(doc)<=120,'不支持加密文件或超过 120 页')
            n=len(doc)
            check(all(0<p.rect.width<16000 and 0<p.rect.height<16000 for p in doc),'页面尺寸异常')
    except (RuntimeError,ValueError):raise HTTPException(422,'PDF 无法打开')
    with closing(db()) as c,c:
        return dict(id=create_job(c,Path(file.filename).name,n,raw))

def create_job(c,name,n,raw):
    id='AI-'+uuid4().hex
    folder=DATA/id;folder.mkdir()
    (folder/'source.pdf').write_bytes(raw)
    c.execute('insert into jobs values(?,?,?, ?,0,?,?,?,?)',(id,name,n,'待解析','{}','{}','null','{}'))
    event(c,id,'待解析',dict(pages=n))
    return id

slots=BoundedSemaphore(6)
def parse_failed(c,id,reason):
    status='待复核' if 'draft' in json.loads(job(c,id)['meta']) else '解析失败'
    c.execute('update jobs set status=?,rev=rev+1 where id=?',(status,id))
    event(c,id,'解析失败',reason)

def work(id,pages,ocr,model,update=False):
    result=parse(DATA/id/'source.pdf',pages,ocr,model)
    # 原地重跑使用独立目录，成功提交 meta 后才切换页面证据。
    folder=DATA/id
    if update:
        result['evidenceDir']=uuid4().hex
        folder=folder/result['evidenceDir']
        folder.mkdir()
    overview=[]
    for p in result.pop('pages'):
        (folder/f"{p['page']}.json").write_text(dump(p),encoding='utf8')
        overview.append(dict(page=p['page'],alerts=p['alerts'],images=[o for o in p['objects'] if o['kind']=='image'],
                             vectors=sum(o['kind']=='vector' for o in p['objects']),texts=sum(o['kind']=='text' for o in p['objects'])))
    result.update(overview=overview,parsedAt=now(),id=id,alerts=[f"p{p['page']} {a}" for p in overview for a in p['alerts']])
    if any(p['images'] for p in overview):result['alerts'].append('含嵌入图，图意及归属须复核')
    return result

def merge_review(previous,edited,result):
    new=initial(result['draft'])
    old=initial(previous['draft'])
    new['business']=edited['business']
    for key,value in edited['values'].items():
        if value!=old['values'].get(key):new['values'][key]=value
    # 页码或分组变化时，不能把旧图案和配色按下标套到新的物料上。
    for key in ['colors','logos']:
        if old[key]==new[key]:
            new[key]=edited[key]
        elif edited[key]!=old[key]:
            result['alerts'].append(('配色' if key=='colors' else '图案')+'结构已变化，请核对新结果。原修改可在留痕中查看。')
    if previous['draft']['colors']==result['draft']['colors']:
        for key in ['choice','colorway','manualColors']:
            if key in edited:new[key]=edited[key]
    if [p['page'] for p in previous['overview']]==[p['page'] for p in result['overview']]:
        new['images']=edited['images']
    return new

def finish(id,future):
    ready=False
    try:
        with closing(db()) as c,c:
            j=job(c,id)
            try:
                res=future.result()
                edit=initial(res['draft'])
                if 'evidenceDir' in res:
                    old=json.loads(j['edit'])
                    edit=merge_review(json.loads(j['meta']),old,res)
                    event(c,id,'重新解析前的复核内容',old)
            except Exception as exc:
                parse_failed(c,id,type(exc).__name__+' '+str(exc)[:180])
                return
            if len(res['overview'])<j['count']:res['alerts'].append('仅解析选中页，其余尚未检测')
            c.execute("update jobs set status='待复核',rev=rev+1,meta=?,edit=? where id=?",(dump(res),dump(edit),id))
            event(c,id,'待复核',dict(seconds=res['seconds'],model=res['model']))
            ready=True
    finally:slots.release()
    if ready:
        # 解析完成即异步启动默认（mock）五岗协作；失败不影响解析结果，监控读取时还会兜底补起。
        try:integration_api.schedule_auto_start(id)
        except Exception:pass

@app.post('/jobs/{id}/parse')
def start(id:str,body:dict):
    with closing(db()) as c,c:
        c.execute('begin immediate')
        j=job(c,id)
        reparse=body.get('reparse') is True
        update=reparse and body.get('mode')=='update'
        if update:
            check(j['status']=='待复核','请先解锁再更新当前任务')
            if j['rev']!=body.get('rev'):raise HTTPException(409,'任务已被修改，请刷新后核对')
        if reparse:
            check(body.get('mode','new') in ['update','new'],'请选择保存方式')
            check(j['status'] in ['待复核','已确认','已导入','需平台复核'],'当前任务无法重新解析')
            check((DATA/id/'source.pdf').is_file(),'原稿文件不存在，请重新上传')
        else:
            check(j['status'] in ['待解析','解析失败'],'请使用重新解析')
        pages=body.get('pages');model=body.get('model','')
        check(isinstance(pages,list) and pages and all(type(i)==int and 1<=i<=j['count'] for i in pages),'请选择有效页')
        check(model in ['','qwen3-vl:2b','qwen3-vl:4b'],'模型未配置')
        if not slots.acquire(False):raise HTTPException(429,'任务已满，请稍后重试')
        try:
            if reparse and not update:
                body['sourceJob']=id
                id=create_job(c,j['name'],j['count'],(DATA/id/'source.pdf').read_bytes())
            c.execute("update jobs set status='解析中',rev=rev+1 where id=?",(id,))
            event(c,id,'解析中',body)
        except Exception:
            slots.release()
            raise
    try:
        task=(gpu if model else cpu).submit(work,id,sorted(set(pages)),bool(body.get('ocr',True)),model,update)
    except Exception as exc:
        from concurrent.futures import Future
        task=Future();task.set_exception(exc)
    task.add_done_callback(lambda f:finish(id,f))
    return {'status':'解析中','id':id}

def needs_layout(meta):
    return not meta['draft'].get('classified') or (meta.get('calls') and not meta.get('checkedRoles'))

def restore_layout(id,meta,edit):
    # 旧任务复用已保存的页面证据，只补充空缺，保留审核员已有选择。
    draft=meta['draft']
    if not needs_layout(meta):return
    folder=DATA/id/meta.get('evidenceDir','')
    pages=[]
    for summary in meta['overview']:
        path=folder/f"{summary['page']}.json"
        if not path.is_file():return
        pages.append(json.loads(path.read_text(encoding='utf8')))
    updated=fields(pages)
    if meta.get('calls') and not meta.get('checkedRoles'):
        for call in meta['calls']:
            page=next((p for p in pages if p['page']==call['page']),None)
            if page and isinstance(call.get('answer'),dict):
                merge_candidates(updated,[o for o in page['objects'] if o['kind']=='text'],call['answer'],meta['model'])
        for key,old in draft['fields'].items():
            if old.get('alternative') or old.get('source')==meta['model'] or key=='material':
                draft['fields'][key]=updated['fields'][key]
                if edit['values'].get(key)==old['value']:edit['values'][key]=updated['fields'][key]['value']
        meta['checkedRoles']=True
    for summary,page in zip(meta['overview'],pages):
        summary['images']=[o for o in page['objects'] if o['kind']=='image']
    if not draft['colors'] and not edit.get('manualColors') and not edit.get('colorway'):
        draft['colors']=updated['colors']
        edit['colors']=[c['rows'] for c in updated['colors']]
    for k,f in updated['fields'].items():
        if not draft['fields'][k]['value'] and not edit['values'].get(k) and f['value']:
            draft['fields'][k]=f
            edit['values'][k]=f['value']
    draft['classified']=True

@app.get('/jobs/{id}')
def get(id:str):
    with closing(db()) as c:
        j=job(c,id)
        for k in ['edit','meta','receipt','output']:j[k]=json.loads(j[k])
        # 旧任务在读取时补全识别结果，保留人工改动和已锁定版本；有变化时写回，避免只停留在内存。
        if j['status']=='待复核':
            before=(dump(j['meta']),dump(j['edit']))
            restore_layout(id,j['meta'],j['edit'])
            f=j['meta']['draft']['fields']['material']
            if 'TBD' in f['value'].upper() and f['refs']:
                original=f['value']
                path=DATA/id/j['meta'].get('evidenceDir','')/(f['refs'][0].split('.')[0]+'.json')
                if path.is_file():
                    bom_material(json.loads(path.read_text(encoding='utf8')),f)
                    if j['edit']['values']['material']==original:
                        j['edit']['values']['material']=f['value']
            after=(dump(j['meta']),dump(j['edit']))
            if after!=before:
                c.execute('update jobs set meta=?,edit=? where id=? and rev=?',(after[0],after[1],id,j['rev']))
                c.commit()
        j['events']=[dict(r) for r in c.execute('select at,status,detail from events where id=? order by rowid desc',(id,))]
        return j

@app.get('/jobs/{id}/page/{page}')
def preview(id:str,page:int,kind:str='png',obj:str=''):
    with closing(db()) as c:j=job(c,id)
    check(1<=page<=j['count'],'页码越界')
    folder=DATA/id
    evidence=folder/json.loads(j['meta']).get('evidenceDir','')
    if kind=='ir':
        path=evidence/f'{page}.json'
        if not path.exists():return {'objects':[]}
        return FileResponse(path,media_type='application/json')
    with pdf.open(folder/'source.pdf') as doc:
        p=doc[page-1];box=None
        if obj:
            data=json.loads((evidence/f'{page}.json').read_text(encoding='utf8'))
            o=next((o for o in data['objects'] if o['id']==obj),None)
            check(o is not None,'对象无效')
            if o.get('xref') and kind=='original':
                im=doc.extract_image(o['xref'])
                if im and im['ext'] in ('png','jpeg','jpg','webp'):return Response(im['image'],media_type='image/'+im['ext'])
                pm=pdf.Pixmap(doc,o['xref'])
                if pm.n>4:pm=pdf.Pixmap(pdf.csRGB,pm)
                return Response(pm.tobytes('png'),media_type='image/png')
            box=o['box']
            if kind=='context':
                box=pdf.Rect(box)+(-p.rect.width*.14,-p.rect.height*.14,p.rect.width*.14,p.rect.height*.14)
        return Response(render(p,box,320 if kind=='thumb' else 1900),media_type='image/png')

@app.post('/jobs/{id}/{action}')
def change(id:str,action:str,body:dict):
    with closing(db()) as c,c:
        c.execute('begin immediate')
        j=job(c,id)
        if j['rev']!=body.get('rev'):raise HTTPException(409,'任务已被修改，请刷新后核对')
        status=j['status'];out=j['output'];edit=json.loads(j['edit']);receipt=j['receipt'];meta_json=j['meta'];meta=None
        if action in ['save','lock']:
            check(status=='待复核','请先解锁')
            edit=body.get('edit',{})
            meta_json=j['meta'];meta=None
            try:
                meta=json.loads(j['meta'])
                if needs_layout(meta):
                    # 用本次提交的 edit 补全，保证服务端 meta 与待导出的 edit 同源。
                    restore_layout(id,meta,edit)
                check(type(edit['checked']) is bool and type(edit['approved']) is bool,'确认状态无效')
                check(len(edit['colors'])==len(meta['draft']['colors']),'配色数量不一致')
                if action=='lock':
                    # 双校验：本地 contract.py 导出 + 平台 order-contract/scripts/verify.py 实测。
                    integration_orchestrator.hydrate_meta(meta,id,DB,DATA)
                    export_obj=export(meta,edit)
                    pv=integration_protocol.verify_order_platform(export_obj,DATA/id/'integration-verify')
                    if not pv['ok']:
                        raise ValueError('平台订单契约校验失败 '+((pv.get('stderr') or pv.get('stdout') or '')[:180]))
                    out=dump(export_obj);status='已确认'
                    meta.setdefault('integration',{})['platformVerify']=dict(
                        ok=True,exit=pv['exit'],stdout=(pv.get('stdout') or '').strip()[:200],
                        stderr=(pv.get('stderr') or '')[:300],at=now(),orderFile='integration-verify/order-for-platform-verify.json')
                if meta is not None:
                    meta_json=dump(meta)
            except (ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:raise HTTPException(422,'校验失败 '+str(exc)[:160])
            detail=edit
        elif action=='unlock':
            check(status in ['已确认','已导入','需平台复核'],'当前无法解锁')
            status='待复核';edit.update(checked=False,approved=False)
            detail=dict(snapshot=json.loads(out),receipt=json.loads(receipt));out='null';receipt='{}'
        elif action=='receipt':
            check(status in ['已确认','已导入','需平台复核'],'请先确认')
            detail=body['receipt'];check(detail.get('status') in ['imported','needs_review','duplicate','rejected'],'回执状态无效')
            if detail['status'] in ['imported','needs_review']:
                check(detail.get('batch') and detail.get('order'),'请记录订单号和批次号')
                # 平台 needs_review 不等于已导入：单列为“需平台复核”，待平台返回 imported 再回填。
                status='已导入' if detail['status']=='imported' else '需平台复核'
            elif status=='需平台复核':
                status='已确认'
            receipt=dump(detail)
        else:raise HTTPException(404)
        c.execute('update jobs set rev=rev+1,status=?,edit=?,output=?,receipt=?,meta=? where id=?',(status,dump(edit),out,receipt,meta_json,id))
        event(c,id,dict(lock='已确认',save='保存修改',unlock='解锁',receipt='人工回填')[action],detail)
    return get(id)

@app.get('/jobs/{id}/export')
def download(id:str):
    with closing(db()) as c:j=job(c,id)
    check(j['status'] in ['已确认','已导入','需平台复核'],'尚未确认')
    return Response(j['output'],media_type='application/json',headers={'Content-Disposition':f'attachment; filename="{id}.json"'})

