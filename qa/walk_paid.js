// QA walk B: as the test login, one real dinner run and one real flights run (1440, paid, capped), then every step of the result; at 390 the saved results are walked free.
const { open } = require('./lib.js');
(async () => { for (const W of (process.env.WIDTHS || '1440,390').split(',').map(Number)) {
  const PAID = W >= 900 && !process.env.NO_RUN, DINNER = PAID && !process.env.FLY_ONLY, q = await open(W), { p, log, ok, txt, has, vis, tap, step, pane, bar, clean, shot } = q;
  try {
    await q.signIn();
    // the guided run once, by hand: Next through every step
    await tap('#welcomePane [data-play], [data-play]', 'Play the run'); await p.waitForTimeout(800); await tap('#pPlay', 'Pause');
    for (let i = 0; i < 8 && !/^07/.test(await step()); i++) { await tap('#pNext', 'Next'); await p.waitForTimeout(700); }
    ok('Next walks the guided run to step 07', /^07/.test(await step()), await step()); await p.waitForTimeout(1200);
    await tap('[data-setup]', 'Create your agent');
    await tap('[data-persona="Founder"]', 'Founder'); await tap('#snext', 'next');
    for (let i = 0; i < 9; i++) { const x = await p.$('[data-love^="Food|"][aria-pressed="true"]'); if (!x) break; await x.click(); await p.waitForTimeout(150); }
    await tap('[data-love="Food|Indian"]', 'Indian'); await tap('#snext', 'next'); await tap('#snext', 'next');
    await tap('[data-obj="Best price"]', 'Best price'); for (let i = 0; i < 4; i++) { if (!(await has('#snext'))) break; await tap('#snext', 'next'); }
    const mine = { persona: await txt('#idc .ps'), rules: await p.$$eval('#idc .chips .chip.ok', (x) => x.map((c) => c.innerText)), trait: await txt('#idc .trait') };
    log('my agent:', JSON.stringify(mine));
    await tap('.nextup .btn', 'where and what');
    if (DINNER) {
      // ---- a real dinner run
      await p.fill('#placeQ', ''); await p.type('#placeQ', 'cyber hub gurgaon', { delay: 25 }); await p.waitForSelector('#sugg:not([hidden]) button', { timeout: 15000 }); await p.waitForTimeout(500); await tap('#sugg button', 'DLF Cyber Hub'); await p.waitForTimeout(2600);
      const placed = await p.$eval('#placeQ', (x) => x.value); log('place picked:', placed);
      await tap('#goLive', 'Send my agent'); await p.waitForTimeout(2500);
      ok('the live scan opens on step 03 under my place name', /^03/.test(await step()) && (await txt('#feed .head .mono')).toLowerCase().includes(placed.split(',')[0].toLowerCase()), `${await step()} | ${await txt('#feed .head .mono')}`);
      ok('the scan says what it is doing', (await txt('#stageLine')).length > 8, await txt('#stageLine'));
      let lastStage = ''; const t0 = Date.now();
      while (Date.now() - t0 < 480000) { if (await p.evaluate(() => new URLSearchParams(location.search).has('live'))) break; const st = await txt('#stageLine'); if (st && st !== lastStage) { lastStage = st; log('  scan:', st.slice(0, 110)); }
        if (/stopped/i.test(st)) break; await p.waitForTimeout(3000); }
      ok('the run finishes and the page shows my live run', await p.evaluate(() => new URLSearchParams(location.search).has('live')), lastStage);
      await p.waitForTimeout(3500);
    } else { await p.goto(q.BASE + '/proto?live=1#3'); await p.waitForTimeout(3000); }
    // ---- my run, step by step
    if ((await txt('#pPlay')) === 'Pause') await tap('#pPlay', 'Pause my run');
    ok('header says it is my live run', /your live run/i.test(await txt('.who .tag')), await txt('.who .tag'));
    await tap('.st[data-go="3"]', 'step 3'); await p.waitForTimeout(1500);
    const area = (await txt('#feed .head .mono')).replace(/^live run · /i, ''); log('run area (named by the server):', area);
    ok('the run is named for Gurugram, where the box was', /Gurugram|Gurgaon/i.test(area), area);
    ok('the scan found restaurants and counted them', /\d+/.test(await txt('#cnt')), (await txt('#cnt')).slice(0, 80)); await clean('my run 03');
    await tap('.st[data-go="4"]', 'step 4'); await p.waitForTimeout(1800);
    const disc = await txt('#side .story h1'); log('discovery:', disc); const fit = +(disc.match(/(\d+)\s*fit/i) || [0, -1])[1];
    ok('discovery says how many were read and how many fit', fit >= 0, disc);
    ok('with nothing fit the agent comes back with why; otherwise no such card', fit === 0 ? await vis('.pane.on .cameback') : !(await has('.pane.on .cameback')), `fit ${fit}`);
    ok('the card on my run carries my own rules', JSON.stringify(await p.$$eval('#idc .chips .chip.ok', (x) => x.map((c) => c.innerText))) === JSON.stringify(mine.rules) || !PAID, (await p.$$eval('#idc .chips .chip.ok', (x) => x.map((c) => c.innerText))).join(' / ') + ' vs ' + mine.rules.join(' / '));
    const brief = await txt('#idc .mandate'); log('brief:', brief.slice(0, 200));
    ok('the brief names nothing I did not set', !/Apple|Thriller|Beach|Italian|vegetarian/i.test(brief) || !PAID, brief.slice(0, 200));
    await clean('my run 04'); await shot('run-04');
    const sq = p.locator('#discPane [data-shop], #discPane .sq, #discPane button').first(); if (await sq.count()) { await sq.click({ timeout: 5000 }).catch(() => {}); await p.waitForTimeout(600);
      if (await p.$eval('#drawer', (x) => x.classList.contains('on'))) { ok('a restaurant opens its details', (await txt('#dBody')).length > 30, (await txt('#dTitle')).slice(0, 60)); await clean('restaurant drawer'); await tap('#drawer [data-close]', 'close'); } }
    await tap('.st[data-go="5"]', 'step 5'); await p.waitForTimeout(2500);
    ok('step 5 shows only my run: no hotel demo', !(await has('#hotelTalk')), ''); log('conversation step:', (await txt('#side .story h1')).slice(0, 80), '|', (await txt('#talkPane')).slice(0, 140)); await clean('my run 05'); await shot('run-05');
    await tap('.st[data-go="6"]', 'step 6'); await p.waitForTimeout(2500);
    log('deal:', (await txt('#side .story h1')).slice(0, 100)); ok('the deal step has a headline and a settings table', (await txt('#side .story h1')).length > 5 && (await p.$$eval('.pane.on .atwork .awr', (x) => x.length)) >= 6, await p.$$eval('.pane.on .atwork .awr', (x) => x.length));
    const rows = await p.$$eval('.pane.on .atwork .awr', (x) => x.map((r) => r.innerText.replace(/\s+/g, ' ')));
    ok('budget and pay-alone rows show the local money with coins', rows.filter((r) => /^(BUDGET|PAYS ALONE)/i.test(r)).every((r) => /SI coins/.test(r)), rows.filter((r) => /^(BUDGET|PAYS ALONE)/i.test(r)).join(' || ').slice(0, 200));
    if (await has('.pane.on .askc [data-choice], .pane.on [data-choice]')) { const n = await p.$$eval('.pane.on [data-choice]', (x) => x.map((b) => b.innerText).join(' / ')); log('the agent asks me:', n); }
    await clean('my run 06'); await shot('run-06');
    await tap('.st[data-go="7"]', 'step 7'); await p.waitForTimeout(2500);
    ok('step 7 explains who lost and why', (await txt('#side .story h1')).length > 5 && (await txt('.pane.on')).length > 200, (await txt('#side .story h1')).slice(0, 80)); await clean('my run 07'); await shot('run-07');
    await tap('.st[data-go="2"]', 'step 2 of my run'); await p.waitForTimeout(1500);
    ok('where & what on my run shows the place it ran in', ((await p.$eval('#placeQ', (x) => x.value).catch(() => '')) || await txt('#mapnote')).toLowerCase().includes(area.split(',')[0].toLowerCase()), `${await p.$eval('#placeQ', (x) => x.value).catch(() => '')} | ${await txt('#mapnote')}`);
    await p.goBack(); await p.waitForTimeout(800); ok('browser Back returns to the step before', /^07/.test(await step()), await step());
    // ---- flights
    await tap('.st[data-go="2"]', 'step 2'); await tap('[data-cat="flights"]', 'Flights'); await p.waitForTimeout(600);
    ok('Flights opens its form', await has('#goFly'), await pane());
    if (PAID) {
      for (const [k, t] of [['from', 'Delhi'], ['to', 'Singapore']]) { await p.type(`[data-fly="${k}"]`, t, { delay: 25 }); await p.waitForSelector(`[data-sugg-for="${k}"]:not([hidden]) button`, { timeout: 15000 }); await p.waitForTimeout(300); await tap(`[data-sugg-for="${k}"] button`, `${k} ${t}`); await p.waitForTimeout(1300); }
      ok('the flight readback names both cities', /Delhi/.test(await txt('.readback')) && /Singapore/.test(await txt('.readback')), (await txt('.readback')).slice(0, 150));
      await tap('[data-fly-set="travellers|2"]', '2 travellers'); await tap('#goFly', 'Send my agent to book flights'); await p.waitForTimeout(3000);
      ok('the live flight view opens with a visible step', (await pane()) === 'flightPane' && (await txt('#flyStages')).length > 5, (await txt('#flyStages')).slice(0, 80));
      let sawChat = false, heard = false; const t1 = Date.now();
      while (Date.now() - t1 < 300000) { if (await has('#flightPane .ticket, #flightPane .realband')) break;
        if (!sawChat && await has('#flyChatList .bub')) { sawChat = true; log('  first live words:', (await txt('#flyChatList .bub')).slice(0, 120)); if (await has('[data-hear-live]')) { await tap('[data-hear-live]', 'Hear them as they talk'); heard = true; } }
        if (/stopped/i.test(await txt('#flyEye'))) break; await p.waitForTimeout(2500); }
      ok('airline conversations appear live, word by word', sawChat, await txt('#flyStages'));
      if (heard) ok('live read-aloud queued spoken lines', (await p.evaluate(() => window.__said.length)) > 0, await p.evaluate(() => window.__said.length));
    } else { await tap('[data-fly-last]', 'See my last flight run'); await p.waitForTimeout(2000); }
    await p.waitForTimeout(2000); const fside = await txt('#side .story h1'); log('flights result:', fside.slice(0, 100), '|', (await txt('#side .story .lede')).slice(0, 160));
    ok('the flight result has a headline', fside.length > 5, fside);
    const routings = await p.$$eval('#flightPane [data-fly-row]', (x) => x.map((r) => r.innerText.replace(/\s+/g, ' ').slice(0, 110))); log('airline routings:', routings.join(' ## ').slice(0, 900));
    ok('real reads name Delhi and Singapore airports (DEL, SIN)', /DEL/.test(await txt('#flightPane')) && /SIN/.test(await txt('#flightPane')), (await txt('#flightPane .ticket .band')).slice(0, 80));
    ok('every airline conversation is kept after the run', (await p.$$eval('#flightPane .chatg', (x) => x.length)) >= 1 && (await p.$$eval('#flightPane .chatg .bub', (x) => x.filter((b) => b.innerText.trim().split('\n').length < 2).length)) === 0, `${await p.$$eval('#flightPane .chatg', (x) => x.length)} chats`);
    if (await has('#flightPane [data-fly-choice="book"]')) { log('the agent asks me:', (await txt('#flightPane .askc .q')).slice(0, 160)); await tap('#flightPane [data-fly-choice="book"]', 'Book it'); ok('my yes books it and offers Undo', await has('[data-fly-choice="undo"]'), ''); await tap('[data-fly-choice="undo"]', 'Undo'); ok('Undo brings the question back', await has('[data-fly-choice="book"]'), ''); }
    if (await has('#flightPane [data-fly-row]')) { await tap('#flightPane [data-fly-row]', 'an airline row'); ok('an airline row opens its details', await p.$eval('#drawer', (x) => x.classList.contains('on')), ''); await clean('airline drawer'); await tap('#drawer [data-close]', 'close'); }
    await clean('flights result'); await shot('flights');
  } catch (e) { q.R.fail.push('walk stopped: ' + String(e).slice(0, 200)); log('WALK STOPPED', String(e).slice(0, 300)); await shot('stoppedB'); }
  await q.done(); } })();
