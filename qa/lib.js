// Shared by the QA walks: the standing test login, real clicks (no force), expectation-first checks, and a record of every error
const { chromium } = require('playwright-core');
const BASE = process.env.BASE || 'https://agent-market-phi.vercel.app';

async function open(W) {
  const b = await chromium.launch({ executablePath: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' });
  const ctx = await b.newContext({ viewport: { width: W, height: W < 900 ? 844 : 900 }, isMobile: W < 900, hasTouch: W < 900 });
  const p = await ctx.newPage();
  await p.addInitScript(() => { window.__said = []; if (window.speechSynthesis) { speechSynthesis.speak = (u) => { window.__said.push(u.text.slice(0, 50)); setTimeout(() => u.onstart && u.onstart(), 0); }; } });
  const R = { W, pass: 0, fail: [], errs: [], bad: [] };
  p.on('pageerror', (e) => R.errs.push('page error: ' + String(e).slice(0, 200)));
  p.on('console', (m) => { if (m.type() === 'error' && !/favicon|Failed to load resource/.test(m.text())) R.errs.push('console: ' + m.text().slice(0, 200)); });
  p.on('response', (r) => { const u = r.url(); if (r.status() >= 400 && !/favicon/.test(u)) R.bad.push(`${r.status()} ${u.replace(BASE, '').slice(0, 90)}`); });
  p.on('requestfailed', (r) => { const u = r.url(); if (!/tile|arcgis|nominatim/.test(u) && r.failure()?.errorText !== 'net::ERR_ABORTED') R.bad.push(`failed ${u.replace(BASE, '').slice(0, 90)} ${r.failure()?.errorText}`); });
  const log = (...a) => console.log(W, ...a);
  // expect: what should be true, written before it is checked
  const ok = (expect, cond, got) => { if (cond) { R.pass++; if (process.env.VERBOSE) log('PASS', expect, got !== undefined ? '| ' + String(got).slice(0, 140) : ''); } else { R.fail.push(`${expect} | got: ${String(got).slice(0, 200)}`); log('FAIL', expect, '| got:', String(got).slice(0, 240)); } };
  const txt = (sel) => p.$eval(sel, (x) => x.innerText.replace(/\s+/g, ' ').trim()).catch(() => '');
  const has = async (sel) => !!(await p.$(sel));
  const vis = (sel) => p.locator(sel).first().isVisible().catch(() => false);
  // a person's tap: scrolled into view, hit-tested, never forced
  const tap = async (sel, what) => { try { await p.evaluate((q) => { const el = document.querySelector(q), d = el?.closest('details:not([open])'); if (d && !el.closest('summary')) d.querySelector('summary')?.click(); }, sel).catch(() => {}); await p.locator(sel).first().click({ timeout: 8000 }); await p.waitForTimeout(350); return true; } catch (e) { R.fail.push(`tap ${what || sel}: ${String(e).split('\n')[0].slice(0, 160)}`); log('FAIL tap', what || sel, String(e).split('\n').slice(0, 6).join(' ').slice(0, 300)); return false; } };
  const step = () => txt('.st[aria-current="true"]');
  const pane = () => p.$eval('.pane.on', (x) => x.id).catch(() => 'none');
  const bar = () => p.$eval('#player', (x) => x.classList.contains('on')).catch(() => false);
  // what no screen should ever show, and nothing wider than the screen
  const clean = async (where) => {
    const t = await p.evaluate(() => [...document.querySelectorAll('.side, .pane.on, #drawer.on, header.top')].map((x) => x.innerText).join('\n'));
    const m = t.match(/[^\n]{0,40}(\bundefined\b|\bNaN\b|\[object |\bnull\b|\$\{)[^\n]{0,40}/);
    ok(`${where}: no raw code words on screen`, !m, m && m[0]);
    ok(`${where}: nothing wider than the screen`, !(await p.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)), await p.evaluate(() => document.documentElement.scrollWidth + ' > ' + innerWidth));
    const wrap = await p.evaluate(() => [...document.querySelectorAll('.btn.primary')].filter((b) => b.offsetParent).filter((b) => { const r = document.createRange(); r.selectNodeContents(b); return new Set([...r.getClientRects()].map((x) => Math.round(x.top))).size > 1; }).map((b) => b.innerText.slice(0, 40)));
    ok(`${where}: primary buttons stay on one line`, !wrap.length, wrap.join(' / '));
    const prim = await p.evaluate(() => [...document.querySelectorAll('.side .btn.primary, .pane.on .btn.primary')].filter((b) => b.offsetParent && !b.disabled).map((b) => b.innerText.slice(0, 30)));
    if (prim.length > 1) (R.notes = R.notes || new Set()).add(`${where}: ${prim.length} primary buttons: ${prim.join(' / ')}`);
  };
  const shot = (name) => p.screenshot({ path: `${(process.env.S || require('os').tmpdir())}/qa-${name}-${W}.png` }).catch(() => {});
  const signIn = async () => { await p.goto(`${BASE}/test?key=${encodeURIComponent(process.env.TEST_KEY)}`); await p.waitForSelector('#welcomePane h1', { timeout: 30000 }); await p.waitForTimeout(800); };
  const done = async () => { if (R.notes) log('NOTES (more than one primary button on a screen): ' + [...R.notes].join(' ## ')); log(`RESULT: ${R.pass} passed, ${R.fail.length} failed | page/console errors: ${R.errs.length ? [...new Set(R.errs)].slice(0, 6).join(' ## ') : 'none'} | bad responses: ${R.bad.length ? [...new Set(R.bad)].slice(0, 8).join(' ## ') : 'none'}`); await b.close(); return R; };
  return { p, R, log, ok, txt, has, vis, tap, step, pane, bar, clean, shot, signIn, done, BASE };
}
module.exports = { open };
