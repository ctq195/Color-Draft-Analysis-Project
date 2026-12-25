"""生成仅含虚构内容的合成彩稿 PDF，用于本地闭环与验收。
用法: python scripts/make_synthetic.py <output-dir>
"""
import sys
from pathlib import Path
import pymupdf as pdf


def _text(page, x, y, s, size=11):
    page.insert_text((x, y), s, fontsize=size)


def make(kind='normal', out=None, style='NC-001', name='HARBOR CAP'):
    doc = pdf.open()
    # 第 1 页：封面与款式
    p = doc.new_page(width=900, height=600)
    _text(p, 40, 40, 'NOVACREST SYNTHETIC TECH PACK', 15)
    _text(p, 40, 70, '仅用于本地合成数据验收 · 非真实订单', 10)
    _text(p, 40, 120, f'STYLE #: {style} | {name}', 14)
    _text(p, 40, 160, 'Silhouette: 6-panel baseball', 11)
    _text(p, 40, 180, 'Closure: Snapback', 11)
    _text(p, 40, 200, 'Sweatband: Cotton twill', 11)
    _text(p, 40, 220, 'Brim type: Curved', 11)
    _text(p, 40, 240, 'Packing method: Polybag', 11)
    _text(p, 40, 260, 'Quality standard: AQL 2.5', 11)
    _text(p, 40, 280, 'Stitch type: Single needle', 11)
    _text(p, 40, 320, 'Colourways on page 2 · Logos on page 3 · BOM on page 4', 10)

    # 第 2 页：双配色多行
    p = doc.new_page(width=900, height=600)
    _text(p, 40, 40, 'COLOURWAYS', 14)
    groups = [
        (60, 'COLOUR WAY 1', [('Main:', 'AF45 Navy'), ('Underbrim:', '095A Grey'), ('Sweatband:', 'AF45 Navy')]),
        (210, 'COLOUR WAY 2', [('Main:', 'AETE Black'), ('Underbrim:', '095A Grey'), ('Sweatband:', 'AETE Black')]),
    ]
    for y, head, rows in groups:
        _text(p, 40, y, head, 12)
        for j, (label, value) in enumerate(rows):
            _text(p, 40, y + 25 + j * 20, label, 11)
            _text(p, 160, y + 25 + j * 20, value, 11)

    # 第 3 页：多 Logo 图案（ARTWORK 泳道）
    p = doc.new_page(width=900, height=600)
    _text(p, 40, 40, 'ARTWORK & EXECUTION', 14)
    wide = (90.0, 30.0) if kind == 'overlimit' else (48.0, 22.0)
    lanes = [
        (40, 'Front', 'Embroidery', '50 mm', '25 mm'),
        (360, 'Back', 'Screen print', f'{wide[0]:g} mm', f'{wide[1]:g} mm'),
    ]
    for i, (x, label, proc, w, h) in enumerate(lanes, 1):
        _text(p, x, 80, label, 11)
        _text(p, x, 100, 'ARTWORK', 11)
        _text(p, x, 130, proc, 11)
        _text(p, x, 170, w, 11)
        _text(p, x + 100, 170, h, 11)
        _text(p, x, 200, 'EXECUTION', 11)
        _text(p, x, 225, f'Logo ID: LG-0{i}', 11)
        _text(p, x, 245, 'Colors: ' + ('White, Navy' if i == 1 else 'White, Black'), 11)

    # 第 4 页：结构与 BOM（续表形式）
    p = doc.new_page(width=900, height=600)
    _text(p, 40, 40, 'BOM & MATERIALS', 14)
    material = 'TBD' if kind == 'd6' else 'Cotton Twill'
    _text(p, 40, 80, f'Main fabric: {material}', 11)
    _text(p, 40, 110, 'BOM TABLE (SYNTHETIC)', 11)
    rows = [
        ('M1', 'Main Fabric', material, '100% Cotton'),
        ('M2', 'Sweatband', 'Cotton Twill', '100% Cotton'),
        ('M3', 'Closure', 'Plastic Snapback', 'Plastic'),
    ]
    for i, (code, cat, nm, comp) in enumerate(rows):
        _text(p, 40, 145 + i * 22, f'BOM {code} | {cat} | {nm} | {comp}', 11)
    _text(p, 40, 240, 'Continued synthetic BOM · no real supplier data', 10)

    # 第 5 页：备注
    p = doc.new_page(width=900, height=600)
    _text(p, 40, 40, 'NOTES', 14)
    _text(p, 40, 80, 'Synthetic document for local validation only.', 11)
    _text(p, 40, 100, 'No customer, supplier or production data included.', 11)

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    doc.close()
    return out


def make_large(out, target_mb=31):
    """生成 >=30MB 的合成 PDF，用于性能测试（嵌入确定性随机样式的页面流，不用于解析真实性）。"""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    base = Path(str(out) + '.base.pdf')
    make('normal', base)
    data = base.read_bytes()
    # 在 PDF 尾部追加注释流达到目标大小，保证仍是可解析 PDF；性能测试只验证大文件上传/解析路径。
    need = target_mb * 1024 * 1024 - len(data)
    if need > 0:
        chunk = b'\n% synthetic padding ' + (b'0123456789abcdef' * 4096) + b'\n'
        with out.open('wb') as f:
            f.write(data)
            f.write(b'\n%LARGE-SYNTHETIC-PADDING\n')
            left = need
            while left > 0:
                part = chunk if len(chunk) <= left else chunk[:left]
                f.write(part)
                left -= len(part)
            f.write(b'\n%%EOF\n')
    base.unlink(missing_ok=True)
    return out


if __name__ == '__main__':
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else 'artifacts/synthetic')
    folder.mkdir(parents=True, exist_ok=True)
    for kind, style, name in [
        ('normal', 'NC-001', 'HARBOR CAP'),
        ('d6', 'NC-D6', 'HARBOR CAP D6'),
        ('overlimit', 'NC-090', 'HARBOR CAP 90MM'),
    ]:
        p = make(kind, folder / f'synthetic-{kind}.pdf', style, name)
        print(p, p.stat().st_size)
    p = make_large(folder / 'synthetic-large.pdf')
    print(p, p.stat().st_size)
