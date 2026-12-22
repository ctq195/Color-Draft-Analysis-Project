"""从空白画布生成新稿件，独立于本机彩稿目录。"""
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import pymupdf as pdf
from engine import parse


class LayoutTests(unittest.TestCase):
    def read(self,doc):
        with TemporaryDirectory() as folder:
            path=Path(folder)/'sample.pdf'
            doc.save(path)
            return parse(path,list(range(1,len(doc)+1)),False)

    def test_reordered_columns_and_pages(self):
        for x,y in [(50,260),(280,80)]:
            with self.subTest(code_column=x),pdf.open() as doc:
                doc.new_page().insert_text((40,90),'Product Name: Alpine')
                p=doc.new_page()
                for n,(code,name) in enumerate([('Colour Code','Colour Name'),('06AZ','Dune'),('8Z12','Sea Salt')]):
                    p.insert_text((y,140+25*n),name)
                    p.insert_text((x,140+25*n),code)
                draft=self.read(doc)['draft']
                self.assertEqual(draft['fields']['styleName']['value'],'Alpine')
                self.assertEqual([c['name'] for c in draft['colors']],['06AZ · Dune','8Z12 · Sea Salt'])
                self.assertTrue(all(c['ref'].startswith('2.') for c in draft['colors']))

    def test_vector_palette_and_split_labels(self):
        with pdf.open() as doc:
            doc.new_page()
            p=doc.new_page(width=900,height=420)
            p.insert_text((290,80),'0008-K')
            p.insert_text((180,80),'Style ID')
            for x,code,name in [(100,'M73','Pearl'),(230,'Q83','Fog')]:
                p.draw_rect((x,160,x+56,216),fill=(.4,.5,.6))
                p.insert_text((x+15,230),code)
                p.insert_text((x+15,244),name)
            draft=self.read(doc)['draft']
            self.assertEqual(draft['fields']['itemNumber']['value'],'0008-K')
            self.assertEqual([c['name'] for c in draft['colors']],['M73 · Pearl','Q83 · Fog'])

    def test_same_picture_different_roles(self):
        with pdf.open() as doc:
            p=doc.new_page()
            pix=pdf.Pixmap(pdf.csRGB,(0,0,32,32),False)
            pix.clear_with(95)
            for n,label in enumerate(['Front logo','Main fabric','Hang tag','Unlabelled']):
                y=140+n*170
                p.insert_image((85,y,135,y+50),pixmap=pix)
                p.insert_text((145,y+22),label)
            page=self.read(doc)['pages'][0]
            self.assertEqual([o['category'] for o in page['objects'] if o['kind']=='image'],['logo','material','finish','unknown'])

    def test_unrelated_numbers(self):
        with pdf.open() as doc:
            p=doc.new_page()
            p.insert_text((45,65),'Invoice 778812')
            p.insert_text((50,265),'Part 2 - CF')
            self.assertEqual(self.read(doc)['draft']['colors'],[])

    def test_chinese_fields(self):
        with pdf.open() as doc:
            p=doc.new_page()
            for i,s in enumerate(['款号：XZ-07','款式名称：轻量帽','配色方案：晨雾蓝']):
                p.insert_text((100,140+i*40),s,fontname='china-s')
            d=self.read(doc)['draft']
            self.assertEqual(d['fields']['styleName']['value'],'轻量帽')
            self.assertEqual(d['colors'][0]['name'],'晨雾蓝')

    def test_model_roles(self):
        from unittest.mock import patch
        with pdf.open() as doc,TemporaryDirectory() as folder:
            p=doc.new_page()
            p.insert_text((40,60),'Style #: GX-04')
            p.insert_text((40,95),'Concept code:')
            p.insert_text((170,95),'YY-88')
            p.insert_text((40,125),'Decoration: Printed patch')
            p.insert_text((40,160),'Details: Left side')
            p.insert_text((40,195),'Main fabric: Cotton Twill')
            p.insert_text((40,230),'Closure: TBD')
            path=Path(folder)/'model.pdf'
            doc.save(path)
            answer=dict(itemNumber='YY-88',decoration='Left side',material='Cotton',closure='TBD')
            with patch('engine.infer',return_value=(answer,[])):
                result=parse(path,[1],False,'qwen3-vl:2b')
            fields=result['draft']['fields']
            self.assertFalse(any(f.get('alternative') for f in fields.values()))
            self.assertEqual(result['calls'][0]['answer'],answer)
            self.assertEqual(fields['itemNumber']['value'],'GX-04')

    def test_genuine_disagreement(self):
        from unittest.mock import patch
        with pdf.open() as doc,TemporaryDirectory() as folder:
            p=doc.new_page()
            p.insert_text((40,60),'Style #: GX-04')
            p.insert_text((40,95),'Style #: GX-09')
            path=Path(folder)/'different.pdf'
            doc.save(path)
            with patch('engine.infer',return_value=({'itemNumber':'GX-09'},[])):
                result=parse(path,[1],False,'qwen3-vl:2b')
            field=result['draft']['fields']['itemNumber']
            self.assertEqual(field['alternative'],'GX-09')
            self.assertEqual(field['refs'][1],'1.1')
