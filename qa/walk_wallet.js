// QA walk (free): the wallet's currency. Pick SI coins, US dollars or rupees; every amount follows at the day's rate,
// with its source; the deal shows what the agent converted when the place prices in another currency.
const { open } = require('./lib.js');
(async () => { for (const W of (process.env.WIDTHS || '1440,390').split(',').map(Number)) {
  const q = await open(W), { p, log, ok, txt, has, tap, clean, shot } = q;
  try {
    await q.signIn(); await tap('#welcomePane [data-play]', 'Play'); await p.waitForTimeout(800); await tap('#pPlay', 'Pause');
    for (let i = 0; i < 8 && !/^07/.test(await txt('.st[aria-current="true"]')); i++) { await tap('#pNext', 'Next'); await p.waitForTimeout(600); }
    await tap('[data-setup]', 'Create your agent'); await p.waitForTimeout(600);
    for (let i = 0; i < 4; i++) await tap('#snext', 'next setup step');

    // ---- 1. the wallet's currency is a choice, set by where you are
    log('EXPECT: step 05 offers SI coins, USD and INR; the first visit holds the currency of where you are (no country known: SI coins)');
    const picks = await p.$$eval('[data-wallet-cur]', (x) => x.map((e) => [e.dataset.walletCur, e.getAttribute('aria-pressed')]));
    ok('the wallet can hold SI coins, USD or INR', ['SI', 'USD', 'INR'].every((c) => picks.some(([k]) => k === c)), JSON.stringify(picks));
    ok('exactly one currency is held', picks.filter(([, on]) => on === 'true').length === 1, JSON.stringify(picks));
    const rate = await txt('.stepc');
    ok('the rate is stated once, with its source and day', /1 USD = ₹[\d.,]+ · European Central Bank reference rate, \d+ \w+/.test(rate), rate.slice(0, 400));
    await shot('wallet-si');

    // ---- 2. rupees: every amount follows, the switch says what it did, Undo puts it back
    log('EXPECT: holding INR shows the wallet and the limit in rupees, with USD and SI coins beside them; one line says what changed, with Undo');
    if ((await p.$eval('[data-wallet-cur="INR"]', (x) => x.getAttribute('aria-pressed'))) === 'true') { log('  the wallet starts in INR: this login is in India'); await tap('[data-wallet-cur="SI"]', 'Wallet holds SI coins first'); }
    await tap('[data-wallet-cur="INR"]', 'Wallet holds INR');
    const big = await txt('.money .box .big'), lim = await txt('#limN');
    ok('the wallet shows in rupees, with dollars and coins beside it', /^₹[\d,]+$/.test(big) && /[\d,]+ SI coins · USD [\d,]+/.test(await txt('.money .box .quiet')), `${big} | ${await txt('.money .box .quiet')}`);
    ok('the limit shows in rupees too', /^₹[\d,]+$/.test(lim) && /USD [\d,]+/.test(await txt('#limA')), `${lim} | ${await txt('#limA')}`);
    ok('the switch says what it did, with Undo', /Your wallet now holds INR: ₹[\d,]+, the same [\d,]+ SI coins/.test(await txt('.stepc')) && await has('[data-undo-cur]'), (await txt('.stepc')).slice(0, 300));
    ok('the add button adds in rupees', /Add ₹50,000/.test(await txt('#addCoins')), await txt('#addCoins'));
    await shot('wallet-inr');
    await tap('[data-undo-cur]', 'Undo');
    ok('Undo puts the wallet back', (await p.$eval('[data-wallet-cur="INR"]', (x) => x.getAttribute('aria-pressed'))) === 'false' && !(await has('[data-undo-cur]')), await txt('.money .box .big'));

    // ---- 3. dollars: add, slide, and the rule stays off unless chosen
    log('EXPECT: holding USD, Add adds USD 500 and the limit slider reads in dollars; "paying in another currency" is a rule, off by default');
    await tap('[data-wallet-cur="USD"]', 'Wallet holds USD');
    const before = await txt('.money .box .big'); await tap('#addCoins', 'Add USD 500');
    const after = await txt('.money .box .big'), n = (x) => +x.replace(/[^\d]/g, '');
    ok('Add puts USD 500 in the wallet', /^USD [\d,]+$/.test(after) && n(after) - n(before) === 500, `${before} → ${after}`);
    await p.$eval('#lim', (x) => { x.value = 60; x.dispatchEvent(new Event('input', { bubbles: true })); });
    ok('the limit slider reads in dollars, beside coins and rupees', (await txt('#limN')) === 'USD 60' && /60 SI coins · ₹[\d,]+ per purchase/.test(await txt('#limA')), `${await txt('#limN')} | ${await txt('#limA')}`);
    ok('paying in another currency is a rule you can set, off by default', (await p.$eval('[data-breaker="another currency"]', (x) => x.getAttribute('aria-pressed'))) === 'false', '');
    await tap('#snext', 'Finish my agent');
    ok('the finished agent reads its wallet in dollars', /USD [\d,]+ · up to USD 60 alone/.test(await txt('#setupPane')), (await txt('#setupPane')).slice(0, 300));
    ok('its rules name the limit in dollars', /Pays alone up to USD 60/.test(await txt('#setupPane .ready')), await txt('#setupPane .ready'));

    // ---- 3b. after setup, every budget speaks the wallet's currency
    log('EXPECT: after setup with a USD wallet, the dinner and flights budgets read in USD; a hotel priced in EUR shows what it is from the USD wallet');
    await tap('.nextup .btn', 'Where and what'); await p.waitForTimeout(800);
    const cat = async (k, name) => { if (await has('details.buy.fold:not([open])')) await p.click('details.buy.fold summary').catch(() => {}); await tap(`[data-cat="${k}"]`, name); await p.waitForTimeout(800); };
    await cat('dinner', 'Dinner out');
    ok('dinner: the budget reads in dollars, no coins', /^Budget [\w ]+ · USD \d+$/i.test(await txt('#budgetL')), await txt('#budgetL'));
    await cat('flights', 'Flights');
    ok('flights: budget and limit read in dollars', /· USD [\d,]+/i.test(await txt('#flyBudgetL')) && /Pays alone up to · USD [\d,]+ · above/i.test(await txt('#flyLimitL')) && !/SI coins/i.test(await txt('#flyBudgetL') + await txt('#flyLimitL')), `${await txt('#flyBudgetL')} | ${await txt('#flyLimitL')}`);
    await cat('hotels', 'Hotels');
    ok('hotels: the euro budget says what it is from the dollar wallet', /€\d+ for the stay · ≈ USD [\d,]+ from your wallet/i.test(await txt('#shopBudgetL')), await txt('#shopBudgetL'));
    await p.$eval('[data-shop-range="budget"]', (x) => { x.value = 800; x.dispatchEvent(new Event('input', { bubbles: true })); });
    ok('hotels: sliding keeps the wallet line', /€800 for the stay · ≈ USD [\d,]+ from your wallet/i.test(await txt('#shopBudgetL')), await txt('#shopBudgetL'));
    await shot('wallet-hotel');

    // ---- 4. the guided run is the owner's run: it shows the wallet it paid from, never the viewer's
    log('EXPECT: the guided run\'s deal shows the SI wallet its own passport paid from, even though my wallet now holds USD (my own runs convert: walk_wallet_live)');
    await tap('[data-go="0"]', 'Home'); await p.waitForTimeout(600); await tap('#welcomePane [data-play]', 'Play the run again'); await p.waitForTimeout(800); await tap('#pPlay', 'Pause');
    for (let i = 0; i < 8 && !/^06/.test(await txt('.st[aria-current="true"]')); i++) { await tap('#pNext', 'Next'); await p.waitForTimeout(700); }
    ok('the replay reaches the deal', /^06/.test(await txt('.st[aria-current="true"]')), await txt('.st[aria-current="true"]'));
    const fxl = await txt('#dealPane .fxline');
    ok('the guided deal says it was paid by SI wallet and settled in the place\'s currency', /Paid by SI wallet: [\d,]+ SI coins, settled with the place in [A-Z]{3}\./.test(fxl), fxl);
    ok('its wallet line is in SI coins, the same wallet', /^[\d,]+ SI coins$/i.test(await txt('#dealPane .wal b')), await txt('#dealPane .wal'));
    await clean('guided deal'); await shot('wallet-deal');
  } catch (e) { log(`CRASH ${e.message}`); }
  await q.done();
} })();
