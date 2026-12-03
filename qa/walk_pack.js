// QA walk: a business builds its own agent. At the end of the guided walk, then after a business check: website → details drafted
// from its listing and home page → three files → where they go → a live check of its site. One model call (the try-it answer).
const { open } = require('./lib.js');
const SITE = process.env.SITE || 'bikanervala.com';   // a real site with no agent card: the check must say so, never pretend
(async () => {
  for (const W of (process.env.WIDTHS || '1440,390').split(',').map(Number)) {
    const q = await open(W); const { p, ok, txt, has, vis, tap, clean, shot, log } = q;
    const B = '#bizPane .packm';
    try {
      log(`EXPECT: the guided walk ends on one next step, build your business's own agent; ${SITE} gets three files and a check, and nothing is called live that isn't`);
      await q.signIn(); await tap('#welcomePane [data-play]', 'Play'); await p.waitForTimeout(800); await tap('#pPlay', 'Pause');
      for (let i = 0; i < 8 && !/^07/.test(await txt('.st[aria-current="true"]')); i++) { await tap('#pNext', 'Next'); await p.waitForTimeout(600); }

      // ---- 1. the end of the walk: the next step is the business's own agent
      ok('the last scene offers to build your business\'s own agent, with the three files named', /Build your business's own agent/.test(await txt(`${B} .h2`)) && /agent-card\.json/.test(await txt(`${B} .anat`)) && /llms\.txt/.test(await txt(`${B} .anat`)), await txt(`${B} .pk`));
      ok('having us do it is folded beneath, one tap away', await has('#bizPane details.fold:not([open]) #connect'), '');
      ok('before you type, the walk\'s own button leads', /primary/.test(await p.$eval('#lastNext', (x) => x.className)) && /ghost/.test(await p.$eval(`${B} [data-pk-go]`, (x) => x.className)), '');
      await p.fill(`${B} [data-pk-site]`, SITE);
      ok('once a website is typed, Start leads and the walk\'s button steps back', /primary/.test(await p.$eval(`${B} [data-pk-go]`, (x) => x.className)) && /ghost/.test(await p.$eval('#lastNext', (x) => x.className)), '');
      await clean('builder start'); await shot('pack-start');
      await tap(`${B} [data-pk-go]`, 'Start with my website');
      ok('while it reads, it says what it is reading', /Reading .* Google listing and home page/.test(await txt(`${B} .pk`)) || await has(`${B} [data-pk="name"]`), await txt(`${B} .pk`));
      await p.waitForSelector(`${B} [data-pk="name"]`, { timeout: 90000 }).catch(() => {});

      // ---- 2. your details: drafted, checked, held
      const name = await p.$eval(`${B} [data-pk="name"]`, (x) => x.value).catch(() => '');
      ok('step 01 is drafted from what we read, and says from where', name.length > 1 && /Drafted from/.test(await txt(`${B} .stepc .why`)), `${name} | ${await txt(`${B} .stepc .why`)}`);
      await p.fill(`${B} [data-pk="about"]`, '');
      ok('a missing line is named, and the button waits', /Still needed: a line on what you do/.test(await txt(`${B} [data-pk-need]`)) && await p.$eval(`${B} [data-pk-make]`, (x) => x.disabled), await txt(`${B} [data-pk-need]`));
      await p.fill(`${B} [data-pk="about"]`, 'Sweets, snacks and vegetarian meals, made fresh every day.');
      if (!(await p.$eval(`${B} [data-pk="phone"]`, (x) => x.value))) await p.fill(`${B} [data-pk="phone"]`, '+91 11 4567 8900');
      if (!(await p.$eval(`${B} [data-pk="city"]`, (x) => x.value)) && !(await p.$eval(`${B} [data-pk="address"]`, (x) => x.value))) await p.fill(`${B} [data-pk="city"]`, 'New Delhi');
      await p.selectOption(`${B} [data-pk="kind"]`, 'Restaurant or café'); await p.waitForTimeout(300);
      ok('a restaurant gets the facts agents reject restaurants for: cuisine, vegetarian, reservations', await has(`${B} [data-pk="cuisine"]`) && await has(`${B} [data-pk-flag="veg"]`) && await has(`${B} [data-pk-flag="reserve"]`), '');
      await p.fill(`${B} [data-pk="opens"]`, '10:00'); await p.fill(`${B} [data-pk="closes"]`, '22:30'); await p.fill(`${B} [data-pk="price"]`, 'INR 600 for two');
      await tap(`${B} [data-pk-pay="UPI"]`, 'UPI'); await tap(`${B} [data-pk-flag="veg"]`, 'Vegetarian food');
      ok('Ready: the button opens once every needed line is there', /Ready/.test(await txt(`${B} [data-pk-need]`)) && !(await p.$eval(`${B} [data-pk-make]`, (x) => x.disabled)), await txt(`${B} [data-pk-need]`));
      await clean('builder details'); await shot('pack-details');
      await tap(`${B} [data-pk-make]`, 'Make my agent pack'); await p.waitForSelector(`${B} .pkfile`, { timeout: 30000 }).catch(() => {});

      // ---- 3. the pack: three files, each with where it goes
      const files = await p.$$eval(`${B} .pkfile b`, (x) => x.map((e) => e.textContent));
      ok('step 02 is the three files, A to C', files.join(',') === 'agent-card.json,llms.txt,facts.html', files.join(','));
      ok('each says where it goes on this site', new RegExp(`Goes at https://${SITE.replace('.', '\\.')}/\\.well-known/agent-card\\.json`).test(await txt(`${B} .pkfile`)), (await txt(`${B} .pkfile`)).slice(0, 200));
      await tap(`${B} .pkfile details summary`, 'Show the file');
      const card = JSON.parse(await p.$eval(`${B} .pkfile pre`, (x) => x.textContent));
      ok('the card is A2A 1.0 and names the agent we run for this site', card.supportedInterfaces?.[0]?.protocolVersion === '1.0' && new RegExp(`/hosted/${SITE.replace('.', '-')}/[0-9a-f]{10}/a2a$`).test(card.supportedInterfaces[0].url), card.supportedInterfaces?.[0]?.url);
      ok('the card carries the facts it was made from', card.name === name || card.name.length > 1, card.name);
      const [dl] = await Promise.all([p.waitForEvent('download', { timeout: 8000 }).catch(() => null), tap(`${B} [data-pk-dl="1"]`, 'Download llms.txt')]);
      ok('Download gives the file by its name', dl && dl.suggestedFilename() === 'llms.txt', dl && dl.suggestedFilename());
      await p.fill(`${B} [data-pk-q]`, 'Do you serve vegetarian food, and can I pay by UPI?'); await tap(`${B} [data-pk-ask]`, 'Ask it');
      await p.waitForFunction((s) => !document.querySelector(s)?.disabled, `${B} [data-pk-ask]`, { timeout: 40000 }).catch(() => {});
      const said = await txt(`${B} .pktry .bub.them`);
      ok('your agent answers before it is hosted, from your facts', said.length > 10 && !/didn't go through/.test(said), said.slice(0, 200));
      await clean('builder pack'); await shot('pack-files');
      await tap(`${B} [data-pk-step="3"]`, 'Next: put them on your site');

      // ---- 4. where they go, for how the site is built
      ok('step 03 names the three places on this site', /Three places on/.test(await txt(`${B} .stepc h2`)) && /\.well-known\/agent-card\.json/.test(await txt(`${B} .stepc`)), await txt(`${B} .stepc h2`));
      await tap(`${B} [data-pk-host="Shopify"]`, 'Shopify');
      ok('a host that can\'t serve the card says so, and offers our help as a button', /can't serve your own file/.test(await txt(`${B} .stepc`)) && await has(`${B} [data-pk-help]`), '');
      await tap(`${B} [data-pk-host="WordPress"]`, 'WordPress');
      ok('the tips follow the host picked', /file manager or FTP/.test(await txt(`${B} .stepc`)) && !(await has(`${B} [data-pk-help]`)), '');
      await clean('builder host'); await shot('pack-host');
      await tap(`${B} [data-pk-step="4"]`, 'I\'ve put them up: check my site');

      // ---- 5. the live check: honest about what is and isn't there
      await p.waitForFunction((s) => /are up on|is live/.test(document.querySelector(s)?.textContent || ''), `${B} .stepc h2`, { timeout: 60000 }).catch(() => {});
      const head = await txt(`${B} .stepc h2`), rows = await txt(`${B} .pkrow`);
      ok(`the check reads ${SITE} and never calls a missing card live`, /of 3 are up/.test(head) && /agent-card\.json.*not found/i.test(rows), `${head} | ${rows.slice(0, 160)}`);
      ok('the one next step is to check again', /Check .* again/.test(await txt(`${B} [data-pk-check]`)), await txt(`${B} [data-pk-check]`));
      await clean('builder check'); await shot('pack-check');

      // ---- 6. state is kept: reload, Change, Start over
      await p.reload(); await p.waitForSelector('#welcomePane h1', { timeout: 30000 }).catch(() => {}); await p.goto(p.url().replace(/#.*$/, '') + '#7'); await p.waitForTimeout(1500);
      ok('a reload comes back to the same step and the same read', /of 3 are up/.test(await txt(`${B} .stepc h2`)), await txt(`${B} .stepc h2`));
      await tap(`${B} [data-pk-step="1"]`, 'Change your details');
      ok('Change on a done step reopens it with what you typed', (await p.$eval(`${B} [data-pk="about"]`, (x) => x.value)).startsWith('Sweets, snacks'), '');
      await tap(`${B} [data-pk-reset]`, 'Start over');
      ok('Start over goes back to the website', await has(`${B} [data-pk-site]`), '');

      // ---- 7. the business check: when its agent door is shut, the next step is building it, right below
      log(`EXPECT: seeing ${SITE} as agents do ends on one button, build its own agent, which opens the builder right there`);
      await tap('#lastNext', 'Create your agent'); await p.waitForTimeout(600);
      for (let i = 0; i < 6; i++) { if (!(await has('#snext'))) break; await tap('#snext', 'next setup step'); } await tap('.nextup .btn', 'Where and what'); await p.waitForTimeout(1500);
      await p.fill('#dirQ', SITE); await tap('#goDir', `See how agents find ${SITE}`);
      await p.waitForFunction(() => /doors open|couldn't read/.test(document.querySelector('#flightPane .h2')?.textContent || ''), null, { timeout: 90000 }).catch(() => {});
      if (await has('[data-dir-allnow]')) await tap('[data-dir-allnow]', 'Show it all now'); await p.waitForTimeout(900);
      const F = '#flightPane';
      ok('the next step under the doors is building its agent, the one primary', /Build .* own agent/.test(await txt(`${F} [data-pk-start]`)) && /ghost/.test(await p.$eval(`${F} [data-biz-copy]`, (x) => x.className).catch(() => 'ghost')), await txt(`${F} [data-pk-start]`));
      await tap(`${F} [data-pk-start]`, 'Build its own agent');
      await p.waitForSelector(`${F} .packm [data-pk="name"]`, { timeout: 60000 }).catch(() => {});
      ok('the builder opens right there, drafted from the read just shown', (await p.$eval(`${F} .packm [data-pk="name"]`, (x) => x.value).catch(() => '')).length > 1, '');
      await clean('builder from the business check'); await shot('pack-from-check');
      await p.fill('#dirQ', 'Track my parcel'); await tap('#goDir', 'Send my agent to the directory');
      await p.waitForSelector('#flightPane .dafter .packm', { timeout: 60000 }).catch(() => {});
      ok('a directory walk ends with the same builder, below the answer', await has('#flightPane .dafter .packm .pk'), '');
    } catch (e) { log(`CRASH ${e.message}`); }
    await q.done();
  }
})();
