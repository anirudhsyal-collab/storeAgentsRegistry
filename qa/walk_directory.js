// QA walk (free): my agent goes to our directory, searches it, picks a business agent and asks it, live. As the test login.
const { open } = require('./lib.js');
(async () => { for (const W of (process.env.WIDTHS || '1440,390').split(',').map(Number)) {
  const q = await open(W), { p, log, ok, txt, has, vis, tap, clean, shot } = q;
  const result = async () => { await p.waitForSelector('#flightPane .ticket, #flightPane .cameback, #flightPane .deal > .dflow .dstep.now:nth-child(2)', { timeout: 60000 }).catch(() => {});
    await p.waitForFunction(() => !document.querySelector('#goDir')?.textContent.includes('in the directory…'), null, { timeout: 60000 }).catch(() => {}); await p.waitForTimeout(1200); };
  try {
    // ---- get to my own agent's step 2, as every walk does: the guided run once, then setup
    await q.signIn(); await tap('#welcomePane [data-play]', 'Play'); await p.waitForTimeout(800); await tap('#pPlay', 'Pause');
    for (let i = 0; i < 8 && !/^07/.test(await txt('.st[aria-current="true"]')); i++) { await tap('#pNext', 'Next'); await p.waitForTimeout(600); }
    await tap('[data-setup]', 'Create your agent'); await p.waitForTimeout(600);
    for (let i = 0; i < 6; i++) { if (!(await has('#snext'))) break; await tap('#snext', 'next setup step'); } await tap('.nextup .btn', 'Where and what'); await p.waitForTimeout(1500);

    // ---- 1. the directory as a choice, and the directory itself before any run
    ok('step 02 opens on one question, by name, with the field first', /What do you need, \w+\?/.test(await txt('#side h1')) && await has('#dirQ'), await txt('#side h1'));
    ok('the categories are folded behind one line, below the field', await has('details.buy.fold:not([open])') && (await p.$eval('details.buy.fold', (d) => d.getBoundingClientRect().top)) > (await p.$eval('#dirQ', (x) => x.getBoundingClientRect().top)), '');
    const prim0 = await p.evaluate(() => [...document.querySelectorAll('.side .btn.primary, .pane.on .btn.primary')].filter((b) => b.offsetParent).length);
    ok('one primary on the opening screen', prim0 === 1, prim0);
    const ex0 = await p.$$eval('#side [data-dir-ex]', (x) => x.map((e) => e.dataset.dirEx));
    ok('the opening examples put a real booking one tap away: the dated room and the London table, right after Evas', /Valencia/.test(ex0[1] || '') && ex0[2] === 'Book a table in London', ex0.join(' | '));
    await shot('dir-open');
    await p.click('details.buy.fold summary'); await p.waitForTimeout(300);
    ok('opening the fold shows every category, ours first', (await p.$$eval('details.buy.fold[open] [data-cat]', (x) => x.length)) >= 10 && /our directory/i.test(await txt('.buy [data-cat]')), await txt('details.buy.fold'));
    await p.click('details.buy.fold summary');
    await p.waitForSelector('#flightPane .dlist .drow', { timeout: 60000 }).catch(() => {});
    const rows = await p.$$eval('#flightPane .drow', (x) => x.length);
    ok('the directory opens with every agent, each one tappable', rows >= 20, rows);
    ok('the head says how many are listed and when they were checked', /\d+ business agents your agent can ask/.test(await txt('#flightPane .h2')) && /checked/i.test(await txt('#flightPane .eyebrow')), `${await txt('#flightPane .eyebrow')} | ${await txt('#flightPane .h2')}`);
    ok('Send waits until I say what I need', await p.$eval('#goDir', (x) => x.disabled), 'enabled');
    await clean('directory before a run'); await shot('dir-list');
    await tap('#flightPane .drow[data-dir-agent="evas-designs"]', 'Evas Designs row');
    ok('a row opens its checks in the drawer, every one passed', (await p.$$eval('#dBody .dchk .y', (x) => x.filter((e) => e.textContent === '✓').length)) >= 7 && !(await has('#dBody .dchk .n')), await txt('#dBody'));
    ok('the drawer shows the agent\'s own description whole', /before any commitment\.?$/.test((await txt('#dBody .lede')).trim()), (await txt('#dBody .lede')).slice(-80));
    if (W < 900) ok('on a phone the open drawer is not covered by the Send bar', !(await vis('#goDir')), 'Send bar visible over the drawer');
    await shot('dir-drawer'); await tap('#drawer [data-close]', 'Close the drawer');

    // ---- 2. an example need: search, pick, ask, every word shown
    await tap('[data-dir-ex="A 3BHK interior in Gurgaon"]', 'example: 3BHK interior');
    ok('the example fills my need and the read-back names it', /3BHK interior in Gurgaon/.test(await txt('#dirRead')) && !(await p.$eval('#goDir', (x) => x.disabled)), await txt('#dirRead'));
    await p.evaluate(() => { window.__swept = false; new MutationObserver(() => { if (document.querySelector('#flightPane .dlist.scanning') && /Opens our directory/.test(document.querySelector('#flightPane .dflow')?.textContent || '')) window.__swept = true; }).observe(document.body, { childList: true, subtree: true }); });
    await tap('#goDir', 'Send my agent to the directory');
    ok('while it works, the steps show where it is and the directory is swept', await p.evaluate(() => window.__swept), 'the working state never showed');
    await result();
    const steps = await p.$$eval('#flightPane .dflow .dstep', (x) => x.map((e) => ({ t: e.querySelector('.tt')?.innerText || '', why: !!e.querySelector('.why') })));
    ok('discovery shows six steps in order, each with its why', steps.length === 6 && steps.every((x) => x.why)
      && /Opens our directory/.test(steps[0].t) && /trust|Trusts/.test(steps[1].t) && /Reads what you need/.test(steps[2].t)
      && /Shortlists/.test(steps[3].t) && /reads its card/.test(steps[4].t) && /Asks it one question/.test(steps[5].t), steps.map((x) => x.t).join(' | '));
    ok('the shortlist says where each of my words was found and the points', /3bhk · what it is for/.test(await txt('#flightPane .dmatches')) && await has('#flightPane .dmatches .pts'), await txt('#flightPane .dmatches'));
    ok('the card step names the address, version and login', /evasdesigns\.in/.test(await txt('#flightPane .anat')) && /A2A 0\.3/.test(await txt('#flightPane .anat')) && /none needed/.test(await txt('#flightPane .anat')), await txt('#flightPane .anat'));
    ok('a fresh answer plays at reading pace, with a way to see it all now', await has('#flightPane .dflow.slow') && await has('[data-dir-allnow]'), '');
    await tap('[data-dir-allnow]', 'Show it all now'); await p.waitForTimeout(900);
    ok('Show it all now shows every step and the answer at once', (await p.$$eval('#flightPane .dstep, #flightPane .dafter', (x) => x.filter((e) => getComputedStyle(e).opacity < 0.99).length)) === 0 && !(await has('#flightPane .slow')), '');
    ok('it picks Evas Designs and says why', /Picks Evas Designs/.test(await txt('#flightPane .dflow')) && /gurgaon/.test(await txt('#flightPane .dflow')), await txt('#flightPane .dflow'));
    ok('Evas Designs answered, in its own words, with its figures', /answered/.test(await txt('#flightPane .ticket .band')) && /lakh|sq ft/i.test(await txt('#flightPane .dreply')), (await txt('#flightPane .dreply')).slice(0, 160));
    ok('every message is there to open', (await p.$$eval('#flightPane .htalk details', (x) => x.length)) === 2, '');
    ok('the next step sits under the answer, one primary', (await p.$$eval('#flightPane .nextup .btn.primary', (x) => x.length)) === 1, await txt('#flightPane .nextup'));
    ok('the search step shows the matches, the picked one marked', await has('#flightPane .dmatches .drow.pick[data-dir-agent="evas-designs"]'), await txt('#flightPane .dmatches'));
    ok('the full directory below shows the matches lit and the others dimmed', await has('#flightPane .dlist.searched .drow.pick'), '');
    const prim = await p.evaluate(() => [...document.querySelectorAll('.side .btn.primary, .pane.on .btn.primary')].filter((b) => b.offsetParent && !b.disabled).map((b) => b.innerText));
    ok('after the answer there is one primary: the next step under it', prim.length === 1 && /Ask it/.test(prim[0]), prim.join(' / '));
    ok('Send becomes Ask the directory again', /Ask the directory again/.test(await txt('#goDir')), await txt('#goDir'));
    if (W < 900) ok('on a phone, sending takes me to the answer', await p.$eval('#flightPane .dflow', (x) => { const r = x.getBoundingClientRect(); return r.top < innerHeight && r.bottom > 0; }), '');
    await clean('directory answer'); await shot('dir-answer');
    await p.$eval('#flightPane .dmatches', (x) => x.scrollIntoView({ block: 'start' })); await p.waitForTimeout(400); await shot('dir-found');
    await p.$eval('#flightPane .dafter', (x) => x.scrollIntoView({ block: 'start' })); await p.waitForTimeout(400); await shot('dir-after'); await p.$eval('#flightPane', (x) => { x.scrollTop = 0; });

    // ---- 3. Back/reload keep my answer
    await p.reload(); await p.waitForSelector('#flightPane .ticket', { timeout: 30000 }).catch(() => {}); await p.waitForTimeout(1500);
    ok('reload keeps my need and the answer', /Evas Designs/.test(await txt('#flightPane .ticket')) && (await p.$eval('#dirQ', (x) => x.value)) === 'A 3BHK interior in Gurgaon', await txt('#flightPane .ticket'));

    // ---- 4. a follow-up to the same agent, from its own examples
    const nextQ = await p.$eval('#flightPane .nextup .btn.primary', (x) => x.textContent).catch(() => '');
    await tap('#flightPane .nextup .btn.primary', 'Ask it: …'); await result();
    ok('the follow-up goes to Evas Designs, the one I picked', /Goes to Evas Designs/.test(await txt('#flightPane .dflow')) && /answered/.test(await txt('#flightPane .ticket .band')), `${nextQ} | ${await txt('#flightPane .dflow')}`);

    // ---- 5. nothing fits: my agent comes back with what the directory holds
    await p.fill('#dirQ', 'xyzzy quux'); await p.keyboard.press('Enter'); await result();
    ok('nothing fits: it comes back with why and what the directory holds', /came back to you/i.test(await txt('#flightPane .cameback')) && (await p.$$eval('#flightPane .cameback [data-dir-ex]', (x) => x.length)) >= 10, (await txt('#flightPane .cameback')).slice(0, 200));
    await shot('dir-cameback');
    await tap('#flightPane .cameback [data-dir-ex="Parcel tracking"]', 'Parcel tracking'); await result();
    ok('one tap on what it holds asks again and finds it', /lastscanned/.test(await txt('#flightPane .ticket')), await txt('#flightPane .dflow'));

    // ---- 6. an action is asked, never done
    await p.fill('#dirQ', 'Book a plumber in Virginia'); await tap('#goDir', 'send'); await result();
    ok('asking to book is sent as a question, and says so', /asked, not acted/.test(await txt('#flightPane .htalk')) && !/Book a plumber/.test(await txt('#flightPane .htalk .bub:not(.them)')), (await txt('#flightPane .htalk')).slice(0, 200));

    // ---- 7. an agent the app already shops with hands over to its category
    await p.fill('#dirQ', 'a hotel with a pool in Spain'); await tap('#goDir', 'send'); await result();
    ok('a hotel need picks iQuota', /iQuota/.test(await txt('#flightPane .ticket')), await txt('#flightPane .dflow'));
    await tap('#flightPane [data-dir-shop]', 'Shop with iQuota Hotels'); await p.waitForTimeout(900);
    ok('Shop with it opens Hotels with its form', await has('#goShop') && /Hotels/.test(await txt('#side h1')), await txt('#side h1'));
    await tap('[data-cat="directory"]', 'back to the directory'); await p.waitForTimeout(900);
    ok('coming back to the directory keeps my last answer', /iQuota/.test(await txt('#flightPane .ticket')), await txt('#flightPane .eyebrow'));
    await clean('directory after hand-over');

    // ---- 7b. a booking agent from the registry: an exact room, live
    await tap('[data-dir-ex="A room in Valencia for 2, 15 to 17 January 2027"]', 'example: a room in Valencia'); await tap('#goDir', 'send'); await result();
    if (await has('[data-dir-allnow]')) await tap('[data-dir-allnow]', 'Show it all now');
    ok('a dated room need picks pickyourmatch, and it answers with live totals for those nights', /pickyourmatch/i.test(await txt('#flightPane .ticket')) && /answered/.test(await txt('#flightPane .ticket .band')) && /2027-01-15/.test(await txt('#flightPane .dreply')) && /total/i.test(await txt('#flightPane .dreply')), (await txt('#flightPane .dreply')).slice(0, 160));
    const nAll = await p.$$eval('#flightPane .dlist:not(.dmatches) .drow', (x) => x.length);
    ok('the first step names every agent in the directory, the same count as its list', new RegExp(`directory of ${nAll} business agents`).test(await txt('#flightPane .dflow')), `${nAll} rows | ${(await txt('#flightPane .dflow .tt')).slice(0, 80)}`);
    await shot('dir-room');

    // ---- 7c. the London table from its example: restaurants with their own booking links, never a shop for the word
    await tap('[data-dir-ex="Book a table in London"]', 'example: a table in London'); await tap('#goDir', 'send'); await result();
    if (await has('[data-dir-allnow]')) await tap('[data-dir-allnow]', 'Show it all now');
    ok('the London table picks Surfing Dog, asked for places that take bookings, and each comes with its booking link', /Surfing Dog/.test(await txt('#flightPane .ticket')) && /that takes bookings/.test(await txt('#flightPane .htalk')) && /book it at its own booking link/i.test(await txt('#flightPane .dreply')), (await txt('#flightPane .dreply')).slice(0, 200));
    await shot('dir-table');

    // ---- 8. a business, seen by agents: its listing, its website, its agent (the customer demo)
    const doors = async () => { await p.waitForFunction(() => !/looking for/i.test(document.querySelector('#goDir')?.textContent || '') && /doors open|couldn't read/.test(document.querySelector('#flightPane .h2')?.textContent || ''), null, { timeout: 90000 }).catch(() => {});
      if (await has('[data-dir-allnow]')) await tap('[data-dir-allnow]', 'Show it all now'); await p.waitForTimeout(900); };
    await tap('[data-dir-ex="evasdesigns.in"]', 'business example: evasdesigns.in');
    ok('a website is read back as a business, with the three doors named', /reads this as a business/.test(await txt('#dirRead')) && /See how agents find evasdesigns\.in/.test(await txt('#goDir')), `${await txt('#dirRead')} | ${await txt('#goDir')}`);
    await tap('#goDir', 'See how agents find evasdesigns.in');
    ok('while it reads, it says what it is doing', /Looking for evasdesigns\.in/i.test(await txt('#flightPane .dflow')) || /doors open/.test(await txt('#flightPane .h2')), await txt('#flightPane .dflow'));
    await doors();
    ok('the head is the verdict: how many of 3 doors are open', /\d of 3 doors open for evasdesigns\.in/.test(await txt('#flightPane .h2')), await txt('#flightPane .h2'));
    const bsteps = await p.$$eval('#flightPane .dflow .dstep', (x) => x.map((e) => ({ t: e.querySelector('.tt')?.innerText || '', why: !!e.querySelector('.why') })));
    ok('three doors in order, each with its state and why', bsteps.length === 3 && bsteps.every((x) => x.why) && /Its listing/.test(bsteps[0].t) && /Its website/.test(bsteps[1].t) && /Its agent/.test(bsteps[2].t), bsteps.map((x) => x.t).join(' | '));
    ok('the listing is Evas Designs in Gurugram or Delhi, pointing to its site, one tap from Google Maps', /Evas Designs/.test(await txt('#flightPane .dstep:nth-child(1)')) && /Gurugram|Delhi/.test(await txt('#flightPane .dstep:nth-child(1)')) && await has('#flightPane .dstep:nth-child(1) a[href*="google"]'), await txt('#flightPane .dstep:nth-child(1)'));
    const visits = await p.$$eval('#flightPane .dstep:nth-child(2) .drow', (x) => x.map((e) => e.innerText.replace(/\s+/g, ' ')));
    ok('six visitors knock on the website, each with what happened', visits.length === 6 && visits.every((v) => /let in|turned away|slowed down|challenged|no answer/.test(v)), visits.join(' / '));
    ok('the Googlebot claim is labelled as not from Google', /not Google's/.test(await txt('#flightPane .dstep:nth-child(2)')), '');
    ok('its agent: checks passed, version, the public registry and our directory', /7 of 7 checks/.test(await txt('#flightPane .dstep:nth-child(3)')) && /A2A 0\.3/.test(await txt('#flightPane .dstep:nth-child(3)')) && /A2A registry/.test(await txt('#flightPane .dstep:nth-child(3)')) && /our directory/.test(await txt('#flightPane .dstep:nth-child(3)')), await txt('#flightPane .dstep:nth-child(3)'));
    const bprim = await p.evaluate(() => [...document.querySelectorAll('.side .btn.primary, .pane.on .btn.primary')].filter((b) => b.offsetParent && !b.disabled).map((b) => b.innerText));
    ok('one primary: ask its agent', bprim.length === 1 && /Ask Evas/.test(bprim[0]), bprim.join(' / '));
    await clean('business: evasdesigns.in'); await shot('biz-doors');
    await tap('[data-biz-ask]', 'Ask its agent what it can do');
    await p.waitForSelector('#flightPane .htalk .dreply', { timeout: 60000 }).catch(() => {}); await p.waitForTimeout(800);
    ok('its agent answers in its own words', (await txt('#flightPane .htalk .dreply')).length > 80, (await txt('#flightPane .htalk .dreply')).slice(0, 160));
    await shot('biz-asked');
    await p.reload(); await p.waitForSelector('#flightPane .h2', { timeout: 30000 }).catch(() => {}); await p.waitForTimeout(2000);
    ok('reload keeps the business, its doors and the answer', /of 3 doors open for evasdesigns\.in/.test(await txt('#flightPane .h2')) && await has('#flightPane .htalk .dreply'), await txt('#flightPane .h2'));

    // ---- 9. a business whose host turns agents away, and one whose listing isn't its own
    await p.fill('#dirQ', 'lenskart.com'); await tap('#goDir', 'See how agents find lenskart.com'); await doors();
    const lkShut = (await p.$$eval('#flightPane .dstep:nth-child(2) .drow', (x) => x.slice(0, 4).filter((e) => /turned away/.test(e.innerText)).length)) === 4;   // depends on the network we read from
    ok(lkShut ? 'a host that turns shopper agents away closes the website door, and the fix says what to allow' : 'a host that lets shopper agents in leaves the website door open or partly open, with no allow-list fix',
      lkShut ? /Its website\s*closed/.test(await txt('#flightPane .dstep:nth-child(2) .tt')) && /ChatGPT-User/.test(await txt('#flightPane .nextup')) : !/Its website\s*closed/.test(await txt('#flightPane .dstep:nth-child(2) .tt')) && !/ChatGPT-User/.test(await txt('#flightPane .nextup')), `${await txt('#flightPane .dstep:nth-child(2) .tt')} | ${await txt('#flightPane .nextup')}`);
    ok('fixes come in order, closed doors first, and nothing is offered to ask', (await p.$$eval('#flightPane .nextup .dchk', (x) => x.length)) >= 1 && !(await has('[data-biz-ask]')), await txt('#flightPane .nextup'));
    const allShut = (await p.$$eval('#flightPane .dstep:nth-child(2) .drow', (x) => x.filter((e) => !/let in/.test(e.innerText)).length)) === 6;
    if (allShut) ok('when every visitor is turned away it says the pages could not be read, never that they lack facts', /couldn't be read/.test(await txt('#flightPane .dstep:nth-child(2)')) && !/no business facts|no llms\.txt/.test(await txt('#flightPane .dstep:nth-child(2)')), await txt('#flightPane .dstep:nth-child(2) .chips'));
    const cprim = await p.evaluate(() => [...document.querySelectorAll('.side .btn.primary, .pane.on .btn.primary')].filter((b) => b.offsetParent && !b.disabled).map((b) => b.innerText));
    ok('with no agent to ask, the one primary is building its agent; copying the fixes steps back', cprim.length === 1 && /Build lenskart\.com's own agent/.test(cprim[0]) && await has('#flightPane .btn.ghost[data-biz-copy]'), cprim.join(' / '));
    await p.context().grantPermissions(['clipboard-read', 'clipboard-write']).catch(() => {});
    await tap('[data-biz-copy]', 'Copy the fixes'); await p.waitForTimeout(400);
    const copied = await p.evaluate(() => document.querySelector('.fixcopy')?.value || navigator.clipboard.readText().catch(() => ''));
    ok('the copied text names the site, the read time, each way in and every fix, in order', /How shopper agents find lenskart\.com/.test(copied) && /Website: (closed|partly open|open)\. /.test(copied) && /What to fix first:\n1\. /.test(copied) && /Copied|Select the text/.test(await txt('[data-biz-copy]')), String(copied).slice(0, 300));
    await shot('biz-closed');
    await p.fill('#dirQ', 'iquota.io'); await tap('#goDir', 'See how agents find iquota.io'); await doors();
    ok("another company's listing is never shown as theirs", !/Rezo\.AI\s/.test(await txt('#flightPane .dstep:nth-child(1) .drow')) && /can be sure is yours|points to iquota/.test(await txt('#flightPane .dstep:nth-child(1)')), await txt('#flightPane .dstep:nth-child(1)'));
    await p.fill('#dirQ', 'A 3BHK interior in Gurgaon'); await p.waitForTimeout(400);
    ok('typing a need again turns the button back to the directory', /directory/.test(await txt('#goDir')), await txt('#goDir'));
    await clean('business checks');
  } catch (e) { q.R.fail.push('crash: ' + String(e).slice(0, 300)); log('CRASH', e); }
  await q.done();
} })();
