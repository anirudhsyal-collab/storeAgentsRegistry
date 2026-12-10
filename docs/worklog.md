
## 2026-11-28 — Agent Market demo, tasks 4–8
1. Built scoring.py and scan.py: real businesses become scored A2A agents, streamed live.
2. Moved business agents to Claude Haiku; code holds floor, stock and the seller's own last quote.
3. Added signed AP2-style mandates (HMAC demo key); the official a2a-sdk completes a payment turn.
4. Built buyer.py: intent parsing, discovery with reasons, parallel A2A haggling, a code guard on money.
5. Added /api routes; runs live in the background so reloads re-attach; one run at a time (409).
6. Removed Gemini from code, requirements and .env.example.
7. Rewrote the page: seven-step stepper, live map, threads, decision card, mandate chain, replay.
8. Walked every control with a fake model at 1440, 1280 and 390: 0 errors; 43 tests pass.

## 2026-11-28 — Real scans and runs, three products
1. Scanned DLF Phase 2 three times on real data: 30 shops each, 43–49 s, 0 failed.
2. iPhone 16 128GB: Croma confirmed every term at ₹67,104 under the ₹67,500 limit; agent paid alone.
3. Pixel 9 Pro 256GB: best full-terms offer ₹1,06,699, ₹699 over limit; asked Anirudh; counter refused; approved.
4. Galaxy S24 128GB: two ₹71,999 offers each missing a must-have; asked Anirudh; approved Grest.
5. Fixed four logic gaps the real runs exposed (product fit, seller terms, offer always reaches the person, seller reply room).
6. Model spend from call records: scans $0.27, runs $0.13. Places and DataForSEO not metered in code (≈ $0.49 by list price).
7. Walk (control → what it did), real data, 1440: Re-scan → 30 pins drop and fill; Send my agent → discovery checks then shortlist;
   Show the A2A message → JSON shown; Counter → number sent, seller answers; Approve → three mandates signed, receipt.
8. Replay of the last real run at 1440 and 390: every step opens, labelled "Replay", 0 errors, 0 px sideways.

## 2026-11-28 — Final review fixes
1. Fresh reviewer read the whole build: 1 critical, 9 important, 4 minor findings.
2. Wrote 14 failing tests, one per finding, then fixed each; 64 tests pass.
3. A run cut off by a restart now closes as an error instead of blocking every run.
4. Must-haves and deal-breakers are now checked in code against each shop's own terms.
5. A payment mandate works once, only for its shop; sellers remember their own quotes.
6. A scan and a run can no longer overlap; a closed scan stops its paid work.
7. An unanswered counter or unconfirmed payment returns the decision to you, with a button back.
8. Walked scan, accept, escalation and failed payment on the fake model at 1440 and 390: 0 errors.

## 2026-11-28 — Ready for launch (Neon, sign-in, caps, repo)
1. Ported the store to Neon Postgres; one SQL contract runs on SQLite and Neon, tested on both.
2. Runs, the scan lock and spend now live in Neon, so any Vercel instance can follow a run.
3. A run's request stays open until the journey ends, since Vercel work lives only inside a request.
4. Added a passcode sign-in with your name in the rail; seller endpoints need our agent key.
5. Caps: $5 per scan or run, $10 per day across everything, India time.
6. Copied the real market (30 shops), 3 scans and 4 runs into Neon.
7. Walked sign-in, scan, accept and escalation at 1440 and 390 on the fake model: 0 errors.
8. One real Galaxy run on Neon through the gate: escalated on missing warranty, approved, $0.039.
9. Pushed to github.com/anirudhsyal-collab/storeAgentsRegistry main as anirudhSyal; Vercel builds only [deploy] commits.

## 2026-11-28 — Security review fixes (pushed commit fb1dfcd)
1. Daily $10 cap now also covers wording your agent from a sentence and every seller reply.
2. Removed cross-site access (CORS); the page and API share one address.
3. Wrong passcodes are limited to 8 per address per 15 minutes and 60 per hour overall.
4. Hosted with a passcode but no session secret, the app refuses to serve.
5. Passcode lengthened to four words and three digits (about 34 bits).
6. Deleted outside-agent registration, which nothing used; it carried the SSRF and size findings.
7. Shop-website reads stop at 2 MB and are refused if the connected address is private.
8. Tests no longer read the real .env; 78 pass, each fix seen failing first.
9. Second review: a flood of wrong tries now only slows answers (2 s), never blocks the right passcode; per-address block stays.
10. A seller turn that fails after spending is still counted toward the day's cap; 80 tests pass.
11. Third review: a flood allows one passcode check per 2 s across all instances; guesses blocked per /24 or /64; hosted passcode must be 16+ characters; 83 tests pass.
12. Fourth review: the right passcode is never blocked by a flood (alert instead); wrong guesses blocked per /24 or /48; passcode now five words + digits (~40 bits); 84 tests pass.
13. Fifth review, settled at the root: a 128-bit invite secret (hosted refuses shorter); the right secret always works; wrong guesses blocked per /24 or /64; floods alert; invite link fills the secret so a person types only a name; 86 tests pass.
14. Sixth review: a hosted secret must look machine-made (22+ URL-safe characters, both cases, 14+ distinct); block-before-check not restored, since round 4 showed it locks out the real user; 87 tests pass.

## 2026-11-28 — The page rebuilt as a play in four acts
1. 01 You: the agent's passport, filled by one sentence; fields stamp in, all editable.
2. 02 The street: map pins show each shop's agent-ready score; a ranking sits beside the map.
3. 03 The deal: radar sweep over the map, then a trading floor of live price tickers, then a deal ticket with the signatures.
4. 04 What it means: measured figures, a labelled estimate for a person, why each shop lost.
5. Replay plays the real run's own events at real pace, $0; events now carry a timestamp; replay carries the run's passport.
6. Walked at 1440 and 390: 0 errors, 0 sideways scroll; 89 tests pass.
7. Shop names into map tooltips are now escaped (they come from outside listings).
8. Finale tells a no-deal run straight: 'checked the street', nothing paid, why every shop lost. Real iPhone run-63e30149: 16 s, no seller qualified, $0.0257.

## 2026-11-28 — Live runs: real data where it exists, a fresh simulated shelf where it doesn't
1. Stock, lowest price and terms are now drawn fresh for every run (seeded by the run, so its replay matches); agent-ready shops (70+) always give GST invoice and warranty.
2. A shop whose website shows only categories ("Mobiles, Tablets") is now asked, not dropped; only another brand's models drop it.
3. Free check on the iPhone passport: 13 of 30 shops now pass (was 7); the shortlist leads with both Reliance Digital stores (92, 81).
4. The drawer says stock, lowest price and terms are simulated fresh every run; 92 tests pass.

## 2026-11-28 — Live proofs: each run priced for its own product, from a fresh page
1. Live iPhone proof run-c0a911ab ($0.037) bought at ₹71,999, but that was the Galaxy's scanned price.
2. Root: shop prices were read at scan time for the scanned product only.
3. A run for another product now reads its price once (cached per day) and pins it for every seller.
4. Live proof run-933aa33e ($0.104) bought, but the price page was 647 days old (₹89,900).
5. The lookup now gives today's date, demands a page within 60 days, retries once, and marks a stale price.
6. Only fresh prices are cached; 98 tests pass.

## 2026-11-28 — Shop agents know which product their stock is for
1. Read run-53e4ae10: both Reliance agents refused to quote, because their brief listed only "Mobiles, Tablets".
2. Every run now pins its product server-side; each seller's brief names it as what its stock and price are for.
3. The product comes from our run record, never the buyer's message; 99 tests pass.

## 2026-11-28 — Your own stock and prices from a sheet (Excel or CSV)
1. Street act: download a sheet (Excel or CSV) already listing every shop; fill only the shops and cells you know.
2. Upload shows a preview first ("I read 2 shops…"), names each unusable row with its reason, then "Use it for N shops".
3. Saved figures win over simulated ones for that shop: price, lowest price, stock, each term; blanks stay simulated.
4. Rows key on the Google place id, so they survive a re-scan; a row for another product does not apply.
5. Undo restores the previous sheet; the drawer marks each figure "your sheet" or "simulated".
6. Live proof run-841a97bc ($0.04): Unicorn's agent quoted ₹67,000 with 2 units, as in the sheet, and won.
7. Test figures cleared afterwards; 106 tests pass; walked at 1440 and 390, no errors or sideways scroll.

## 2026-11-28 — Sheet hardening (security review)
1. Shop names and addresses from Google are written as text, never formulas, in Excel and CSV.
2. An Excel upload is refused if it unpacks past 20 MB; any sheet past 2,000 rows is refused.
3. Three new tests failed first, then passed; 109 tests pass.

## 2026-11-28 — First production deploy on Vercel
1. Created and linked Vercel project agent-market (Pro team), region sin1; repo already connected.
2. Copied 12 settings from .env to production by name; values never printed.
3. Pushed 665baaf "[deploy]" under anirudhSyal; build Ready in 27 s.
4. Live at https://agent-market-phi.vercel.app: health ok, 30 shops from Neon, API refuses unsigned calls.
5. Signed-in replay walk at 1440 and 390: finale, 5 conversations, 0 errors.
6. Live run run-820aa409 on production ($0.057): 4 offers, bought from Unicorn at ₹66,500 in 26 s.

## 2026-11-28 — Sheet walked on production
1. On agent-market-phi.vercel.app at 1440 and 390: download, preview, bad row named, apply, saved state; 0 errors.
2. A sheet shop's drawer shows ₹68,500, stock 4, lowest ₹66,900, GST yes, each marked "your sheet".
3. Undo twice stepped back to the earlier sheet, then to empty; test figures cleared.

## 2026-11-28 — Watch together: everyone joins the one live run
1. Each run records who started it; the busy answer and the last-run answer carry that name.
2. Others on the page see "Watch the live run · <name> sent their agent just now" within 10 s.
3. Pressing Send mid-run joins the run instead of failing.
4. Three-browser walk: B offered Watch after 7 s, a third joined, both reached the finale; 0 errors; 110 tests pass.

## 2026-11-28 — Redesign prototype at /proto (real scan, real agents)
1. Made sources country-agnostic: country, open now, price range, stated attributes from Google; search volume per market.
2. Scanned 30 real Tanjong Pagar restaurants into static/proto/scan.json, $0.0135, kept out of the live market.
3. scripts/proto_talk.py: discovery in code (30 read, 23 dropped with reasons, 7 passed), terms drawn per restaurant.
4. Ran 6 real buyer/seller conversations, seller tone from its reviews; Annalakshmi booked at SGD 30; $0.063.
5. Built static/proto/index.html: welcome CTA, passport, map, scan, discovery, conversation web, deal, business lens.
6. Walked all 8 scenes at 1440 and 390: 0 errors, no sideways scroll after fixing the header width.

## 2026-11-28 — /proto deployed for review
1. Pushed abb34eb with [deploy] so the prototype can be reviewed on Vercel.
2. Walked all 8 scenes on agent-market-phi.vercel.app/proto at 1440 and 390: 0 errors.

## 2026-11-28 — Prototype v2 from Anirudh's review
1. Setup is now five guided steps: persona templates, loves by domain, shopping style, objective, wallet and limit.
2. The model distils the passport into one mandate; edits redraft it live and say the replay used the saved one.
3. Every restaurant agent has a personality the model wrote from its reviews; price stance and pace are simulated, labelled.
4. Shop agents now see the conversation so far; before, they answered each message cold and repeated themselves.
5. Map tiles moved to Esri (Carto needed a key); the map flies in and takes a dragged box.
6. Scan is a radar sweep from home; each business is born in a live feed with its persona.
7. Discovery is five ordered checks; each drop names its reason; ranking says why #1 beats #2.
8. Conversation is a web of agents with travelling messages, a followed thread and a live terms table.
9. Approve and Keep work, with Undo; the ticket and wallet follow the choice. Business copy names exact counts.
10. Re-ran the conversations: $0.098. Walked every control at 1440 and 390: 0 errors.

## 2026-11-29 — Prototype v2.1: demo-ready for a viewer who isn't Anirudh
1. Welcome speaks to the viewer: "Watch Anirudh's agent book dinner", plus "Set up your own agent".
2. Added "Play the run": the 7 scenes play themselves in about 93 s, with Back, Pause and Next.
3. Agent web labels are now page text in a fixed ring, so names and personalities stay readable.
4. The conversation thread follows whoever is speaking, with "3 of 6 finished"; a tap pins one restaurant.
5. Re-distilled the mandate to name Anirudh, with no pronoun: $0.003.
6. Phone: player buttons no longer wrap, the scan box sits centred, and the step bar fades at its edges.
7. Walked hands-free and every control at 1440 and 390: 0 errors.

## 2026-11-29 — Agent Market goes live: the personal-agent journey runs anywhere
1. Added journey.py: scan any box, a personality per business, discovery, six talks, decision, as one stream.
2. Added /api/journey/stream and /api/journey/last, with a one-run lock, the daily spend cap, and the result kept.
3. /proto now takes a live run: search a place, pick day, time and budget, then "Send my agent here".
4. The scan streams live: pins, review and website reads, personalities, then agents talking.
5. The result opens at /proto?live=1 and every scene draws from it, in the local currency.
6. SI coins are pegged to about 1 USD; the vegetarian check runs only when the passport asks for it.
7. Fixed: persona tiles say what they changed (with Undo); the phone scan feed is shorter; zero-drop checks fold.
8. Added "Draft a note" for each business in its drawer (copy only; nothing is sent).
9. Every model call now times out at 75 s with one retry; one hung call stalled a live run.
10. Prices use the middle of Google's range, since "INR 1–200" read as INR 12 for two.
11. scripts/proto_replay.py replaces proto_scan.py and proto_talk.py, on the same pipeline.
12. Fixed test_list_price_lookup: it compared local date with UTC and failed after midnight IST.
13. Tests 117 pass. Live runs: Indiranagar $0.097 in 82 s, then $0.103.
14. Security review: the server keeps only known passport values, because a stored run is shown to every viewer.
15. Day and time are also checked and escaped on the page; a planted-script test passes.
16. Each live run is capped at $1, and starts only if $1 of the day's cap remains.
17. Production live run in Shoreditch, London: GBP, booked in 108 s, 0 errors. Tests: 118 pass.
18. Security review: a stopped live run now logs the error on the server and shows a plain reason, never raw exception text.

## 2026-11-30 — Shareable /proto link
1. A signed-out /proto link now shows the sign-in screen, then opens /proto; before, it showed "Sign in first."
2. Walked a fresh browser through /proto?invite=… at 1440 and 390: lands on the prototype, passcode hidden, 0 errors.
3. The last scene shows only Back in the player; Next and Play pointed nowhere.
4. The root link now opens the new experience; the first screen moved to /classic. Sign-in returns to the page the link opened.

## 2026-11-30 — Welcome, guided run, conversation tabs, replay
1. Welcome reads "Before you set up your own agent, watch Anirudh's agent book dinner".
2. The agent card labels its brief, personality, tone and rules.
3. The left panel lists the 7 guided steps, each with a state pill: Starts here, Up next, To come, Seen.
4. "Set up your own agent" opens after the guided run; done is stored on the login name, so later sign-ins skip it.
5. Added /api/walked and a walked flag on /api/me; test signs in twice with the same name.
6. Scene 2 labels the box "Your agent scans this box next", so an empty map no longer reads as not loaded.
7. The conversation scene shows all 6 restaurants as tabs with their state; one tap opens each thread.
8. "Play the run" resets watched scenes, so a replay animates instead of showing finished scenes.
9. Tests 120 pass; viewer walk at 1440 and 390, 0 errors.
10. Map restyled: navy-tinted base, crisp labels, outside the box in shadow, edge vignette; tiles scale past zoom 16.
11. Added Sign out to the header at every size; it ends the session and returns to the sign-in screen.

## 2026-11-30 — Sign in with Google for Singleinterface
1. Added google_auth.py: Google OAuth code flow, hd=singleinterface.com, token swapped server-side.
2. Code admits only a verified @singleinterface.com address with hd set; other accounts get a named refusal.
3. Added /auth/google, /auth/google/callback (state cookie checked) and /api/auth-options.
4. Sign-in screen: "Sign in with Google" as the main button; passcode kept below for guests.
5. Sign-in story updated to the personal-agent product.
6. Off until GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET are set in Vercel. Tests 130 pass.
7. Google keys set in Vercel Production from .env (unprinted); redeployed to switch sign-in on.

## 2026-11-30 — Guided run never stalls; scan explains itself; live talks; losses lead the deal
1. During the guided run, Change and every setup control show a hint; nothing pauses except Pause.
2. Before a viewer finishes the run, editing and live runs show "set up your own once the guided run is done".
3. "Play the run" restarts the setup steps too, so a replay streams every scene.
4. Wallet and limit values are bold.
5. The scan scene leads with "Scanning for business agents · and checking their configuration", four steps with state pills.
6. The conversation panel shows a live strip (talking now, messages so far) and pulsing Talking pills.
7. The deal page leads with "5 restaurants lost this booking": each loss, its agent's words, and what would have won it.
8. Phones: from scene 2 the agent card is one tappable line (500 px to 92 px). Tests 130 pass; walks 0 errors.
9. Conversation states: Talking green and pulsing, Waiting amber, Booked green with a tick, Lost red; web labels match the tabs.

## 2026-11-30 — After the run: set up your own agent; phone conversation
1. Last scene's main button is now "Set up your own agent", because viewers had no path from the run to their own.
2. It opens setup from step 1 in the viewer's name, editable; then Where & what and "Send my agent here" run a fresh live scan.
3. Phones: the conversation thread comes first, the web after it; the thread grows to fit.
4. The offers table turns into cards whenever its column is narrow; it fits at 1440, 1280 and 390.
5. Tests 130 pass; local walks 0 errors at 1440 and 390.
6. Button reads "Configure your own agent" (personal shopping) on the first page and the last scene; first visit: "First complete the full prototype walk". Business agents keep building themselves.

## 2026-11-30 — Fixes from the independent UX review (web and phone)
1. Live results are kept per login, because the latest run was shared and one viewer could open another's.
2. The viewer's cuisines now drop places that don't show them; deal-breakers are the viewer's own (set in Money and reach).
3. The "switch the booking?" question shows only on the viewer's own live run, for a higher-rated place that fits how they shop.
4. "What should it buy?": Dinner out today; Groceries, Gadgets, Movie tickets, Travel shown as being built.
5. Phone: welcome hero and Play come first; the player shows 2/7; chips wrap.
6. The live tag no longer squeezes the step tabs; names keep their case; setup steps play at reading pace; a new viewer's agent starts with no tastes.
7. Saved run's rule now reads "Vegetarian, Indian first", matching what its agent did. Tests 133 pass.
8. When nothing fits, the deal reads "Nothing booked: every place broke a rule" and What it means counts all as lost (live run proved it: Japanese only, none fit).
9. Minors: agent card shows wallet after booking and the limit in local money; revisiting the conversation shows every thread complete; a fresh live result plays on.
10. Simulated terms friendlier: about half of restaurants now pass table, payment and deposit (was about a third), so a live run usually books; two live runs before this booked nothing. Cuisine names capitalised.

## 2026-11-30 — Second review fixes, and a standing live-run walker
1. Cuisine drops a place only when its own Google type names a different cuisine; places that name none stay, ranked lower, because the review's Italian run in Koramangala dropped all 30.
2. What it means labels cuisine drops "another cuisine"; an empty shortlist says "No restaurant fit, so no conversations".
3. A first-time viewer's card stays Anirudh's until they change something; the brief keeps every food; rules don't repeat.
4. The walk unlocks setup only when every scene was seen, not by jumping to 07.
5. scripts/walk_live.js: signs in as the test login "QA Walker", configures, runs one live run, checks every scene and run privacy.
6. When no place of the picked cuisine fits, the run says so and widens to the best other fits, because the walker run asked salad shops for Italian and booked nothing.
7. A name that names another cuisine (e.g. "Backyard Burgers") is dropped too; common words like bar or cafe are ignored in names. Walker: 390 Italian Koramangala booked (widened, said so); 1440 Indian Indiranagar booked.
8. Phone: wrapped chips read left-aligned; the focused offer card highlights as one card, not cell by cell.
9. Third review: when widening, places dropped for cuisine come back in; rules read "Prefers Italian", never "Italian only"; Play hidden while setting up your own agent.

## 2026-11-30 — Back to a strict agent: show businesses their missing value
1. Anirudh: the point is what a business loses when its public data isn't structured, not a more forgiving agent.
2. The agent confirms a cuisine only from the listing's type, its name or its reviews; if none states it, the place is dropped.
3. That drop counts as "Lost on a missing fact · cuisine not stated"; a place naming another cuisine is a fair loss on fit.
4. Widening and "Prefers" rules removed. A run where no one qualifies says all lost before a conversation, and why.
5. Walker, Italian in Koramangala: no place confirmed Italian in public data, so no talks; 5 of 30 lost only on an unstated cuisine, 25 named another cuisine.

## 2026-11-30 — Agent Protocol Optimization: the core theme
1. Anirudh: "A narrative on Agent Protocol Optimization .. why your business will not work with agents" is the core theme; "What it lacks! and fix it..connect with us!"
2. Sign-in, welcome and page title carry the theme; step 07 is "Why agents reject you": "Why my agent rejected 29 of 30".
3. Missing facts lead as "What it lacks: a fact agents check".
4. New "Fix it · connect with us": pick your business, see what it lacks, leave a name and email or phone; kept as connect:* in the store.
5. /leads lists every business that asked to connect: business, what it lacks, who to reach, when. Singleinterface Google sign-ins only; passcode guests get 403.
6. The session cookie now carries the verified Google email, so the team check is the address, never a typed name.
7. Root fix: gated pages are sent no-store, because Chrome was reusing the cached sign-in page after signing in.
8. Deleted our 4 QA Walker test entries from production; the list starts at 0.
9. Security review: team access now needs SESSION_SECRET, since without it a guest could forge the email claim from the passcode.

## 2026-11-30 — Phone navigation (iPhone 17, 402 px)
1. Each step opened mid-page (up to 1,800 px down) because the phone kept the old scroll; now it opens at the top.
2. The step bar was 896 px wide in a 176 px slot; now seven tap circles plus the current step's short name, fixed at the top.
3. Brand reads APO on the phone and takes you to the start; Sign out moved to the welcome screen.
4. Loss cards fold to three with "See all 5 that lost"; space kept so the player never covers the last line.
5. Root fix: the phone header rule matched the loss cards' own .top row; now scoped to header.top.
6. Where & what on the phone: every control 44 px or more (chips, search, slider thumb, map zoom, drawer close).
7. Day and time sit on their own rows; the slider has a real thumb.
8. Root fix: the map measured itself while hidden and zoomed past its tiles; it now measures first and lands on the box.
9. Root fix: the map measures itself the moment any step shows it, and never zooms past sharp tiles (lands at 15 on phone, 16 on laptop).
10. Scan on the phone: zoom buttons hidden over the live feed; gap under the agent card trimmed.

## 2026-11-30 — Fix it all: folding, the web, the header, loss reasons
1. Phone: long reasoning and each loss quote show 4 and 3 lines, then "Show more" / "Show less".
2. Conversation web: labels scale with the web, so none overlap at 1280 or 1440; the top label has room.
3. Laptop header 901–1480 px: brand reads APO and the prototype tag hides, so all seven steps fit; short step names under 1180 px.
4. Loss reasons gain "rated lower" and "a better match won", and must match the written reason, so a quality loss is never labelled "price".
5. Not done: party size stays at 2, because "for two" runs through every schema, price and prompt.
6. Live run (Indiranagar, Indian): loss reasons match their text (deal-breaker, no table, price). Walker now reads review themes like the agent; all 6 talks confirmed Indian.

## 2026-11-30 — Party size is a real choice
1. Where & what has "How many": Just me, 2, 3, 4, 6, 8; the budget follows the table size (68 coins for two becomes 136 for four).
2. The agent books for the party: "Dinner for four", "table for 4 at 8 pm", prices per party from each listing's range per head.
3. Business agents price the whole party, and every page label says "for four" or "for two" to match.
4. Fields renamed price_for_party / offer_for_party; older saved runs are read in the new words, so they still show "for two".
5. The walker takes PARTY=4 and checks the readback and the passport.
6. Live run, table for four (Koramangala, Indian): ALL PASSED; booked Aahaar Andhra at INR 386 for four, losses read "no table for four".
7. Switch card walked with a live-shaped result: Approve, Undo and Keep each did their job at 1440 and 402; no errors.
8. Safari's engine (WebKit 18) at iPhone size on production: all 7 steps open at the top, bar fixed, map sharp (zoom 15), Show more works, no errors.

## 2026-11-30 — Simple to walk, with stage motion
1. Loss label read from the facts: a broken rule, then a higher price than the winner, then a lower rating; the model's word only if none.
2. Each step says one line ("Each one drops at the first check it fails"); long reasoning folds to three lines with Show more on every screen.
3. Each chapter has its own light: blue for the scan, amber for discovery, violet for the talks, green for the deal, red for the rejections; it shifts over 1.4 s.
4. Steps arrive: the story lines rise in sequence, the pane lifts in, loss cards and rejection groups cascade, the booking lands with a green glow.
5. Hero numbers count up on first view; a progress line under the header fills step by step. All motion is off under reduced motion.
6. The wallet counts down from its balance (500 → 475), so every frame is a true figure.

## 2026-11-30 — Walk first, for the owner too
1. "Change your agent" shows for the owner but stays disabled with "First complete the full prototype walk" until the walk is done.
2. Persona "Founder & CEO" is now "Founder"; the agent card reads "Persona type: Founder"; old saved runs map over.
3. Before the walk is done, the setup step leads with "Complete the walk first" and Play the run; its choices rest, dimmed, so taps never look broken.
4. A failed Google retry no longer leaves ?signin_error on a signed-in page.

## 2026-11-30 — Standing tester link
1. /test?key=<TEST_KEY> signs in as Tester with no form or Google; each visit forgets the walk and the saved setup.
2. TEST_KEY lives in .env and Vercel production; the link is in data/tester-link.txt (0600, ignored by git).

## 2026-11-30 — Persona taps dead on Your agent
1. Root: the hidden map pane's scan box (Leaflet sets its own pointer-events) sat invisibly over Your agent and swallowed taps on the tiles beneath it.
2. Fix: no element in a hidden pane takes a tap.
3. During the run the agent card shows the passport that run used; your edits show on Your agent and your next run.
4. /test tester link opened past the sign-in gate.

## 2026-11-30 — Activity log, Back, run passport, step bar
1. Activity log under step 07, owner only (LOG_VIEWERS, fails closed): logins by device, agents, personas, shoppings; sign-ins logged from now, walks and live runs from earlier records.
2. Browser Back moves one step back and Forward one step on; it no longer leaves the app.
3. During the run, Your agent shows the run's passport, locked; configuring is after the run, via Change your agent (owner uses the same path).
4. The step bar fits itself at any width: tag and brand shorten first, then step names; no step clipped from 920 to 2200.
5. During the simulated run (playing or paused), Your agent says "Changing personas is not possible during the simulated run" with the choices resting; your own setup after the run is editable.

## 2026-11-30 — Welcome: Create your agent or Review the run
1. Activity log locked to the owner's Google login (LOG_VIEWERS set on Vercel).
2. Before the walk: Play the run, with Create your agent shown locked. After: exactly two actions, Create your agent (primary) and Review the run.
3. One name everywhere: "Create your agent" (the simulated run's step 1, step 7, the lock message).
4. Both journeys walked end to end: Review the run (step 1 "The agent that ran", fixed, through to 7, back home) and Create your agent (five parts, ready, where & what, Send my agent here). The card beside a run's results is that run's agent.

## 2026-11-30 — The test login checks everything
1. The tester link's session carries a signed tester mark; with it the activity log opens, so every owner-only screen is walkable without his sign-in. Typing the name Tester grants nothing.
2. Review the run has its own colour (green tint, play mark) so it is not missed beside Create your agent.
3. Tester sessions carry a mark tied to the current TEST_KEY: replacing the key ends them at once.

## 2026-11-30 — Old screen removed
1. /classic and its script (static/index.html, static/app.js) deleted; both now 404. The experience at / is the only screen.
2. Left in place: the APIs only that screen called (agent, market, run and scan streams, sheet); no page reaches them.

## 2026-11-30 — Next under the ready card, world place search, cleanup
1. "Next: where and what" now sits under "Your agent is ready", not in the side panel.
2. Place search suggests as you type, anywhere in the world (Gurugram, Mumbai, Sydney tested).
3. A country or state flies the map there and asks for an area inside it.
4. Own setup no longer shows Singapore or SGD once another place is picked.
5. Groceries, Gadgets, Movie tickets, Travel carry a "Soon" label.
6. Deleted the old-screen server routes (agent, market, sheet, scan, run), buyer.py, and 13 tests of them; 610 lines out.

## 2026-11-30 — Settings drive the agent, visibly
1. On price changes discovery weights in code: Cheapest 40/10, Fair 20/25, Best quality 5/40 (price/rating).
2. Deciding sets how many it talks to: fast 3, weighs it up 6.
3. Negotiating sets the instruction and rounds: hard 3, polite 2, never 1 at the asking price.
4. Deal-breakers checked in code: a rule-breaker is excluded before the decision and can never win.
5. Pay limit held in code on the all-in price: over it always asks first.
6. Step 6 shows Your settings at work, Why it won, and Decided by on every loss.
7. New places and Reach me on marked Soon; the run card reads the run settings (talk.json pace corrected to Weighs it up: it talked to all 6).
8. 109 tests, 4 new.

## 2026-11-30 — Real agents, side by side
1. realagents.py: checks each business website for /.well-known/agent-card.json, live, no model, SSRF-guarded.
2. Real A2A conversation with FlightLogic, a live public agent: nearest airports to the run area.
3. /api/real-agents (demo or live run), cached 10 min.
4. Step 3 row 02 now reports the live check instead of a fixed sentence; tap opens every check.
5. Step 5 ends with Side by side: our 6 created agents vs the real agent, its real answer.
6. 112 tests, 3 new.
7. Security review: card fetches now connect only to the address that was checked (no DNS rebinding) and stop reading at 128 KB within a time limit. 114 tests.

## 2026-11-30 — Flights, slice 1 (real reads + simulated airlines)

1. New `journey_flights.py`: FlightLogic answers airports at both ends, 28 airline ratings, disruptions, live.
2. Fares and terms are simulated per airline, seeded by route, so an airline keeps its offer.
3. Passport settings act as for dinner: On price weights, Deciding talk count, Negotiating rounds.
4. Deal-breakers (non-refundable, overnight layover) and the pay limit are held in code.
5. Routes `/api/flights/stream` and `/api/flights/last`; same caps and lock as dinner.
6. Step 2: Flights chip, From/To city search, route on the map, budget set from distance until moved.
7. Result: ticket, your yes when over the limit, real and simulated side by side, settings at work, every airline's reason.
8. Tests: 3 new in `tests/test_flights.py`; 117 pass. Walked locally at 1440 and 402 on the free test model.
9. Security review: last flight run keyed by type, email:<verified> or name:<login>; no login keeps and returns nothing. 118 pass.
10. Prod run stopped: route question hit 400 tokens. Raised to 1500 (talks 800, decision 2000, as dinner); a failed route question falls back to the five best-rated, labelled. 119 pass.
11. Proved on production at 1440: Gurgaon to Sydney, real FlightLogic reads, Japan Airlines picked, asked first (over limit), ~20 s.

## 2026-11-30 — Watch two agents talk (iQuota Hotels, live)

1. `realagents.talk_hotel`: reads iQuota's card, then search, confirm the cheapest, try to book without a yes.
2. Test property only: no stay booked, no email sent; the agent refuses to book without the traveller's yes.
3. Route `/api/real-agents/hotel`, free (no model), answer kept 10 minutes.
4. Step 5 panel "How agents actually talk": numbered turns, each with its raw message behind "Show".
5. Walked locally at 1440 and 402: 4 turns, 6 raw toggles, no errors, no sideways scroll. 120 tests pass.
6. Security review: hotel stars coerced to a number, currency escaped; server keeps only numeric prices and 3-letter currencies.
7. Proved on production at 1440 and 402: 4 turns, raw messages open, 1.0 s, no errors.

## 2026-11-30 — FlightLogic conversation panel in Flights

1. `realagents.send` keeps each raw message, tidied; long strings cut with a "more characters" note.
2. `journey_flights.real_reads` adds 4 turns: ask, FlightLogic's answer in plain words, which airport your agent took.
3. Flight result: "How your agent asked a real flight agent", same numbered turns and raw toggles as the hotel panel.
4. Hotel and flight panels share one turn and one speaker piece.
5. Walked locally at 1440 and 402: 5 turns, 8 raw toggles, no errors, no sideways scroll. 121 tests pass.
6. Proved on production at 1440: live Gurgaon to Sydney run, 5 turns, 8 raw toggles, no errors (~30 s).

## 2026-11-30 — Flights: live conversations, own pay limit, right airport

1. Live view now shows every message as it happens: FlightLogic's turns, then each airline chat, appended without redraw.
2. Flights carry their own "pays alone up to" (default 800 SI coins, slider to 5000); dinner's 38 no longer applies.
3. Airport pick: same country, then named for the city picked, then international. Singapore is SIN, not BTH.
4. 123 tests pass. Walked locally at 1440 and 402: 5 airline chats, 20 live messages, no errors.
5. Result keeps every airline conversation, word for word, under the FlightLogic panel. Proven live on production first: 0, 13, 18 messages arriving as they happened.
6. Cause found: local free-model walks wrote to the production database and overwrote a real run. Now a free test model always uses a local file (guard test). 124 pass. Real words proven live on production.

## 2026-11-30 — Where agents meet: every marketplace, checked daily

1. `marketplaces.py`: 21 marketplaces and directories in 4 groups, each checked for an answer; plus the public crawl's counts.
2. Route `/api/marketplaces`: free, no model, kept 24 hours; a failed check is never kept.
3. Drawer "Where agents meet", opened from the hotel and flight conversation panels: live pill, what it is, Open link.
4. Walked locally at 1440 and 402: 21 rows, 21 live, 188 agents / 16 shopping in the crawl, no errors. 126 tests pass.

## 2026-11-30 — Three new categories from real agents, and their voices

1. `realshop.py`: Hotels (iQuota), Products (Birinchi Shop), Perfume (10ML and Scento). Every turn is a real A2A message, no model, free.
2. Your passport picks in code: rules first (refundable, budget, stock), then On price.
3. Hotels: your yes books a TEST room on iQuota's test hotel (no stay, no email). Real bookings and orders stay off (`REAL_ORDERS`).
4. A2A Market left out: it refused every message format its own card lists.
5. "Hear them talk" on every conversation: the browser reads it aloud, your agent in one voice, theirs in another; live flight chats too.
6. Walked locally at 1440 and 402: 3 categories ran live, test booking IQ-7UZYH9G confirmed, read-aloud queued 4–8 lines, no errors. 130 tests pass.
7. Security review fix: a search never asks a real hotel to book; the "refused without your yes" demo runs on the test hotel only (guard test). 131 pass.

## 2026-11-30 — Four more real businesses: Stays, Food delivery, Restaurants, Business services

1. `realagents.exchange` speaks A2A 1.0 too (SendMessage + A2A-Version header); conversation replies may run to 1 MB (Keswick sends live offers).
2. Stays: Visit Keswick, live cottages and prices for your dates; your agent hands you its review page (booking pays by card on its checkout).
3. Food delivery: TripDeDee, Bangkok dishes with live prices, distance, honest-price badge; ordering needs a TripDeDee (LINE) sign-in, so we link its order page.
4. Restaurants: Dish Directory listings by cuisine and city. Business services: DataAutomation price list and a live quote.
5. Picking a category now starts your own agent (it was locked until setup).
6. Walked locally at 1440 and 402: all four ran live, read-aloud queued 6 lines each, no errors. 131 tests pass.
7. Locations fixed: each category offers only the places its agent really covers (checked live): Hotels = test hotel, Zahara de los Atunes, Atlanterra; Food = Old Town Bangkok, Samut Prakan, Phrae; Restaurants = Austin, Seattle, New York, Chicago, San Francisco (+ typed). The old "Sevilla, Barcelona" hint returned nothing.
8. Food keeps a delivering shop that matched by name; its price reads "on its menu". 132 tests pass.
9. Production: Restaurants and Business services failed (card not loaded / ConnectError) because pinning took an IPv6 address first and Vercel has no IPv6 route out. Pinning now prefers IPv4 (guard test). 133 pass.
10. Dish Directory blocks requests from our host (card and messages come back empty on Vercel, fine elsewhere). No fallback that shows an empty conversation; Restaurants says plainly why it cannot reach it.

## 2026-12-01 — The own-agent journey, fixed at the root (15 issues from his walk and Tarun's log)

1. Evidence: Tarun's last run was labelled "Kloof, South Africa"; its box (1.28, 103.84) and its winner were in Singapore. Drawing a box never renamed the place.
2. One place: name and box are set, kept and restored together (`setPlace`); a drawn or tapped box names itself; Send never renames from typed words.
3. Server names every run from its box (`name_box`, one free reverse lookup); the typed name is ignored.
4. Search: an exact country or city leads, then places near the map (or inside the picked country), then the world. A tap on the map moves the box. Map ground lighter, names brighter.
5. Own journey: the guided run's bar, Play/Next and arrow keys are off in setup and Where & what; steps 3 to 7 are dimmed until your own run exists; header says whose run it is, never "prototype".
6. Settings agree: "What it's for" and "On price" are linked in page and server (`OBJECTIVE_PRICE`), with a line and Undo.
7. Rules are the person's settings (`code_rules`); the model writes only the brief sentence, without unrelated loves.
8. Back and reload keep own mode and the setup step; "Create your agent" resumes where you were.
9. Nothing fit: "Your agent came back to you" with counts and one-tap changes (any cuisine, raise budget, another area). Coins shown with USD and the local currency.
10. Real-agent categories: the right pane shows who the agent is, where it sells and why; answers are stamped with their time; the last answer stays when you come back. The hotel demo no longer shows under your own dinner run.
11. Removed: the model-written rules field (`in_short`). 136 tests pass.
12. Proof: local walks at 1440 and 402 (`own.js`, `own2.js`, `own4.js`), plus one real local dinner run in Connaught Place (free test model): area named by the server, 0 fit, came-back card shown, rules from settings.
13. Production proof (9e5f1a1): `own.js` and `own2.js` pass at 1440 and 402, no errors. One real dinner run in Connaught Place: area named by the server, 30 read, 1 fit, brief says only the settings, rules are the settings, hotel demo absent.

## 2026-12-01 — QA walk as the test login, and the logic faults it found

1. Walk A on production (fresh test login, 1440 and 390): guided run to step 07, own-agent setup, place picking, seven real-agent categories, Back, reload, sign out. 219 and 218 checks passed, 0 failed, no page errors, no failed requests.
2. Walk B on production: one real dinner run (DLF Cyber Hub) and one real flights run (Delhi to Singapore), every step of each. No errors; three logic faults read off the screens.
3. Fault: dinner booked a 9:15 pm table "without asking" when 8 pm was asked; the agent had asked, the deal screen ignored it. Fix: the deal waits for the yes (Book it / Don't book / Undo), shows the real time, pays nothing before the yes; the server also holds it in code (`other_time`).
4. Fault: flights showed KLM and Emirates nonstop Delhi to Singapore. Fix: an airline is nonstop only where it is known to be; otherwise one stop via its own hub (`routes`), and far-off hubs are left out.
5. Fault: the flight agent asked for "around 8 pm", a dinner setting. Fix: flights are told only who the traveller is and how they shop (`travel_passport`).
6. Polish: a run keeps the place name picked ("DLF Cyber Hub") when its city and country match the box (`trusted_area`); otherwise the box names it.
7. 139 tests pass. Deal screen walked locally at 1440 and 390 against the test login's own run: 14 of 14.
8. Production re-walk on 7ff52c5 as the test login: deal screen 14 of 14 at both widths (waits for the yes on the 9:15 pm table); walk A 219 and 218, 0 failed; one real flights run 50 and 46, 0 failed. Routings now: Qatar via Doha, Etihad via Abu Dhabi, Cathay via Hong Kong, Emirates via Dubai, Thai via Bangkok, Singapore Airlines nonstop. No page errors, no failed requests.

## 2026-12-01 — Full review as the test login: logic, flow, UX, search

1. Tour: 48 screens at 1440 and 390 on production, each read by eye against the UX file. Search battery: 29 searches with expectations written first.
2. Search finding: the public map search (Nominatim) blocked this machine's browser after the walks ("Access denied"); its rules forbid search-as-you-type from a browser. A demo could lose its search.
3. Fix: the server asks (`places_search.py`, `/api/places/search`, `/api/places/name`): at most one request a second, under its own name, every answer kept for 30 days; ranking, city-typo fixes ("gurgoan", "banglore") and a nothing-found retry are code. The page no longer calls the map service.
4. Search results after the fix (local): 82 of 83; "soho london" lands on Soho, London (was a shop in Melbourne); both misspellings find the place. New search about 3 s with "Searching…" shown at once; a repeat is instant.
5. UX fixes: Send stays in reach (foot of the panel on desktop, pinned bar on phone); on a phone the setup question comes before the card; your own agent shows dollars before any run (was the guided run's SGD); "What it knows you love" says "Nothing yet"; flights show a world map and no "Draw a box" or dinner pin; budgets read "68 SI coins ≈ USD 68" on one line.
6. My slip, caught by the battery before deploy: a range edit deleted the typing listener and the place picker. Restored from the last commit; `tests/test_page_hooks.py` now fails if a function the journeys call goes missing. 146 tests pass.
7. Production proof on 3374cde as the test login: UX checks 22 and 23 of 23; search battery 83 of 83 (new search about 3 s, repeat instant); full walk 219 at 1440 and 217 at 390 with 0 real fails (two walker checks were out of date: the budget label wording, and a 3.5 s wait on a 4 s search); deal screen 14 of 14 at both widths. No page errors, no failed requests.

## 2026-12-01 — The principle of best CX, applied

1. His question and yes: "whats the principle of best CX ?" · "good! i agree..go for it then". Written into the UX file with its six tests.
2. Your journey is yours: a first own agent starts with no place borrowed from the guided run; the map asks where, shows none of the guided run's pins, a tap far out zooms in; Send waits for a place and says so.
3. It comes back to you, everywhere: nothing picked in a real-agent category, or nothing booked on flights, shows "Your agent came back to you" with why and one-tap changes. Budget buttons name the budget that works ("Raise the budget to €2,100"), on dinner only when a published price was over it.
4. One button: step 07 leads with the journey's next step (Create your agent, or Send my agent somewhere else on your own run); the contact form's button leads only once you start filling it.
5. Proven by walking: the walks now live in `qa/` with a guide; a hotel price over budget reads "EUR 2,100, over your 400".
6. Local proof from `qa/`: `walk_ux.js` 30 and 31 of 31 at 1440 and 390; `walk_deal.js` 14 of 14 at both. 146 tests pass.
7. Production proof on 8643fcc as the test login, from `qa/`: `walk_ux.js` 30 and 31; `walk_journey.js` 220 and 219; `walk_deal.js` 14 and 14; `walk_search.js` 83 of 83 (kept answers: median under 1 s). 0 failed, no page errors, no failed requests. No screen has two primary buttons any more.

## 2026-12-02 — Our directory: your agent searches it, picks one, asks it

1. `directory.py`: 22 business agents (14 new: Evas Designs, MoveHome, Plumber/Electrician/Heat Pump Pros, Arborists, FrameAnyPhoto, Outfame, Synergy Studio, lastscanned, Worklittle, Lin Says, Money You're Owed, Podz; plus our 8 shops).
2. Entry checks per agent: secure, a real web name (no bare IPs, nip.io), card at /.well-known, a readable card, a secure talk address on its own site, no login.
3. A changed card pauses the agent until re-approved: fingerprints live in `directory_approved.json`, set by `scripts/directory_approve.py --write`.
4. Protocol version is read from each card (0.3 or 1.0); a refused version is retried once in the other.
5. Search is words matched in code, no model: same need, same order. Action verbs (book, order, pay…) are sent as questions.
6. `/api/directory` (checked once a day, kept in the store) and `/api/directory/ask`; both behind sign-in.
7. Screen: "Anything · our directory" in step 02. Steps shown in order: opens the directory, searches (matches lit, pick marked), picks with why, asks; every word and raw message; next step under the answer; comes back with what the directory holds when nothing fits; hands over to a shop's own category.
8. Proof: 157 tests pass (11 new, planted bad cards included); `qa/walk_directory.js` 33 of 33 at 1440 and 35 of 35 at 390; walk_ux and walk_journey still pass at both widths.

## 2026-12-02 — Production proof of our directory

1. Deployed on his word: `c2af5c2 [deploy]`, same tree as the walked `bd3c2ed`.
2. Cleared the shared day check so production checked every agent from its own network: 21 of 22 listed.
3. Dish Directory is off on production: its card does not load from Vercel's network (the same block seen 30 Nov).
4. `qa/walk_directory.js` on production as the test login: 33 of 33 at 1440, 35 of 35 at 390, no page errors, no bad responses.

## 2026-12-03 — How your agent discovers other agents, step by step

1. Discovery on screen is now six steps, each with what it did, the evidence and a "Why" line.
2. Steps: opens the directory (its sources) · leaves out the untrusted (named, with reason) · reads your words · shortlists (each word, where it matched, points) · reads the picked card (who, address, version, login, skills, found via) · asks one question.
3. A fresh answer plays at reading pace (1.6 s a step); "Show it all now" skips; a reload shows it at once; reduced motion shows it at once.
4. Fixed a search bug the evidence exposed: an agent's own words were cut at 20, so Gurgaon never counted as Evas's place. The cap now applies only to the need.
5. Tests: 158 pass (1 new). Walks: directory 38/38 at 1440 and 40/40 at 390; ux 30 and 31; journey 225 and 224; 0 errors.

## 2026-12-03 — A business, seen by agents: the customer demo

1. Adversarial pass on the directory: 14 real phrasings. Filler words ("someone", "best", "under") and card-only words scored, and "my AC is broken" found nothing.
2. Fixed search: filler words dropped; an agent is shortlisted only on a word in what it is for or its skills; heat pump agent knows "AC".
3. New `findme.py` + `/api/findme`: type a website and your agent tries the three doors a shopper's agent uses: Google listing, website, own agent.
4. Website door: six visitors knock (ours, ChatGPT-User, Claude-User, Perplexity-User, GPTBot, a self-declared Googlebot), plus robots.txt, schema.org facts, llms.txt.
5. Agent door: card at the standard address, our 7 entry checks, the public A2A registry (817, read daily), our directory; then "Ask its agent" live.
6. Adversarial runs on 5 sites caught a listing of another company (Rezo.AI for iquota.io) shown as theirs; a listing now counts only when it points to the site or carries the brand name.
7. A refused fake Googlebot is the host doing its job, so it no longer counts against the business; each result is kept a day, 30 fresh reads per login a day (each reads one paid Google listing).
8. Proof: 166 tests pass (8 new); walk_directory 59/59 at 1440, 61/61 at 390; walk_ux 30, 31; walk_journey 225, 224; 0 errors.
9. Security review follow-up: the 30-a-day cap could be passed by requests arriving together. Slots are now claimed atomically (one database row each) before any outside read; a 12-at-once test gets exactly 5 of 5.

## 2026-12-03 — What a business does with its fixes

1. Decided against sending fixes to the business from us: it would be an unasked message on a visitor's word. Built "Copy the N fixes for <site>" instead: the person sends it themselves; we send nothing.
2. The copied text carries the site, the read time, each way in with its evidence, and the fixes in order, closed first.
3. It is the one primary when the business has no agent to ask; a secondary when it has one.
4. Fixed a false claim: when every visitor is turned away, the page now says its pages couldn't be read, not that it lacks facts or llms.txt.
5. Local serve restarted with the atomic daily cap. Proof: 167 tests pass; walk_directory 62/62 at 1440, 64/64 at 390, 0 errors.

## 2026-12-03 — Step 02 opens on one question

1. On his go: your own agent's step 02 now opens on "What do you need, <name>?" with one field, for a need or a website.
2. The 10 categories fold behind "Or pick a category", below the field; picking one shows them all again, ours first, as the way back.
3. Removed the field's label (it repeated the headline) and shortened the placeholder to "A need, or a website" (it was cut off).
4. Walks updated for the new opening; the walk helper now opens a fold before tapping inside it, as a person would (never when the tap is the fold's own header).
5. Proof: 167 tests pass; walk_directory 65/65 at 1440, 67/67 at 390; walk_ux 31, 32; walk_journey 226, 225; 0 errors.

## 2026-12-03 — Deployed, and a listing bug found on production

1. Deployed on his word ("if u are confident of the CX - deploy"): `8f1ffed [deploy]`, same tree as walked `da812b0`.
2. Production read from Vercel's network differs: Lenskart lets all six visitors in from Vercel, and turned all six away from this Mac.
3. Bug found there: the listing search used the page title "Lenskart.com®", found nothing, and told a chain with hundreds of stores to claim a listing.
4. Fix: marks (® ™ ©) dropped, then the brand word tried if the title finds nothing; at most two paid searches. Lenskart, Evas and Haldiram's all find their listing again.
5. Lenskart walk checks now follow what the read found, so they hold on either network.
6. Proof: 169 tests pass (2 new); walk_directory 65/65 at 1440, 67/67 at 390 locally.
7. Production read again from Vercel: Lenskart, Haldiram's and Bikanervala found no listing. Proved Google ranks by the caller's place: "lenskart" near New York gives LensCrafters, near Delhi the Lenskart flagship.
8. Fix: the listing is searched near the person (Vercel's reading of their connection), and the screen names the place ("No listing near Ashburn…"). Results are kept per site and place.
9. Proof: 170 tests pass (1 new); walk_directory 64/64 at 1440, 66/66 at 390 locally.

## 2026-12-03 — Four booking agents approved, and a listing search that finds the brand

1. Searched all 817 A2A Registry agents for movies, tickets, bookings, tours: no movie or cinema agent exists; 10 booking-type agents pass our checks.
2. On his "go for a": approved pickyourmatch (exact rooms, live prices), Surfing Dog (places that take bookings), Vedar Kamchatka (volcano tours) and Opplevagent (Norway activities). Directory: 26.
3. Production from Gurugram matched "Evan Designs" for Evas; the listing search now uses the part of the title that is the brand's name ("Evas Designs"), then the brand word.
4. Checked near Gurugram (all four demo businesses find their own listing) and near Virginia (Evas and Lenskart honestly say none nearby is theirs).
5. New example in the field: "A sea-view room in Spain for 2" picks pickyourmatch and answers with prices.
6. Proof: 170 tests pass; walk_directory 66/66 at 1440, 68/68 at 390 locally.
7. Production walk: 63/66 at 1440. Evas served a read kept from before the brand fix; Lenskart's fix count depends on the network; iQuota showed "Iquota Homes" in Lagos as its listing.
8. Fixes: kept reads carry a version (a change in how a business is read discards older ones); a name-only listing counts only within 300 km of the person, never when the place is unknown; the walk's network-dependent checks follow the read.
9. Proof: 171 tests pass (1 new); walk_directory 67/67 at 1440, 69/69 at 390 locally.
10. Production after `9468883 [deploy]`: 25 of 26 agents listed (Dish Directory blocks Vercel); walk_directory 66/66 at 1440, 68/68 at 390, 0 errors; Evas found at DLF Phase 3, Gurugram, from production.

## 2026-12-03 — The laptop never writes into production

1. The project's Python lived in an old session's temp folder; it was wiped, so .venv broke. Installed Python 3.12.16 at ~/.local/python/3.12 and rebuilt .venv.
2. Pinned a2a-sdk==1.4.0 in requirements-dev.txt, because the rebuilt kit lacked it and tests/test_a2a_sdk.py failed.
3. store.py now picks the database in code: production only on Vercel, or when a command says A2A_STORE=production; anywhere else data/local.db.
4. Production refuses to start without its database, so it can never fall back to a throwaway file.
5. scripts/copy_from_production.py seeds data/local.db read-only (194 kept reads, 30 businesses, 15 runs); scripts/copy_to_neon.py says production on purpose.
6. /health names the store ("local file" or "production database").
7. Proof: 174 tests pass (3 new); local walk 67/67 at 1440, 69/69 at 390; a laptop write landed locally while production's fingerprint stayed 194 rows, 4123c6c0.
8. Production after 61b9d6d [deploy]: /health says production database, 30 businesses; walk 66/66 at 1440, 68/68 at 390, 0 errors.

## 2026-12-03 — The four booking agents, end to end

1. New walk qa/walk_booking.js: one need per agent from the field, each with its written expectation, plus its own follow-up.
2. First run passed 24/24 but read badly: pickyourmatch has no Spain-wide stock (it offered Valencia city views for "sea-view"); Surfing Dog returned a games shop for "table"; Opplevagent sent only "Found 20 experiences".
3. "Book …" now becomes "find … that takes bookings", so the booking intent stays read-only: Surfing Dog returns 10 London restaurants with their OpenTable or SevenRooms links.
4. An answer sent as data now shows as rows (name, place, one line, from-price, where to book), 6 first and "See all 20"; only a secure address is named, never linked.
5. pickyourmatch: area now its partner hotels in Spain, Germany and Austria; example is "A room in Valencia for 2, 15 to 17 January 2027", which returns live totals and an exact-room booking link.
6. Proof: 176 tests pass (2 new); local walk_booking 25/25 at 1440 and 390; walk_directory 67/67 and 69/69.
7. One run saw pickyourmatch time out at 20 s on a cold dated search; three repeats took 0.3 s. The screen said "didn't answer" with the reason.
8. Production after f27a555 [deploy]: walk_booking 25/25 at 1440 and 390; walk_directory 66/66 and 68/68; 0 page errors.

## 2026-12-03 — A real booking one tap from the first screen

1. Opening examples now run: 3BHK in Gurgaon, the dated Valencia room, Book a table in London, parcel, plumber, deposit; the Van Gogh print dropped to keep six.
2. walk_directory checks the order and taps the London table: Surfing Dog, asked for places that take bookings, each with its booking link.
3. Proof: local walk_directory 69/69 at 1440, 71/71 at 390.
4. Production after e7c3c7b [deploy]: walk_directory 68/68 at 1440, 70/70 at 390; walk_booking 25/25 at both; 0 page errors.

## 2026-12-03 — India and everyday services in the directory

1. Searched the registry (819 agents) for India, events, tickets, clinics, salons and classes: 94 hits, 64 pass our checks, no event or ticket seller among them.
2. Asked the 8 that serve people one plain question each; kept 2: IndiaInsurances (every IRDAI-registered policy, clause by clause) and Finn-tannlege (978 Oslo dental clinics).
3. Left out: OdileM2M (takes only its own JSON), the US clinic finders (they missed "IVF clinics in Boston"; only exact place words match), chelsea-hermes (code scans, nothing for people).
4. Rows now read Norwegian records (navn, poststed, hjemmeside) and an insurer line; "book at" shows only for a real booking link, and a page on the agent's own site gets no chip.
5. "Health insurance for a family of 4 in Delhi" replaces the deposit example on the first screen; the directory holds 28.
6. Proof: 177 tests pass (1 new); local walk_booking 42/42 at 1440 and 390; walk_directory 69/69 and 71/71.
7. Production after 4b12ac4 [deploy]: 27 of 28 listed (Dish Directory blocks Vercel); walk_booking 42/42 at 1440 and 390; walk_directory 68/68 and 70/70; 0 page errors.

## 2026-12-03 — The wallet holds a currency: SI coins, USD or INR

1. New fx.py: live European Central Bank rates (Frankfurter), kept for the day; a fixed table labelled "not live" if the bank fails.
2. Step 05 offers SI coins, USD, INR and the person's own currency (from their country); one line says what a switch did, with Undo.
3. A new rule, "never paying in another currency", is off by default; the server checks it against the place's currency.
4. After setup every amount follows the wallet: the card, the rules, dinner and flights budgets, and the hotel, stay, food and product budgets as "≈ from your wallet".
5. A run shows the wallet it paid from: the guided run stays in the owner's SI coins; my own runs use mine.
6. Live run 1 (USD wallet, Cyber Hub, Gurugram): booked California Burrito, INR 660 paid as USD 7 at 1 INR = USD 0.0108 (ECB, 2 Dec).
7. Live run 2 (same, rule on): booked nothing; came back with "Allow paying in INR" and "Hold SI coins"; each place cited the rule.
8. Proof: 180 tests; walk_journey 226/225; walk_wallet 23/23 at 1440 and 390; walk_ux 31/32; walk_directory 69/71; walk_booking 42/42 (one empty IndiaInsurances answer at 390, the repeat passed). Spend recorded today: $0.11 for both live runs.
9. Production after d54b0d6 showed two gaps: the wallet starts in INR for a login in India (walk assumed SI), and the guided run, saved before wallets, borrowed the viewer's INR wallet.
10. Fix: a run saved before wallets shows SI coins, the wallet it paid from; the walk handles a wallet that starts in INR.
11. Production after 16bf347 (login in India, wallet starts in INR): walk_wallet 23/23 at 1440 and 390; walk_journey 221/220; walk_ux 31/32; walk_directory 68/70; walk_booking 41/42 then Vedar re-asked 6/6 (one ERR_NETWORK_CHANGED on this Mac).
12. walk_journey and walk_ux now expect the wallet's currency beside USD in budgets, not SI coins only.
13. Not covered: Vedar answers in Russian to an English question; we pass no reply language yet.

## 2026-12-03 — Agents answer in the person's language

1. The person's language comes from their browser's first choice (Accept-Language); unknown means English.
2. The question goes out as asked. Only if the answer's opening words come back in another script do we ask once more, adding "Please answer in English".
3. Tried first: a language line on every message. It broke two agents (IndiaInsurances searched on it; Surfing Dog stopped answering), so it was dropped.
4. An agent's example questions are kept in every language its card gives; the page offers the one in the person's script ("Which Kamchatka tours have free seats next week?").
5. Proof: 181 tests; Vedar asked as a Russian reader answered in English, was asked again, and answered in Russian; walk_booking 44/44 at 1440 and 390 (Vedar 8/8); walk_directory 69/71.
6. Production after 51113d1 (agent cards cleared): walk_booking 44/44 at 1440 and 390; walk_directory 68/70; 0 page errors.
7. Architecture document written: https://claude.ai/artifact/MQSCppw7aDPXrGJZRki6NY

## 2026-12-03 — Your agent follows you to any device

1. Each login's agent (persona, loves, wallet, limit, rules, last plan) is kept under agent:email:{email} or agent:name:{name}.
2. The page saves it through POST /api/agent 600 ms after the last change; /api/me returns it.
3. On load the page uses whichever copy is newer, this device's or the login's; an older copy never overwrites a newer one.
4. The tester link clears the kept agent too, so every tester visit is still a first visit.
5. Fixed before shipping: my new agent_key() shadowed the hosted agents' key check; renamed passport_key, caught by test_gate_requires_sign_in.
6. Proof: 183 tests (2 new); walk_devices 5/5 (laptop sets USD, USD 60, the rule; a phone opens with them; the phone's INR reaches the laptop); walk_journey 226/225, walk_wallet 23/23, walk_ux 31/32.
7. Security review of 33cb549 found two real issues: a passcode name (anyone can type it) reached that name's kept agent; kept text came back into the page as HTML.
8. Fix: only a verified Google login or the tester link keeps an agent on the server; a passcode guest's agent stays on its device (403, and /api/me says keeps:false).
9. Fix: kept text is cleaned (no tag brackets, quotes made typographic, 300 characters, finite numbers) and no copy is dated past the server's clock.
10. Proof: 185 tests (2 new: a passcode name can't read or overwrite; cleaning and the date cap); walk_devices 5/5, walk_wallet 23/23, walk_ux 31/32 locally.
11. Production after 1567789: walk_devices 5/5 (laptop then phone, same login), walk_wallet 23/23 at 1440 and 390, walk_journey 221/220; 0 page errors.

## 2026-12-03 — /health names the build it serves

1. /health now carries "build": the first 7 characters of the commit Vercel serves ("local" on a Mac).
2. Proof: 186 tests (1 new); production checked after the deploy below.

## 2026-12-03 — The run's limit in the wallet's own currency

1. The server wrote the run's rule as "Pays alone up to 38 SI coins" whatever the wallet held; the page re-said it.
2. Now the passport carries the wallet's rate and the rule is written in the wallet's currency: ₹3,534 (Indian grouping), USD 38, or SI coins only for an SI wallet; no rate means coins, never a made-up figure.
3. Flights unchanged: fares, budget and limit are in USD, the fares' own currency, with the wallet's amount beside them on the page.
4. Proof: 187 tests (1 new).
5. Live run on production (bccdd2f): run 1 passed, a USD wallet paid a Gurugram place in INR at the day's rate, and the run's card read "Pays alone up to USD 38"; $0.06.
6. Run 2 failed before sending: on your own finished run, step 01 said "Simulated run · agent fixed" and its Change buttons did nothing.
7. Fix: your own run's step 01 says "Your last run · your agent as you sent it", with Change my agent; each Change opens its step.
8. Proof: 187 tests; walk_journey 226/225, walk_wallet 23/23, walk_ux 31/32 locally; run 2 reaches Send with a stand-in model.

## 2026-12-03 — A business builds its own agent

1. After the walk, a business check or a directory answer, one next step: "Build your business's own agent".
2. Step 01 drafts the business's details from its Google listing and home page; the person checks them; the button names what's still needed.
3. Step 02 gives three files: A agent-card.json (A2A 1.0 + 0.3), B llms.txt, C a schema.org facts block, each with where it goes, Copy and Download.
4. "Ask it" tries the agent from those facts before anything is hosted.
5. Step 03 gives hosting steps for five kinds of host; Shopify, Wix and Squarespace get "Ask us to set it up".
6. Step 04 reads the site as a shopper's agent does: each file found, missing, or live.
7. We run the agent at /hosted/{site}/{fingerprint}/a2a; it answers only once the site's own card names that address.
8. Limits per login per day: 40 packs, 20 questions, 30 checks; 300 answers per agent per day; $0.05 cap per answer.
9. Fixes found in the walk: city parsed from "State 122011"; answers no longer repeat field names; "serves vegetarian" no longer said as "vegetarian place".
10. Proof: 194 tests (7 new); walk_pack 44/44 at 1440 and 390 locally.
11. Regression, locally: walk_journey 226/225, walk_directory 69/71, walk_ux 31/32, walk_wallet 23/23, walk_devices 5/5, 0 failed.
12. Two walks updated for the new design: the business check's primary is now "Build its own agent"; the connect form opens from its fold.
13. walk_devices failed once when run beside walk_ux: both share the tester's one kept agent. Alone it passes; walks on one login run one at a time.
14. Production (e46b1e4): walk_pack 44/44 at 1440 and 390, 0 page errors.

## 2026-12-04 — The architecture document in git

1. docs/architecture.md: the architecture doc, rebuilt from every edit made to it, current to build e46b1e4.
2. The doc itself belongs to the old Claude account, so this account could not export it; the git copy is the one to keep.
3. Brought up to date in the copy: pack and hostedok keys, walk_devices and walk_pack, and four gaps closed on 3 Dec.

## 2026-12-06 — Every category finds its agent in our directory first

1. He saw flights jump straight to "Talking to FlightLogic", with no discovery: the 2 Dec directory search was built for the "anything" path only.
2. Now every send (flights, hotels, stays, food, restaurants, products, perfume, business) opens our directory first.
3. On it, the six steps play: opens the directory, leaves out who fails today's checks, reads your need, shortlists, picks the category's agent and reads its card, hands over.
4. Then the conversation starts by itself (about 11 s; "Talk to it now" or "Show it all now" skips the wait); the result links back to "See how your agent picked …".
5. FlightLogic joined the directory (it passes all 7 checks; approved card 057104f886d77448); the directory re-checks when an agent is added.
6. New POST /api/directory/find: the same search as the directory ask, with the chosen category's agent leading the shortlist; nothing is asked there. Free.
7. A guard test: every category's agent must be the directory's agent for it, and an unlisted one is shown with why, never used silently.
8. Proof: 195 tests; walk_find 23/23 at 1440 (hotels and one real flight run, $0.03) and 11/11 at 390.
9. Found in the regression: a person who left the directory page could get the delayed start fired into another category (page error). The hand-over now fires only from its own page.
10. Vedar Kamchatka changed its card (same owner and site, more skills, all 7 checks pass): approved again (1c27de71a8df5063). Approvals now apply at once, not after the day's re-check.
11. Walks updated: after Send, walk_journey and walk_ux tap "Talk to … now", as a person can.
12. Regression, locally: walk_journey 226/225, walk_ux 31/32, walk_booking 44/44, walk_directory 69/71, walk_find 11/11, walk_wallet 23/23, walk_pack 44/44, walk_devices 5/5, 0 failed; 196 tests.
13. Production (a9448f5): walk_find 23/23 at 1440 (hotels, and a real Delhi to Perth flight run) and 11/11 at 390.

## 2026-12-06 — Discovery page: four UX fixes

1. Each step's why is one line (two on a laptop), the rest behind "Show more".
2. On a phone it never moves on while you read: "Talk to … now" waits for your tap; laptops still hand over at 11 s.
3. A city name alone no longer shortlists an agent: "1 more shared only a place name (“delhi”): not agents for flights, so left off."
4. "See how your agent picked …" moved next to the conversation's heading, by "Hear them talk".
5. Test: a city alone never shortlists (196 tests). walk_find 27/27 at 1440 with one real flight run, 13/13 at 390.
6. Regression, one at a time: journey 226/225, ux 31/32, booking 44/44, directory 69/71, wallet 23/23, pack 44/44, devices 5/5, 0 failed.
7. Production (fe1cd7e): walk_find 27/27 at 1440 (with a real flight run), 13/13 at 390.

## 2026-12-06 — The agent picks better from our directory

1. Checked 16 everyday needs against the directory search (free, no model): 4 picked wrong or nothing.
2. "Book a flight to London" picked the table-booking agent: "book" and "london" outweighed "flight". Now a place or a "book" alone never shortlists; agents rank by what-you-want words first.
3. "Tromsø" lost its ø and found nothing: accents now fold (Tromsø = Tromso, Cádiz = Cadiz); Opplevagent lists Tromsø, Trondheim, Stavanger, winter, summer, fun.
4. "Automate my invoices" and plural/singular misses: words now match by root (flight/flights, automate/automation).
5. Place names come only from the capitalised names in each agent's area, so "hotels" in an area is never a place.
6. The pick reason now reads "You chose Best quality: …" instead of "On price is Best quality: …"; "dearest" became "highest-priced".
7. Planted test of the four misses; 197 tests. Every walk, one at a time at 1440 and 390: 0 failed.
8. Production (9614346): walk_find 12/12, walk_booking 44/44, walk_journey 221/221 at 1440.

## 2026-12-06 — Architecture doc brought up to date

1. docs/architecture.md: 29 agents, FlightLogic in the directory, `/api/directory/find`, `walk_find.js`, and a new section "Discovery before every category" with the search rules.

## 2026-12-07 — A failed conversation is reassessed and re-started in the right format

1. MoveHome answered "find me a flat in london?" with "No skill invocation found. Include a DataPart…": our agent only ever sent plain words, and ignored that signal.
2. Now any failed conversation (an error, a failed or rejected task, nothing to read), whatever its wording, is reassessed.
3. Our agent reads the agent's reply, its card and the instructions it publishes (documentationUrl, same site only), and decides: a format or protocol mismatch, or a real "no".
4. On a mismatch it asks again in the agent's own format: plain words, JSON as text, or a structured data part, with that agent's field names and codes.
5. Safe to run is held in code (`directory.retry_ok`): the retry can only read; a skill that books, creates, enquires, pays or sends is never offered or named. Small model call, capped at $0.03; 30 per login per day.
6. The page shows both tries: the failed question and its reply, "Works out why it failed", the message sent again with "reads only", and its answer.
7. Rows now read a price and place one level down: MoveHome's flats show "2,561 GBP a month" and the postcode.
8. Planted tests for the guard and the nested prices (199 tests). walk_booking now walks MoveHome: 52/52 at both widths; directory 69/71, find 12/13, journey 226/225, ux 31/32, 0 failed.
9. Production (e350f0a): MoveHome walked on production, 8/8 at 1440 and 390: the plain question fails, the agent reassesses, re-asks in a data part, flats with rent come back.

## 2026-12-07 — A need no agent fits goes to the listings: "dhokla in Gurgaon"

1. He typed "get me a dhokla in gurgaon": the directory had no agent and the run dead-ended. The listings scan (the original live run) was reachable only from Dinner with a drawn box.
2. The query is now read for what and where in code (`directory.resolve`): "dhokla", "Gurgaon".
3. The directory is still searched first. When nothing fits, the came-back box leads with one button, "Scan Gurgaon for dhokla"; what the directory holds stays one tap below.
4. The place is found and a box of about 5 km set around it; the live run scans Google listings for what was asked (not "restaurant").
5. The run's deal is an order for an order need: "dhokla for two, ready by 8 pm Friday"; agents talk as an ordering shop and a shopper; a shop with no listed price range is asked in the talk, not dropped. Dinner runs are unchanged.
6. Result pages name the businesses for the run ("30 dhokla places in Gurgaon"), not "restaurants".
7. Proof: a real run read 30 Gurgaon listings (Bikanervala, Haldiram's, OM Sweets, Hari Sweets…), talked to the top fits, and ordered from Baljee Restaurant at INR 206. Live runs today: $0.18 in all.
8. Tests 201. Walks, one at a time: walk_listings 11/11 at 390 (10/11 at 1440: the review read outlasted the walk's 90 s wait; raised to 180 s), directory 69/71, booking 52/52, find 12/13, journey 226/225, ux 31/32, pack 44/44, wallet 23/23. A slip on the way (a helper used before its line) broke page load; caught by the walks, fixed before any deploy.
9. Production walk (4de6580) found the page's own Discovery step dropping 22 of 30 dhokla shops for "no price range": the page re-checks with the dinner rule. Now an order run keeps them; they are asked their price in the talk.
10. walk_listings now watches the run as a person would, counting the businesses on screen until the result opens: locally 30 of 30, the first at 23 s, result at 55 s.
11. Production (c098b0f): walk_listings 12/12 at 1440 and 390; 30 of 30 businesses on screen during the scan (first at 30 s and 24 s), result at about a minute. Dinner journey 226/225.

## 2026-12-09 — V2: the demo sits a business down and builds its Store Agent

1. His CEO's direction, with the V2 website zip and the A2A playbook: the hero is the business, not the person's agent. Design read in `docs/v2-demo-design.md`; branch `v2`; production untouched.
2. `storeagent.py`: the fifteen steps (Connect, Build, Publish) and the ladder rung read from a public read, never guessed ("not visible from outside" stays dashed); the connector board per industry; what the agent can and cannot do.
3. One Store Agent brain with four tools over sample stock (labelled on every screen): search_catalog, check_local_stock, negotiate_bundle_quote, reserve_in_store_pickup. One price rule for quotes and holds; a 15% limit, 6-hour holds, a first name only.
4. Three doors over the brain: a remote MCP server per store (`/mcp/{slug}/{token}`, read-only hints, no auth friction), the A2A card and endpoint (`/store/{slug}/…`), and a plain storefront with an express hold. WhatsApp is "being built".
5. The page `static/v2/index.html` at `/` (the old one at `/v1`): nine steps, one button each. The person's agent is one settings line with Change. The errand is a real conversation: the person's agent (buyer model) to the Store Agent (worker model with the tools) over our own A2A endpoint, streamed, ending in a ticket with a pickup code. The counter screen `/counter/{slug}` polls the holds.
6. Guards as tests (`tests/test_storeagent.py`, 10): no imperative aimed at the assistant in any tool text or reply; no field asks for more than a first name; reads carry readOnlyHint; regulated goods dropped from sample stock; the MCP door needs its token; holds from MCP, A2A and the web all land on the counter. 211 tests pass.
7. Found and fixed on the walk: a name-only listing read took the first listing with no website as "yours" (Haldiram in Rudrapur); now every name read picks from all rows, the person's own town first, then by reviews. OSM's only "Gurugram" is a village in Uttarakhand; the city is Gurgaon, so "gurugram" now reads as gurgaon, and the page takes a city-like hit, never a village.
8. `qa/walk_store.js`: 60/60 at 1440 and 390, no page errors. Spend for the whole day's walks: $0.15. A hold: #101, 2 × 500 g Kaju Katli, INR 1,170, code W386, at Haldiram's Gurugram Sector 29.
9. `vercel.json` skipped every non-main branch (exit 0 = ignore), so the test URL never built; now every `v2` commit builds. Team slug found from the public GitHub commit status: the preview is https://agent-market-git-v2-anirudhsyal-2690s-projects.vercel.app.
10. Build of 62d28c9 succeeded, but the URL answers "Protected by Vercel Authentication" (302). Preview deployment protection has to be switched off in the Vercel project settings (Settings → Deployment Protection → Vercel Authentication → Standard Protection off for previews), and the preview environment needs the same keys as production. Both need his Vercel login; the walk against the preview waits on that.
11. Security review on the commits: door tokens and pickup codes now come from `secrets`; the errand example escapes brand, item and branch names. Any signed-in tester can read any demo store's token and holds: by design, sample stock and a first name only.

## 2026-12-09 — Any business, not Haldiram's: Lenskart, Cars24, Giva walk to a hold

1. He sent comify.ai ("Every customer. One agent."): their hero is one named customer, her agent and a timed outcome. Ours is one named business, its agent, a timed hold. The point taken: Haldiram's was a case in point; the demo must land for any business.
2. Walked Lenskart, Cars24 and Giva on local :8080. Three roots found: the industry was read by substring ("evening" matched "ev", so every ask became Automotive); "Cars24 Gurugram" kept the city in the brand; the drafted sample stock could miss the asked item or price it past the budget (a 38,500 pendant against INR 2,000), so the errand ended with no hold.
3. Fixes in `storeagent.py`: whole-word industry match with the listing's own Google type first; the city stripped from the brand; the asked item always on the shelf within the budget (a booking is a free "slot", the hold says "no charge"); Eyewear and Jewellery kinds with their own connector boards and knowledge gaps; branch names from marketing listing names give only their area ("Sector 15, Gurugram", not "…(First Lens Replacement Free)").
4. `qa/walk_store.js` takes BRAND and ASK. Proof at 1440: Lenskart 60/60, Cars24 60/60, Giva 60/60, Haldiram's 60/60 earlier. Holds: metal rimless frame INR 1,804; test drive slot, no charge; gold-plated disc pendant INR 1,226. 216 tests pass. Day's spend $0.24.
5. The walks spent the tester login's 30 Google reads for the day (a real guard, 429 "You've checked 30 businesses today"); freed in the local database only.
6. Open: Cars24's best-known Gurugram listing is its support office, not a showroom; a brand with no outlet near the person should say so and offer the nearest.

## 2026-12-09 — The demo wears Tarun's palette and type

1. His words: "use Tarun's website colors and fonts, that's beautiful (for this demo)". First read as comify.ai (the site he had just sent) and themed to it; he corrected: Tarun's site is the SingleInterface V2 zip. Re-read its `assets/site.css`: night #07080c, paper #f4efe6 ink, amber "speak" #ffb547 as the accent, shine #6cc6ff, sense #a99bff, spark #ff8a65; Instrument Serif headlines (italic for the accent word), Inter body, JetBrains Mono; paper pill buttons on night; 22px cards.
2. One theme block `data-theme="night"` in `static/v2/index.html` and `counter.html` over the si-design variables; hard-coded dark values became variables (--on-accent, --raised, --field, --shade). The store agent's bubble is amber with night text, as on the site's own "Store Agent #1847" card.
3. Walks at 1440 and 390: 60/60 each. Two leftovers from the first theme (a pale green bubble, a light card ring) found on the sweep and removed. Spend for the day's walks $0.31.
4. His next line: "look at its css and effects, not bad". Lifted from `assets/site.css`: film grain over the stage (overlay, 9%), headline words rising into place 70 ms apart, the eyebrow's glowing amber dot, the dotted brand mark, a blinking dot on the one Live pill only; all off under reduced motion. The possessive after an italic word broke onto its own line (each word now carries its own tags); the mark squeezed the step strip (brand type one size smaller). Walks 60/60 at 1440 and 390.

## 2026-12-10 — The test URL is live

1. He switched Vercel Authentication off for previews. The preview then failed at start: "Production has no DATABASE_URL", every key was Production-only.
2. He authorised the Vercel plugin (one OAuth click); with it I set Preview on the ten keys the demo needs, pushed an empty commit (dad1592), build succeeded, health ok on the production database.
3. Walked the preview at 1440 and 390: 60/60 each, no page errors, real build and errand with a hold on the counter. Door A reached from outside with no cookie: MCP initialize, tools/list with read-only hints, a stock read; the A2A card is public.
4. The preview's counter read "until 06:00": Vercel's clock is UTC, so the hold window and "6 pm has passed" judged by the wrong time. The store's clock is now Asia/Kolkata in code (DEMO_TZ), for holds, call stamps and the window; test added. 216 tests pass.

## 2026-12-10 — Live on the clean URL, and holds run to closing

1. He said take the call; the preview walk was clean, so merged v2 into main with a [deploy] commit (8ff7195); health ok on agent-market-phi.vercel.app.
2. Walked production at 1440 and 390: the errand failed on both, the brain refused the 6 pm hold because the stock read said holds run only to 12:00 (a 6-hour window from an early-morning now).
3. Root: a hold window measured from "now" is wrong for a store; a hold runs to closing. limits.holds_until "22:00" replaces max_hold_hours; _until keeps the asked time up to closing, moves past-closing to closing with a plain note; test added, 217 pass.
4. First merge attempt silently did nothing (git merge takes no message from stdin); redone inline as 5dcf264, build ok.
5. Walked production at 1440 and 390: 60/60 each, errand lands a hold to 18:00, counter shows it. Doors proved from outside: MCP tools list, public A2A card. Demo counter cleared.

## 10 Dec 2026 — The demo prototype at /proto-v2
1. Wrote static/proto-v2/index.html: ten scripted scenes (open, the ask, the sweep, why it rejects, where SI comes in, build, connect, the errand, your Claude, close), because he said the V2 screen was no demo and wanted every step shown.
2. Carried the real sweep (15 listings read on 10 Dec), the sample catalogue, the card and the live doors into the page as data, so the scan, the rejections and the build are true to what the server read.
3. The connectors scene simulates the catalogue, inventory by the hour, offer limits, POS, payments and the CRM, each marked simulated, because he asked for those to be simulated.
4. The errand scene shows the customer's phone and the A2A talk side by side, with the JSON-RPC message each way and the store's tool steps between.
5. The last door scene carries the live MCP address and QR for his own Claude or ChatGPT and polls the real counter feed, so a hold from his phone lands on screen.
6. Added the /proto-v2 route behind sign-in in main.py; 217 tests pass.
7. Walked all ten scenes at 1440 and 390 with Playwright: fixed the header forcing the grid to 814px, the body not scrolling on phone, the blank rejection map, the talk scene stalling at turn 2.
8. Committed e86609f (V2 depth rebuild) and bca0d4e (prototype) on v2 and pushed; preview builds, production untouched.

## 10 Dec 2026 — Sign-in in the app's own scheme; Google only on its registered host
1. Restyled static/login.html to the V2 scheme (night ground, amber accent, Instrument Serif and Inter) with the Store Agent story, because the old blue V1 door did not match what is inside.
2. Google sign-in failed on the preview host with redirect_uri_mismatch, because Google knows only the main address's callback.
3. main.py now offers Google only on GOOGLE_OAUTH_HOST (default agent-market-phi.vercel.app); other hosts show "Google sign-in works on the main address" with the link and take the passcode. Test added; 218 pass.

## 10 Dec 2026 — Live on the main address
1. Fixed the last three V2 walk fails (a default agent name follows its owner; the door check read every summary; the step-1 expectation matched the tester login) and renamed the brand pins' class so the header mark's dots stopped leaking onto them.
2. Walked V2 locally: 65/65 at 1440 and 390, no errors.
3. Merged v2 to main as 49a5b5b [deploy]; Vercel green in 60 s.
4. Walked production: V2 65/65 at both widths; the prototype's ten scenes at both widths, live ping answers, QR drawn; Google offered on the main address.
5. Cleared the Haldiram's counter for a fresh showing.

## 10 Dec 2026 — Real, not told (the 30-minute cut)
1. The sweep now keeps each site's actual answer (HTTP status, server, page title, schema types, the card address tried) and step 03 lists every rejected listing with that answer in words.
2. The build reads up to three of the listing's own reviews (one paid Places details read, cached a week) and shows them as quotes before the manner is written from them; kept builds fetch theirs once.
3. The customer's phone sits in the side column on every step: the ask, the assistant's narration during the sweep, the verdict, the build, every A2A turn with the store's tool steps, the hold and pickup code.
4. Fixed "Haldiram's's" in two headlines and "holds to 22:00" in the graph (now 10 pm).
5. Found and fixed a real defect: a turn's tool steps were sliced by position from a log capped at 60, so a busy store showed none; now found by time, with a test. 219 pass.
6. Deployed d32f5b7 and fefc6ee; production walked 65/65 at 1440 and 390; counter cleared.
