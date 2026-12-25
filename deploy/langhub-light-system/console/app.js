const $=s=>document.querySelector(s), main=$('main'), modal=$('dialog')
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const names={itemNumber:'款号',styleName:'款式名称',silhouette:'帽型',closure:'后扣 / 调节',sweatband:'汗带',brim:'帽檐类型',material:'主面料',decoration:'装饰工艺',packaging:'包装标签',stitching:'车缝',quality:'质检',colorway:'目标配色',position:'部位',process:'工艺',width:'宽度',height:'高度',logoId:'图案编号',sourceOrderNo:'来源单号',customerPoNumber:'客户 PO',customerName:'客户名称',quantity:'数量',unitPrice:'单价',orderDate:'下单日期',requestedShipDate:'要求交期',uom:'数量单位'}
const platform='https://www.langhub.cn/light-systems/ls-cd4069b56dc49f9dba94c0f8e07a4ce0/'
/* CapSpec 复核台模式（默认开启；仅 ?from=novacrest 显式保留旧 NovaCrest 行为）：
   上传/返回等入口交还给 CapSpec 工作台，避免从 CapSpec 复核台点击上传时落入 NovaCrest 上传与 Qwen 模型选项。 */
const query=new URLSearchParams(location.search)
const fromCapspec=query.get('from')!=='novacrest'
function capspecHome(){
 const back=query.get('back')
 if(back){try{
  const u=new URL(back,location.href)
  if(/^https?:$/.test(u.protocol)){
   for(const k of [...u.searchParams.keys()]) if(k.startsWith('__noumi_')) u.searchParams.delete(k)
   u.hash=''
   if(/^\/light-systems\/ls-[^/]+$/.test(u.pathname)) u.pathname+='/'
   return u.href
  }
 }catch(e){}}
 return new URL('../index.html',location.href).href.replace(/#.*$/,'')
}
function toCapspecWorkbench(keepConsole){
 const jid=location.hash.slice(1)
 let url
 try{
  const u=new URL(capspecHome());u.searchParams.set('view','workbench');
  if(/^[A-Za-z0-9_-]{1,80}$/.test(jid)&&jid!=='job-1002')u.searchParams.set('returnJob',jid)
  u.hash='workbench';url=u.href
 }catch(e){url=capspecHome()+'?view=workbench#workbench'}
 if(keepConsole){
  const w=window.open(url,'_blank')
  if(w){try{w.opener=null}catch(_){}return}
 }
 location.href=url
}
if(fromCapspec){
 document.title='CapSpec · 彩稿复核台'
 const hb=$('#home');if(hb)hb.childNodes.forEach(n=>{if(n.nodeType===3&&n.textContent.trim()==='NovaCrest')n.textContent='CapSpec'})
 const nb=$('#new');if(nb){nb.textContent='返回工作台';nb.title='返回 CapSpec 工作台'}
 const hist=$('#history');if(hist)hist.title='查看任务记录'
}
let historyOpen=false
let job,ed,meta,tab,page,zoom,toastTimer,timer,dirty=false
const NOVA_CFG=window.NOVA_CONFIG||{}
// 部署适配：API_BASE 默认为空（相对同源 /jobs）；可在 config.js 或 window.NOVA_API_BASE 配置授权解析服务地址。
const API_BASE=String(window.NOVA_API_BASE??NOVA_CFG.API_BASE??'').replace(/\/+$/,'')
const apiUrl=p=>API_BASE&&/^\/(?!\/)/.test(p)?API_BASE+p:p
const url=()=>apiUrl('/jobs/'+job.id)
const notify=s=>{clearTimeout(toastTimer);$('#toast').textContent=s;$('#toast').hidden=false;toastTimer=setTimeout(()=>$('#toast').hidden=true,5200)}
const on=(s,fn)=>{if($(s))$(s).onclick=fn}
window.addEventListener('unhandledrejection',e=>notify(e.reason.message))
window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=true}}
async function api(path,data){
 const res=await fetch(apiUrl(path),data?{method:'POST',headers:{'X-Desk':'1',...(data instanceof FormData?{}:{'Content-Type':'application/json'})},body:data instanceof FormData?data:JSON.stringify(data)}:{})
 if(!res.ok)throw Error((await res.json().catch(()=>({}))).detail||'请求失败 '+res.status)
 return res.json()
}
function openModal(html){$('article').innerHTML=html;modal.showModal()}
on('#close',()=>modal.close())
modal.oncancel=e=>{if($('#close').disabled)e.preventDefault()}
modal.onclose=()=>{$('article').replaceChildren()}
function go(hash){if(dirty&&!confirm('当前修改未保存，仍要离开吗？'))return;dirty=false;location.hash=hash;if(!hash)load()}
on('#home',()=>fromCapspec?toCapspecWorkbench(true):go(''));on('#history',()=>{historyOpen=true;go('')});on('#new',()=>fromCapspec?toCapspecWorkbench(true):$('#file').click())
if(fromCapspec&&$('#new'))$('#new').title='前往 CapSpec 新建任务上传彩稿'
async function upload(file){
 if(!file||dirty&&!confirm('放弃尚未保存的修改？'))return
 let form=new FormData();form.append('file',file);notify('正在校验 PDF…')
 const j=await api('/jobs',form);dirty=false;location.hash=j.id;notify('文件已接收，请核对页码')
}
$('#file').onchange=e=>{upload(e.target.files[0]);e.target.value=''}
function parseOptions(){
 return '<div class="row">'+(fromCapspec?'':'<select id="model"><option value="">结构解析 + OCR</option><option value="qwen3-vl:2b">本地视觉 · Qwen3-VL 2B</option><option value="qwen3-vl:4b">本地视觉 · Qwen3-VL 4B</option></select>')+'<button id="all">全选</button><button class="primary" id="parse">开始解析 →</button></div><div id="parseError" role="alert"></div><h3>页面范围</h3><div class="thumbs">'+Array.from({length:job.count},(_,i)=>'<label><img loading="lazy" src="'+url()+'/page/'+(i+1)+'?kind=thumb"><input type="checkbox" value="'+(i+1)+'" '+(job.count<=8||i<3?'checked':'')+'> 第 '+(i+1)+' 页</label>').join('')+'</div>'
}
function bindParse(reparse){
 const selected=()=>[...document.querySelectorAll('.thumbs input:checked')].map(x=>+x.value)
 const button=$('#parse')
 if(reparse){
  const pages=new Set(meta.overview.map(p=>p.page))
  document.querySelectorAll('.thumbs input').forEach(x=>x.checked=pages.has(+x.value))
  if($('#model'))$('#model').value=meta.model||''
  const options=document.querySelectorAll('input[name="parseMode"]')
  options[0].disabled=!!job.output
  options[job.output?1:0].checked=true
  function describe(){
   const update=options[0].checked
   $('#modeHint').textContent=update?'保留人工修改和商务信息，重新核对识别结果。若配色或图案结构变化，旧内容可在留痕中查看。':
    '原任务保持不变，新任务从识别结果开始。'+(job.output?'如需更新当前任务，请先解锁。':'')
   button.textContent=update?'更新当前任务':'新建并解析'
  }
  options.forEach(o=>o.onchange=describe)
  describe()
 }
 on('#all',()=>document.querySelectorAll('.thumbs input').forEach(x=>x.checked=true))
 button.onclick=async()=>{
  const pages=selected(),model=$('#model')?$('#model').value:''
  if(!pages.length){$('.thumbs input').focus();$('#parseError').textContent='请至少选择一页';return}
  $('#parseError').textContent=''
  button.disabled=true
  if(reparse)$('#close').disabled=true
  try{
   if(reparse&&dirty)await save('save')
   const mode=reparse?$('input[name="parseMode"]:checked').value:undefined
   const result=await api(url()+'/parse',{pages,model,reparse,mode,rev:job.rev})
   if(reparse)modal.close()
   if(result.id===job.id)load()
   else location.hash=result.id
  }catch(e){
   $('#parseError').textContent=e.message
   button.disabled=false
  }finally{if(reparse)$('#close').disabled=false}
 }
}
// 部署适配：后端不可达时显示明确未连接页与人工交接入口，不展示静态样稿或假进度。
function showOffline(err){
 main.innerHTML='<div class="wrap"><section class="intro"><div><div class="eyebrow">CAPSPEC / 解析服务未连接</div><h1>本地/授权主机解析服务未连接</h1><p>复核台页面已加载，但无法访问授权解析服务'+(API_BASE?'：'+esc(API_BASE):'（未配置 API_BASE）')+'。这里不显示任何静态样稿、假任务或假进度。</p><p>请确认已在本机/授权主机启动 FastAPI 服务，并由运维把当前页面来源加入 NOVA_ALLOWED_ORIGINS 与 NOVA_FRAME_ANCESTORS。</p><p><small>'+esc(err&&err.message||'网络不可达')+'</small></p><div class="row" style="display:flex;gap:12px;flex-wrap:wrap"><button class="accent" id="offlineRetry" style="padding:12px 22px">重新检测连接</button><a href="../index.html" style="align-self:center">返回 CapSpec 工作台 / 人工交接 →</a></div></div></section></div>'
 on('#offlineRetry',()=>load())
}
async function loadInner(){
 clearTimeout(timer)
 const id=location.hash.slice(1)
 if(!id){
 if(fromCapspec&&!historyOpen)return toCapspecWorkbench()
 const list=await api('/jobs')
 main.innerHTML='<div class="wrap"><section class="intro"><div><div class="eyebrow">NOVACREST / ORDER DESK</div><h1>从帽款彩稿到生产订单</h1><p>对照原稿核对配色、材料与工艺，确认后生成订单。</p><small>课堂内部 · 本地处理 · 人工复核后导出</small></div><button class="drop" id="drop"><svg viewBox="0 0 190 104" aria-hidden="true"><circle cx="131" cy="38" r="36" fill="#ebcf78"/><path d="M14 71Q18 14 79 12Q127 9 140 66L80 83Z" fill="#495478"/><path d="M51 77Q49 34 79 12Q122 11 140 66L82 85Z" fill="#879aca"/><path d="M79 12Q110 18 101 76L140 66Q128 11 79 12" fill="#b6c4e2"/><path d="M14 71L80 81L140 64L179 79Q153 101 102 95Z" fill="#9f503d"/><path d="M54 76L140 62L179 76Q153 97 102 90Z" fill="#e8aa93"/><path d="M74 12Q78 3 87 11" stroke="#342f3d" stroke-width="5" fill="none"/><path d="M76 32l4 9 10 1-8 7 2 10-9-5-9 4 2-10-7-7 10-1Z" fill="#ffedb5"/></svg><b>＋ 选择或拖入彩稿</b><small>单份 PDF · 最大 50 MB</small></button></section><h2>任务记录　<small>'+list.length+' 份彩稿</small></h2>'+list.map(j=>'<button data-id="'+j.id+'" class="task"><span class="ellipsis">'+esc(j.name)+'<br><small>'+j.id.slice(-8)+'</small></span><small>'+j.count+' 页</small><span class="pill">'+j.status+'</span>→</button>').join('')+'</div>'
 if(fromCapspec){
  const drop=$('#drop')
  if(drop){drop.querySelector('b').textContent='＋ 前往工作台新建彩稿任务';drop.querySelector('small').textContent='上传与解析在 CapSpec 工作台进行';drop.onclick=()=>toCapspecWorkbench(true)}
 }else{
  on('#drop',()=>$('#file').click());$('#drop').ondragover=e=>e.preventDefault();$('#drop').ondrop=e=>{e.preventDefault();upload(e.dataTransfer.files[0])}
 }
 document.querySelectorAll('[data-id]').forEach(b=>b.onclick=()=>go(b.dataset.id));return
 }
 if(!/^AI-[a-f0-9]{32}$/.test(id))return go('')
 job=await api('/jobs/'+id);dirty=false
 if(['待解析','解析失败','解析中'].includes(job.status)){
 let busy=job.status==='解析中'
 main.innerHTML='<div class="wrap"><div class="eyebrow">01 / '+job.status+'</div><h2>'+esc(job.name)+'</h2>'+(busy?'<progress></progress><p>正在提取文字、图像和版面关系。可以返回任务记录。</p>':'<p>'+job.count+' 页 · '+(job.count>8?'长文档已预选前 3 页，请勾选其余核心页。':'请核对解析范围。纯图页也建议保留。')+'</p>'+(job.status==='解析失败'?'<p class="notice warn">'+esc(job.events[0].detail)+'</p>':'')+parseOptions())+'</div>'
 if(busy)timer=setTimeout(load,1300)
 if(!busy)bindParse(false)
 return
 }
 if(job.events[0]?.status==='解析失败')notify('重新解析失败，已保留原稿和修改。请检查留痕后重试。')
 selectedImage=null;irCache.clear();ed=job.edit;ed.manualColors??=[];ed.business.orderDate??='';meta=job.meta;page=meta.overview[0].page;zoom=100;tab=job.output?5:0
 main.innerHTML='<div class="bar"><strong class="ellipsis">'+esc(job.name)+'</strong><span class="pill">'+job.status+'</span><div class="spacer"></div><div class="flow">01 解析<i></i><b>02 复核</b><i></i>03 订单</div><button id="reparse">重新解析</button><button id="log">留痕</button></div><div class="desk"><section class="paper"><div class="row"><button id="prev">‹</button><select id="pages">'+Array.from({length:job.count},(_,i)=>'<option value="'+(i+1)+'">第 '+(i+1)+' / '+job.count+' 页</option>').join('')+'</select><button id="next">›</button><div class="spacer"></div><button id="minus">−</button><button id="reset">100%</button><button id="plus">＋</button></div><div id="viewport"><div id="sheet"><img id="pdf"><div hidden id="spot"></div></div></div><div id="snippet">点击右侧字段，查看对应原文和位置。</div></section><section class="panel"><nav></nav><aside id="review"></aside><div id="content"></div><footer></footer></section></div>'
 on('#reparse',()=>{
  openModal('<h2>重新解析</h2><p>'+esc(job.name)+'</p><div class="row modes"><label><input type="radio" name="parseMode" value="update"> 更新当前任务</label><label><input type="radio" name="parseMode" value="new"> 新建任务</label></div><p class="muted" id="modeHint"></p>'+parseOptions())
  bindParse(true)
 })
 on('#log',()=>openModal('<h2>任务留痕</h2><small>'+id+'</small>'+job.events.map(e=>'<details><summary>'+e.status+' · '+new Date(e.at).toLocaleString()+'</summary><pre>'+esc(JSON.stringify(JSON.parse(e.detail),null,2))+'</pre></details>').join('')+'<details><summary>解析原稿与模型记录</summary><pre>'+esc(JSON.stringify([meta.draft,meta.calls],null,2))+'</pre></details>'))
 $('#pages').onchange=e=>showPage(+e.target.value);on('#prev',()=>showPage(page-1));on('#next',()=>showPage(page+1));on('#plus',()=>scale(zoom+30));on('#minus',()=>scale(zoom-30));on('#reset',()=>scale(100))
 $('#pdf').onclick=async e=>{
  const n=page,rect=e.target.getBoundingClientRect()
  if(!meta.overview.some(p=>p.page===n))return
  const ir=await irPage(n)
  if(page!==n||!e.target.isConnected)return
  const x=(e.clientX-rect.left)*ir.size[2]/rect.width,y=(e.clientY-rect.top)*ir.size[3]/rect.height
  const area=o=>(o.box[2]-o.box[0])*(o.box[3]-o.box[1])
  const im=ir.objects.filter(o=>o.kind==='image'&&x>=o.box[0]&&x<=o.box[2]&&y>=o.box[1]&&y<=o.box[3]).sort((a,b)=>area(a)-area(b))[0]
  if(!im)return
  const info=meta.overview.find(p=>p.page===n).images.find(i=>i.id===im.id)
  const swatch=meta.draft.colors.findIndex(c=>c.swatch===im.id)
  if(swatch>=0){
   tab=1;panel();locate(meta.draft.colors[swatch].ref)
   $('[data-color="'+swatch+'"]').focus();return
  }
  selectedImage=im.id;tab=imageTab(info);panel()
  const button=$('[data-photo="'+im.id+'"]')
  button.click();button.scrollIntoView({block:'center'})
 }
 showPage(page);panel()
}
window.onhashchange=load
function scale(n){zoom=Math.max(70,Math.min(500,n));$('#sheet').style.width=zoom+'%';$('#reset').innerText=zoom+'%'}
function showPage(n){page=Math.max(1,Math.min(n,job.count));$('#pdf').src=url()+'/page/'+page;$('#pages').value=page;$('#spot').hidden=true;$('#snippet').innerText=meta.overview.some(o=>o.page===page)?'点击右侧文字定位原稿 · 点击稿中图片查看原图':'本页尚未检测';scale(100);$('#viewport').scrollTo(0,0)}
const irCache=new Map()
function irPage(n){
 if(!irCache.has(+n))irCache.set(+n,api(url()+'/page/'+n+'?kind=ir'))
 return irCache.get(+n)
}
let locating=0
async function locate(id,path=''){
 const ticket=++locating
 if(id&&path.startsWith('logos.')){
  const [,index,key]=path.split('.'),l=ed.logos[index]
  const sources=await Promise.all(l.refs.map(async ref=>(await irPage(ref.split('.')[0])).objects[+ref.split('.')[1]]))
  if(ticket!==locating)return
  const match=sources.find(o=>o?.text===l[key])||sources.find(o=>o&&l[key]&&o.text.includes(l[key]))
  if(match)id=match.id
 }
 if(!id){$('#spot').hidden=true;$('#snippet').textContent='此项没有对应原文，请对照彩稿核实';return}
 let n=+id.split('.')[0];if(page!==n)showPage(n)
 const ir=await irPage(n),o=ir.objects.find(x=>x.id===id)
 if(ticket!==locating||!o||n!==page)return
 const selected=meta.draft.colors.find(c=>c.ref===id&&c.swatch)
 const photo=meta.overview.find(p=>p.page===n)?.images.find(im=>im.id===id)
 const material=meta.draft.fields.material
 const parts=selected?[ir.objects[+selected.swatch.split('.')[1]],o]:path==='values.material'&&material.refs.length>1&&!material.alternative?
  material.refs.map(ref=>ir.objects[+ref.split('.')[1]]):[o]
 const [x,y,r,b]=[0,1,2,3].map(i=>(i<2?Math.min:Math.max)(...parts.map(t=>t.box[i]))),[,,w,h]=ir.size,spot=$('#spot')
 scale(130);Object.assign(spot.style,{left:100*x/w+'%',top:100*y/h+'%',width:100*(r-x)/w+'%',height:100*(b-y)/h+'%'})
 spot.style.background=selected||o.kind==='image'?'transparent':''
 spot.hidden=false
 $('#snippet').textContent='第 '+page+' 页 · '+(selected?selected.name:photo&&categoryOf(photo)==='brand'?'品牌标识候选 · 请核对是否用于生产':photo?((photo.caption||photo.links).slice(0,8).map(i=>ir.objects[+i.split('.')[1]].text).join(' ')||imageLabels[categoryOf(photo)]):parts.map(t=>t.text).filter(Boolean).join(' '))
 const img=$('#pdf');try{await img.decode()}catch(e){if(img.isConnected&&page===n)notify('页面解码失败，请重新选择页码');return}if(ticket===locating&&spot.isConnected&&page===n)$('#viewport').scrollTo(spot.offsetLeft+(spot.offsetWidth-$('#viewport').clientWidth)/2+14,spot.offsetTop+(spot.offsetHeight-$('#viewport').clientHeight)/2+24)
}
const missing=v=>!String(v??'').trim()||String(v).trim()==='待确认'||/\b(?:X{3,}|TBD|FPO)\b/i.test(v)
const optional=['packaging','stitching','quality']
const rows=()=>ed.colors[ed.choice]||ed.manualColors
const value=path=>path.split('.').reduce((a,k)=>a?.[k],ed)
function autoColorway(c,rows){return c.swatch||!c.rows.length?c.name:(rows&&rows.length?splitColor(rows[0]).join(' ').trim():'')}
function splitColor(row){
 const m=row.value.trim().match(/^(.+?)\s+([A-Z0-9]{4})(?:\s+\(.*\))?$/)
 return m&&(!('colorCode' in row)||row.colorCode===m[2])?[m[1],m[2]]:[row.value,row.colorCode||'']
}
function field(path,label,id,v=value(path)){
 const key=path.split('.').pop(),manual=path.startsWith('business.')
 return '<label class="field"><span>'+esc(label||names[key])+'</span><input data-path="'+path+'" data-src="'+(id||'')+'" value="'+esc(missing(v)?'':v)+'" placeholder="'+(manual?'请填写':'待确认')+'" '+(path.endsWith('Date')?'type="date"':'')+'><small></small></label>'
}
function dimension(v,limit){
 if(missing(v))return '待确认'
 const m=v.trim().match(/^(?:(\d+)\s+)?(\d+(?:[.,]\d+)?)(?:\/([1-9]\d*))?\s*(mm|cm|inch(?:es)?|in|["″])$/i)
 if(!m||m[1]&&!m[3])return '核对单位'
 const n=Number(m[1]||0)+Number(m[2].replace(',','.'))/Number(m[3]||1)
 if(n<=0||n>=10000)return '核对数值'
 const factor=({mm:25.4,cm:2.54})[m[4].toLowerCase()]||1
 return n>limit*factor+1e-10?'超限':(n/factor).toFixed(2)+' in'
}
function review(){
 const blockers=[],pending=[],d=meta.draft
 const jump=(path,text)=>'<button data-jump="'+path+'">'+esc(text)+'</button>'
 for(const el of document.querySelectorAll('.field input')){
  const path=el.dataset.path,k=path.split('.').pop(),f=path.startsWith('values.')&&d.fields[k]
  const low=f&&f.score<.85&&f.value===el.value
  const status=['width','height'].includes(k)?dimension(el.value,k==='width'?3:1.75):
   missing(el.value)?(optional.includes(k)?'可留空':'待确认'):low?'需核对':f&&f.value!==el.value?'已修改':el.dataset.src?'有原文':'人工录入'
  el.nextElementSibling.textContent=status
  el.parentNode.classList.toggle('risk',['需核对','核对单位','核对数值','超限'].includes(status))
 }
 for(const [k,f] of Object.entries(d.fields)){
  const v=ed.values[k]
  if(missing(v)&&optional.includes(k))continue
  if(missing(v)||f.score<.85&&v===f.value)
   (missing(v)&&['itemNumber','styleName'].includes(k)?blockers:pending).push(jump('values.'+k,names[k]))
 }
 if(missing(ed.colorway))blockers.push(jump('colorway','目标配色'))
 if(!rows().length)pending.push(jump('addRow','部位配色'))
 rows().forEach((r,i)=>{
  const [name,code]=splitColor(r)
  const key=missing(r.part)?'part':missing(name)?'value':missing(code)?'colorCode':''
  if(key)pending.push(jump(rowPath(i)+'.'+key,'配色行 '+(i+1)))
 })
 if(!ed.logos.length)pending.push(jump('add','Logo 未核明'))
 let over=false
 ed.logos.forEach((l,i)=>{
  const absent=['position','process','colors','logoId'].filter(k=>missing(l[k]))
  if(absent.length)pending.push(jump('logos.'+i+'.'+absent[0],'图案 '+(i+1)+' 缺 '+absent.length+' 项'))
  for(const k of ['width','height']){
   const state=dimension(l[k],k==='width'?3:1.75)
   if(state.endsWith(' in'))continue
   if(state==='超限')over=true
   const block=state.startsWith('核对')||state==='超限'&&!ed.approved
   ;(block?blockers:pending).push(jump('logos.'+i+'.'+k,'图案 '+(i+1)+' '+names[k]+(state==='超限'&&ed.approved?'已核对超限':state)))
  }
 })
 const approval=$('[data-path="approved"]')
 if(approval)approval.parentNode.hidden=!over
 const b=ed.business,biz=Object.keys(b).filter(k=>missing(b[k]))
 if(!missing(b.quantity)&&!/^[1-9]\d{0,7}$/.test(b.quantity))blockers.push(jump('business.quantity','数量应为正整数'))
 if(!missing(b.unitPrice)&&!/^\d{1,8}(?:\.\d{1,2})?$/.test(b.unitPrice))blockers.push(jump('business.unitPrice','核对单价'))
 if(!missing(b.uom)&&!['EA','PCS','DOZ'].includes(b.uom))blockers.push(jump('business.uom','核对数量单位'))
 if(b.requestedShipDate&&b.orderDate>b.requestedShipDate)blockers.push(jump('business.requestedShipDate','交期早于下单日期'))
 if(biz.length)blockers.push(jump('business.'+biz[0],'商务缺 '+biz.length+' 项'))
 const box=$('#review')
 if(!box||job.output)return
 box.innerHTML=(blockers.length?'<div class="block"><b>锁定前处理</b>'+blockers.join('')+'</div>':'')+
  (pending.length?'<div><b>待核对 '+pending.length+'</b>'+pending.join('')+'</div>':'')+
  (d.notes.length||meta.alerts.length?'<details><summary>原稿提示 · '+(d.notes.length+meta.alerts.length)+'</summary>'+d.notes.map(([id,v])=>'<button data-ref="'+id+'">'+esc(v)+'</button>').join('')+meta.alerts.map(a=>'<div>'+esc(a)+'</div>').join('')+'</details>':'')
 box.hidden=!box.innerHTML
 box.onclick=e=>{
  if(e.target.dataset.ref)return locate(e.target.dataset.ref)
  const path=e.target.dataset.jump
  if(!path)return
  tab=path.startsWith('values.')?fieldGroups.findIndex(g=>g.includes(path.slice(7))):path.startsWith('business.')?5:path.startsWith('logos.')||path==='add'?2:1
  panel()
  const target=$('[data-path="'+path+'"]')||document.getElementById(path)
  target?.focus({preventScroll:true})
  target?.scrollIntoView({block:'center'})
 }
}
const rowPath=i=>(ed.colors.length?'colors.'+ed.choice:'manualColors')+'.'+i
const fieldGroups=[['itemNumber','styleName','silhouette','closure','brim'],[],['decoration'],['material','sweatband','stitching'],['packaging','quality']]
const imageGroups=['style','color','logo','material','finish']
const imageLabels={style:'款式结构',color:'配色',logo:'Logo',material:'材料',finish:'包装质检',brand:'品牌标识',unknown:'归属待核对'}
function categoryOf(im){return ed.images[im.id]?.category||im.category||'unknown'}
function imageTab(im){
 const key=categoryOf(im)
 return key==='brand'?2:Math.max(0,imageGroups.indexOf(key))
}
let selectedImage
function pictures(){
 const images=meta.overview.flatMap(p=>p.images).filter(im=>imageTab(im)===tab&&
  (im.id===selectedImage||!meta.draft.colors.some(c=>c.swatch===im.id)&&im.box[2]-im.box[0]>5&&im.box[3]-im.box[1]>5))
 function sample(im){
  const src=url()+'/page/'+im.page+'?kind=original&obj='+im.id
  const saved=ed.images[im.id],category=categoryOf(im)
  const label=category==='brand'?'品牌标识候选 · 请核对是否用于生产':category==='logo'&&!saved?.category?'Logo 相关图片 · 待核对':imageLabels[category]
  return '<div class="sample"><button data-photo="'+im.id+'" aria-expanded="false"><img loading="lazy" alt="第 '+im.page+' 页原图" src="'+src+'"></button><div><small>第 '+im.page+' 页 · '+label+'</small><div data-caption="'+im.id+'"></div><div class="annotation" hidden><select aria-label="图片分类" data-category="'+im.id+'">'+Object.entries(imageLabels).map(([k,v])=>'<option value="'+k+'" '+(category===k?'selected':'')+'>'+v+'</option>').join('')+'</select><select aria-label="审核状态" data-img="'+im.id+'">'+['已检测未识别','已识别','多来源冲突','不存在'].map(a=>'<option '+(saved?.state===a?'selected':'')+'>'+a+'</option>').join('')+'</select><input data-note="'+im.id+'" placeholder="复核备注" value="'+esc(saved?.note)+'"></div></div></div>'
 }
 const brands=new Set()
 const visible=images.filter(im=>{
  if(!im.xref||categoryOf(im)!=='brand'||im.id===selectedImage)return true
  if(brands.has(im.xref))return false
  brands.add(im.xref);return true
 })
 const unknown=visible.filter(im=>categoryOf(im)==='unknown')
 return visible.filter(im=>categoryOf(im)!=='unknown').sort((a,b)=>(categoryOf(a)==='brand')-(categoryOf(b)==='brand')).map(sample).join('')+
  (unknown.length?'<details '+(unknown.some(i=>i.id===selectedImage)?'open':'')+'><summary>图片归属待核对 · '+unknown.length+'</summary>'+unknown.map(sample).join('')+'</details>':'')
}
function contextImage(id){
 return id?'<button class="contextImage" data-ref="'+id+'"><img loading="lazy" alt="图案原稿局部" src="'+url()+'/page/'+id.split('.')[0]+'?kind=context&obj='+id+'"><small>第 '+id.split('.')[0]+' 页 · 工艺标注附近</small></button>':''
}
function check(key,label){return '<label class="check"><input type="checkbox" data-path="'+key+'" '+(ed[key]?'checked':'')+'> '+label+'</label>'}
async function save(action,receipt){
 let j=await api(url()+'/'+action,{edit:ed,rev:job.rev,receipt})
 job=j;ed=j.edit;ed.manualColors??=[];dirty=false;notify('已保存')
 if(action!=='save')load();else $('#state').innerText='已保存'
}
function panel(){
 const d=meta.draft,locked=!!job.output,group=ed.choice,container=$('#content')
 $('nav').innerHTML=['款式结构','配色','Logo','材料','包装质检','订单交接'].map((l,i)=>'<button class="'+(i===tab?'active':'')+'">'+l+'</button>').join('')
 document.querySelectorAll('nav button').forEach((el,i)=>el.onclick=()=>{tab=i;panel()})
 let s=''
 function fields(){
  return fieldGroups[tab].map(k=>{
   const f=d.fields[k]
   return field('values.'+k,null,f.refs[0])+(f.alternative?'<button class="warn" data-ref="'+(f.alternativeRef||f.refs[1])+'">来源冲突 · '+esc(f.alternative)+'</button>':'')
  }).join('')
 }
 if([0,3,4].includes(tab)){
  s='<h3>'+({0:'款式与帽型结构',3:'主辅料与车缝',4:'包装与质检 · 选填'})[tab]+'</h3>'+fields()+pictures()
 }else if(tab===1){
 s='<h3>原稿配色 <small>'+(d.colors.length?d.colors.length+' 套':'未识别到配色分组')+'</small></h3>'
 if(d.colors.length){
  if(!locked)s+='<p class="muted">点击原稿配色，填入本单并定位到原稿。</p>'
  s+='<div class="originalColors">'+d.colors.map((c,i)=>{
   const active=i===group&&!missing(ed.colorway)
   const src=c.swatch?url()+'/page/'+c.swatch.split('.')[0]+'?kind=original&obj='+c.swatch:''
   return '<button data-color="'+i+'" aria-pressed="'+active+'">'+(src?'<img src="'+src+'" alt="">':'')+'<span>'+esc(c.name)+(c.rows[0]?'<small>'+esc(c.rows[0].value)+'</small>':'')+'</span>'+(active?'<b>✓</b>':'')+'</button>'
  }).join('')+'</div>'
 }
 s+='<h3>本单配色</h3>'+field('colorway',null,missing(ed.colorway)?null:d.colors[group]?.ref)
 s+='<h3>部位对照</h3><p class="muted">只导出当前配色。请对照原稿核对每个部位的色号。</p>'
 s+=rows().map((v,i)=>'<div class="card">'+field(rowPath(i)+'.part','部位',v.refs[0])+field(rowPath(i)+'.value','颜色',v.refs[1],splitColor(v)[0])+field(rowPath(i)+'.colorCode','色号',v.refs[1],splitColor(v)[1])+field(rowPath(i)+'.material','材质')+'<button data-delete="'+i+'">移除部位</button></div>').join('')
 s+='<button id="addRow">＋ 添加部位</button>'+pictures()
 }else if(tab===2){
 s='<h3>Logo 与装饰工艺</h3>'+fields()+pictures()+(!ed.logos.length?contextImage(d.fields.decoration.refs[0]):'')+'<p class="muted">填写带单位的尺寸，如 44,966 mm 或 2 1/2"。宽超过 3 英寸或高超过 1.75 英寸需审批。</p>'
 ed.logos.forEach((l,i)=>{s+='<div class="card"><div class="row"><b>图案 '+(i+1)+'</b><div class="spacer"></div><button data-remove="'+i+'">移除</button></div>'+contextImage(l.refs[0])+['position','logoId','process','width','height','colors'].map(k=>field('logos.'+i+'.'+k,k==='colors'?'颜色（逗号分隔）':null,['logoId','colors'].includes(k)?null:l.refs[0])).join('')+'</div>'})
 s+='<button id="add">＋ 添加图案</button>'+check('approved','已核对超限尺寸，保留审批提示')
 }else if(!locked){
 s='<div class="row"><h2>商务补录</h2><small>人工录入</small><button id="demo">填入教学示例</button></div>'+Object.keys(ed.business).map(k=>field('business.'+k)).join('')+'<p class="muted">数量单位 EA / PCS / DOZ。教学示例仅供联调，须核对交期和金额。</p>'+field('colorway')+check('approved','已核对超限尺寸，保留审批提示')+check('checked','已对照原稿复核款式及目标配色')+'<button class="primary" id="lock">确认并生成导入 JSON</button>'
 }else{
 s='<h2>确认稿已锁定</h2><p>'+esc(job.output.order.sourceOrderNo)+' · '+esc(ed.colorway)+'</p><div class="row"><button id="copy" class="primary">复制 JSON</button><a href="'+url()+'/export">下载 JSON</a><a rel="noreferrer" target="_blank" href="'+platform+'">生产平台 ↗</a></div><details><summary>报文与警告（'+job.output.warnings.length+'）</summary><pre>'+esc(JSON.stringify(job.output,null,2))+'</pre></details><h3>实际导入回执 · 人工回填</h3><p>请在平台点击导入并校验，预检不算建单。平台返回 imported 才记为“已导入”，needs_review 只记为“需平台复核”。审核前的 A4 草稿不能用于生产。</p><div class="row"><select id="status">'+['needs_review','imported','duplicate','rejected'].map(k=>'<option>'+k+'</option>').join('')+'</select><input placeholder="批次号" id="batch"><input placeholder="平台订单号" id="order"><button id="receipt">记录回执</button></div><pre>'+esc(JSON.stringify(job.receipt,null,2))+'</pre>'
 }
 container.innerHTML=s;container.scrollTop=0
 $('footer').innerHTML=locked?'<span class="pill">'+job.status+'</span><button id="unlock">解锁修改</button>':'<small id="state">'+(dirty?'修改未保存':'已保存')+'</small><div class="spacer"></div><button id="save">保存修改</button>'+(tab<5?'<button id="continue" class="primary">下一步 →</button>':'')
 function touch(){dirty=true;$('#state').innerText='修改未保存'}
 container.querySelectorAll('[data-path]').forEach(el=>{
 if(el.type!=='checkbox'){
  const focusSource=()=>locate(el.dataset.src,el.dataset.path)
  el.onfocus=focusSource
  el.onpointerdown=()=>{if(document.activeElement===el)focusSource()}
 }
 el.oninput=()=>{if(locked)return;const keys=el.dataset.path.split('.'),k=keys.pop(),record=keys.reduce((a,v)=>a[v],ed)
 if(k==='value'||k==='colorCode'){
  const [name,code]=splitColor(record)
  record.value=name;record.colorCode=code
 }
 record[k]=el.type==='checkbox'?el.checked:el.value;touch()
 if(k!=='checked'&&k!=='approved'){ed.checked=false;let c=$('[data-path="checked"]');if(c)c.checked=false}
 if(['width','height'].includes(k)){ed.approved=false;$('[data-path="approved"]').checked=false}
 review()}
 })
 container.querySelectorAll('[data-ref]').forEach(el=>el.onclick=e=>{e.preventDefault();locate(el.dataset.ref)})
 container.querySelectorAll('[data-color]').forEach(el=>el.onclick=()=>{ed.choice=+el.dataset.color;ed.colorway=autoColorway(d.colors[ed.choice],ed.colors[ed.choice]);ed.checked=false;touch();panel();locate(d.colors[ed.choice].ref)})
 container.querySelectorAll('[data-remove]').forEach(el=>el.onclick=()=>{ed.logos.splice(+el.dataset.remove,1);ed.checked=ed.approved=false;touch();panel()})
 container.querySelectorAll('[data-img],[data-note]').forEach(el=>el.oninput=()=>{const k=el.dataset.img||el.dataset.note;ed.images[k]??={state:'已检测未识别'};ed.images[k][el.dataset.img?'state':'note']=el.value;ed.checked=false;touch()})
 container.querySelectorAll('[data-photo]').forEach(btn=>{
  const id=btn.dataset.photo,box=btn.closest('.sample')
  btn.onclick=()=>{
   const open=box.classList.toggle('expanded')
   btn.setAttribute('aria-expanded',open)
   box.querySelector('.annotation').hidden=!open
   if(open){
    locate(id)
    btn.querySelector('img').decode().then(()=>{
     if(box.isConnected&&box.classList.contains('expanded'))box.scrollIntoView({block:'center'})
    }).catch(()=>notify('原图读取失败，请核对左侧彩稿'))
   }
  }
 })
 container.querySelectorAll('[data-category]').forEach(el=>el.onchange=()=>{
  const id=el.dataset.category
  ed.images[id]??={state:'已检测未识别'}
  ed.images[id].category=el.value
  ed.checked=false;touch();selectedImage=id;tab=imageTab({id});panel()
  const moved=$('[data-photo="'+id+'"]')
  moved?.click()
 })
 if(tab<5)for(const p of meta.overview){
  const linked=p.images.filter(im=>categoryOf(im)!=='brand'&&im.caption?.length&&container.querySelector('[data-caption="'+im.id+'"]'))
  if(linked.length)irPage(p.page).then(ir=>{
   if(!container.isConnected)return
   for(const im of linked){
    const caption=container.querySelector('[data-caption="'+im.id+'"]')
    if(!caption)continue
    caption.innerHTML=im.caption.slice(0,8).map(id=>'<button data-ref="'+id+'">'+esc(ir.objects[+id.split('.')[1]].text)+'</button>').join(' ')
    caption.onclick=e=>{if(e.target.dataset.ref)locate(e.target.dataset.ref)}
   }
  })
 }
 on('#addRow',()=>{rows().push({part:'',value:'',refs:[]});ed.checked=false;touch();panel();$('[data-path="'+rowPath(rows().length-1)+'.part"]').focus()})
 container.querySelectorAll('[data-delete]').forEach(el=>el.onclick=()=>{rows().splice(+el.dataset.delete,1);ed.checked=false;touch();panel()})
 review()
 if(locked)$('#review').hidden=true
 if(locked&&tab!==5)container.querySelectorAll('input:not([type=checkbox])').forEach(e=>e.readOnly=true)
 if(locked&&tab!==5)container.querySelectorAll('input[type=checkbox],select,[data-remove],#add,#addRow,[data-delete],[data-color]').forEach(e=>e.disabled=true)
 on('#add',()=>{ed.logos.push({process:'',position:'',width:'',height:'',refs:[]});ed.checked=ed.approved=false;touch();panel();$('[data-path="logos.'+(ed.logos.length-1)+'.position"]').focus()})
 on('#save',()=>save('save'));on('#lock',()=>save('lock'));on('#unlock',()=>save('unlock'));on('#continue',()=>{tab++;panel()})
 on('#demo',()=>{let tag=job.id.slice(-8);Object.assign(ed.business,{sourceOrderNo:'DEMO-'+tag,customerPoNumber:'DEMO-PO-'+tag,customerName:'课堂虚构客户',quantity:'12',unitPrice:'5',uom:'EA',orderDate:new Date().toISOString().slice(0,10),requestedShipDate:new Date(Date.now()+30*86400000).toISOString().slice(0,10)});ed.checked=false;touch();panel()})
 on('#copy',async()=>{await navigator.clipboard.writeText(JSON.stringify(job.output,null,2));notify('JSON 已复制')})
 on('#receipt',()=>save('receipt',{batch:$('#batch').value,order:$('#order').value,status:$('#status').value}))
}
async function load(){
 const prev=job;job=null
 try{await loadInner()}catch(e){job=prev;if(!prev)showOffline(e);else notify('连接失败：'+(e&&e.message||e))}
}
load()
