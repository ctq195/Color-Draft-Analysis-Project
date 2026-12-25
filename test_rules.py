import unittest
from contract import *
from engine import parse
from verify import FILES
SKIP_REASON='需要 ../彩稿 下的样例 PDF'
class Rules(unittest.TestCase):
    def test_units(self):
        for raw,want in [('44,966 mm',D('44.966')/D('25.4')),('2 1/2"',D('2.5')),('7.62 cm',3),('1/4 in',D('.25'))]:
            self.assertEqual(inches(raw),want)
        for s in ['90','1/0"','-1 cm','123 kg']:
            with self.assertRaises(ValueError):inches(s)
    def test_thresholds(self):
        for w,h,flag in [('76.2mm','1.75in',False),('76.201mm','',True),('','44.46mm',True),('90 mm','23 mm',True)]:
            self.assertEqual(logo(dict(position='front',process='emb',width=w,height=h))['approvalRequired'],flag)
    def test_missing(self):
        for s in ['XXXX','FPO**','TBD','']:self.assertEqual(clean(s),UNKNOWN)
    @unittest.skipUnless(len(FILES)>15,SKIP_REASON)
    def test_five(self):
        t=parse(FILES[2],[1,2,3],False)
        t.update(id='test',parsedAt='2026-12-19T00:00:00Z')
        e=initial(t['draft'])
        self.assertEqual(len(e['colors']),5)
        e.update(checked=True,choice=0,colorway=e['colors'][0][0]['value'])
        e['business']=dict(sourceOrderNo='TEST',customerPoNumber='P',customerName='DEMO',unitPrice='1',quantity='1',uom='EA',orderDate='2026-12-19',requestedShipDate='2027-01-01')
        with self.assertRaisesRegex(ValueError,'超限'):export(t,e)
        e['approved']=True
        data=export(t,e)
        self.assertTrue(data['order']['lines'][0]['logos'][0]['approvalRequired'])
        self.assertNotIn('AEX5',str(data['order']['lines'][0]['colors']))
        e['business']['quantity']='0'
        with self.assertRaises(ValueError):export(t,e)
    @unittest.skipUnless(len(FILES)>15,SKIP_REASON)
    def test_partial_draft(self):
        t=parse(FILES[15],[3],False)
        t.update(id='partial',parsedAt='2026-12-19T00:00:00Z')
        e=initial(t['draft'])
        e['business']=dict(sourceOrderNo='TEST',customerPoNumber='P',customerName='DEMO',unitPrice='1',quantity='1',uom='EA',orderDate='2026-12-19',requestedShipDate='2027-01-01')
        e['values'].update(itemNumber='TEST',styleName='样款',packaging='TBD',quality='',stitching='XXXX')
        e.update(checked=True,colorway='蓝色',manualColors=[dict(part='帽身',value='Dark Blue',colorCode='19-4052 TCX',material='棉')])
        out=export(t,e)
        line=out['order']['lines'][0]
        self.assertEqual(line['colors'][0]['colorCode'],'19-4052 TCX')
        self.assertEqual(line['colors'][0]['position'],'帽身')
        self.assertEqual(line['packaging']['method'],UNKNOWN)
        self.assertEqual(line['quality']['standard'],UNKNOWN)
        self.assertEqual(line['stitching'],[])
        self.assertIn('order.lines.0.colors',out['rawPayload']['manualOverrideFields'])
        e['values']['itemNumber']='FPO**'
        with self.assertRaisesRegex(ValueError,'款号'):export(t,e)

    @unittest.skipUnless(len(FILES)>15,SKIP_REASON)
    def test_decimal(self):
        g=parse(FILES[6],[2],False)['draft']['logos']
        self.assertEqual(len(g),2)
        self.assertEqual(g[1]['width'],'44,966 mm')
        self.assertTrue(logo(g[1])['approvalRequired'])
    @unittest.skipUnless(len(FILES)>15,SKIP_REASON)
    def test_bom_material(self):
        path=next(f for f in FILES if f.name.startswith('CF8K-TNF_FIVE_PANEL'))
        field=parse(path,[6],False)['draft']['fields']['material']
        self.assertEqual(clean(field['value']),'KM5C · Franchise woven washed cotton · 100% Cotton')
        self.assertLess(field['score'],.85)
        self.assertEqual(field['refs'][0].split('.')[0],'6')

    @unittest.skipUnless(len(FILES)>15,SKIP_REASON)
    def test_cover_colors(self):
        d=parse(FILES[15],[1],False)['draft']
        self.assertEqual([c['name'] for c in d['colors']],[
            '0023 - BLK/WHT','068898 - CLBL/WHT','069395 - LITN','076067 - LTIV/IVYG',
            '077100 - LLAV','077101 - MHAZ/RNFG','2449 - WHT/SEAF'])
        self.assertEqual(len({c['swatch'] for c in d['colors']}),7)
        self.assertEqual(initial(d)['colorway'],'')

    @unittest.skipUnless(len(FILES)>15,SKIP_REASON)
    def test_image(self):
        objs=parse(FILES[15],[3],False)['pages'][0]['objects']
        target=next(x for x in objs if x.get('pixels')==[893,406])
        self.assertIn('P0210',[x['text'] for x in objs if x['id'] in target['links']])
if __name__=='__main__':unittest.main()
