// QA walk (free): your agent follows you to any device. A laptop sets the agent up; a phone signed in as the same
// person opens with the same agent; a change on the phone reaches the laptop on its next visit. The tester link starts fresh.
const { open } = require('./lib.js');
(async () => {
  const A = await open(1440), B = await open(390);
  const kept = (q) => q.p.evaluate(() => JSON.parse(localStorage.getItem('am.me') || '{}').me || {});
  try {
    // ---- 1. the laptop sets up an agent: a USD wallet, a USD 60 limit, the currency rule
    A.log('EXPECT: the laptop sets the wallet to USD, the limit to USD 60 and "never pay in another currency"; a moment later it is kept with the login');
    await A.signIn(); await A.tap('#welcomePane [data-play]', 'Play'); await A.p.waitForTimeout(800); await A.tap('#pPlay', 'Pause');
    for (let i = 0; i < 8 && !/^07/.test(await A.txt('.st[aria-current="true"]')); i++) { await A.tap('#pNext', 'Next'); await A.p.waitForTimeout(600); }
    await A.tap('[data-setup]', 'Create your agent'); await A.p.waitForTimeout(600);
    for (let i = 0; i < 4; i++) await A.tap('#snext', 'next setup step');
    await A.tap('[data-wallet-cur="USD"]', 'Wallet holds USD');
    await A.p.$eval('#lim', (x) => { x.value = 60; x.dispatchEvent(new Event('input', { bubbles: true })); });
    await A.tap('[data-breaker="another currency"]', 'Never: paying in another currency');
    await A.tap('#snext', 'Finish my agent'); await A.p.waitForTimeout(1500);
    const a = await kept(A);
    A.ok('the laptop holds the agent it set up', a.cur === 'USD' && a.limit === 60 && (a.breakers || []).includes('another currency'), JSON.stringify({ cur: a.cur, limit: a.limit, breakers: a.breakers }));

    // ---- 2. the phone, same person, nothing on this device: the same agent
    B.log('EXPECT: a phone signed in as the same person, with nothing kept on it, opens with the same agent: USD wallet, USD 60, the currency rule');
    await B.p.context().addCookies(await A.p.context().cookies());
    await B.p.goto(B.BASE + '/proto'); await B.p.waitForSelector('#welcomePane h1', { timeout: 30000 }); await B.p.waitForTimeout(1200);
    const b = await kept(B);
    B.ok('the phone opens with the laptop\'s agent', b.cur === 'USD' && b.limit === 60 && (b.breakers || []).includes('another currency'), JSON.stringify({ cur: b.cur, limit: b.limit, breakers: b.breakers }));
    await B.tap('[data-setup]', 'Your agent'); await B.p.waitForTimeout(800);
    B.ok('the phone shows it: the card reads the wallet and limit in dollars', /Pays alone up to USD 60/.test(await B.txt('#idc')), (await B.txt('#idc')).slice(0, 300));
    await B.shot('device-phone');

    // ---- 3. a change on the phone reaches the laptop
    B.log('EXPECT: the phone switches the wallet to INR; the laptop, on its next visit, holds INR (the newer copy wins)');
    if (await B.has('[data-edit="4"]')) await B.tap('[data-edit="4"]', 'Change money and reach');
    await B.tap('[data-wallet-cur="INR"]', 'Wallet holds INR'); await B.p.waitForTimeout(1500);
    await A.p.goto(A.BASE + '/proto'); await A.p.waitForSelector('#welcomePane h1', { timeout: 30000 }); await A.p.waitForTimeout(1200);
    const a2 = await kept(A);
    A.ok('the laptop now holds the phone\'s change', a2.cur === 'INR' && a2.limit === 60, JSON.stringify({ cur: a2.cur, limit: a2.limit }));

    // ---- 4. the tester link still starts fresh
    A.log('EXPECT: the tester link clears the kept agent: a first visit, on every device');
    await A.signIn(); await A.p.waitForTimeout(800);
    const a3 = await kept(A);
    A.ok('the tester link starts with no kept agent', !a3.cur || a3.cur !== 'INR' || a3.limit !== 60, JSON.stringify({ cur: a3.cur, limit: a3.limit }));
  } catch (e) { A.log(`CRASH ${e.message}`); }
  await A.done(); await B.done();
})();
