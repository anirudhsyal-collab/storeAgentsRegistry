// QA walk (PAID, about $0.10 a run, two runs): my own agent holds US dollars and books dinner in Gurugram, where places price in rupees.
// Run 1: it converts at the day's rate and says so. Run 2: my rule says never pay in another currency, so it books nothing and comes back with the one change.
const { open } = require('./lib.js');
(async () => { const W = +(process.env.WIDTHS || '1440').split(',')[0];
  const q = await open(W), { p, log, ok, txt, has, tap, clean, shot } = q;
  const toMoney = async () => { await tap('[data-go="1"]', '01 Your agent'); await p.waitForTimeout(800);
    const gate = await txt('#setupPane .walkfirst');
    if (gate) ok('my own run\'s step 01 says it is my agent as sent, never "simulated"', /Your last run/i.test(gate) && !/simulated/i.test(gate), gate.slice(0, 160));
    if (await has('#setupPane .walkfirst [data-setup]')) { await tap('#setupPane .walkfirst [data-setup]', 'Change my agent'); await p.waitForTimeout(800); }
    else if (!(await has('[data-edit]')) && await has('[data-setup]')) { await tap('[data-setup]', 'Change my agent'); await p.waitForTimeout(800); }
    log('  setup shows:', (await txt('#setupPane')).replace(/\s+/g, ' ').slice(0, 160));
    if (await has('[data-edit="4"]')) await tap('[data-edit="4"]', 'Change money and reach'); else for (let i = 0; i < 5 && !(await has('[data-wallet-cur]')); i++) await tap('#snext', 'next setup step'); };
  const send = async (label) => {
    await tap('#snext', 'Finish my agent'); await tap('.nextup .btn', 'Where and what'); await p.waitForTimeout(800);
    if (await has('details.buy.fold:not([open])')) await p.click('details.buy.fold summary');
    await tap('[data-cat="dinner"]', 'Dinner out'); await p.waitForTimeout(800);
    await p.fill('#placeQ', ''); await p.type('#placeQ', 'cyber hub gurgaon', { delay: 25 });
    await p.waitForSelector('#sugg:not([hidden]) button', { timeout: 15000 }).catch(() => {}); await p.waitForTimeout(400);
    await tap('#sugg button', 'first suggestion: DLF Cyber Hub, Gurugram'); await p.waitForTimeout(2600);
    const placed = /Gurugram|Gurgaon/i.test(await p.$eval('#placeQ', (x) => x.value)) && !(await p.$eval('#goLive', (x) => x.disabled));
    ok(`${label}: the place is picked and Send is ready`, placed, await p.$eval('#placeQ', (x) => x.value)); if (!placed) throw new Error(`${label}: wrong place, not sending (no spend)`);
    ok(`${label}: the budget reads in dollars`, /Budget for two · USD \d+/i.test(await txt('#budgetL')), await txt('#budgetL'));
    ok(`${label}: the read-back says it pays from US dollars`, /pays from USD/.test(await txt('.readback, #side')), (await txt('#side')).slice(0, 300));
    await tap('#goLive', `Send my agent here (${label})`);
    let last = ''; const t0 = Date.now();
    while (Date.now() - t0 < 480000) { if (/live=1/.test(p.url())) break; const st = await txt('#stageLine'); if (st && st !== last) { last = st; log(`  ${label}:`, st.slice(0, 110)); } if (/stopped/i.test(st)) break; await p.waitForTimeout(3000); }
    ok(`${label}: the run finishes and opens my live run`, /live=1/.test(p.url()), last); if (!/live=1/.test(p.url())) throw new Error(`${label}: the run did not finish`); await p.waitForTimeout(3000);
    if ((await txt('#pPlay')) === 'Pause') await tap('#pPlay', 'Pause my run');
    await p.goto(p.url().replace(/#.*$/, '') + '#6'); await p.waitForTimeout(3000);
  };
  try {
    await q.signIn(); await tap('#welcomePane [data-play]', 'Play'); await p.waitForTimeout(800); await tap('#pPlay', 'Pause');
    for (let i = 0; i < 8 && !/^07/.test(await txt('.st[aria-current="true"]')); i++) { await tap('#pNext', 'Next'); await p.waitForTimeout(600); }
    await tap('[data-setup]', 'Create your agent'); await p.waitForTimeout(600);
    for (let i = 0; i < 4; i++) await tap('#snext', 'next setup step');
    await tap('[data-wallet-cur="USD"]', 'Wallet holds USD');
    if ((await p.$eval('[data-breaker="another currency"]', (x) => x.getAttribute('aria-pressed'))) === 'true') await tap('[data-breaker="another currency"]', 'allow converting');

    if (!process.env.RULE_ONLY) {
    // ---- run 1: converting is allowed
    log('EXPECT run 1: Gurugram prices in INR; the USD wallet pays, converted at the day\'s rate with its source; the wallet after is in USD');
    await send('run 1');
    const deal = await txt('#dealPane'), fxl = await txt('#dealPane .fxline');
    log('RUN 1 deal:', deal.replace(/\s+/g, ' ').slice(0, 500));
    if (await has('#dealPane .ticket')) {
      ok('run 1: the place takes INR and the agent converted to USD at a named rate', /The place takes INR; your wallet holds USD\. Your agent converted INR [\d,]+ to USD [\d,]+ at 1 INR = USD 0\.\d+ \(European Central Bank reference rate/.test(fxl), fxl);
      ok('run 1: the wallet after is in dollars, and says what reached the place', /USD [\d,]+ paid, INR [\d,]+ to the place/.test(await txt('#dealPane .wal')), await txt('#dealPane .wal'));
    } else ok('run 1: a booking was made (converting is allowed)', false, deal.slice(0, 300));
    ok('run 1: the limit leads with the wallet\'s currency', /inside your USD \d+ \(INR [\d,]+\) limit/.test(deal), (deal.match(/At .{0,120}limit/) || [''])[0]);
    ok('run 1: the run\'s own card says its limit in dollars, written so by the server, and no SI coins', /Pays alone up to USD \d+/.test(await txt('#idc')) && !/SI coins/i.test(await txt('#idc')), (await txt('#idc')).slice(-260));
    await clean('run 1 deal'); await shot('wallet-live-convert'); }

    // ---- run 2: never pay in another currency
    log('EXPECT run 2: with "never pay in another currency" on, every Gurugram place breaks it; nothing is booked; it comes back with why and two one-tap changes');
    await toMoney();
    await tap('[data-wallet-cur="USD"]', 'Wallet holds USD');
    await tap('[data-breaker="another currency"]', 'Never: paying in another currency');
    ok('run 2: the rule is on', (await p.$eval('[data-breaker="another currency"]', (x) => x.getAttribute('aria-pressed'))) === 'true', '');
    await send('run 2');
    const back = await txt('#dealPane .cameback');
    log('RUN 2 deal:', (await txt('#dealPane')).replace(/\s+/g, ' ').slice(0, 500));
    ok('run 2: nothing booked; it says the places price in INR and the wallet holds USD', !(await has('#dealPane .ticket')) && /prices in INR\. Your wallet holds USD/.test(back), back || (await txt('#dealPane')).slice(0, 300));
    ok('run 2: the one change is a button, with the other way beside it', /Allow paying in INR/.test(await txt('#dealPane .cameback .btn.primary')) && await has('[data-cur-again="si"]'), await txt('#dealPane .cameback .cta'));
    ok('run 2: each place lost on the rule, cited', /Lost on\s*paying in another currency/i.test(await txt('#dealPane .lost')) && /never pay in a currency your wallet doesn't hold/i.test(await txt('#dealPane .lost')), (await txt('#dealPane .lost')).slice(0, 300));
    await clean('run 2 came back'); await shot('wallet-live-rule');
    await tap('[data-cur-again="allow"]', 'Allow paying in INR');
    ok('the one change lifts the rule and returns to where and what', /^02/.test(await txt('.st[aria-current="true"]')) && /Paying in INR is allowed now/.test(await txt('body')), await txt('.st[aria-current="true"]'));
  } catch (e) { log(`CRASH ${e.message}`); }
  await q.done();
})();
