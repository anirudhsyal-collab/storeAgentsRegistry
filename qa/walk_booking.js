// QA walk (free): each booking agent from the registry, end to end from the field, as the test login.
// Every need carries its written expectation before it is asked: the agent it must pick, and what its answer must hold.
const { open } = require('./lib.js');
const NEEDS = [
  { q: 'A room in Valencia for 2, 15 to 17 January 2027', pick: 'pickyourmatch', name: /pickyourmatch/i, says: /2027-01-15[\s\S]*total/i, expect: 'pickyourmatch answers with rooms free on those nights, each with its total and a link to book that exact room' },
  { q: 'Book a table in London', pick: 'surfingdog', name: /Surfing Dog/i, says: /book it at its own booking link/i, expect: 'Surfing Dog answers with London places whose own booking link it names, never a shop for the word table' },
  { q: 'A volcano tour in Kamchatka', pick: 'vedar-kamchatka', name: /Vedar|Kamchatka/i, says: /tour|volcano|seat|Kamchatka/i, english: true, expect: 'Vedar answers with live tours, in English: we ask every agent to answer in the person\'s language' },
  { q: 'Family activities in Oslo', pick: 'opplevagent', name: /Opplev/i, says: /Oslo/, rows: 6, expect: 'Opplevagent answers in data: its experiences show as named rows with place and price, never a bare count' },
  { q: 'Health insurance for a family of 4 in Delhi', pick: 'indiainsurances', name: /IndiaInsurances/i, says: /Health/i, rows: 6, expect: 'IndiaInsurances answers with family health policies by name and insurer, never a bare count' },
  { q: 'find me a flat in london?', pick: 'movehome', name: /MoveHome/i, says: /flat/i, redo: true, expect: 'MoveHome refuses plain words; your agent reads why and its docs, asks again in its format (a read skill only), and London flats come back as rows with rent' },
  { q: 'A dentist in Oslo', pick: 'finn-tannlege', name: /tannlege/i, says: /Oslo/i, rows: 6, expect: 'Finn-tannlege answers with Oslo clinics by name and place, never a bare count' },
];
(async () => { for (const W of (process.env.WIDTHS || '1440,390').split(',').map(Number)) {
  const q = await open(W), { p, log, ok, txt, has, tap, clean, shot } = q;
  const result = async () => { await p.waitForSelector('#flightPane .ticket, #flightPane .cameback', { timeout: 90000 }).catch(() => {});
    await p.waitForFunction(() => !/in the directory…|asking/i.test(document.querySelector('#goDir')?.textContent || ''), null, { timeout: 90000 }).catch(() => {});
    await p.waitForTimeout(1200); if (await has('[data-dir-allnow]')) { await tap('[data-dir-allnow]', 'Show it all now'); await p.waitForTimeout(700); } };
  try {
    await q.signIn(); await tap('#welcomePane [data-play]', 'Play'); await p.waitForTimeout(800); await tap('#pPlay', 'Pause');
    for (let i = 0; i < 8 && !/^07/.test(await txt('.st[aria-current="true"]')); i++) { await tap('#pNext', 'Next'); await p.waitForTimeout(600); }
    await tap('[data-setup]', 'Create your agent'); await p.waitForTimeout(600);
    for (let i = 0; i < 6; i++) { if (!(await has('#snext'))) break; await tap('#snext', 'next setup step'); } await tap('.nextup .btn', 'Where and what'); await p.waitForTimeout(1500);

    for (const n of NEEDS.filter((x) => !process.env.ONLY || x.pick === process.env.ONLY)) {
      log(`EXPECT "${n.q}": ${n.expect}`);
      await p.fill('#dirQ', n.q); await tap('#goDir', `send: ${n.q}`); await result();
      const picked = await p.$eval('#flightPane .dmatches .drow.pick', (x) => x.dataset.dirAgent).catch(() => '');
      const band = await txt('#flightPane .ticket .band'), reply = await p.$$eval('#flightPane .dreply', (x) => x.length ? x[x.length - 1].innerText : '');   // the last answer: after a retry, the one that counts
      ok(`"${n.q}" picks ${n.pick}`, picked === n.pick && n.name.test(await txt('#flightPane .ticket')), `${picked} | ${(await txt('#flightPane .dflow')).slice(0, 200)}`);
      ok(`${n.pick} answered, in its own words`, /answered/.test(band) && n.says.test(reply) && reply.length > 40, `${band} | ${reply.slice(0, 200)}`);
      const cyr = (x) => { const l = x.slice(0, 400).match(/\p{L}/gu) || []; return l.filter((c) => /\p{Script=Cyrillic}/u.test(c)).length / Math.max(1, l.length); };
      const lead = reply.split(/[:•\n]/)[0];   // its own opening words; tour names it quotes may stay Russian
      if (n.english) ok(`${n.pick} answers in English, as asked (its own names may stay Russian)`, lead.length > 8 && cyr(lead) < 0.1, `${Math.round(cyr(reply) * 100)}% Cyrillic overall | lead: ${lead.slice(0, 120)}`);
      if (n.redo) { const conv = await txt('#flightPane .htalk');
        ok(`${n.pick}: both tries are shown: the failed plain question, why, and the retry in its own format that only reads`, /Works out why it failed/.test(conv) && /Asks again, in a structured data part/.test(conv) && /reads only/.test(conv) && /search_properties/.test(conv) && !/create_enquiry/.test(conv.replace(/Available skills[^.]*\./g, '')), conv.slice(0, 400));
        ok(`${n.pick}: its listings show as rows with their monthly rent`, (await p.$$eval('#flightPane .dreply .found > .drow', (x) => x.length)) >= 3 && /GBP a month/.test(await txt('#flightPane .dreply .found')), (await txt('#flightPane .dreply .found')).slice(0, 200)); }
      if (n.rows) ok(`${n.pick}'s rows say "book at" only where the agent sent a booking link`, n.pick === 'opplevagent' ? /book at koknorge\.no/.test(await txt('#flightPane .dreply .found')) : !/book at/.test(await txt('#flightPane .dreply .found')), await txt('#flightPane .dreply .found'));
      if (n.rows) ok(`${n.pick}'s finds show as ${n.rows} named rows, the rest behind See all`, (await p.$$eval('#flightPane .dreply .found > .drow', (x) => x.length)) === n.rows && /See all \d+/i.test(await txt('#flightPane .dreply .found')), await txt('#flightPane .dreply'));
      log(`ANSWER ${n.pick} (${reply.length} chars): ${reply.replace(/\s+/g, ' ').slice(0, 400)}`);
      await clean(`${n.pick} answer`); await shot(`book-${n.pick}`);
      await p.$eval('#flightPane .dreply', (x) => x.scrollIntoView({ block: 'start' })).catch(() => {}); await p.waitForTimeout(400); await shot(`book-${n.pick}-reply`);
      const nextQ = await p.$eval('#flightPane .nextup .btn.primary', (x) => x.textContent).catch(() => '');
      if (n.english) ok(`${n.pick}: the next question it offers is in English`, /^Ask it/.test(nextQ) && cyr(nextQ) === 0, nextQ);
      if (/^Ask it/.test(nextQ)) {
        await tap('#flightPane .nextup .btn.primary', nextQ); await result();
        const r2 = await txt('#flightPane .dreply');
        ok(`the follow-up goes to ${n.pick} and it answers`, /Goes to/.test(await txt('#flightPane .dflow')) && /answered/.test(await txt('#flightPane .ticket .band')) && r2.length > 40, `${nextQ} | ${r2.slice(0, 200)}`);
        log(`FOLLOW-UP ${n.pick} "${nextQ}": ${r2.replace(/\s+/g, ' ').slice(0, 400)}`);
        await shot(`book-${n.pick}-2`);
      } else ok(`${n.pick} offers a next step under its answer`, !!nextQ, await txt('#flightPane .nextup'));
    }
  } catch (e) { log(`CRASH ${e.message}`); }
  await q.done();
} })();
