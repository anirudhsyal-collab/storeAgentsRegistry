// QA walk: a need no agent in our directory fits goes to the listings. "get me a dhokla in gurgaon": the query is read for what
// and where, the directory comes back empty, one button scans Gurgaon's Google listings for dhokla, each shop gets its own agent,
// they talk, and the deal is an order. One paid, capped live run (about $0.10).
const { open } = require('./lib.js');
(async () => { for (const W of (process.env.WIDTHS || '1440').split(',').map(Number)) {
  const q = await open(W), { p, log, ok, txt, has, tap, clean, shot } = q, F = '#flightPane';
  try {
    log('EXPECT: directory first; nothing fits; the listings offer names what and where; the live run scans for dhokla in Gurgaon and closes an order');
    await q.signIn(); await tap('#welcomePane [data-play]', 'Play'); await p.waitForTimeout(800); await tap('#pPlay', 'Pause');
    for (let i = 0; i < 8 && !/^07/.test(await txt('.st[aria-current="true"]')); i++) { await tap('#pNext', 'Next'); await p.waitForTimeout(600); }
    await tap('[data-setup]', 'Create your agent'); await p.waitForTimeout(600);
    for (let i = 0; i < 6; i++) { if (!(await has('#snext'))) break; await tap('#snext', 'next setup step'); } await tap('.nextup .btn', 'Where and what'); await p.waitForTimeout(1500);
    await p.fill('#dirQ', 'get me a dhokla in gurgaon'); await tap('#goDir', 'Send my agent to the directory');
    await p.waitForSelector(`${F} [data-listings]`, { timeout: 60000 }).catch(() => {});
    if (await has('[data-dir-allnow]')) await tap('[data-dir-allnow]', 'Show it all now');
    ok('the directory is searched first, and finds no agent for it', /Finds no agent/.test(await txt(`${F} .dflow`)), (await txt(`${F} .dflow`)).slice(0, 200));
    ok('the next step names what and where: no business agent sells dhokla in gurgaon, so it goes to the listings', /sells dhokla in Gurgaon yet/.test(await txt(`${F} .cameback`)) && /Scan Gurgaon for dhokla/.test(await txt(`${F} [data-listings]`)), await txt(`${F} .cameback`));
    await clean('listings offer'); await shot('listings-offer');
    await tap(`${F} [data-listings]`, 'Scan gurgaon for dhokla');
    await p.waitForFunction(() => /dhokla/i.test(document.querySelector('#feed .head')?.textContent || ''), null, { timeout: 30000 }).catch(() => {});
    ok('the live run starts on Gurgaon, for dhokla', /dhokla/i.test(await txt('#feed .head')) && /Gur/i.test(await txt('#feed .head')), await txt('#feed .head'));
    let most = 0, shotTaken = false, t0 = Date.now(), seenAt = 0;   // watch the run as a person would, until it opens its result
    while (Date.now() - t0 < 300000 && !/live=1/.test(p.url())) {
      const n = await p.$$eval('#births .birth', (x) => x.length).catch(() => 0);
      if (n > most) { most = n; seenAt = Math.round((Date.now() - t0) / 1000); }
      if (n >= 3 && !shotTaken) { shotTaken = true; await shot('listings-scan'); }
      await p.waitForTimeout(1500);
    }
    log(`births: at most ${most} on screen, the first by ${seenAt} s; result after ${Math.round((Date.now() - t0) / 1000)} s`);
    ok('real listings are found, each one getting its own agent, on screen while it runs', most >= 2, `${most} seen`);
    await p.waitForURL(/live=1/, { timeout: 30000 }).catch(() => {}); await p.waitForTimeout(4000);
    const page = await p.evaluate(() => document.body.innerText);
    log(`RESULT PAGE: ${page.replace(/\s+/g, ' ').slice(0, 900)}`);
    ok('the run finishes and opens its result', /live=1/.test(p.url()), p.url());
    const disc = await p.evaluate(() => document.body.innerText);
    ok('discovery keeps shops that list no price: they are asked in the talk', !/no price range/.test(disc) && /dhokla places in/i.test(disc), (disc.match(/\d+ read\. \d+ fit\./) || [''])[0]);
    await clean('listings result'); await shot('listings-result');
  } catch (e) { log(`CRASH ${e.message}`); }
  await q.done();
} })();
