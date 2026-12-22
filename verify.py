from pathlib import Path
import requests,time,json,concurrent.futures
BASE='http://127.0.0.1:8732/jobs'
FILES=sorted(Path('../彩稿').glob('*.pdf'))
HEAD={'X-Desk':'1'}
def post(path='',data=None,file=None):
    r=requests.post(BASE+path,headers=HEAD,json=data,files=file,timeout=60)
    if not r.ok:raise RuntimeError(r.status_code,r.text[:240])
    return r.json()

def run(i):
    start=time.monotonic()
    with FILES[i].open('rb') as f:id=post(file={'file':f})['id']
    url='/'+id
    count=requests.get(BASE+url).json()['count']
    post(url+'/parse',dict(pages=list(range(1,count+1)),ocr=True))
    for _ in range(360):
        time.sleep(.5)
        j=requests.get(BASE+url,timeout=15).json()
        if j['status']!='解析中':break
    assert j['status']=='待复核',j['events'][0]
    print(i,id,j['meta']['seconds'],round(time.monotonic()-start,2),flush=True)
    return j

def confirm(j):
    url='/'+j['id']
    edit=j['edit']
    assert requests.get(BASE+url+'/export').status_code==422
    assert requests.post(BASE+url+'/lock',headers=HEAD,json=dict(rev=j['rev'],edit=edit)).status_code==422
    tag=j['id'][-8:].upper()
    edit['business'].update(sourceOrderNo='DEMO-'+tag,customerPoNumber='CLASS-'+tag,customerName='课堂虚构客户',quantity='12',unitPrice='5',uom='EA',orderDate='2026-12-19',requestedShipDate='2027-06-01')
    edit['colorway']=edit['colors'][0][0]['value']
    edit['values']['silhouette']={'BUCKET':'渔夫帽','CAP':'帽子（CAP）'}[edit['values']['silhouette']]
    edit['checked']=True
    s=post(url+'/save',dict(rev=j['rev'],edit=edit))
    assert requests.post(BASE+url+'/lock',headers=HEAD,json=dict(rev=j['rev'],edit=edit)).status_code==409
    locked=post(url+'/lock',dict(rev=s['rev'],edit=edit))
    r=requests.get(BASE+url+'/export')
    assert locked['output']==r.json()
    Path('.local/'+j['id']+'.json').write_bytes(r.content)
    return j['id']

if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(2) as pool:jobs=list(pool.map(run,[4,10]))
    ids=[confirm(j) for j in jobs]
    Path('.local/ids.json').write_text(json.dumps(ids))
    for i in [15,2,6,14]:run(i)

