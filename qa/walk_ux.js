// The UX fixes, checked as the test login: the Send button in reach, the setup question first on a phone, dollars before any run, flights without dinner leftovers
const { open } = require('./lib.js');
(async () => { for (const W of (process.env.WIDTHS || '1440,390').split(',').map(Number)) {
  const q = await open(W), { p, log, ok, txt, has, tap, clean, shot } = q;
  const inView = (sel) => p.$eval(sel, (x) => { const r = x.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight && r.width > 0; }).catch(() => false);
  try {
    await q.signIn(); await tap('#welcomePane [data-play]', 'Play'); await p.waitForTimeout(800); await tap('#pPlay', 'Pause');
    for (let i = 0; i < 8 && !/^07/.test(await txt('.st[aria-current="true"]')); i++) { await tap('#pNext', 'Next'); await p.waitForTimeout(600); }
    await p.waitForTimeout(1500);
    const prim = await p.evaluate(() => [...document.querySelectorAll('.side .btn.primary, .pane.on .btn.primary')].filter((b) => b.offsetParent && !b.disabled).map((b) => b.innerText));
    ok('the last step has one primary button', prim.length === 1, prim.join(' / '));
    await tap('#bizPane details.fold > summary', 'Rather have Singleinterface do it for you?'); await p.fill('#cName', 'A person'); await p.waitForTimeout(300);   // the form sits folded under the builder
    const prim2 = await p.evaluate(() => [...document.querySelectorAll('.side .btn.primary, .pane.on .btn.primary')].filter((b) => b.offsetParent && !b.disabled).map((b) => b.innerText));
    ok('starting the contact form makes its button the one primary', prim2.length === 1 && /connect/i.test(prim2[0]), prim2.join(' / '));
    await tap('[data-setup]', 'Create your agent'); await p.waitForTimeout(600);
    ok('setup: the question and its Next are on the first screen', await inView('#setupPane h2') && await inView('#snext'), `h2 ${await inView('#setupPane h2')} next ${await inView('#snext')}`);
    if (W < 900) ok('phone setup: the question comes before the card', await p.evaluate(() => document.querySelector('#setupPane').getBoundingClientRect().top < document.querySelector('#idc').getBoundingClientRect().top), '');
    ok('my agent before any run shows dollars, not the guided run\'s currency', /about USD \d+/.test(await txt('#idc')) && !/SGD/.test(await txt('#idc')), (await txt('#idc')).slice(-120));
    ok('with nothing picked, What it knows you love says so', /Nothing yet/.test(await txt('#idc')), '');
    await shot('ux-setup'); await clean('setup');
    for (let i = 0; i < 6; i++) { if (!(await has('#snext'))) break; await tap('#snext', 'n'); } await tap('.nextup .btn', 'where'); await p.waitForTimeout(2000);
    ok('a first own agent opens step 02 on one question, categories folded', await has('#dirQ') && await has('details.buy.fold:not([open])'), await txt('#side h1'));
    await tap('[data-cat="dinner"]', 'Dinner out, from the folded categories'); await p.waitForTimeout(1500);
    ok('a first own agent starts with no place borrowed from the guided run', (await p.$eval('#placeQ', (x) => x.value)) === '' && await p.$eval('#goLive', (x) => x.disabled) && /pick a place first/i.test(await txt('#side')), `${await p.$eval('#placeQ', (x) => x.value)} | disabled ${await p.$eval('#goLive', (x) => x.disabled)}`);
    ok('the map asks where, and shows none of the guided run\'s pins', /where should your agent shop/i.test(await txt('#mapnote')) && (await p.$$eval('#map .pin', (x) => x.filter((e) => e.offsetParent !== null).length)) === 0, await txt('#mapnote'));
    await p.type('#placeQ', 'khan market', { delay: 25 }); await p.waitForSelector('#sugg:not([hidden]) button', { timeout: 25000 }).catch(() => {}); await tap('#sugg button', 'Khan Market'); await p.waitForTimeout(2600);
    ok('picking a place enables Send and names the box', !(await p.$eval('#goLive', (x) => x.disabled)) && /Khan Market/.test(await txt('#mapnote')), await txt('#mapnote'));
    ok('where & what: Send is on screen without scrolling', await inView('#goLive'), '');
    await p.mouse.wheel(0, 600); await p.waitForTimeout(400); ok('where & what: Send stays on screen while the form scrolls', await inView('#goLive'), '');
    await shot('ux-where'); await clean('where');
    for (const c of ['hotels', 'food', 'business']) { await tap(`[data-cat="${c}"]`, c); await p.waitForTimeout(500); ok(`${c}: Send is on screen without scrolling`, await inView('#goShop'), ''); }
    await shot('ux-business');
    await tap('[data-cat="hotels"]', 'hotels'); await tap('[data-shop-set="destination|Zahara de los Atunes"]', 'Zahara'); await tap('#goShop', 'send'); await p.waitForSelector('#flightPane [data-find-go], #flightPane .cameback', { timeout: 60000 }).catch(() => {}); if (await has('#flightPane [data-find-go]')) await tap('#flightPane [data-find-go]', 'Talk to it now: skip the directory steps');
    await p.waitForSelector('#flightPane .htalk .turn, #flightPane .deal > .lede', { timeout: 60000 }).catch(() => {}); await p.waitForTimeout(500);
    ok('nothing picked: the agent comes back with why and the one change', await has('.pane.on .cameback') && /came back to you/i.test(await txt('.pane.on .cameback')) && (await p.$$eval('.pane.on .cameback .btn.primary', (x) => x.length)) === 1, (await txt('.pane.on .cameback')).slice(0, 220));
    ok('the budget button names the budget that would work', /Raise the budget to €2,100/.test(await txt('.pane.on .cameback')), (await txt('.pane.on .cameback .cta')).slice(0, 120));
    await shot('ux-cameback');
    if (await has('.pane.on .cameback [data-shop-again="demo"]')) { await tap('.pane.on .cameback [data-shop-again="demo"]', 'Try its test hotel'); await p.waitForSelector('#flightPane .ticket', { timeout: 60000 }).catch(() => {});
      ok('one tap asks again and finds a room', await has('#flightPane .ticket') && !(await has('.pane.on .cameback')), (await txt('#side .story h1')).slice(0, 80)); }
    await tap('[data-shop-clear]', 'clear');
    await tap('[data-cat="flights"]', 'flights'); await p.waitForTimeout(1800);
    ok('flights: no Draw a box, and a world map until cities are picked', !(await p.locator('#drawBtn').isVisible()) && (await p.evaluate(() => document.querySelector('#mapnote').textContent)).includes('Pick where you fly'), await txt('#mapnote'));
    ok('flights: Send is on screen (dimmed until two cities)', await inView('#goFly'), '');
    ok('flights: the budget shows the wallet\'s currency and dollars', /(\d+ SI COINS|₹[\d,]+) ≈ USD/i.test(await txt('#flyBudgetL')), await txt('#flyBudgetL'));
    await shot('ux-flights'); await clean('flights');
    await p.type('[data-fly="from"]', 'Delhi', { delay: 25 }); await p.waitForSelector('[data-sugg-for="from"]:not([hidden]) button', { timeout: 20000 }).catch(() => {});
    ok('flights: a city search answers through our server', await has('[data-sugg-for="from"] button'), await txt('[data-sugg-for="from"]'));
    if (await has('[data-sugg-for="from"] button')) await tap('[data-sugg-for="from"] button', 'Delhi');
    await tap('[data-cat="dinner"]', 'dinner'); await p.waitForTimeout(800);
    ok('back on Dinner: the box and Draw a box return', await p.locator('#drawBtn').isVisible() && await has('#placeQ'), '');
  } catch (e) { q.R.fail.push('walk stopped: ' + String(e).slice(0, 200)); log('WALK STOPPED', String(e).slice(0, 300)); }
  await q.done(); } })();
