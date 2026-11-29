// The standing live-run walk: signs in as our own test login, configures an agent, runs one real live run
// and checks every scene it produces. Costs one live run (about $0.10 of model calls, capped at $1).
//
//   set -a; . ./.env; set +a; PASS="$DEMO_PASSCODE" NODE_PATH=<playwright-core dir>/node_modules \
//     BASE=https://agent-market-phi.vercel.app node scripts/walk_live.js [1440|390] [neighbourhood] [cuisine]
//
// The test login is "QA Walker". The passcode is read from the environment and never printed.
// Exit code 0 = every check passed; 1 = at least one failed (each failure is printed as FAIL).
const { chromium } = require('playwright-core');

const BASE = process.env.BASE || 'http://127.0.0.1:8080';
const W = +(process.argv[2] || 390), PLACE = process.argv[3] || 'Indiranagar, Bengaluru', CUISINE = process.argv[4] || 'Indian';
const OUT = process.env.OUT || '/tmp';
const LOGIN = 'QA Walker';
let failed = 0;
const check = (ok, what, seen) => { console.log(`${ok ? 'ok  ' : 'FAIL'} ${what}${seen !== undefined ? ` · ${seen}` : ''}`); if (!ok) failed++; };

(async () => {
  if (!process.env.PASS) { console.log('FAIL PASS is not set (export it from DEMO_PASSCODE)'); process.exit(1); }
  const b = await chromium.launch({ executablePath: process.env.CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' });
  const mob = W < 900;
  const ctx = await b.newContext({ viewport: { width: W, height: mob ? 844 : 900 }, isMobile: mob, hasTouch: mob });
  const p = await ctx.newPage(); const errs = []; p.on('pageerror', (e) => errs.push(String(e)));
  const tap = (sel) => (mob ? p.tap(sel) : p.click(sel));
  const goScene = (n) => p.evaluate((n) => document.querySelector(`.st[data-go="${n}"]`).click(), n);

  // 1. sign in as the test login; it has done the guided walk before, so setup is open
  await p.goto(BASE + '/?invite=' + encodeURIComponent(process.env.PASS));
  await p.fill('#name', LOGIN); await tap('#go'); await p.waitForSelector('#welcomePane h1'); await p.waitForTimeout(800);
  await p.evaluate(() => fetch('/api/walked', { method: 'POST' }));
  await goScene(7); await p.waitForTimeout(600);
  check(!!(await p.$('#side [data-setup]')), 'last scene offers "configure your own agent"');

  // 2. configure: one cuisine, cheapest, both deal-breakers
  await tap('#side [data-setup]'); await p.waitForTimeout(500);
  check((await p.textContent('#idc .nm')).includes('QA'), 'setup opens the test login\'s own agent', (await p.textContent('#idc .nm')).trim());
  await tap('#snext'); await p.waitForTimeout(300);
  const love = `[data-love="Food|${CUISINE}"]`;
  if ((await p.getAttribute(love, 'aria-pressed')) !== 'true') await tap(love);
  await p.waitForTimeout(200);
  for (let i = 0; i < 4; i++) { await tap('#snext'); await p.waitForTimeout(300); }

  // 3. where and what
  await tap('#side [data-go="2"]'); await p.waitForTimeout(1200);
  check((await p.$$('.buy .pick[disabled]')).length >= 3, 'categories beyond dinner are shown as being built');
  await p.fill('#placeQ', PLACE); await p.press('#placeQ', 'Enter'); await p.waitForTimeout(4000);
  check((await p.textContent('.readback')).includes(CUISINE), 'the readback carries the cuisine', CUISINE);

  // 4. the live run
  const t0 = Date.now(); await tap('#goLive');
  await p.waitForTimeout(6000);
  check(/Live/i.test(await p.textContent('#feed').catch(() => '')), 'the scan streams live');
  await p.screenshot({ path: `${OUT}/walk-live-${W}-scan.png` });
  await p.waitForURL(/live=1/, { timeout: 280000 }); await p.waitForTimeout(3000);
  check(true, 'live run finished', `${Math.round((Date.now() - t0) / 1000)} s`);
  check((await p.textContent('#pPlay')).trim() === 'Pause', 'the result plays on by itself');

  // 5. the result belongs to this login and follows its choices
  const r = await p.evaluate(async () => (await fetch('/api/journey/last')).json());
  check(r.by === 'QA', 'the run is this login\'s own', r.by);
  const types = r.talk.talks.map((x) => r.scan.shops.find((s) => s.place.place_id === x.id).place);
  check(types.length > 0, 'its agent negotiated', `${types.length} restaurants`);
  const WORDS = { indian: ['indian', 'dosa', 'biryani', 'tandoor', 'udupi', 'chettinad', 'punjabi', 'thali'], italian: ['italian', 'pizza', 'pasta', 'trattoria', 'osteria', 'pizzeria'],
    japanese: ['japanese', 'sushi', 'ramen', 'izakaya', 'omakase', 'yakitori', 'udon', 'tempura', 'teppanyaki'], 'south indian': ['south indian', 'dosa', 'idli', 'udupi', 'chettinad', 'kerala', 'andhra'] };
  const words = WORDS[CUISINE.toLowerCase()] || [CUISINE.toLowerCase()];
  const match = (pl) => words.some((w) => `${pl.primary_type} ${pl.name}`.toLowerCase().includes(w));
  const widened = r.talk.passport.cuisine_widened;
  check(widened ? !types.some(match) : types.some(match), widened ? 'no place of the cuisine fit, and the run says it widened' : 'its agent negotiates with the picked cuisine', widened || types.map((pl) => pl.primary_type).join(', '));
  // the same list the server drops on (journey.OTHER_CUISINES), as whole words
  const OTHER = ['indian', 'italian', 'japanese', 'sushi', 'ramen', 'chinese', 'thai', 'korean', 'mexican', 'french', 'american', 'burger', 'pizza', 'seafood', 'vietnamese', 'indonesian', 'malaysian', 'mediterranean', 'middle eastern', 'lebanese', 'turkish', 'greek', 'spanish', 'german', 'steak', 'barbecue', 'bakery', 'dessert', 'ice cream', 'continental', 'european', 'asian', 'fusion', 'tibetan', 'nepali', 'bengali', 'punjabi', 'south indian', 'north indian', 'kerala', 'andhra', 'chettinad', 'hyderabadi', 'mughlai', 'cantonese', 'dim sum', 'noodle', 'hamburger', 'sandwich', 'brunch', 'breakfast', 'cafe', 'coffee', 'tea', 'juice', 'pub', 'bar'];
  const COMMON = ['vegan', 'vegetarian', 'bar', 'pub', 'cafe', 'coffee', 'tea', 'juice', 'brunch', 'breakfast', 'fusion', 'asian', 'european', 'continental', 'american', 'noodle'];
  const hit = (w, x) => new RegExp(`\\b${w}s?\\b`).test((x || '').toLowerCase());
  const names = (pl) => OTHER.some((w) => hit(w, pl.primary_type)) || OTHER.some((w) => !COMMON.includes(w) && hit(w, pl.name));
  if (!widened) check(types.every((pl) => match(pl) || !names(pl)), 'no negotiation with a place of another named cuisine', types.map((pl) => pl.primary_type).join(', '));
  const rules = r.talk.passport.rules || [];
  check(!rules.some((x) => /\bonly\b/i.test(x) && x.toLowerCase().includes(CUISINE.toLowerCase())), 'cuisine shows as a preference, never "only"', rules.join(' · '));
  const winner = r.talk.decision.winner;
  for (const n of [4, 5, 6, 7]) { await goScene(n); await p.waitForTimeout(n === 5 ? 2500 : 1200); await p.screenshot({ path: `${OUT}/walk-live-${W}-s${n}.png`, fullPage: mob }); }
  await goScene(6); await p.waitForTimeout(1200);
  const head = (await p.textContent('#side h1')).trim();
  check(winner ? /Booked|Switched/.test(head) : /Nothing booked/.test(head), 'the deal headline tells the truth', `${head} · ${winner ? 'booked' : 'nothing booked'}`);
  if (winner) {
    const ticket = (await p.textContent('.wal b')).trim();
    await p.evaluate(() => document.querySelector('#idc .row')?.click()); await p.waitForTimeout(200);
    const card = await p.$$eval('#idc .lim b', (xs) => xs.map((x) => x.textContent.trim()));
    check(card.includes(ticket), 'agent card wallet matches the ticket', `${ticket} / ${card[0]}`);
  }
  check(/lost this booking/.test(await p.textContent('#dealPane')), 'the losses lead the deal page');

  // 6. another login never sees this run
  const other = await b.newContext(); const q = await other.newPage();
  await q.goto(BASE + '/?invite=' + encodeURIComponent(process.env.PASS)); await q.fill('#name', 'QA Other ' + Date.now() % 1000); await q.click('#go'); await q.waitForSelector('#welcomePane h1');
  const theirs = await q.evaluate(async () => (await fetch('/api/journey/last')).json());
  check(!theirs.by, 'a second login cannot open this run');
  await other.close();

  check(!(await p.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1)), 'no sideways scroll');
  check(!errs.length, 'no page errors', errs.join(' | ') || 'none');
  console.log(failed ? `${failed} FAILED` : 'ALL PASSED', `· screenshots in ${OUT}`);
  await b.close(); process.exit(failed ? 1 : 0);
})().catch((e) => { console.log('FAIL walk crashed:', String(e).split('\n')[0]); process.exit(1); });
