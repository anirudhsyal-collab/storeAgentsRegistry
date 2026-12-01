# The journey walks

A feature is proven only by the journey a person walks. These scripts walk it in a real browser as the standing test login
(the secret tester link, a fresh first visit each time), with real clicks and the expectation of each check written first.

Needs: `playwright-core` on `NODE_PATH`, Chrome, and `TEST_KEY` in the environment. `BASE` picks the site (default: production).

| Walk | What it proves | Cost |
|---|---|---|
| `walk_journey.js` | Guided run to step 07, own-agent setup, place picking, every real-agent category, Back, reload, sign out | none |
| `walk_ux.js` | Send in reach, the setup question first on a phone, a clean start, the agent coming back when nothing is picked | none |
| `walk_search.js` | The place search battery: each search with its expected place | none |
| `walk_deal.js` | The dinner deal waiting for your yes when the table time changed (uses the test login's saved run) | none |
| `walk_paid.js` | One real dinner run and one real flights run, every step of each (`FLY_ONLY=1` skips dinner, `NO_RUN=1` walks saved runs) | real model spend, capped per run |
| `tour.js` | A screenshot of every screen at 1440 and 390, to read by eye | none |

Run one: `TEST_KEY=… NODE_PATH=…/node_modules node qa/walk_journey.js`. Widths: `WIDTHS=1440,390`.
