from playwright.sync_api import sync_playwright,expect
from pathlib import Path
import json,re
url='https://www.langhub.cn/light-systems/ls-cd4069b56dc49f9dba94c0f8e07a4ce0/'
out=Path('.local')
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel='msedge')
    page=browser.new_page(viewport={'width':1500,'height':1000})
    page.set_default_timeout(45000)
    page.goto(url,wait_until='domcontentloaded',timeout=45000)
    frame=page.frame_locator('iframe').first
    def click(t):frame.get_by_text(t,exact=True).first.click();page.wait_for_timeout(600)
    click('AI 彩稿接入')
    # Only structured teaching orders go to the specified classroom platform.
    ids=json.loads((out/'ids.json').read_text())
    for n,id in enumerate(ids+ids[:1]):
        frame.locator('textarea').first.fill((out/(id+'.json')).read_text(encoding='utf8'))
        click('导入并校验')
        expect(frame.get_by_text('导入并校验',exact=True).first).to_be_enabled(timeout=100000)
        page.wait_for_timeout(1300)
        content=frame.locator('body').inner_text()
        (out/f'receipt{n}.txt').write_text(content,encoding='utf8')
        print(content[1100:1490],frame.locator('button').all_text_contents()[10:21])
        print(content[1040:1150],flush=True)
        page.screenshot(path=out/f'receipt{n}.png')

