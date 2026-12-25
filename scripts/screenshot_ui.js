// 用法: node scripts/screenshot_ui.js <out-dir> <prefix> [url] [taskId]
const path = require('path');
const fs = require('fs');
let chromium;
try { ({ chromium } = require('/opt/neo-noumi/playwright-cli/node_modules/playwright-core')); }
catch (e) { ({ chromium } = require('playwright-core')); }
const EXE = process.env.PW_CHROMIUM || '/opt/neo-noumi/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-linux64/chrome-headless-shell';
const outDir = process.argv[2] || 'artifacts/screenshots';
const prefix = process.argv[3] || 'shot';
const url = process.argv[4] || 'http://127.0.0.1:8732/';
const taskId = process.argv[5] || '';
(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch({ headless: true, executablePath: EXE, args: ['--no-sandbox'] });
  for (const [w, h, tag] of [[1440, 900, '1440x900'], [375, 812, '375x812']]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    await page.goto(url, { waitUntil: 'networkidle' });
    await page.waitForTimeout(600);
    if (taskId) {
      const el = page.locator(`button.task[data-id="${taskId}"]`).first();
      if (await el.count()) { await el.click(); await page.waitForTimeout(1000); }
    }
    const file = path.join(outDir, `${prefix}-${tag}.png`);
    await page.screenshot({ path: file, fullPage: false });
    console.log(file);
    await ctx.close();
  }
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
