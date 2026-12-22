/* Opens every published page in a real browser and fails on a script error, a console error or a missing file.
   The pages with a live 3D scene must bring it up, and must also work without it.
   Run from anywhere, after `npm ci` in this folder:  node tools/checks/smoke.mjs */
import { spawn, execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const ROOT = fileURLToPath(new URL('../../', import.meta.url)), PORT = process.env.PORT || 8799, SITE = `http://localhost:${PORT}`;
const pages = execFileSync('git', ['ls-files', '*.html'], { cwd: ROOT, encoding: 'utf8' }).trim().split('\n')
  .filter(f => !f.startsWith('archive/')).map(f => '/' + f.replace(/index\.html$/, ''));

const WIDE = { viewport: { width: 1280, height: 800 } }, PHONE = { viewport: { width: 390, height: 844 } };
const HOME = '/', RING = '/projects/sage-barista-grind-by-weight/';
const homeUp = () => document.querySelectorAll('.tag').length > 0 && document.documentElement.classList.contains('anim');
const ringUp = () => document.documentElement.classList.contains('ready');
const plain = () => !document.documentElement.classList.contains('anim') && !document.documentElement.classList.contains('gl');
const listed = () => document.querySelectorAll('.bom .row').length > 0 && [...document.querySelectorAll('.bom .row')].every(r => r.getBoundingClientRect().height > 20);

const checks = [
  ...pages.filter(p => p !== HOME && p !== RING).map(p => ({ name: p, path: p, ...WIDE })),
  { name: 'homepage, wide', path: HOME, ...WIDE, until: homeUp },
  { name: 'homepage, phone', path: HOME, ...PHONE, until: homeUp },
  { name: 'homepage, reduced motion', path: HOME, ...WIDE, reducedMotion: 'reduce', until: plain, then: listed },
  { name: 'homepage, no JavaScript', path: HOME, ...WIDE, javaScriptEnabled: false, then: listed },
  { name: 'grind by weight, wide', path: RING, ...WIDE, until: ringUp },
  { name: 'grind by weight, phone', path: RING, ...PHONE, until: ringUp },
  { name: 'grind by weight, reduced motion', path: RING, ...WIDE, reducedMotion: 'reduce', until: plain },
];

let failed = 0;
async function run(browser, { name, path, until, then, ...options }) {
  const problems = [], context = await browser.newContext(options), page = await context.newPage();
  // only this site is under test: nothing goes out to the analytics or anywhere else
  await context.route(url => url.origin !== SITE && url.protocol.startsWith('http'), route => route.fulfill({ body: '' }));
  page.on('pageerror', e => problems.push('script error: ' + e.message));
  page.on('console', m => { if (m.type() === 'error') problems.push('console error: ' + m.text()); });
  page.on('response', r => { if (r.status() >= 400) problems.push(`${r.status()} for ${r.url().replace(SITE, '')}`); });
  try {
    await page.goto(SITE + path, { waitUntil: 'load', timeout: 60000 });
    // wait for the 3D scene, but not once something has already gone wrong
    const giveUp = Date.now() + 60000;
    while (until && !problems.length && !await page.evaluate(until)) {
      if (Date.now() > giveUp) problems.push('after a minute, not in the expected state (3D scene up, or plain page)');
      await page.waitForTimeout(200);
    }
    await page.waitForTimeout(500);
    if (then && !await page.evaluate(then)) problems.push('the projects list is not showing');
  } catch (e) { problems.push(e.message.split('\n')[0]); }
  await context.close();
  console.log(problems.length ? `FAIL ${name}\n     ${problems.join('\n     ')}` : `ok   ${name}`);
  if (problems.length) failed++;
}

const server = spawn('python3', ['tools/serve.py', PORT], { cwd: ROOT, stdio: 'ignore' });
try {
  for (let n = 0; ; n++) {
    if (server.exitCode !== null) throw new Error(`the preview server stopped; is port ${PORT} in use?`);
    try { await fetch(SITE); if (n) break; } catch { if (n > 50) throw new Error('the preview server did not start'); }
    await new Promise(r => setTimeout(r, 100));
  }
  // CI machines have no graphics card, so WebGL is drawn in software
  const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  const queue = [...checks];
  await Promise.all([1, 2].map(async () => { while (queue.length) await run(browser, queue.shift()); }));
  await browser.close();
} finally { server.kill(); }
console.log(`${checks.length} checks, ${failed} failed`);
process.exit(failed ? 1 : 0);
