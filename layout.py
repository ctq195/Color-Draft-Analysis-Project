"""按页面几何关系和业务标签组织证据。只使用本次上传的页面对象。"""
import re


def cx(o):
    return (o['box'][0]+o['box'][2])/2


def cy(o):
    return (o['box'][1]+o['box'][3])/2


def height(o):
    return max(1,o['box'][3]-o['box'][1])


def right_of(label,texts):
    # 同行优先，容许字号不同，不依赖 PDF 内部的文字存放顺序。
    edge=label['box'][2]
    return min((t for t in texts if t!=label and t['box'][0]>=edge-1
                and abs(cy(t)-cy(label))<max(height(t),height(label))*.48),
               key=lambda t:t['box'][0],default=None)


LABELS={
    'itemNumber':r'style\s*(?:#|id|no\.?|number)?|item\s*(?:no\.?|number)|款号|货号',
    'styleName':r'style\s*(?:desc(?:ription)?|name)|design name|product name|款式名(?:称)?|品名',
    'silhouette':r'silhouette|hat type|帽型',
    'closure':r'closure|back adjustment|后扣',
    'sweatband':r'sweat\s*band|汗带',
    'brim':r'(?:brim|visor) type|帽檐类型',
    'material':r'main fabric|self fabric|shell fabric|主面料',
    'decoration':r'decoration|technique|logo process|装饰工艺',
    'packaging':r'packing method|包装方式',
    'quality':r'quality standard|质检标准',
    'stitching':r'stitch type|车缝工艺'
}


def labelled_fields(texts):
    for label in texts:
        parts=re.split('[:：]',label['text'],maxsplit=1)
        for key,pattern in LABELS.items():
            if not re.fullmatch(pattern,parts[0].strip(),re.I):continue
            if len(parts)>1 and parts[1].strip():
                yield key,label,parts[1].strip()
                continue
            value=right_of(label,texts)
            if not value or value['box'][0]-label['box'][2]>height(label)*14:continue
            if re.search(r'[:：]$',value['text']) or re.fullmatch(r'X{3,}|TBD|FPO\**',value['text'],re.I):continue
            if key=='itemNumber' and not re.fullmatch(r'[\w./-]+',value['text']):continue
            yield key,value,value['text']


def palette(page):
    """色块与右侧或下方标签、横向分栏表以及单独标注的配色。"""
    texts=[t for t in page['objects'] if t['kind']=='text']
    found=[]
    tiles=[]
    def add(t,name,swatch=None):
        c=dict(name=name,ref=t['id'],rows=[])
        if swatch:c['swatch']=swatch['id']
        found.append((t,c))

    for o in page['objects']:
        if o['kind'] not in ('image','vector'):continue
        if o['kind']=='vector' and 'f' not in o.get('shape',''):continue
        x,y,r,b=o['box']
        h=height(o)
        if not 0.6*h<r-x<2.5*h or h<6:continue
        right=right_of(o,texts)
        if right and right['box'][0]-r<h*1.5 and re.fullmatch(r'(?=[\w.]*\d)[\w.]{3,12}\s*[-–]\s*[A-Z]{2,10}(?:/[A-Z]{2,10})*',right['text']):
            add(right,right['text'],o)
            continue
        if o.get('row') or any(x<cx(t)<r and y<cy(t)<b for t in texts):continue
        below=sorted((t for t in texts if b-1<=t['box'][1]<=b+1.3*h and abs(cx(t)-cx(o))<.48*(r-x)),key=cy)
        if not below or below[0]['box'][1]-b>height(below[0]):continue
        code=below[0]['text']
        if not re.fullmatch(r'(?=.*\d)[\w-]{2,12}',code):continue
        lines=[]
        for t in below[1:]:
            if re.search(r'copyright|confidential|^page\s*\d|©',t['text'],re.I) or cy(t)-cy(below[len(lines)])>1.55*height(t) or not re.search('[A-Za-z一-龥]',t['text']):break
            if t['text'].startswith('('):break
            lines.append(t['text'])
        if lines:tiles.append((o,below[0],code+' · '+' '.join(lines)))
    for o,t,name in tiles:
        if any(other!=o and abs(cy(other)-cy(o))<height(o)*.25 and
               abs(height(other)-height(o))<height(o)*.2 and abs(cx(o)-cx(other))>height(o)*.5
               for other,_,_ in tiles):
            add(t,name,o)

    # 根据表头定位色号与名称列，列序可以互换。
    names=[t for t in texts if re.fullmatch(r'colou?r(?:way)?\s*name|配色名(?:称)?|颜色名(?:称)?',t['text'],re.I)]
    for t in texts:
        s=t['text']
        m=re.fullmatch(r'(?:colou?r\s*way|配色(?:方案)?)\s*[:：]\s*(.+)',s,re.I)
        if m:add(t,m[1])
        if re.fullmatch(r'colou?r\s*[:：]|配色[:：]',s,re.I):
            v=right_of(t,texts)
            if v and len(v['text'])<42 and ':' not in v['text']:add(v,v['text'])
        if re.fullmatch(r'colou?r\s*(?:way)?\s*(?:ID|code)|配色编号|色号',s,re.I):
            header=next((n for n in names if abs(cy(n)-cy(t))<height(t)*.5),None)
            if header:
                bottom=t['box'][3]
                for code in sorted(texts,key=cy):
                    if cy(code)<=bottom or abs(code['box'][0]-t['box'][0])>height(t)*1.5:continue
                    if code['box'][1]-bottom>height(t)*3 or not re.fullmatch(r'[\w./-]{2,20}',code['text']):break
                    name=next((n for n in texts if abs(n['box'][0]-header['box'][0])<height(header)*1.5 and abs(cy(n)-cy(code))<height(n)*.5),None)
                    if not name:break
                    add(name,code['text']+' · '+name['text'])
                    bottom=code['box'][3]
                continue
            for code in texts:
                if code['box'][0]<t['box'][2] or abs(cy(code)-cy(t))>.5*height(t):continue
                name=min((v for v in texts if abs(v['box'][0]-code['box'][0])<height(code)
                          and 0<cy(v)-cy(code)<3*height(code)),key=cy,default=None)
                if name:add(name,code['text']+' · '+name['text'])
    if not found and any(re.fullmatch(r'(?:product )?colou?r\s*ways|配色方案',t['text'],re.I) for t in texts):
        # 同一个款号下方并排印刷不同的配色名。
        for t in texts:
            if not re.fullmatch(r'(?=.*\d)[\w-]{3,}',t['text']):continue
            if sum(v['text']==t['text'] for v in texts)<2:continue
            name=min((v for v in texts if abs(cx(t)-cx(v))<height(t)*2 and 0<cy(v)-cy(t)<2*height(t)),key=cy,default=None)
            if name:add(name,name['text'])
    return [c for t,c in sorted(found,key=lambda pair:(pair[0]['box'][1],cx(pair[0])))]


def category(text):
    for key,pattern in [
        ('finish',r'care label|hang\s*tag|packaging|carton|polybag|wash label|质检|吊牌|包装|洗唛'),
        ('logo',r'\blogos?\b|artwork|embroide|embellish|screen\s*print|badge|patch|heat transfer|刺绣|绣花|印花|图案|商标'),
        ('material',r'\bfabric\b|materials?|thread|buckle|webbing|sweatband|trim|binding|面料|辅料|汗带|扣具'),
        ('color',r'colou?r\s*ways?|swatch|pantone|配色|色卡'),
        ('style',r'sketch|measurement|silhouette|款式|尺寸')]:
        if re.search(pattern,text,re.I):return key
    return ''


def classify(page):
    texts=[o for o in page['objects'] if o['kind']=='text']
    w,h=page['size'][2:]
    heading=' '.join(t['text'] for t in texts if cy(t)<h*.16 and len(t['text'])<45)
    for im in page['objects']:
        if im['kind']!='image':continue
        x,y,r,b=im['box']
        row=[page['objects'][int(i.split('.')[1])] for i in im['links']]
        if not row:
            # 当图片没有完全落在单元格内，使用同行右边紧邻的说明列。
            side=sorted((t for t in texts if height(t)<h*.08 and r-2<=t['box'][0]<r+max(20,height(t)*3) and y-height(t)<cy(t)<b+height(t)*1.6),key=cy)
            if side and b-y<h*.3:row=side
        nearby=sorted((t for t in texts if x-12<cx(t)<r+12 and min(abs(t['box'][3]-y),abs(t['box'][1]-b))<height(t)*3),
                      key=lambda t:min(abs(cy(t)-y),abs(cy(t)-b)))
        evidence=row[:10] or nearby[:3]
        words=' '.join(t['text'] for t in evidence)
        key=category(words)
        if re.search(r'binding|webbing|thread',words,re.I) and not re.search(r'\blogo\b',words,re.I):key='material'
        if not key and r-x>.35*w and b-y>.45*h and re.search('cover|style #',heading,re.I):key='style'
        if not key and y<h*.15 and b<h*.22 and .04*w<r-x<w*.46:
            key='brand'
        if not key:key=category(heading)
        if not key and re.search(r'artwork|embroidery|logo',heading,re.I):key='logo'
        if not key:
            local=sorted((t for t in texts if category(t['text']) and len(t['text'])<70),
                         key=lambda t:abs(cx(t)-cx(im))+abs(cy(t)-cy(im)))
            if local and abs(cx(local[0])-cx(im))+abs(cy(local[0])-cy(im))<.18*max(w,h):
                key=category(local[0]['text'])
                if not evidence:evidence=local[:1]
        im['category']=key or 'unknown'
        im['caption']=[o['id'] for o in evidence[:8]]
