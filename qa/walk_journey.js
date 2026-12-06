// QA walk A (free): a fresh first visit as the test login. Guided run to the end, then my own agent: setup, where & what, every real-agent category, Back, reload, sign out.
const { open } = require('./lib.js');
(async () => { for (const W of (process.env.WIDTHS || '1440,390').split(',').map(Number)) {
  const q = await open(W), { p, log, ok, txt, has, vis, tap, step, pane, bar, clean, shot } = q;
  try {
    // ---- 1. first visit
    await q.signIn();
    ok('first visit lands on the welcome screen with a headline', (await txt('#welcomePane h1')).length > 5, await txt('#welcomePane h1'));
    log('welcome buttons:', (await p.$$eval('#welcomePane button', (x) => x.map((b) => b.innerText.trim()).join(' / '))));
    ok('header never says prototype', !/prototype/i.test(await txt('header.top')), await txt('header.top .who'));
    await clean('welcome');
    // ---- 2. before the walk, my own agent is locked with a plain reason
    if (await has('#welcomePane [data-setup]')) { await tap('#welcomePane [data-setup]', 'Create your agent (before the walk)'); log('before walking, Create your agent ->', await pane(), '|', (await txt('#setupPane .askc')).slice(0, 120)); }
    else { await tap('.st[data-go="1"]', 'step 1 chip'); }
    ok('before the walk, setup says walk first and offers Play', /walk/i.test(await txt('#setupPane')) && await has('#setupPane [data-play]'), (await txt('#setupPane')).slice(0, 140));
    ok('before the walk, the setup tiles are dimmed and cannot be tapped', await p.$eval('[data-persona="Student"]', (x) => getComputedStyle(x).pointerEvents === 'none' && +getComputedStyle(x.closest('.stepc')).opacity < 1).catch(() => false), 'tile is live');
    // ---- 3. the guided run, start to finish
    await tap('#setupPane [data-play]', 'Play the run');
    ok('the guided run shows its bar', await bar(), await step());
    const seen = new Set(); let pausedOnce = false, t0 = Date.now();
    while (Date.now() - t0 < 420000) {
      const s = await step(); if (s && !seen.has(s)) { seen.add(s); log('guided run at:', s, '|', (await txt('#side h1')).slice(0, 70)); await clean('guided ' + s.slice(0, 2));
        ok(`guided ${s.slice(0, 2)}: header says guided run`, /guided run/i.test(await txt('#runTag')), await txt('#runTag')); }
      if (!pausedOnce && seen.size === 3) { pausedOnce = true; await tap('#pPlay', 'Pause'); ok('Pause turns into Play', (await txt('#pPlay')) === 'Play', await txt('#pPlay')); const at = await step(); await p.waitForTimeout(2500);
        ok('paused run stays on its step', (await step()) === at, await step()); await tap('#pBack', 'Back'); await tap('#pNext', 'Next'); await tap('#pPlay', 'Play again'); }
      if (/^07/.test(s)) break; await p.waitForTimeout(1500); }
    ok('the guided run reaches step 07', /^07/.test(await step()), [...seen].join(' > '));
    await p.waitForTimeout(3000); await shot('guided-end');
    // ---- 4. my own agent
    ok('the last step offers Create your agent', await vis('[data-setup]'), await pane());
    await tap('[data-setup]', 'Create your agent');
    ok('setup opens at step 1 of 5', /1 OF 5/i.test(await txt('#setupPane .eyebrow')), await txt('#setupPane .eyebrow'));
    ok('my setup has no guided-run bar', !(await bar()), 'bar on');
    ok('header says Your agent', /your agent/i.test(await txt('#runTag')), await txt('#runTag'));
    ok('steps 3 to 7 are dimmed until my own run', (await p.$$eval('.st.off', (x) => x.length)) === 5, await p.$$eval('.st.off', (x) => x.length));
    for (const per of ['Founder', 'Student', 'Executive']) { await tap(`[data-persona="${per}"]`, per); ok(`picking ${per} shows on the card`, (await txt('#idc .ps')).includes(per), await txt('#idc .ps')); }
    const afterPersona = await txt('#idc .trait');
    ok('a persona pick offers Undo', await has('[data-undo-persona]'), '');
    await tap('#snext', 'Next: what you love');
    ok('step 2 of 5', /2 OF 5/i.test(await txt('#setupPane .eyebrow')), await txt('#setupPane .eyebrow'));
    for (const l of ['Food|Italian', 'Movies|Drama', 'Travel|Mountains']) { const was = await p.$eval(`[data-love="${l}"]`, (x) => x.getAttribute('aria-pressed')); await tap(`[data-love="${l}"]`, l); ok(`love ${l} toggles`, (await p.$eval(`[data-love="${l}"]`, (x) => x.getAttribute('aria-pressed'))) !== was, was); }
    ok('the card lists what I love', /Italian|Drama|Mountains/.test(await txt('#idc')), (await txt('#idc')).slice(-160));
    await tap('#snext', 'Next: how you shop');
    for (const s of ['price|Fair price', 'pace|Weighs it up', 'talk|Haggles hard', 'new|Likes new places']) { await tap(`[data-style="${s}"]`, s); ok(`style ${s} is pressed`, (await p.$eval(`[data-style="${s}"]`, (x) => x.getAttribute('aria-pressed'))) === 'true', ''); }
    ok('the card personality follows How you shop', /Fair price · Weighs it up · Likes new places/.test(await txt('#idc')), (await p.$$eval('#idc .trait', (x) => x.map((t) => t.innerText).join(' || '))));
    ok('the card tone follows Negotiating', /Haggles hard/.test(await txt('#idc')), '');
    await tap('#snext', 'Next: what it is for');
    for (const [o, price] of [['Best price', 'Cheapest'], ['Best quality', 'Best quality']]) { await tap(`[data-obj="${o}"]`, o);
      ok(`"${o}" sets On price to ${price} on the card`, (await txt('#idc .trait')).startsWith(price), await txt('#idc .trait'));
      ok(`"${o}" says what else it changed, with Undo`, await has('[data-undo-link]') && /Also set/.test(await txt('.stepc')), (await txt('.stepc .quiet')).slice(0, 100));
      const rules = await p.$$eval('#idc .chips .chip.ok', (x) => x.map((c) => c.innerText)); ok(`rules for "${o}" never contradict`, !(rules.includes('Best price') && rules.includes('Best quality')) && rules[0] === o, rules.join(' / ')); }
    await tap('[data-obj="Save my time"]', 'Save my time'); ok('Save my time keeps the price style and shows in the brief', /books well and fast/i.test(await txt('#idc .mandate')), (await txt('#idc .mandate')).slice(0, 120));
    await tap('#snext', 'Next: money and reach');
    const lim0 = await txt('#limN'); await p.focus('#lim'); for (let i = 0; i < 5; i++) await p.keyboard.press('ArrowRight'); await p.waitForTimeout(200);
    ok('the pay-alone slider moves the number and the card', (await txt('#limN')) !== lim0 && (await txt('#idc')).includes(await txt('#limN')), `${lim0} -> ${await txt('#limN')}`);
    const w0 = await txt('.money .big'); await tap('#addCoins', 'Add 500 coins'); ok('Add 500 coins adds 500', (await txt('.money .big')) !== w0, `${w0} -> ${await txt('.money .big')}`);
    await tap('[data-breaker="cash only"]', 'breaker'); await tap('[data-breaker="cash only"]', 'breaker back'); await tap('[data-contact="Email"]', 'reach on Email');
    await tap('[data-edit="0"]', 'Change step 1'); ok('Change reopens that step', /1 OF 5/i.test(await txt('#setupPane .eyebrow')), await txt('#setupPane .eyebrow'));
    for (let i = 0; i < 6; i++) { if (!(await has('#snext'))) break; await tap('#snext', 'Next'); }
    ok('setup ends on Your agent is ready with the next step under it', /ready/i.test(await txt('#setupPane')) && await vis('.nextup .btn'), (await txt('#setupPane .ready')).slice(0, 120));
    await clean('setup done'); await shot('setup-done');
    // Back and reload keep my place
    await p.goBack(); await p.waitForTimeout(700); await p.goForward(); await p.waitForTimeout(700);
    ok('browser Back then Forward returns to my finished setup', /ready/i.test(await txt('#setupPane')) || /^01/.test(await step()), `${await pane()} ${await step()}`);
    await p.reload(); await p.waitForTimeout(1800);
    ok('reload keeps my own agent mode', /your agent/i.test(await txt('#runTag')) && !(await bar()), `${await txt('#runTag')} | pane ${await pane()}`);
    if ((await pane()) !== 'setupPane') await tap('.st[data-go="1"]', 'step 1');
    for (let i = 0; i < 6; i++) { if (!(await has('#snext'))) break; await tap('#snext', 'Next'); }
    await tap('.nextup .btn', 'Next: where and what');
    // ---- 5. where and what: dinner
    ok('where & what opens on one question, by name, with the categories folded', /^02/.test(await step()) && await has('#dirQ') && /What do you need/.test(await txt('#side h1')) && await has('details.buy.fold:not([open])'), `${await step()} ${await txt('#side h1')}`);
    await tap('[data-cat="dinner"]', 'Dinner out, from the folded categories'); await p.waitForTimeout(1200);
    ok('Dinner opens with a place box and a map', /^02/.test(await step()) && await has('#placeQ') && (await pane()) === 'mapPane', `${await step()} ${await pane()}`);
    ok('no guided-run bar here', !(await bar()), '');
    await tap('.st[data-go="4"]', 'a dimmed step'); ok('a dimmed step explains itself and stays', /hasn.t run yet/i.test(await txt('#hint')) && /^02/.test(await step()), await txt('#hint'));
    const pick = async (text) => { await p.fill('#placeQ', ''); await p.type('#placeQ', text, { delay: 25 }); await p.waitForSelector('#sugg:not([hidden]) button', { timeout: 15000 }).catch(() => {}); await p.waitForTimeout(500); const first = await txt('#sugg button'); if (await has('#sugg button')) await tap('#sugg button', `first result for ${text}`); await p.waitForTimeout(2600); return first; };
    const place = () => p.evaluate(() => { const k = JSON.parse(localStorage.getItem('am.me') || '{}').plan?.place; return k ? { name: k.name, lat: (k.box[0] + k.box[2]) / 2, lon: (k.box[1] + k.box[3]) / 2 } : null; });
    ok('a first own agent has no place yet and Send waits for one', await p.$eval('#goLive', (x) => x.disabled) && (await p.$eval('#placeQ', (x) => x.value)) === '', await p.$eval('#placeQ', (x) => x.value));
    let first = await pick('sector 66 gurgaon'), pl = await place();
    ok('"sector 66 gurgaon" picks Sector 66 and moves the box there', /Sector 66/.test(pl?.name || '') && Math.abs(pl.lat - 28.4) < .1, JSON.stringify(pl));
    ok('the box, the map note and the search box say the same place', (await txt('#mapnote')).startsWith(pl.name) && (await p.$eval('#placeQ', (x) => x.value)) === pl.name, `${await txt('#mapnote')} | ${await p.$eval('#placeQ', (x) => x.value)}`);
    first = await pick('golf course road'); ok('a street name finds the one near the map first', /Gurugram/.test(first), first);
    first = await pick('South Africa'); ok('a country asks for an area inside it', /whole country/.test(first) && /South Africa/.test(await p.$eval('#placeQ', (x) => x.placeholder)), `${first} | ${await p.$eval('#placeQ', (x) => x.placeholder)}`);
    ok('a country pick does not rename the place by itself', (await place()).name === 'Golf Course Road, Gurugram, India', (await place()).name);
    first = await pick('sandton'); pl = await place(); ok('then "sandton" lands in South Africa, name and box together', /South Africa/.test(pl.name) && pl.lat < -25, JSON.stringify(pl));
    await pick('Singapore'); first = await pick('orchard road'); pl = await place(); ok('"Singapore" then "orchard road" lands in Singapore', /Singapore/.test(pl.name) && Math.abs(pl.lat - 1.3) < .1, JSON.stringify(pl));
    const map = p.locator('#map'); await map.scrollIntoViewIfNeeded(); await p.waitForTimeout(400); const bb = await map.boundingBox();
    await p.mouse.click(bb.x + bb.width * .25, bb.y + Math.min(bb.height * .3, 180)); await p.waitForTimeout(2600); const tapped = await place();
    ok('a tap on the map moves the box and renames the place', tapped.name !== pl.name && Math.abs(tapped.lat - 1.3) < .15 && !/area you picked/.test(tapped.name), JSON.stringify(tapped));
    if (W >= 900) { await tap('#drawBtn', 'Draw a box'); await p.mouse.move(bb.x + bb.width * .55, bb.y + 220); await p.mouse.down(); await p.mouse.move(bb.x + bb.width * .7, bb.y + 380, { steps: 6 }); await p.mouse.up(); await p.waitForTimeout(2800); const drawn = await place();
      ok('a drawn box names itself from where it is', drawn.name !== tapped.name && Math.abs(drawn.lat - 1.3) < .2, JSON.stringify(drawn)); }
    for (const pl2 of ['day|Saturday', 'time|9 pm', 'party|4']) { await tap(`[data-plan="${pl2}"]`, pl2); ok(`${pl2} is pressed`, (await p.$eval(`[data-plan="${pl2}"]`, (x) => x.getAttribute('aria-pressed'))) === 'true', ''); }
    ok('the readback repeats my picks', /party of 4|for four/i.test(await txt('.readback')) && /Saturday/.test(await txt('.readback')) && /9 pm/.test(await txt('.readback')), (await txt('.readback')).slice(0, 170));
    ok('the budget shows the wallet\'s currency and dollars together', /(\d+ SI COINS|₹[\d,]+) ≈ USD \d+/i.test(await txt('#budgetL')), await txt('#budgetL'));
    await pick('sector 66 gurgaon'); await clean('where and what'); await shot('where');
    // ---- 6. every real-agent category: who it is, its controls, a live answer, its voice, back to the form
    const cats = { hotels: ['iQuota', '[data-shop-set="destination|Zahara de los Atunes"]'], stays: ['Visit Keswick', '[data-shop-set="vibe|dog-friendly"]'], food: ['TripDeDee', '[data-shop-set="dish|tom yum"]'],
      restaurants: ['Dish Directory', '[data-shop-set="city|Seattle"]'], products: ['Birinchi', '[data-shop-set="query|atir"]'], perfume: ['10ML', '[data-shop-set="query|oud"]'], business: ['DataAutomation', '[data-shop-flow="shopify-katana"]'] };
    for (const [c, [who, ctl]] of Object.entries(cats)) {
      await tap(`[data-cat="${c}"]`, `category ${c}`);
      ok(`${c}: the right side says who the agent is, not the dinner map`, (await pane()) === 'flightPane' && (await txt('#shopIntro')).includes(who), `${await pane()} | ${(await txt('#shopIntro')).slice(0, 90)}`);
      const rb0 = await txt('#shopRead'); await tap(ctl, `${c} control`); ok(`${c}: a pick changes what my agent reads`, (await txt('#shopRead')) !== rb0, (await txt('#shopRead')).slice(0, 110));
      if (c === 'hotels') await tap('[data-shop-set="destination|demo"]', 'test hotel');
      if (c === 'food') await tap('[data-shop-set="dish|pad thai"]', 'pad thai');
      if (await has('[data-shop-range]')) { const l0 = await txt('#shopBudgetL'); await p.focus('[data-shop-range]'); for (let i = 0; i < 3; i++) await p.keyboard.press('ArrowRight'); await p.waitForTimeout(150); ok(`${c}: the budget slider moves its label`, (await txt('#shopBudgetL')) !== l0, `${l0} -> ${await txt('#shopBudgetL')}`); }
      await clean(`${c} form`);
      await tap('#goShop', `${c} send`); await p.waitForSelector('#flightPane [data-find-go], #flightPane .cameback', { timeout: 60000 }).catch(() => {}); if (await has('#flightPane [data-find-go]')) await tap('#flightPane [data-find-go]', 'Talk to it now: skip the directory steps');
      await p.waitForSelector('#flightPane .htalk .turn, #flightPane .deal > .lede', { timeout: 60000 }).catch(() => {}); await p.waitForTimeout(600);
      const side = await txt('#side .story'), answered = await has('#flightPane .htalk .turn');
      log(`${c} result:`, side.slice(0, 150));
      if (c === 'restaurants') { ok('restaurants: says plainly why Dish Directory cannot be reached, or lists places', answered || /turns away|didn.t answer/i.test(side), side.slice(0, 160)); }
      else ok(`${c}: a real answer with its conversation`, answered, side.slice(0, 160));
      if (answered) {
        ok(`${c}: the answer is stamped live with its time`, /Asked live at \d/.test(await txt('#flightPane .htalk .lede')), (await txt('#flightPane .htalk .lede')).slice(0, 90));
        ok(`${c}: every turn has both sides' words`, (await p.$$eval('#flightPane .htalk .bub', (x) => x.filter((b) => b.innerText.trim().split('\n').length < 2).length)) === 0, 'an empty bubble');
        await p.evaluate(() => { window.__said = []; }); await tap('#flightPane [data-hear]', `${c} Hear them talk`); await p.waitForTimeout(300);
        ok(`${c}: Hear them talk reads the lines aloud and can stop`, (await p.evaluate(() => window.__said.length)) >= 2 && /Stop/.test(await txt('#flightPane [data-hear]')), `${await p.evaluate(() => window.__said.length)} lines | ${await txt('#flightPane [data-hear]')}`);
        await tap('#flightPane [data-hear]', 'stop reading'); ok(`${c}: stop returns the button`, /Hear them talk/.test(await txt('#flightPane [data-hear]')), await txt('#flightPane [data-hear]'));
        if (await has('#flightPane .htalk details summary')) { await tap('#flightPane .htalk details summary', 'show the raw message'); ok(`${c}: the raw message opens`, (await txt('#flightPane .htalk details[open] pre')).length > 20, ''); }
      }
      await clean(`${c} result`); if (['food', 'stays', 'hotels'].includes(c)) await shot(`cat-${c}`);
      if (c === 'hotels' && answered) { await tap('#flightPane [data-markets]', 'See where agents meet'); await p.waitForSelector('#dBody .mkt', { timeout: 30000 }).catch(() => {});
        ok('the marketplace list opens with live checks', (await p.$$eval('#dBody .mkt', (x) => x.length)) >= 15, await p.$$eval('#dBody .mkt', (x) => x.length)); await clean('marketplaces drawer'); await tap('#drawer [data-close]', 'close drawer');
        ok('the drawer closes', !(await p.$eval('#drawer', (x) => x.classList.contains('on'))), ''); }
      await tap('.st[data-go="1"]', 'away to my agent'); await tap('.st[data-go="2"]', 'back to where & what');
      ok(`${c}: coming back keeps my last answer`, answered ? await has('#flightPane .htalk .turn') : true, await pane());
      await tap('[data-shop-clear]', 'Change what to buy'); ok(`${c}: Change what to buy returns the form and the intro`, await has('#goShop') && await has('#shopIntro'), await pane());
    }
    await tap('[data-cat="flights"]', 'Flights'); ok('Flights shows its form and the map', await has('#goFly') && (await pane()) === 'mapPane', await pane()); await clean('flights form');
    await tap('[data-cat="dinner"]', 'Dinner out'); ok('back on Dinner the map and my place return', (await pane()) === 'mapPane' && /Sector 66/.test(await p.$eval('#placeQ', (x) => x.value)), `${await pane()} | ${await p.$eval('#placeQ', (x) => x.value)}`);
    // typed but not picked never starts a wrongly named run
    let started = 0; await p.route('**/api/journey/stream', (r) => { started++; r.abort(); });
    await p.fill('#placeQ', 'Connaught Place Delhi'); await tap('#goLive', 'Send with unpicked text'); for (let i = 0; i < 12; i++) { await p.waitForTimeout(1000); pl = await place(); if (/Connaught/.test(pl.name)) break; }
    ok('Send with typed, unpicked text moves the box first and starts nothing', started === 0 && /Connaught/.test(pl.name) && Math.abs(pl.lat - 28.63) < .05, `${started} runs | ${JSON.stringify(pl)}`);
    await p.unroute('**/api/journey/stream');
    // ---- 7. sign out
    if (await vis('#signout')) await tap('#signout', 'Sign out'); else { await tap('header.top [data-go="0"]', 'back to the start'); await p.waitForTimeout(600); await tap('#welcomePane [data-signout]', 'Sign out (welcome screen)'); }
    await p.waitForTimeout(1500);
    ok('Sign out returns to the sign-in screen', await has('#go') || /sign in|passcode|google/i.test(await p.evaluate(() => document.body.innerText)), (await p.evaluate(() => document.body.innerText)).slice(0, 80));
  } catch (e) { q.R.fail.push('walk stopped: ' + String(e).slice(0, 200)); log('WALK STOPPED', String(e).slice(0, 300)); await shot('stopped'); }
  await q.done(); } })();
