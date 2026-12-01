// The dinner deal when the agent needs a yes (a later table): it waits, shows the real time, and your answer books or declines it
const { open } = require('./lib.js');
(async () => { for (const W of (process.env.WIDTHS || '1440,390').split(',').map(Number)) {
  const q = await open(W), { p, log, ok, txt, has, tap, step, clean, shot } = q;
  try {
    await q.signIn(); await p.goto(q.BASE + '/proto?live=1#6'); await p.waitForTimeout(3000);
    if ((await txt('#pPlay')) === 'Pause') await tap('#pPlay', 'Pause'); await tap('.st[data-go="6"]', 'step 6'); await p.waitForTimeout(2000);
    const head = () => txt('#side .story h1'), chip = () => txt('#dealPane .ticket .band .chip'), wal = () => txt('#dealPane .wal');
    log('deal:', await head(), '| ticket:', await chip(), '| asks:', (await txt('#dealAsk .q')).slice(0, 150));
    ok('a later table waits for my yes: headline says one question', /one question before booking/i.test(await head()), await head());
    ok('the ticket says waiting for your yes, not booked', /waiting for your yes/i.test(await chip()), await chip());
    ok('the ticket shows the real table time against the one I asked', /table at 9:15 pm · you asked 8 pm/i.test(await txt('#dealPane .ticket .chips')), await txt('#dealPane .ticket .chips'));
    ok('nothing is paid before my yes', /nothing paid/i.test(await wal()) && !/Wallet after booking/i.test(await txt('#idc')), `${await wal()} | ${(await txt('#idc')).slice(-90)}`);
    ok('the agent asks in its own words with two answers', (await txt('#dealAsk .q')).length > 20 && await has('[data-deal-yes="book"]') && await has('[data-deal-yes="skip"]'), await txt('#dealAsk'));
    await clean('deal waiting'); await shot('deal-wait');
    await tap('[data-deal-yes="book"]', 'Book it');
    ok('my yes books it', /Booked, on your yes/i.test(await head()) && /booked on your yes/i.test(await chip()) && /coins paid/i.test(await wal()), `${await head()} | ${await chip()} | ${await wal()}`);
    await tap('[data-deal-yes="undo"]', 'Undo'); ok('Undo brings the question back', /one question/i.test(await head()) && await has('[data-deal-yes="book"]'), await head());
    await tap('[data-deal-yes="skip"]', "Don't book");
    ok('my no leaves it unbooked and unpaid', /Not booked: your no/i.test(await head()) && /not booked/i.test(await chip()) && /nothing paid/i.test(await wal()), `${await head()} | ${await chip()} | ${await wal()}`);
    await tap('[data-deal-yes="undo"]', 'Undo'); await clean('deal after answers');
  } catch (e) { q.R.fail.push('walk stopped: ' + String(e).slice(0, 200)); log('WALK STOPPED', String(e).slice(0, 300)); }
  await q.done(); } })();
