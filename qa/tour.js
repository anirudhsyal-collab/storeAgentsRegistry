// A screenshot tour as the test login (free): every screen a person meets, at 1440 and 390, plus the text of each for a logic read
const { open } = require('./lib.js');
const fs = require('fs');
(async () => { for (const W of (process.env.WIDTHS || '1440,390').split(',').map(Number)) {
  const q = await open(W), { p, log, txt, has, tap, step } = q; const out = [];
  const snap = async (name, scrollSel) => { await p.waitForTimeout(700); if (scrollSel) await p.locator(scrollSel).first().scrollIntoViewIfNeeded().catch(() => {});
    await p.screenshot({ path: `${(process.env.S || require('os').tmpdir())}/tour-${W}-${name}.png` }); out.push(`### ${name}\nSIDE: ${(await txt('#side')).slice(0, 900)}\nPANE: ${(await txt('.pane.on')).slice(0, 1600)}`); };
  try {
    await q.signIn(); await snap('01-welcome');
    await tap('#welcomePane [data-play]', 'Play'); await p.waitForTimeout(900); await tap('#pPlay', 'Pause');
    for (let i = 1; i <= 7; i++) { await p.waitForTimeout(i === 3 || i === 5 ? 2500 : 1200); await snap(`02-guided-${i}`); if (i < 7) await tap('#pNext', 'Next'); }
    await tap('[data-setup]', 'Create your agent'); await snap('03-setup-1');
    await tap('#snext', 'n'); await snap('03-setup-2'); await tap('#snext', 'n'); await snap('03-setup-3'); await tap('#snext', 'n'); await tap('[data-obj="Best price"]', 'obj'); await snap('03-setup-4');
    await tap('#snext', 'n'); await snap('03-setup-5'); await tap('#snext', 'n'); await snap('03-setup-ready');
    await tap('.nextup .btn', 'where'); await p.waitForTimeout(2500); await snap('04-where-dinner');
    await p.fill('#placeQ', ''); await p.type('#placeQ', 'khan market', { delay: 30 }); await p.waitForSelector('#sugg:not([hidden]) button', { timeout: 15000 }).catch(() => {}); await snap('04-where-search');
    if (await has('#sugg button')) await tap('#sugg button', 'pick'); await p.waitForTimeout(5000); await snap('04-where-picked');
    for (const c of ['hotels', 'stays', 'food', 'restaurants', 'products', 'perfume', 'business']) { await tap(`[data-cat="${c}"]`, c); await snap(`05-${c}-form`);
      await tap('#goShop', 'send'); await p.waitForSelector('#flightPane .htalk .turn, #flightPane .deal > .lede', { timeout: 60000 }).catch(() => {}); await snap(`05-${c}-result`);
      if (await has('#flightPane .htalk')) await snap(`05-${c}-talk`, '#flightPane .htalk'); await tap('[data-shop-clear]', 'clear'); }
    await tap('[data-cat="flights"]', 'flights'); await snap('06-flights-form'); await tap('[data-fly-last]', 'last flight'); await p.waitForTimeout(2500); await snap('06-flights-result');
    if (await has('#flightPane .atwork')) await snap('06-flights-settings', '#flightPane .atwork'); if (await has('#flightPane [data-fly-row]')) await snap('06-flights-rows', '#flightPane [data-fly-row]');
    await p.goto(q.BASE + '/proto?live=1#3'); await p.waitForTimeout(3000); if ((await txt('#pPlay')) === 'Pause') await tap('#pPlay', 'Pause');
    for (let i = 3; i <= 7; i++) { await tap(`.st[data-go="${i}"]`, `step ${i}`); await p.waitForTimeout(i === 5 ? 9000 : 2200); await snap(`07-myrun-${i}`); if (i === 6 && await has('.pane.on .atwork')) await snap('07-myrun-6-settings', '.pane.on .atwork'); if (i === 7) { await p.mouse.wheel(0, 900); await snap('07-myrun-7-lower'); } }
  } catch (e) { log('TOUR STOPPED', String(e).slice(0, 300)); }
  fs.writeFileSync(`${(process.env.S || require('os').tmpdir())}/tour-${W}.txt`, out.join('\n\n')); log('screens:', out.length); await q.done(); } })();
