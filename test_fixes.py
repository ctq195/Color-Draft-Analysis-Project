"""针对复核缺陷的回归测试：全部从空白画布生成，不依赖本机彩稿目录。"""
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import pymupdf as pdf
from engine import parse
from contract import initial, issues, logo, UNKNOWN


class Fixes(unittest.TestCase):
    def read(self,doc):
        with TemporaryDirectory() as folder:
            path=Path(folder)/'sample.pdf'
            doc.save(path)
            return parse(path,list(range(1,len(doc)+1)),False)

    def test_multiline_colourway_keeps_last_row(self):
        with pdf.open() as doc:
            p=doc.new_page(width=900,height=600)
            p.insert_text((40,70),'COLOUR WAY 1')
            p.insert_text((40,95),'Main:')
            p.insert_text((160,95),'AF45 Navy')
            p.insert_text((40,115),'Underbrim:')
            p.insert_text((160,115),'095A Grey')
            p.insert_text((40,150),'COLOUR WAY 2')
            p.insert_text((40,175),'Main:')
            p.insert_text((160,175),'AETE Black')
            draft=self.read(doc)['draft']
            self.assertEqual([c['name'] for c in draft['colors']],['COLOUR WAY 1','COLOUR WAY 2'])
            self.assertEqual([r['part'] for r in draft['colors'][0]['rows']],['Main','Underbrim'])
            self.assertEqual([r['value'] for r in draft['colors'][0]['rows']],['AF45 Navy','095A Grey'])
            self.assertEqual([r['value'] for r in draft['colors'][1]['rows']],['AETE Black'])

    def test_single_row_colourway_unchanged(self):
        with pdf.open() as doc:
            p=doc.new_page(width=900,height=600)
            p.insert_text((40,70),'COLOUR WAY 1')
            p.insert_text((40,95),'Main:')
            p.insert_text((160,95),'AF45 Navy')
            p.insert_text((40,150),'COLOUR WAY 2')
            p.insert_text((40,175),'Main:')
            p.insert_text((160,175),'AETE Black')
            draft=self.read(doc)['draft']
            self.assertEqual([[r['value'] for r in c['rows']] for c in draft['colors']],[['AF45 Navy'],['AETE Black']])

    def test_style_line_split_before_generic_label(self):
        with pdf.open() as doc:
            p=doc.new_page(width=900,height=600)
            p.insert_text((40,40),'STYLE #: AB12345 | TEST CAP')
            fields=self.read(doc)['draft']['fields']
            self.assertEqual(fields['itemNumber']['value'],'AB12345')
            self.assertEqual(fields['styleName']['value'],'TEST CAP')

    def test_short_style_code_with_pipe(self):
        with pdf.open() as doc:
            p=doc.new_page(width=900,height=600)
            p.insert_text((40,40),'Style #: GX-04 | Alpine Cap')
            p.insert_text((40,70),'Style #: GX-09')
            fields=self.read(doc)['draft']['fields']
            self.assertEqual(fields['itemNumber']['value'],'GX-04')
            self.assertEqual(fields['styleName']['value'],'Alpine Cap')

    def test_artwork_lane_title_not_position(self):
        with pdf.open() as doc:
            p=doc.new_page(width=900,height=600)
            p.insert_text((40,40),'STYLE #: AB12345 | TEST CAP')
            p.insert_text((300,40),'ARTWORK')
            p.insert_text((300,60),'Front embroidery')
            p.insert_text((300,80),'90 mm')
            p.insert_text((420,80),'40 mm')
            p.insert_text((300,100),'EXECUTION')
            draft=self.read(doc)['draft']
            self.assertEqual(len(draft['logos']),1)
            g=draft['logos'][0]
            self.assertEqual(g['position'],'')
            self.assertEqual((g['width'],g['height']),('90 mm','40 mm'))
            warnings=issues(draft,initial(draft))
            self.assertIn('Logo 1 部位待确认',warnings)

    def test_comma_is_european_decimal(self):
        # K1-06：逗号按欧式小数读；K1-04：approvalRequired 只看未舍入英寸 宽 > 3.00 或 高 > 1.75（等号不触发）
        g=logo(dict(position='front',process='embroidery',width='1,000 mm',height='20 mm'))
        self.assertFalse(g['approvalRequired'])
        self.assertIn('逗号',g['notes'])
        g=logo(dict(position='front',process='embroidery',width='12,5 mm',height='20 mm'))
        self.assertFalse(g['approvalRequired'])
        self.assertNotIn('逗号',g['notes'])
        g=logo(dict(position='front',process='embroidery',width='44,966 mm',height='20 mm'))
        self.assertAlmostEqual(g['width'],44.966/25.4,places=5)
        self.assertFalse(g['approvalRequired'])   # 44.966 mm = 1.77 in < 3 in（宽），不超限
        self.assertIn('逗号',g['notes'])
        # 实况用例：MUFC sign off 40 mm × 14,481 mm（欧式小数 14.481 mm = 0.57 in，不超限）
        g=logo(dict(position='front',process='embroidery',width='40 mm',height='14,481 mm'))
        self.assertFalse(g['approvalRequired'])
        self.assertIn('逗号',g['notes'])
        # 同为欧式小数但确实超限：高 44,966 mm = 1.77 in > 1.75 in → 需审批
        g=logo(dict(position='front',process='embroidery',width='40 mm',height='44,966 mm'))
        self.assertTrue(g['approvalRequired'])
        self.assertIn('逗号',g['notes'])

    def test_lane_heading_position_treated_as_unknown(self):
        g=logo(dict(position='ARTWORK',process='embroidery',width='10 mm',height='10 mm'))
        self.assertEqual(g['position'],UNKNOWN)
        self.assertFalse(g['approvalRequired'])


if __name__=='__main__':
    unittest.main()
