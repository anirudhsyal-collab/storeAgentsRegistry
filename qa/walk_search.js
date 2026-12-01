// Search battery as the test login: each query has its written expectation first (a word the top result must carry, and roughly where the box must land)
const { open } = require('./lib.js');
const CASES = [
  // [typed, expectation, top result must match, latitude near, longitude near]
  ['sector 66 gurgaon', 'the Gurgaon sector', /Sector 66.*Gurugram/i, 28.40, 77.05],
  ['sector 29 gurgaon', 'the Gurgaon restaurant hub', /Sector 29.*Gurugram/i, 28.47, 77.06],
  ['cyber hub', 'DLF Cyber Hub while the map is on Gurgaon', /Cyber Hub/i, 28.50, 77.09],
  ['galleria market', 'the Gurgaon market near the map', /Galleria/i, 28.47, 77.08],
  ['connaught place', 'central Delhi', /Connaught Place/i, 28.63, 77.22],
  ['khan market', 'Delhi', /Khan Market/i, 28.60, 77.23],
  ['hauz khas village', 'Delhi', /Hauz Khas/i, 28.55, 77.19],
  ['indiranagar bangalore', 'Bengaluru', /Indiranagar.*Bengaluru/i, 12.97, 77.64],
  ['koramangala', 'Bengaluru, by its own name', /Koramangala/i, 12.93, 77.62],
  ['bandra west mumbai', 'Mumbai', /Bandra/i, 19.06, 72.83],
  ['park street kolkata', 'Kolkata', /Park Street/i, 22.55, 88.35],
  ['banjara hills', 'Hyderabad', /Banjara Hills/i, 17.41, 78.44],
  ['Singapore', 'the country leads, asks for an area', /^Singapore/i, null, null],
  ['orchard road', 'Singapore, after picking the country', /Orchard Road.*Singapore/i, 1.30, 103.83],
  ['tanjong pagar', 'Singapore', /Tanjong Pagar/i, 1.28, 103.84],
  ['South Africa', 'the country leads, asks for an area', /^South Africa/i, null, null],
  ['sandton', 'Johannesburg', /Sandton/i, -26.10, 28.05],
  ['v&a waterfront', 'Cape Town', /Waterfront/i, -33.90, 18.42],
  ['soho london', 'Soho in London, not a shop of that name elsewhere', /^Soho,/i, 51.51, -0.13],
  ['shibuya', 'Tokyo', /Shibuya/i, 35.66, 139.70],
  ['bondi beach sydney', 'Sydney', /Bondi/i, -33.89, 151.27],
  ['dubai marina', 'Dubai', /Marina/i, 25.08, 55.14],
  ['gurgoan sector 54', 'a misspelt Gurgaon still lands in Gurgaon', /Sector 54/i, 28.44, 77.10],
  ['banglore koramangala', 'a misspelt Bangalore still lands in Koramangala', /Koramangala/i, 12.93, 77.62],
  ['times square new york', 'New York', /Times Square/i, 40.76, -73.99],
  ['marina bay sands', 'Singapore', /Marina Bay/i, 1.28, 103.86],
  ['champs elysees paris', 'Paris', /Champs/i, 48.87, 2.31],
  ['juhu', 'Mumbai, by its own name', /Juhu/i, 19.10, 72.83],
  ['zzqqxx', 'nonsense finds nothing and says so', null, null, null],
];
(async () => { const W = +(process.env.W || 1440), q = await open(W), { p, log, ok, txt, has, tap } = q;
  await q.signIn(); await tap('#welcomePane [data-play]', 'Play'); await p.waitForTimeout(800); await tap('#pPlay', 'Pause');
  for (let i = 0; i < 8 && !/^07/.test(await txt('.st[aria-current="true"]')); i++) { await tap('#pNext', 'Next'); await p.waitForTimeout(600); }
  await tap('[data-setup]', 'Create'); for (let i = 0; i < 6; i++) { if (!(await has('#snext'))) break; await tap('#snext', 'n'); } await tap('.nextup .btn', 'where'); await p.waitForTimeout(1500);
  const place = () => p.evaluate(() => { const k = JSON.parse(localStorage.getItem('am.me') || '{}').plan?.place; return k ? { name: k.name, lat: (k.box[0] + k.box[2]) / 2, lon: (k.box[1] + k.box[3]) / 2 } : null; });
  const times = [];
  for (const [typed, expect, must, lat, lon] of CASES) {
    await p.fill('#placeQ', ''); const t0 = Date.now(); await p.type('#placeQ', typed, { delay: 25 });
    await p.waitForFunction(() => { const b = document.querySelector('#sugg'); return b && !b.hidden && (b.querySelector('button') || (b.querySelector('p') && !/^Searching/.test(b.querySelector('p').textContent))); }, null, { timeout: 25000 }).catch(() => {}); const ms = Date.now() - t0; await p.waitForTimeout(500);
    const list = await p.$$eval('#sugg button', (x) => x.map((b) => b.innerText.replace(/\n/g, ' · ').slice(0, 80))), none = await txt('#sugg p');
    times.push(ms);
    if (!must) { ok(`"${typed}": ${expect}`, !list.length && /no place found/i.test(none), list[0] || none); continue; }
    ok(`"${typed}" → ${expect}: top result`, must.test(list[0] || ''), `${list[0] || none} (${ms} ms)`);
    if (!list.length) continue;
    await tap('#sugg button', `first result for ${typed}`); await p.waitForTimeout(2800); const pl = await place(), ph = await p.$eval('#placeQ', (x) => x.placeholder);
    if (lat === null) ok(`"${typed}": a country asks for an area and does not rename the place`, new RegExp(typed, 'i').test(ph), ph);
    else { ok(`"${typed}": the box lands there and carries the same name as the search box`, pl && Math.abs(pl.lat - lat) < .12 && Math.abs(pl.lon - lon) < .15 && pl.name === await p.$eval('#placeQ', (x) => x.value), JSON.stringify(pl));
      ok(`"${typed}": the map note names it`, (await txt('#mapnote')).startsWith(pl?.name || '~'), await txt('#mapnote')); }
    log(`  ${typed} → ${list[0]} | ${list.length} results | ${ms} ms`);
  }
  times.sort((a, b) => a - b); log(`search time: median ${times[Math.floor(times.length / 2)]} ms, slowest ${times[times.length - 1]} ms`);
  if (process.env.AGAIN) { const t0 = Date.now(); await p.fill('#placeQ', ''); await p.type('#placeQ', 'khan market', { delay: 25 }); await p.waitForSelector('#sugg:not([hidden]) button', { timeout: 15000 }).catch(() => {}); log(`a repeated search (kept): ${Date.now() - t0} ms`); }
  await q.done(); })();
