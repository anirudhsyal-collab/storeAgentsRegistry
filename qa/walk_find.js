// QA walk: you choose what to buy, your agent reaches our directory, discovers and picks the agent, then it talks.
// Hotels (free) at every width; flights (one paid, capped run) at the first width only, unless FLY=0.
const { open } = require('./lib.js');
(async () => { let first = true;
  for (const W of (process.env.WIDTHS || '1440,390').split(',').map(Number)) {
    const q = await open(W), { p, log, ok, txt, has, tap, clean, shot } = q, F = '#flightPane';
    const toWhere = async () => { if (await has('#side [data-shop-clear]')) await tap('#side [data-shop-clear]', 'Change what to buy'); else await tap('.st[data-go="2"]', 'step 2'); await p.waitForTimeout(800);
      if (await has('details.buy.fold:not([open])')) await tap('details.buy.fold > summary', 'Or pick a category'); };
    const discovery = async (agent, slug, what) => {
      await p.waitForFunction((s) => /Our directory/.test(document.querySelector(s)?.textContent || ''), `${F} .deal`, { timeout: 15000 }).catch(() => {});
      ok(`${what}: the directory opens first, before any talk`, /our directory/i.test(await txt(`${F} .eyebrow`)) && !(await has('#flyStages')), await txt(`${F} .deal`).then((x) => x.slice(0, 120)));
      ok(`${what}: the side says it is finding an agent`, /Finding an agent for/.test(await txt('#side h1')), await txt('#side h1'));
      await p.waitForSelector(`${F} .dmatches .drow.pick`, { timeout: 60000 }).catch(() => {});
      const picked = await p.$eval(`${F} .dmatches .drow.pick`, (x) => x.dataset.dirAgent).catch(() => '');
      ok(`${what}: while it plays, the head says what it is searching for; the shortlist marks ${agent} as its pick`, picked === slug && /searches \d+ agents for/.test(await txt(`${F} .h2`)), `${picked} | ${await txt(`${F} .h2`)}`);
      const flow = await txt(`${F} .dflow`);
      ok(`${what}: every step is shown: opens the directory, leaves out who fails, reads your need, shortlists, picks and reads the card, hands over`,
        /Opens our directory of \d+/.test(flow) && /(Leaves out|Trusts all)/.test(flow) && /Reads what you need/.test(flow) && /Shortlists/.test(flow) && new RegExp(`Picks ${agent}, the agent for`).test(flow) && new RegExp(`Hands your .* to ${agent}`).test(flow), flow.slice(0, 300));
      const whys = await p.$$eval(`${F} .dflow .dstep .why`, (x) => x.map((e) => ({ folded: e.tagName === 'DETAILS' && !e.open, h: e.getBoundingClientRect().height })));
      ok(`${what}: each step's why is one short line, the rest behind Show more`, whys.length >= 5 && whys.filter((w) => w.folded).length >= 5 && whys.every((w) => w.h < (W > 900 ? 48 : 60)), JSON.stringify(whys));
      await tap(`${F} .dflow .dstep details.why summary`, 'Show more'); ok(`${what}: Show more opens the full why`, await p.$eval(`${F} .dflow .dstep details.why`, (x) => x.open), '');
      await p.waitForTimeout(W > 900 ? 7000 : 12000); await clean(`${what} discovery`); await shot(`find-${slug}`);   // laptops hand over at 11 s; a phone waits for the tap
      if (W <= 900) { ok(`${what}: on a phone it never moves on while you read: it waits for your tap`, await has(`${F} [data-find-go]`) && !/by itself/.test(await txt(`${F} .nextup`)), await txt(`${F} .nextup`));
        await tap(`${F} [data-find-go]`, `Talk to ${agent} now`); }
    };
    try {
      log('EXPECT: choosing a category opens our directory first; the agent is searched for, checked and picked with why; then the conversation starts by itself');
      await q.signIn(); await tap('#welcomePane [data-play]', 'Play'); await p.waitForTimeout(800); await tap('#pPlay', 'Pause');
      for (let i = 0; i < 8 && !/^07/.test(await txt('.st[aria-current="true"]')); i++) { await tap('#pNext', 'Next'); await p.waitForTimeout(600); }
      await tap('[data-setup]', 'Create your agent'); await p.waitForTimeout(600);
      for (let i = 0; i < 6; i++) { if (!(await has('#snext'))) break; await tap('#snext', 'next setup step'); } await tap('.nextup .btn', 'Where and what'); await p.waitForTimeout(1500);

      // ---- hotels: free
      if (await has('details.buy.fold:not([open])')) await tap('details.buy.fold > summary', 'Or pick a category');
      await tap('[data-cat="hotels"]', 'Hotels'); await p.waitForTimeout(600); await tap('#goShop', 'Send my agent to find a hotel');
      await discovery('iQuota Hotels', 'iquota', 'hotels');
      await p.waitForSelector(`${F} .ticket, ${F} .cameback`, { timeout: 60000 }).catch(() => {});
      ok('hotels: then it talks to the agent it picked', await has(`${F} .ticket`) && /iQuota|hotel/i.test(await txt(`${F} .deal`)), (await txt(`${F} .deal`)).slice(0, 160));
      await tap(`${F} [data-find-show]`, 'See how your agent picked iQuota Hotels');
      ok('hotels: the pick is kept: it reopens, and Back returns to the conversation', /picked iQuota Hotels/.test(await txt(`${F} .h2`)) && await has(`${F} [data-find-back]`), await txt(`${F} .h2`));
      await tap(`${F} [data-find-back]`, 'Back to the conversation'); ok('hotels: Back to the conversation', await has(`${F} .ticket`), '');

      // ---- flights: one paid, capped run
      if (first && process.env.FLY !== '0') {
        await toWhere(); await tap('[data-cat="flights"]', 'Flights'); await p.waitForTimeout(600);
        for (const [k, t] of [['from', 'Delhi'], ['to', 'Perth']]) { await p.fill(`[data-fly="${k}"]`, ''); await p.type(`[data-fly="${k}"]`, t, { delay: 25 });
          await p.waitForSelector(`[data-sugg-for="${k}"]:not([hidden]) button`, { timeout: 15000 }).catch(() => {}); await p.waitForTimeout(300); await tap(`[data-sugg-for="${k}"] button`, `${k} ${t}`); }
        await tap('#goFly', 'Send my agent to book flights');
        await discovery('FlightLogic', 'flightlogic', 'flights');
        ok('flights: a city name alone never shortlists an agent; it is counted, with why', /shared only a place name or a word like “book” \(“delhi”/.test(await txt(`${F} .dflow`)) && !(await p.$$eval(`${F} .dmatches .drow`, (x) => x.map((e) => e.dataset.dirAgent))).includes('evas-designs'), (await txt(`${F} .dmatches`)).slice(0, 200));
        await p.waitForSelector('#flyStages', { timeout: 30000 }).catch(() => {});
        ok('flights: after the pick, the live conversation starts by itself', await has('#flyStages'), '');
        await p.waitForSelector(`${F} .ticket, ${F} .cameback`, { timeout: 240000 }).catch(() => {});
        ok('flights: the conversation says FlightLogic was picked from our directory, and the way back sits by its heading', /picked from our directory/.test(await txt(`${F} .htalk`)) && await has(`${F} .htalk > [data-find-show]`), (await txt(`${F} .htalk .lede`)).slice(0, 160));
        await clean('flights result'); await shot('find-flights-result');
      }
    } catch (e) { log(`CRASH ${e.message}`); }
    first = false; await q.done();
  }
})();
