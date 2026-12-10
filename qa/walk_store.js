// QA walk: the Store Agent demo, as a prospect sees it. The ask → brand → why it can't transact (real reads of Google and the site)
// → the fifteen steps → the agent built (one worker call) → connectors → the errand over A2A (model turns, capped) → the doors → the counter.
// Real spend: about $0.05 for the build and up to $0.40 for the errand, per width. BRAND/SITE pick the business.
const { open } = require('./lib.js');
const ASK = process.env.ASK || "Order a kilo of kaju katli from Haldiram's for this evening";
const BRAND = process.env.BRAND || "Haldiram";   // the brand the ask names, as the page should read it
(async () => {
  for (const W of (process.env.WIDTHS || '1440,390').split(',').map(Number)) {
    const q = await open(W); const { p, ok, txt, has, tap, clean, shot, log, BASE } = q;
    const step = () => txt('.st[aria-current="true"]');
    const waitFor = async (sel, ms) => p.waitForSelector(sel, { timeout: ms }).then(() => true).catch(() => false);
    try {
      log(`EXPECT: nine steps in order, each with one primary button; the business is read live; the errand ends in a hold with a ticket and a code; the counter shows it`);
      await p.goto(`${BASE}/test?key=${encodeURIComponent(process.env.TEST_KEY)}`); await waitFor('.h-hero', 30000); await p.waitForTimeout(600);
      await p.evaluate(() => localStorage.removeItem('am.v2')); await p.goto(`${BASE}/`); await waitFor('#ask', 20000);

      // ---- 1. the ask
      ok('01 opens on the ask: the claim, one composer, the agent as one settings line', /01/.test(await step()) && await has('#ask') && /'s agent · shops in .* budget INR/.test(await txt('.me')), await txt('.me'));
      ok('the claim is the website\'s words', /Your customers have agents/.test(await txt('.h-hero')), await txt('.h-hero'));
      await tap('[data-change]', 'Change'); ok('the settings sheet opens, and is small', await p.locator('#sheet.on').isVisible(), '');
      await p.fill('#f-owner', 'Anirudh'); await p.fill('#f-budget', '2000'); await tap('#f-save', 'Save');
      ok('the line follows the setting: the agent is named for the person', /Anirudh's agent/.test(await txt('.me')) && /INR 2,000/.test(await txt('.me')), await txt('.me'));
      await clean('01 the ask'); await shot('v2-01-ask');
      await p.fill('#ask', ASK); await tap('#send', 'Send'); await waitFor('#goBrand, #goAny', 90000);

      // ---- 2. brand or any
      ok('02 sweeps the area, reads every listing and names the brand\'s nearest branch', /02/.test(await step()) && new RegExp(BRAND, "i").test(await txt('.say .bub')) && /listings read/.test(await txt('#stageLine')), await txt('.say .bub'));
      ok('each listing is born on the map with its sources read', (await p.$$('.birth')).length >= 5 && (await p.$$('.birth .src i.y')).length >= 5 && await has('.pin.in') && /Found on Google/.test(await txt('#counts')), (await p.$$('.birth')).length);
      ok('the brand button leads; the scan is the other way', /primary/.test(await p.$eval('#goBrand', (x) => x.className)) && /ghost/.test(await p.$eval('#goAny', (x) => x.className)), '');
      await clean('02 brand or any'); await shot('v2-02-brand');
      await tap('#goBrand', `Go to ${BRAND}`);

      // ---- 3. why it can't transact: a live read
      ok('03 shows what it is reading while it reads', await has('#log') || await has('.stats'), await txt('.say'));
      ok('03 lands with the figures', await waitFor('.stats', 120000), await txt('.pane.on'));
      const verdict = await txt('.say .bub');
      ok('the verdict is one sentence in bold, then why', /can be found|can transact/.test(verdict), verdict.slice(0, 160));
      const stat = await p.$$eval('.stats b', (x) => x.map((b) => b.innerText));
      ok('three figures: steps in place of 15, the rung, the visitors let in', stat.length === 3 && / of 15$/.test(stat[0]), stat.join(' | '));
      ok('03 rejects every listing of the sweep in order, each with the check it failed', (await p.$$('.funnel .dstep')).length === 7 && /agent-card\.json|no agent card/.test(await txt('.funnel')), (await p.$$('.funnel .dstep')).length);
      ok('each door has a state pill and the fix in amber', (await p.$$('.rows .row .pill')).length >= 3, (await p.$$('.rows .row .pill')).length);
      ok('the listing opens on Google in one tap', await has('a[href*="google.com/maps"], a[href*="maps.google"], a[href*="maps.app"], a[href*="g.page"]'), '');
      await clean('03 why'); await shot('v2-03-why');
      await tap('#n4', 'Show what it needs');

      // ---- 4. the fifteen steps and the ladder
      ok('04 shows fifteen steps in three phases', /04/.test(await step()) && (await p.$$('.ph .s')).length === 15 && (await p.$$('.ph')).length === 3, (await p.$$('.ph .s')).length);
      ok('the ladder marks today and the goal', await has('.ladder .here, .ladder .goal') && /Hold/.test(await txt('.ladder .goal')), await txt('.ladder'));
      ok('a step not visible from outside is dashed, never marked done', (await p.$$('.dot.unseen')).length >= 3 && !(await p.$$eval('.ph .s', (r) => r.some((x) => /not visible/i.test(x.innerText) && x.querySelector('.dot.done')))), (await p.$$('.dot.unseen')).length);
      await clean('04 what it needs'); await shot('v2-04-steps');
      await tap('#n5', 'Build its Store Agent');

      // ---- 5. the agent, built
      ok('05 builds in front of you with named steps', await has('#bsteps'), '');
      ok('05 lands: the agent exists, can and cannot, from public data', await waitFor('.two', 120000) && (await p.$$('.cant li')).length >= 2, await txt('.say .bub'));
      ok('the build showed the listing, the site, the card looked for, the graph, the host and a live ping', (await p.$$('#bsteps .dstep')).length >= 7 && await has('.gnode.read') && await has('.gnode.sample') && /answers in \d+ ms/.test(await txt('#bsteps')), await txt('#bsteps').then((t) => t.slice(0, 200)));
      ok('the card is one tap away and names the four skills', await tap('.fold summary', 'Its agent card') && /reserve-in-store-pickup/.test(await txt('pre')), '');
      await clean('05 build'); await shot('v2-05-build');
      await tap('#n6', 'Add what it needs');

      // ---- 6. knowledge and connectors
      ok('06 lists what to add and the connectors with the rung each unlocks', /06/.test(await step()) && (await p.$$('.cn')).length >= 5 && /hold/i.test(await txt('.board')), (await p.$$('.cn')).length);
      await clean('06 what to add'); await shot('v2-06-connectors');
      await tap('#connect', 'Connect'); ok('connecting lights each connector in turn and ends on the errand button', await waitFor('#n7', 8000) && (await p.$$('.cn.on')).length >= 5, (await p.$$('.cn.on')).length);
      ok('data lands on each connector as it connects', (await p.$$('.cn .land')).length >= 5, (await p.$$('.cn .land')).length);
      await shot('v2-06-connected'); await tap('#n7', 'Run the errand');

      // ---- 7. the errand over A2A
      ok('07 waits for Send, with the agent\'s name on the button', /07/.test(await step()) && /Send .*agent/.test(await txt('#run')), await txt('#run'));
      await tap('#run', 'Send');
      ok('turns arrive as they happen', await waitFor('.htalk .bub.them', 90000), await txt('.htalk'));
      const ended = await p.waitForSelector('.ticket, .note, .err', { timeout: 200000 }).then(() => true).catch(() => false);
      ok('the errand ends', ended, await txt('.pane.on'));
      const held = await has('.ticket');
      ok('the hold lands as a ticket with a number and a pickup code', held && /#1\d\d/.test(await txt('.ticket .no')) && /[A-Z]\d{3}/.test(await txt('.ticket .code')), await txt('.ticket, .note, .err'));
      ok('each store turn names the door it came through', /over a2a/i.test(await p.$$eval('.htalk summary', (x) => x.map((e) => e.textContent).join(' '))), await p.$$eval('.htalk summary', (x) => x.map((e) => e.textContent).join(' ')));
      ok('the raw message each way and the store\'s steps are one tap away', await has('.htalk details pre') && (await p.$$('.htalk .tools span')).length >= 1, (await p.$$('.htalk .tools span')).length);
      await clean('07 the errand'); await shot('v2-07-errand');
      if (held) await tap('#n8', 'Open the doors'); else { log('SKIP doors and counter: no hold landed'); await q.done(); continue; }

      // ---- 8. the doors
      ok('08 shows three doors; A has a QR and the MCP address with a token; C says being built', (await p.$$('.door')).length === 3 && await has('.door .qr canvas, .door .qr img') && /\/mcp\/[a-z0-9-]+\/[a-z0-9]{10}/.test(await txt('.door .url')) && /being built/i.test(await txt('.door.soon')), await txt('.door .url'));
      ok('the sample prompt asks for a hold under a first name, nothing else', /hold one under Anirudh/.test(await txt('.door .ex')) && !/phone|card/i.test(await txt('.door .ex')), await txt('.door .ex'));
      await clean('08 doors'); await shot('v2-08-doors');
      const web = await p.$eval('.door:nth-child(2) .url span', (x) => x.innerText);
      const r = await p.request.get(web); ok('the storefront answers on the open internet with a shelf table', r.ok() && /<table/.test(await r.text()), r.status());
      await tap('#n9', 'Watch the counter');

      // ---- 9. the counter
      ok('09 shows the calls through the doors and the hold on the counter', /09/.test(await step()) && await waitFor('.call', 8000) && await has('.hold'), await txt('.split'));
      ok('calls say what happened in business words, with the door and a clock time', /Held an item/.test(await txt('#calls')) && !/reserve_in_store_pickup|check_local_stock/.test(await txt('#calls')) && /a2a/i.test(await txt('#calls .pill')) && /\d{1,2}(:\d{2})? [ap]m/.test(await txt('#calls .at')), await txt('#calls').then((t) => t.slice(0, 160)));
      await clean('09 counter'); await shot('v2-09-counter');
      const counterUrl = await p.$eval('.side a.btn.primary', (x) => x.href);
      const c2 = await p.context().newPage(); await c2.goto(counterUrl); const landed = await c2.waitForSelector('.t .code', { timeout: 10000 }).then(() => true).catch(() => false);
      ok('the counter screen shows the ticket with its pickup code', landed && /#1\d\d/.test(await c2.$eval('.t .no', (x) => x.innerText)), landed);
      await c2.screenshot({ path: `${process.env.S || require('os').tmpdir()}/qa-v2-counter-screen-${W}.png` }).catch(() => {}); await c2.close();
      await p.reload(); await waitFor('.split', 15000);
      ok('reload keeps the step and the business', /09/.test(await step()) && await has('.split'), await step());
      await tap('[data-go="3"]', 'Back to step 3'); ok('a done step reopens from the kept read, instantly', /03/.test(await step()) && await has('.stats'), await step());
    } catch (e) { log('WALK ERROR', String(e).slice(0, 300)); }
    await q.done();
  }
})();
