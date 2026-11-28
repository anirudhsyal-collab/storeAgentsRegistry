/* Agent Market: one page, seven steps. The server streams; this file only draws what it is told. */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const inr = (n) => (n == null || isNaN(n) ? "—" : "₹" + Math.round(n).toLocaleString("en-IN"));
  const num = (n) => (n == null ? "—" : Math.round(n).toLocaleString("en-IN"));
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const when = (iso) => { try { return new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }); } catch { return ""; } };
  const ago = (m) => m == null ? "" : m < 2 ? "just now" : m < 60 ? `${m} min ago` : m < 60 * 24 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`;

  const STEPS = ["Your agent", "The market", "Discovery", "Shortlist", "Conversations", "Decision", "Payment"];
  const DWELL = 3200;

  const S = {
    view: 1, lastAutoView: 0, viewTimer: null,
    cfg: null, authority: null, saved: false, dirty: false, parsing: false, parsedNote: "", parseErr: "",
    market: { scan: null, agents: [], age: null },
    scan: { running: false, lines: [], found: {}, live: {}, failed: {}, total: 0, err: "", done: null },
    box: null, drawing: false,
    run: null, last: null, err: "",
    wireOpen: new Set(), showDropped: false, counterOpen: false, lastLineAt: Date.now(),
  };

  S.seen = new Set();
  const fresh = (key) => { if (S.seen.has(key)) return false; S.seen.add(key); return true; };
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const count = (v, key, fmt) => v == null ? "—" : `<span data-count="${v}" data-key="${esc(key)}" data-fmt="${fmt || ""}">${fmt === "inr" ? inr(v) : num(v)}</span>`;
  function countUp() {
    document.querySelectorAll("[data-count]").forEach((el) => {
      if (!fresh("cu:" + el.dataset.key) || reduced) return;
      const to = +el.dataset.count, fmt = el.dataset.fmt, t0 = performance.now();
      const f = (t) => { const k = Math.min(1, (t - t0) / 1100), v = to * (1 - Math.pow(1 - k, 3));
        el.textContent = fmt === "inr" ? inr(v) : num(v); if (k < 1) requestAnimationFrame(f); };
      requestAnimationFrame(f);
    });
  }
  const TINTS = { 1: ["111,147,255", "150,110,255"], 2: ["82,201,143", "111,147,255"], 3: ["111,147,255", "82,201,143"],
    4: ["142,166,255", "150,110,255"], 5: ["111,147,255", "240,166,60"], 6: ["240,166,60", "150,110,255"], 7: ["82,201,143", "142,166,255"] };
  function light(v) { const [a, b] = TINTS[v]; const st = document.documentElement.style;
    st.setProperty("--wash-1", `rgba(${a},.16)`); st.setProperty("--wash-2", `rgba(${b},.10)`); }

  const newRun = (id, replayOf) => ({ id, status: "running", replayOf, lines: [], disc: null, shortlist: [],
    threads: {}, order: [], decision: null, escalation: null, mandates: [], receipt: null, errors: [], seq: -1, spend: 0 });

  /* ---------------------------------------------------------------- network */
  async function api(url, opts = {}) {
    const r = await fetch(url, { headers: { "Content-Type": "application/json" }, ...opts });
    let body = null; try { body = await r.json(); } catch { /* empty */ }
    if (!r.ok) { const e = new Error(detail(body) || r.statusText); e.status = r.status; e.body = body; throw e; }
    return body;
  }
  const detail = (b) => b && (typeof b.detail === "string" ? b.detail : b.detail && b.detail.running ? "Your agent is already shopping." : "");

  async function stream(url, opts, onEvent) {
    const r = await fetch(url, { headers: { "Content-Type": "application/json" }, ...opts });
    if (!r.ok) { let b = null; try { b = await r.json(); } catch { /* */ } const e = new Error(detail(b) || r.statusText); e.status = r.status; e.body = b; throw e; }
    const rd = r.body.getReader(); const dec = new TextDecoder(); let buf = "";
    for (;;) {
      const { value, done } = await rd.read(); if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const block = buf.slice(0, i); buf = buf.slice(i + 2);
        const data = block.split("\n").filter((l) => l.startsWith("data: ")).map((l) => l.slice(6)).join("\n");
        if (data) { try { onEvent(JSON.parse(data)); } catch (err) { console.error(err); } }
      }
    }
  }

  /* ---------------------------------------------------------------- map */
  let map, pins = {}, boxLayer, radiusLayer, drawStart = null, mapVisible = false;
  const DEFAULT_BOX = [28.4770, 77.0690, 28.5130, 77.1100];

  function initMap() {
    map = L.map("map", { zoomControl: false, attributionControl: true }).setView([28.495, 77.0895], 14);
    L.control.zoom({ position: "bottomright" }).addTo(map);
    const esri = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/";
    L.tileLayer(esri + "World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
      attribution: "Tiles © Esri, HERE, Garmin, © OpenStreetMap contributors", maxZoom: 16 }).addTo(map);
    L.tileLayer(esri + "World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}", { maxZoom: 16, pane: "overlayPane", opacity: 0.9 }).addTo(map);
    const el = $("#map");
    el.addEventListener("pointerdown", (e) => {
      if (!S.drawing) return;
      e.preventDefault(); e.stopPropagation();
      drawStart = map.mouseEventToLatLng(e);
      el.setPointerCapture(e.pointerId);
    }, true);
    el.addEventListener("pointermove", (e) => {
      if (!S.drawing || !drawStart) return;
      const p = map.mouseEventToLatLng(e);
      setBox([Math.min(drawStart.lat, p.lat), Math.min(drawStart.lng, p.lng), Math.max(drawStart.lat, p.lat), Math.max(drawStart.lng, p.lng)], false);
    }, true);
    el.addEventListener("pointerup", () => {
      if (!S.drawing || !drawStart) return;
      drawStart = null; S.drawing = false; map.dragging.enable();
      document.body.classList.remove("drawing");
      if (!S.box || S.box[2] - S.box[0] < 0.002 || S.box[3] - S.box[1] < 0.002) setBox(DEFAULT_BOX, true);
      render();
    }, true);
  }

  function setBox(b, fit) {
    S.box = b;
    const bounds = [[b[0], b[1]], [b[2], b[3]]];
    if (boxLayer) boxLayer.setBounds(bounds);
    else boxLayer = L.rectangle(bounds, { color: css("--accent"), weight: 1.2, dashArray: "6 5", fillOpacity: 0.04, interactive: false }).addTo(map);
    if (fit && mapVisible) map.fitBounds(bounds, { padding: [30, 30] });
  }

  function pinStyle(kind, score) {
    const c = { found: css("--ink-3"), live: css("--accent"), failed: css("--red"), pass: css("--green"), drop: css("--ink-3"), short: css("--accent") }[kind];
    const r = kind === "found" ? 5 : kind === "drop" ? 4 : 5 + Math.round((score || 0) / 25);
    return { radius: kind === "short" ? r + 3 : r, color: c, weight: kind === "short" ? 2.5 : 1.5,
      fillColor: c, fillOpacity: kind === "found" || kind === "failed" ? 0 : kind === "drop" ? 0.35 : 0.85, opacity: kind === "drop" ? 0.6 : 1 };
  }

  function putPin(pid, lat, lng, kind, score, slug) {
    if (lat == null || lng == null) return;
    let p = pins[pid];
    if (!p) {
      p = pins[pid] = { m: L.circleMarker([lat, lng], { ...pinStyle(kind, score), className: S.scan.running ? "pin pin-drop" : "pin" }).addTo(map), kind, slug };
      p.m.on("click", () => openRecord(pid));
    } else {
      const was = p.kind; p.kind = kind; p.m.setStyle(pinStyle(kind, score)); p.m.setRadius(pinStyle(kind, score).radius);
      if (was !== kind && ["live", "short"].includes(kind)) ring(lat, lng, kind);
    }
    if (slug) p.slug = slug;
    p.score = score;
  }

  function ring(lat, lng, kind) {
    if (reduced) return;
    const c = L.circleMarker([lat, lng], { radius: 8, color: pinStyle(kind).color, weight: 1.5, fill: false, interactive: false, className: "pin-ring" }).addTo(map);
    setTimeout(() => c.remove(), 1300);
  }

  function pinsFromMarket() {
    Object.values(pins).forEach((p) => p.m.remove()); pins = {};
    S.market.agents.forEach((a) => putPin(a.place_id, a.lat, a.lng, "live", a.score?.total, a.slug));
  }

  function recolourForRun() {
    const r = S.run;
    const bySlug = Object.fromEntries(S.market.agents.map((a) => [a.slug, a]));
    if (!r || !r.disc) { Object.entries(pins).forEach(([, p]) => p.kind !== "live" && p.m.setStyle(pinStyle("live", p.score))); return; }
    const paint = (row) => {
      const a = bySlug[row.slug]; if (!a) return;
      const kind = r.shortlist.includes(row.slug) ? "short" : row.passed ? "pass" : "drop";
      putPin(a.place_id, a.lat, a.lng, kind, a.score?.total, a.slug);
    };
    if (r.replayOf || reduced || r.checked != null) { if (r.checked == null || r.checked >= r.disc.rows.length) r.disc.rows.forEach(paint); return; }
    r.checked = 0;
    const rows = [...r.disc.rows].sort((x, y) => (x.distance_km ?? 99) - (y.distance_km ?? 99));
    rows.forEach((row, i) => setTimeout(() => {
      paint(row); r.checked = i + 1;
      r.checking = { name: row.name, ok: row.passed, why: row.passed ? `score ${row.score} · ${row.distance_km} km · ${inr(row.start_price)}` : row.reasons[0] };
      if (S.view === 3) { const el = $("#checking"); if (el) el.innerHTML = checkingLine(); legend(); }
      if (i === rows.length - 1) { r.checking = null; if (S.view <= 4) render(); }
    }, 220 + i * 160));
    const c = S.cfg?.centre || [28.495, 77.0895];
    if (!radiusLayer) radiusLayer = L.circle(c, { radius: (S.cfg?.radius_km || 5) * 1000, color: css("--ink-3"), weight: 1, dashArray: "4 6", fill: false, interactive: false }).addTo(map);
  }

  function legend() {
    const L2 = $("#legend");
    const count = (k) => Object.values(pins).filter((p) => p.kind === k).length;
    const row = (k, label) => `<span><i style="background:${pinStyle(k).fillOpacity ? pinStyle(k).fillColor : "transparent"};border:1.5px solid ${pinStyle(k).color}"></i>${label}<b>${count(k)}</b></span>`;
    if (S.view >= 3 && S.run?.disc) L2.innerHTML = row("short", "Shortlisted") + row("pass", "Qualified, not shortlisted") + row("drop", "Dropped by a rule");
    else if (S.scan.running || Object.values(pins).some((p) => p.kind === "found" || p.kind === "failed"))
      L2.innerHTML = row("found", "Found, building its agent") + row("live", "Agent live") + row("failed", "Could not be read");
    else L2.innerHTML = Object.keys(pins).length ? row("live", "Business agents live") : `<span>Drag a box to choose the area</span>`;
  }

  /* ---------------------------------------------------------------- the rail */
  function stepState(n) {
    const r = S.run;
    const has = {
      1: S.saved && !S.dirty, 2: S.market.agents.length > 0 && !S.scan.running, 3: !!r?.disc, 4: !!(r && r.shortlist.length),
      5: !!(r && r.order.length && r.order.every((s) => r.threads[s].end)), 6: !!(r?.decision && (r.decision.guard !== "escalate" || r.receipt)),
      7: !!r?.receipt?.confirmed,
    };
    const sub = {
      1: S.saved ? (S.dirty ? "Changes not saved" : `${esc(S.cfg?.product || "")}`) : "Tell it what you want",
      2: S.scan.running ? `Building agents · ${Object.keys(S.scan.live).length} of ${S.scan.total || "…"}` : S.market.agents.length ? `${S.market.agents.length} agents live` : "Scan an area",
      3: r?.disc ? `${r.disc.searched} searched · ${r.disc.rows.filter((x) => x.passed).length} qualify` : r ? "Searching…" : "Send your agent",
      4: r?.shortlist.length ? `${r.shortlist.length} sellers chosen` : "",
      5: r?.order.length ? `${r.order.filter((s) => r.threads[s].end?.status === "offer").length} offers of ${r.order.length}` : "",
      6: r?.escalation && !r.receipt && r.status !== "done" ? "Needs you" : r?.decision ? ({ accept: "Accepted on its own", escalate: "You decided", none: "Nobody qualified", rejected: "You rejected" }[r.decision.guard] || "") : "",
      7: r?.receipt ? (r.receipt.confirmed ? `Paid ${inr(r.receipt.amount_inr)}` : "Not confirmed") : "",
    };
    const reachable = n <= 2 || (n === 3 && S.market.agents.length) || (r && ((n === 4 && r.shortlist.length) || (n === 5 && r.order.length) || (n === 6 && (r.decision || r.escalation)) || (n === 7 && r.mandates.length)));
    return { done: has[n], sub: sub[n], reachable, warn: n === 6 && sub[6] === "Needs you" };
  }

  function renderRail() {
    const firstOpen = [1, 2, 3, 4, 5, 6, 7].find((n) => !stepState(n).done) || 7;
    $("#steps").innerHTML = STEPS.map((name, i) => {
      const n = i + 1, st = stepState(n);
      const cls = st.done ? "done" : n === firstOpen ? "now" : "";
      return `<li><button class="step ${cls} ${st.warn ? "warn" : ""}" data-step="${n}" ${st.reachable ? "" : "disabled"} aria-current="${S.view === n}">
        <span class="dot">${st.done ? "✓" : String(n).padStart(2, "0")}</span>
        <span class="nm">${name}<span class="sub">${st.sub || ""}</span></span></button></li>`;
    }).join("");
    const done = [1, 2, 3, 4, 5, 6, 7].filter((n) => stepState(n).done).length;
    $("#bar").style.width = `${(done / 7) * 100}%`;
    const foot = $("#railFoot");
    const runOpen = S.run && ["running", "waiting"].includes(S.run.status) && !S.run.replayOf;
    const canReplay = S.last && S.last.id && !["running", "waiting"].includes(S.last.status) && (!S.run || S.run.id !== S.last.id) && !S.scan.running && !runOpen;
    foot.innerHTML = canReplay ? `<button class="btn ghost" data-act="replay">Show the last run</button><span class="quiet" style="margin:0">Real run from ${esc(when(S.last.created_at))}</span>` : "";
  }

  /* ---------------------------------------------------------------- views */
  function go(n, auto) {
    if (!auto) { S.view = n; S.lastAutoView = 0; clearTimeout(S.viewTimer); render(); return; }
    if (n <= S.view) return;
    const dwell = n === 4 && S.run?.disc && !S.run.replayOf && !reduced ? Math.max(DWELL, 1400 + S.run.disc.rows.length * 160) : DWELL;
    const wait = Math.max(0, S.lastAutoView + dwell - Date.now());
    clearTimeout(S.viewTimer);
    S.viewTimer = setTimeout(() => { if (n > S.view) { S.view = n; S.lastAutoView = Date.now(); render(); } }, wait);
  }

  const replayPill = () => S.run?.replayOf ? `<div class="replay-pill"><span class="pill info">Replay of the run from ${esc(when(S.run.replayOf))}</span></div>` : "";
  const working = (text) => `<div class="working"><span class="dots"><i></i><i></i><i></i></span><span>${esc(text)}</span><span class="secs" data-since="${S.lastLineAt}">0 s</span></div>`;
  const errBox = (m) => m ? `<div class="err">${esc(m)}</div>` : "";

  function render() {
    renderRail();
    const v = S.view;
    const showMap = v >= 2 && v <= 4;
    document.querySelector(".stage").classList.toggle("wide-evi", v === 5);
    $("#mapWrap").classList.toggle("on", showMap);
    $("#evi").style.display = showMap ? "none" : "";
    if (showMap && map && !mapVisible) {
      mapVisible = true;
      map.invalidateSize({ pan: false });
      if (S.box) map.fitBounds([[S.box[0], S.box[1]], [S.box[2], S.box[3]]], { padding: [30, 30], animate: false });
    }
    if (!showMap) mapVisible = false;
    ({ 1: v1, 2: v2, 3: v3, 4: v4, 5: v5, 6: v6, 7: v7 })[v]();
    if (showMap) { legend(); mapTools(); }
    light(v); countUp();
  }

  /* 01 Your agent */
  function v1() {
    const btn = S.saved && !S.dirty ? `<span class="done-btn">✓ Agent saved</span>` : `<button class="btn primary" data-act="save">Save my agent</button>`;
    $("#panel").innerHTML = `${replayPill()}<div class="eyebrow">01 · Your agent</div>
      <h1 class="h-hero">Tell your agent what you <em>want</em></h1>
      <p class="lede">Say it the way you'd tell a friend. Your agent turns it into <b>rules it must follow</b>, and you can change any of them.</p>
      <div class="composer"><textarea id="sentence" rows="3" placeholder="A Pixel 9 Pro 256GB under ₹1,10,000, by Saturday, pickup near CyberHub. Sealed box only, don't upsell me.">${esc($("#sentence")?.value || "")}</textarea>
        <button class="send" data-act="parse" aria-label="Read what I said" ${S.parsing ? "disabled" : ""}>
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M3 8h10M9 4l4 4-4 4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg></button></div>
      ${S.parsing ? working("Reading what you said and filling in your agent…") : S.parsedNote ? `<div class="quiet">${esc(S.parsedNote)}</div>` : ""}
      ${errBox(S.parseErr)}
      <div class="cta">${btn}</div>
      <p class="note">Your money limits and the three lists on the right are <b>checked in code</b> after every decision your agent makes. It can't talk its way past them.</p>`;
    $("#evi").innerHTML = S.cfg ? agentCard() : `<div class="working"><span class="dots"><i></i><i></i><i></i></span>Loading your agent…</div>`;
  }

  function agentCard() {
    const c = S.cfg, a = S.authority || { alone: [], ask: [], never: [] };
    const f = (k, label, type = "text", cls = "") => `<label class="${cls}">${label}<input class="inp" data-cfg="${k}" type="${type}" value="${esc(Array.isArray(c[k]) ? c[k].join(", ") : c[k])}"></label>`;
    const seg = (k, opts) => `<div class="seg" role="group">${opts.map(([v, l]) => `<button data-seg="${k}" data-val="${v}" aria-pressed="${String(c[k]) === String(v)}">${l}</button>`).join("")}</div>`;
    return `<div class="card rise"><div class="k">Your buying agent · ${esc(c.name)}</div>
      <h3 style="margin-top:6px">${esc(c.product)}</h3>
      <div class="cfg">
        ${f("product", "What", "text", "full")}
        ${f("variants_ok", "Also fine")}
        ${f("deadline", "By when")}
        ${f("area", "Where")}
        <label>Pickup or delivery${seg("pickup", [["true", "Pickup"], ["false", "Delivery"]])}</label>
        ${f("budget_inr", "Budget, never above (₹)", "number")}
        ${f("cap_inr", "Approve on its own up to (₹)", "number")}
        ${f("must_haves", "Must-haves", "text", "full")}
        ${f("deal_breakers", "Deal-breakers", "text", "full")}
        <label>How it speaks${seg("tone", [["firm", "Firm"], ["friendly", "Friendly"], ["brief", "Brief"]])}</label>
        <label>Language${seg("language", [["en", "English"], ["hinglish", "Hinglish"]])}</label>
        ${f("radius_km", "Search radius (km)", "number")}
        ${f("min_score", "Lowest agent score it talks to", "number")}
        <label class="full">Pays with<input class="inp" value="${esc(c.payment)}" disabled></label>
      </div></div>
      <div class="card rise" style="animation-delay:.1s"><div class="k">What it may do</div>
      <div class="auth">
        <div class="ok"><div class="k">Does alone</div><ul>${a.alone.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
        <div class="ask"><div class="k">Asks you first</div><ul>${a.ask.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
        <div class="no"><div class="k">Never</div><ul>${a.never.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
      </div></div>`;
  }

  /* 02 The market */
  function v2() {
    const m = S.market, sc = S.scan, live = Object.keys(sc.live).length, failed = Object.keys(sc.failed).length;
    let cta;
    if (sc.running) cta = `<span class="done-btn" style="color:var(--blue);border-color:color-mix(in srgb,var(--blue) 45%,transparent)">Building agents · ${live + failed} of ${sc.total || "…"}</span>`;
    else if (m.agents.length && !S.run) cta = `<button class="btn primary" data-act="send">Send my agent</button><button class="btn ghost" data-act="scan">Re-scan this area</button>`;
    else if (m.agents.length) cta = `<span class="done-btn">✓ ${m.agents.length} agents live</span><button class="btn ghost" data-act="scan">Re-scan this area</button>`;
    else cta = `<button class="btn primary" data-act="scan">Scan this area</button>`;
    const sf = sc.running || sc.done ? { found: sc.total, live, failed } : { found: m.scan?.found, live: m.agents.length, failed: m.scan?.failed };
    $("#panel").innerHTML = `${replayPill()}<div class="eyebrow">02 · The market</div>
      <h1 class="h-hero">Every shop gets its own <em>agent</em></h1>
      <p class="lede">We read each real business from <b>its listing, its reviews, how often it shows up in local search, and its website</b>, then build an agent that can answer for it.</p>
      <div class="field-row"><label for="cat">What kind of business</label><input class="inp" id="cat" value="${esc(m.scan?.category || "smartphone store")}" ${sc.running ? "disabled" : ""}></div>
      <div class="field-row"><label for="areaName">Area name</label><input class="inp" id="areaName" value="${esc(m.scan?.area || S.cfg?.area || "DLF Phase 2, Gurgaon")}" ${sc.running ? "disabled" : ""}></div>
      ${m.scan && !sc.running ? `<div class="quiet">Scanned ${esc(ago(m.age))} · ${num(m.agents.length)} agents · ${esc(m.scan.area)}</div>` : ""}
      <div class="stats c3">
        <div><b>${count(sf.found, "found" + (m.scan?.id || ""))}</b><span>Businesses found</span><small>Google listings in the box</small></div>
        <div><b style="color:var(--accent)">${sc.running ? num(sf.live) : count(sf.live, "live" + (m.scan?.id || ""))}</b><span>Agents live</span><small>each with an agent card</small></div>
        <div><b ${sf.failed ? 'style="color:var(--red)"' : ""}>${num(sf.failed || 0)}</b><span>Could not be read</span><small>named below</small></div>
      </div>
      <div class="cta">${cta}</div>
      ${sc.running || sc.lines.length ? `<div class="log">${sc.lines.slice(-4).map((l, i, arr) => `<div class="ln ${i === arr.length - 1 ? "last" : ""}"><b>${esc(l.agent)}</b><span>${esc(l.text)}</span></div>`).join("")}</div>` : ""}
      ${sc.running ? working("Building agents") : ""}
      ${Object.values(sc.failed).length ? `<div class="note">${Object.values(sc.failed).map((f) => `<b>${esc(f.name)}</b>: ${esc(f.reason)}`).join("<br>")}</div>` : ""}
      ${errBox(sc.err)}
      <p class="note">Stock and how far a shop will move on price are <b>simulated</b> and labelled so. No public source has them; a shop's own agent would.</p>`;
  }

  function mapTools() {
    const t = $("#mapTools"), hint = S.drawing ? `<span class="pill info map-hint">Drag across the map to draw the area</span>` : "";
    t.innerHTML = S.view === 2 && !S.scan.running ? `${hint}<button class="btn ghost" data-act="draw">${S.drawing ? "Cancel" : "Redraw area"}</button>` : "";
  }

  /* 03 Discovery */
  function v3() {
    const r = S.run;
    if (!r) {
      $("#panel").innerHTML = `<div class="eyebrow">03 · Discovery</div><h1 class="h-hero">Send your agent to <em>shop</em></h1>
        <p class="lede">It asks the registry who sells <b>${esc(S.cfg?.product || "")}</b> near ${esc(S.cfg?.area || "")}, checks each agent against your rules, and talks to the best.</p>
        <div class="cta">${S.market.agents.length ? `<button class="btn primary" data-act="send">Send my agent</button>` : `<span class="quiet">Build the market first.</span>`}</div>${errBox(S.err)}`;
      return;
    }
    const d = r.disc;
    $("#panel").innerHTML = `${replayPill()}<div class="eyebrow">03 · Discovery</div>
      <h1 class="h-hero">Your agent is <em>looking</em></h1>
      ${d ? `<div class="stats c3"><div><b>${count(d.searched, "ds" + r.id)}</b><span>Agents asked</span><small>in the registry</small></div>
        <div><b>${count(d.matched, "dm" + r.id)}</b><span>List the product</span><small>matched on "${esc(d.terms?.join(" ") || "")}"</small></div>
        <div><b style="color:var(--green)">${num(d.rows.filter((x) => x.passed).length)}</b><span>Pass your rules</span><small>distance, score, price</small></div></div>` : ""}
      <div class="log">${r.lines.map((l, i, arr) => `<div class="ln ${i === arr.length - 1 ? "last" : ""}"><b>${esc(l.agent)}</b><span>${esc(l.text)}</span></div>`).join("")}</div>
      <div id="checking">${checkingLine()}</div>
      ${r.status === "running" && !r.shortlist.length ? working("Searching") : ""}
      ${d ? `<p class="note">On the map: <b>green</b> passed every rule, <b>grey</b> dropped by one. Tap any pin for its record.</p>` : ""}
      ${r.errors.map(errBox).join("")}`;
    recolourForRun();
  }

  function checkingLine() {
    const c = S.run?.checking; if (!c) return "";
    return `<div class="check ${c.ok ? "ok" : "no"}"><span class="mark">${c.ok ? "✓" : "×"}</span><span><b>${esc(c.name)}</b><small>${esc(c.why)}</small></span><span class="secs">${S.run.checked} of ${S.run.disc.rows.length}</span></div>`;
  }

  /* 04 Shortlist */
  function v4() {
    const r = S.run, d = r?.disc;
    if (!d) return;
    const bySlug = Object.fromEntries(S.market.agents.map((a) => [a.slug, a]));
    const short = d.rows.filter((x) => r.shortlist.includes(x.slug));
    const dropped = d.rows.filter((x) => !x.passed);
    const qualifiedOut = d.rows.filter((x) => x.passed && !r.shortlist.includes(x.slug));
    const chips = (a) => a ? ["profile", "trust", "visibility", "catalogue"].map((k) => {
      const p = a.score?.parts?.[k]; if (!p) return "";
      const cls = p.state === "not_scanned" ? "ns" : p.state === "measured" ? "" : "inferred";
      return `<span class="chip sm ${cls}">${k} ${p.value == null ? "<i>not read</i>" : num(p.value)}</span>`;
    }).join("") : "";
    const row = (x, i, drop) => `<div class="row row-hover ${drop ? "drop" : ""}" data-slug="${esc(x.slug)}">
      <span class="rk">${drop ? "—" : String(i + 1).padStart(2, "0")}</span>
      <div><div class="nm">${esc(x.name)}</div>
        <div class="why">${drop ? esc(x.reasons.join(" · ")) : `${esc(x.reasons[0])} · ${x.distance_km ?? "?"} km · starts at ${inr(x.start_price)} <i style="font-style:normal;color:var(--ink-3)">(${x.price_state === "measured" ? "its website" : "list price, store hasn't published one"})</i>`}</div>
        ${drop ? "" : `<div class="chips">${chips(bySlug[x.slug])}</div>`}</div>
      <div class="num">${x.score ?? "—"}<small>agent score</small></div></div>`;
    $("#panel").innerHTML = `${replayPill()}<div class="eyebrow">04 · Shortlist</div>
      <h1 class="h-hero">${short.length} made the <em>shortlist</em></h1>
      <p class="lede">Ranked on <b>agent score, price against your budget, and distance</b>. Your agent will talk to these at the same time.</p>
      <div class="rows">${short.map((x, i) => row(x, i, false)).join("")}</div>
      ${qualifiedOut.length ? `<p class="quiet">${qualifiedOut.length} more passed every rule but ranked lower.</p>` : ""}
      ${dropped.length ? `<button class="linkbtn" data-act="dropped">${S.showDropped ? "Hide" : "See all"} ${dropped.length} dropped</button>` : ""}
      ${S.showDropped ? `<div class="rows">${dropped.map((x) => row(x, 0, true)).join("")}</div>` : ""}
      <div class="keyrow"><span><i style="background:var(--green)"></i>solid: measured</span><span><i style="background:var(--accent)"></i>dashed: estimated</span><span><i style="background:var(--ink-3)"></i>dotted: not read</span></div>`;
    recolourForRun();
  }

  /* 05 Conversations */
  function v5() {
    const r = S.run;
    if (!r) return;
    const offers = r.order.filter((s) => r.threads[s].end?.status === "offer").length;
    const live = r.order.filter((s) => !r.threads[s].end).length;
    $("#panel").innerHTML = `${replayPill()}<div class="eyebrow">05 · Conversations</div>
      <h1 class="h-hero">Agents <em>negotiating</em> with agents</h1>
      <p class="lede">Your agent asks each seller's agent: <b>have it, when, what price, what terms</b>. Then it pushes on price. Every message is a real A2A call.</p>
      <div class="stats c3"><div><b style="color:var(--blue)">${live}</b><span>Talking</span></div>
        <div><b style="color:var(--green)">${offers}</b><span>Offers</span></div>
        <div><b>${r.order.length - live - offers}</b><span>Declined</span></div></div>
      ${live ? working("Talking") : ""}
      <p class="note">Tap <b>Show the A2A message</b> on any reply to see exactly what crossed the wire.</p>`;
    $("#evi").innerHTML = `<div class="threads">${r.order.map((slug) => thread(r.threads[slug])).join("")}</div>`;
    document.querySelectorAll(".thread .turns").forEach((el) => { el.scrollTop = el.scrollHeight; });
  }

  function thread(t) {
    const e = t.end;
    const pill = !e ? `<span class="pill info live">Talking</span>` : e.status === "offer" ? `<span class="pill ok">Offer ${inr(e.best_quote)}</span>`
      : e.status === "declined" ? `<span class="pill warn">Declined</span>` : `<span class="pill bad">No answer</span>`;
    return `<article class="thread"><header><div class="nm">${esc(t.name)}</div><div>${pill}</div></header>
      <div class="turns">${t.turns.map((u, i) => bubble(t.slug, u, i)).join("")}
      ${!e && S.run?.status === "running" ? `<div class="bub ${t.turns.at(-1)?.from === "buyer" ? "them" : "me"} typing"><span class="dots"><i></i><i></i><i></i></span><span>${t.turns.at(-1)?.from === "buyer" ? "Seller replying" : "Thinking"}</span></div>` : ""}
      ${e?.decline_reason ? `<div class="quiet">${esc(e.decline_reason)}</div>` : ""}</div></article>`;
  }

  function bubble(slug, u, i) {
    const me = u.from === "buyer", key = `${slug}:${i}`;
    const amt = me ? (u.offer_inr ? `Offers <span class="amt">${inr(u.offer_inr)}</span>` : "") : (u.quote_inr ? `<span class="amt">${inr(u.quote_inr)}</span>${u.price_state === "estimated" ? " · list price" : ""}` : "");
    return `<div class="bub ${me ? "me" : "them"} ${u.error ? "bad" : ""} ${fresh("b:" + key) && !S.run?.replayOf ? "rise" : ""}"><div class="who"><span>${me ? "Your agent" : "Seller"}</span><span>${u.round === "you" ? "your counter" : u.round ? "R" + esc(u.round) : ""}</span></div>
      ${esc(u.text)}${amt ? `<div style="margin-top:6px;font-size:12.5px;color:var(--ink-2)">${amt}</div>` : ""}
      ${u.wire ? `<button class="wire-btn" data-wire="${esc(key)}">${S.wireOpen.has(key) ? "Hide" : "Show"} the A2A message</button>${S.wireOpen.has(key) ? `<pre class="wire">${esc(JSON.stringify(u.wire, null, 2))}</pre>` : ""}` : ""}</div>`;
  }

  /* 06 Decision */
  function v6() {
    const r = S.run, d = r?.decision;
    if (!r || (!d && !r.escalation)) return;
    const w = r.escalation?.winner || d?.winner;
    const g = d?.guard;
    const waiting = r.escalation && r.status === "waiting" && !r.receipt && g !== "rejected";
    const resolving = r.escalation && r.status === "running" && !r.receipt;
    const head = g === "accept" ? `Your agent <em>accepted</em> ${inr(w?.best_quote)}` : g === "none" ? `Nobody <em>qualified</em>`
      : g === "rejected" ? `You <em>rejected</em> the deal` : waiting || resolving ? `Your agent needs <em>you</em>` : `You <em>approved</em> the deal`;
    $("#panel").innerHTML = `${replayPill()}<div class="eyebrow">06 · Decision</div>
      <h1 class="h-hero">${head}</h1>
      ${w ? `<div class="stats"><div class="wide"><b>${count(w.best_quote, "best" + r.id + w.best_quote, "inr")}</b><span>Best price · ${esc(w.name)}</span></div>
        <div><b class="sm">${inr(S.cfg?.cap_inr)}</b><span>Your auto-approve limit</span><small>budget ${inr(S.cfg?.budget_inr)}</small></div>
        <div><b class="sm txt">${esc(w.ready_by || "—")}</b><span>Ready</span></div></div>` : ""}
      ${d?.why ? `<p class="lede">${esc(d.why)}</p>` : ""}
      ${d?.guard_why ? `<p class="note">${esc(d.guard_why)}</p>` : ""}
      ${waiting ? `<div class="esc"><div class="k">Asks you first</div><p>${esc(r.escalation.why)}</p>
          ${r.escalation.recommendation ? `<p style="color:var(--ink-2)">${esc(r.escalation.recommendation)}</p>` : ""}
          <div class="cta" style="margin-top:14px"><button class="btn primary" data-act="approve">Approve ${inr(w?.best_quote)}</button>
            <button class="btn ghost" data-act="counter">Counter</button><button class="btn ghost" data-act="reject">Reject</button></div>
          ${S.counterOpen ? `<div class="counter-row"><input class="inp" id="counterAmt" type="number" placeholder="Your price, ₹" value="${Math.min(S.cfg?.cap_inr || 0, (w?.best_quote || 0) - 1000)}"><button class="btn ghost" data-act="sendCounter">Send counter</button></div>` : ""}
        </div>` : ""}
      ${resolving ? working(`Taking your answer to ${w?.name || "the seller"}…`) : r.status === "running" && !waiting ? working(r.lines.at(-1)?.text || "Working") : ""}
      ${d?.recommendation && g === "none" ? `<p class="lede">${esc(d.recommendation)}</p>` : ""}
      ${r.errors.map(errBox).join("")}`;
    const others = Object.fromEntries((d?.others || []).map((o) => [o.slug, o.why_not]));
    $("#evi").innerHTML = `<div class="lane-h"><span>Every offer, against your setup</span><b>${r.order.length} sellers</b></div>
      <div class="rows">${r.order.map((slug) => { const t = r.threads[slug], e = t.end || {}; const win = w && slug === w.slug;
        return `<div class="row" aria-current="${win}" style="${win ? "background:color-mix(in srgb,var(--accent) 10%,transparent);box-shadow:inset 2px 0 0 var(--accent);padding-left:12px" : ""}">
          <span class="rk">${win ? "★" : ""}</span><div><div class="nm">${esc(t.name)}</div>
          <div class="why">${win ? "Chosen" : esc(others[slug] || (e.status === "declined" ? e.decline_reason || "Declined" : e.status === "no_answer" ? "Did not answer" : ""))}</div>
          ${e.ready_by ? `<div class="why" style="color:var(--ink-3)">Ready ${esc(e.ready_by)}${e.terms?.length ? " · " + esc(e.terms.join(", ")) : ""}</div>` : ""}</div>
          <div class="num">${e.best_quote ? inr(e.best_quote) : "—"}<small>${e.status === "offer" ? "final offer" : esc(e.status || "")}</small></div></div>`; }).join("")}</div>`;
  }

  /* 07 Payment */
  function v7() {
    const r = S.run;
    if (!r) return;
    const rc = r.replayOf || reduced || (r.shown || 0) >= 3 ? r.receipt : null;  // the receipt lands after the last signature
    $("#panel").innerHTML = `${replayPill()}<div class="eyebrow">07 · Payment</div>
      <h1 class="h-hero">${rc?.confirmed ? `Reserved. <em>No real money</em> moved.` : rc || (r.status !== "running" && !r.replayOf) ? `The store did <em>not</em> confirm` : `Signing the <em>mandates</em>`}</h1>
      ${rc ? `<div class="stats"><div class="wide"><b style="color:var(--green)">${count(rc.amount_inr, "paid" + r.id, "inr")}</b><span>${esc(rc.product)}</span></div>
        <div><b class="sm txt">${esc(rc.merchant)}</b><span>Seller</span></div>
        <div><b class="sm txt">${esc(rc.ready_by || "—")}</b><span>Ready for pickup</span></div></div>
        <p class="lede">${esc(rc.text || "")}</p>
        ${rc.reservation_code ? `<p class="quiet">Reservation <span class="mono">${esc(rc.reservation_code)}</span> · ${rc.human_approved ? "approved by you" : "approved by your agent, inside your limit"}</p>` : ""}
        <p class="note">${esc(rc.note || "No real money moved.")} The signatures are real; the card is a demo card.</p>` : r.status === "running" || r.replayOf ? working("Signing") : ""}
      ${r.errors.map(errBox).join("")}
      ${r.status !== "running" && rc ? `<div class="cta"><button class="btn ghost" data-act="again">Shop again</button></div>` : ""}
      ${!rc && r.status !== "running" && !r.replayOf ? `<p class="note">The store did not confirm, so nothing was reserved. Your agent is waiting for you on the decision.</p>
        ${r.status === "waiting" ? `<div class="cta"><button class="btn primary" data-act="toDecision">Back to the decision</button></div>` : ""}` : ""}`;
    const kinds = [["IntentMandate", "Intent", "What you want and your limits"], ["CartMandate", "Cart", "This item, this store, this price"], ["PaymentMandate", "Payment", "Pay this store this amount"]];
    const shown = r.replayOf || reduced ? r.mandates.length : Math.min(r.mandates.length, r.shown || 0);
    const got = Object.fromEntries(r.mandates.slice(0, shown).map((m) => [m.kind, m.mandate]));
    const rcShown = rc;
    $("#evi").innerHTML = `<div class="lane-h" style="max-width:560px"><span>Signed mandates, sent over A2A</span><b>AP2-style</b></div><div class="mchain" style="margin-top:12px">
      ${kinds.map(([k, label, d], i) => { const m = got[k], p = m?.payload || {};
        return `${i ? `<div class="join"></div>` : ""}<div class="node ${m ? "done" : i === shown ? "now" : ""} ${m && fresh("m:" + p.id) ? "rise stamp" : ""}">
          <div class="k">${m ? "✓ signed" : "waiting"} · ${label} mandate</div><div class="h">${d}</div>
          ${m ? `<div class="kv">${p.amount_inr ? `<span>Amount</span><b>${inr(p.amount_inr)}</b>` : ""}${p.budget_inr ? `<span>Budget</span><b>${inr(p.budget_inr)}</b>` : ""}${p.auto_approve_cap_inr ? `<span>Auto-approve up to</span><b>${inr(p.auto_approve_cap_inr)}</b>` : ""}${p.merchant ? `<span>Store</span><b>${esc(p.merchant)}</b>` : ""}${p.method ? `<span>Method</span><b>${esc(p.method)}</b>` : ""}<span>ID</span><b>${esc(p.id)}</b></div>
          <div class="sig">${esc(m.alg)} · ${esc(String(m.signature).slice(0, 24))}…</div>` : ""}</div>`; }).join("")}
      ${rcShown ? `<div class="join"></div><div class="node ${rc.confirmed ? "done receipt" : ""} ${fresh("rc:" + r.id) ? "rise stamp" : ""}"><div class="k">${rc.confirmed ? "✓ confirmed" : "refused"} · ${esc(rc.merchant)}'s agent</div>
        <div class="h">${rc.confirmed ? "Checked the signature and reserved one unit" : esc(rc.text)}</div>
        ${rc.wire ? `<button class="wire-btn" data-wire="pay">${S.wireOpen.has("pay") ? "Hide" : "Show"} the A2A message</button>${S.wireOpen.has("pay") ? `<pre class="wire">${esc(JSON.stringify(rc.wire, null, 2))}</pre>` : ""}` : ""}</div>` : ""}
      </div>`;
  }

  /* ---------------------------------------------------------------- the record drawer */
  function openRecord(pid) {
    const a = S.market.agents.find((x) => x.place_id === pid);
    const sc = S.scan.found[pid];
    const dr = $("#drawer");
    if (!a) {
      const f = S.scan.failed[pid];
      dr.innerHTML = `<button class="x" data-act="close" aria-label="Close">×</button><div class="eyebrow">Business</div>
        <h2 class="h-sec">${esc(sc?.name || "Business")}</h2><p class="lede">${esc(sc?.address || "")}</p>
        ${f ? `<div class="err">Could not be read: ${esc(f.reason)}</div>` : working("Building its agent")}`;
    } else {
      const parts = ["profile", "trust", "visibility", "catalogue"].map((k) => {
        const p = a.score?.parts?.[k] || {};
        const pill = p.state === "measured" ? `<span class="pill ok">measured</span>` : p.state === "estimated" ? `<span class="pill info">estimated</span>` : `<span class="pill mute">not read</span>`;
        return `<div class="part"><div class="top"><span class="nm">${k}</span><span style="display:flex;gap:10px;align-items:center">${pill}<b style="font-weight:300;font-size:20px">${p.value == null ? "—" : num(p.value)}</b></span></div>
          ${p.value != null ? `<div class="bar ${p.state === "estimated" ? "est" : ""}"><i style="width:${p.value}%"></i></div>` : ""}
          <div class="d">${esc(p.detail || "")}</div>${p.proxy ? `<div class="px">Stand-in: ${esc(p.proxy)}</div>` : ""}<div class="px">Source: ${esc(p.source || "")}</div></div>`;
      }).join("");
      dr.innerHTML = `<button class="x" data-act="close" aria-label="Close">×</button><div class="eyebrow">Business agent</div>
        <h2 class="h-sec">${esc(a.name)}</h2><p class="quiet" style="margin-top:6px">${esc(a.address)}</p>
        <div class="big">${a.score?.total ?? "—"}<small>agent score · ${esc(a.score?.total_basis || "")}</small></div>
        <div style="margin-top:18px">${parts}</div>
        <div class="part"><div class="top"><span class="nm">Starting price</span><b style="font-weight:300;font-size:20px">${inr(a.start_price)}</b></div>
          <div class="d">${a.price_state === "measured" ? `<span class="pill ok">measured</span>` : `<span class="pill info">estimated</span>`} ${esc(a.price_source || "")}</div></div>
        <div class="part"><div class="top"><span class="nm">Stock</span><b style="font-weight:300;font-size:20px">${num(a.sim?.stock_units)}</b></div>
          <div class="d"><span class="chip sm sim">simulated</span> ${esc(a.sim?.source || "")}</div></div>
        <div class="cta">${/^https:\/\//.test(a.maps_url || "") ? `<a class="btn ghost" href="${esc(a.maps_url)}" target="_blank" rel="noopener">Open on Google</a>` : ""}
          <a class="btn ghost" href="${esc(a.agent_card_url)}" target="_blank" rel="noopener">Agent card</a></div>`;
    }
    dr.classList.add("open"); dr.setAttribute("aria-hidden", "false");
  }
  const closeDrawer = () => { $("#drawer").classList.remove("open"); $("#drawer").setAttribute("aria-hidden", "true"); };

  /* ---------------------------------------------------------------- run events */
  function onRun(ev) {
    const r = S.run; if (!r) return;
    if (ev.seq != null) { if (ev.seq <= r.seq) return; r.seq = ev.seq; }
    const line = (agent, text) => { r.lines.push({ agent, text }); S.lastLineAt = Date.now(); };
    switch (ev.type) {
      case "run": r.id = ev.id; break;
      case "step": line(ev.agent || "Your agent", ev.text); break;
      case "discovered": r.disc = ev; line("Your agent", `${ev.searched} agents asked; ${ev.matched} list it; ${ev.rows.filter((x) => x.passed).length} pass your rules.`); break;
      case "shortlist": r.shortlist = ev.rows.map((x) => x.slug); r.order = [...r.shortlist];
        ev.rows.forEach((x) => { r.threads[x.slug] = { slug: x.slug, name: x.name, turns: [], end: null }; }); go(4, true); break;
      case "turn": { const t = r.threads[ev.slug]; if (t) t.turns.push(ev); if (ev.round !== "you") go(5, true); break; }
      case "turn_error": { const t = r.threads[ev.slug]; if (t) t.turns.push({ from: "buyer", text: ev.text, round: "", error: true }); break; }
      case "thread_end": { const t = r.threads[ev.slug]; if (t) t.end = ev; break; }
      case "decision": r.decision = ev; if (ev.guard !== "escalate") r.escalation = null; go(6, true); break;
      case "escalation": r.escalation = ev; r.status = "waiting"; S.counterOpen = false;
        if (r.decision) r.decision.winner = ev.winner; go(6, true); break;
      case "mandate": r.mandates = r.mandates.filter((m) => m.kind !== ev.kind).concat(ev); go(7, true);
        if (!r.replayOf && !r.ticking) { r.ticking = true; r.shown = r.shown || 0;
          const tick = () => { if (r.shown < r.mandates.length) { r.shown++; if (S.view === 7) render(); }
            if (r.shown < 3) setTimeout(tick, 750); else r.ticking = false; };
          setTimeout(tick, 400); }
        break;
      case "receipt": r.receipt = ev; go(7, true); break;
      case "error": r.errors.push(ev.message); break;
      case "status": r.status = ev.status; r.spend = ev.spend_usd; break;
    }
    if (ev.type === "discovered" && S.view < 3) go(3, true);
    render();
  }

  async function sendAgent() {
    S.err = ""; closeDrawer();
    if (S.dirty) await saveAgent(true);
    S.run = newRun(null, null); S.wireOpen.clear(); S.showDropped = false;
    if (radiusLayer) { radiusLayer.remove(); radiusLayer = null; }
    S.view = 3; S.lastAutoView = Date.now(); render();
    try { await stream("/api/run/stream", { method: "POST", body: "{}" }, onRun); }
    catch (e) {
      if (e.status === 409 && e.body?.detail?.running) return attach(e.body.detail.running, false);
      S.run = null; S.err = e.message; render();
    }
    await refreshLast(); render();
  }

  async function attach(id, isReplay, createdAt) {
    S.run = newRun(id, isReplay ? createdAt : null);
    if (isReplay) {
      const data = await api(`/api/run/${id}/events`);
      S.view = 3;
      data.events.forEach((ev) => onRun({ ...ev }));
      S.run.status = data.status;
      clearTimeout(S.viewTimer);
      S.view = S.run.receipt ? 7 : S.run.decision || S.run.escalation ? 6 : S.run.order.length ? 5 : 3;
      render(); return;
    }
    S.view = 3; render();
    try { await stream(`/api/run/${id}/live?since=0`, { method: "GET" }, onRun); } catch (e) { S.err = e.message; }
    render();
  }

  async function resolve(action, counter) {
    const r = S.run; if (!r?.id) return;
    r.status = "running"; S.counterOpen = false; render();
    try {
      await stream(`/api/run/${r.id}/resolve`, { method: "POST", body: JSON.stringify({ action, counter_inr: counter ?? null }) }, onRun);
    } catch (e) { r.errors.push(e.message); r.status = "waiting"; }
    await refreshLast(); render();
  }

  /* ---------------------------------------------------------------- scan */
  async function scan() {
    closeDrawer();
    const box = S.box || DEFAULT_BOX;
    const category = $("#cat")?.value || "smartphone store", area = $("#areaName")?.value || "";
    Object.values(pins).forEach((p) => p.m.remove()); pins = {};
    setBox(box, true);
    S.scan = { running: true, lines: [], found: {}, live: {}, failed: {}, total: 0, err: "", done: null };
    S.run = null; render();
    try {
      await stream("/api/scan/stream", { method: "POST", body: JSON.stringify({ category, area, box }) }, (ev) => {
        const sc = S.scan;
        if (ev.type === "step") { if (!ev.place_id) sc.lines.push(ev); }
        else if (ev.type === "found") { sc.total = ev.of; sc.found[ev.place.place_id] = ev.place; putPin(ev.place.place_id, ev.place.lat, ev.place.lng, "found"); }
        else if (ev.type === "market_read") {
          const lp = ev.list_price?.list_price_inr;
          sc.lines.push({ agent: "Insights", text: `${ev.visibility.monthly_searches ? num(ev.visibility.monthly_searches) + " searches a month for “" + ev.visibility.keyword + "”" : "Search volume not available"}; ${ev.visibility.ranked} shops rank in local results.${lp ? " Today's list price: " + inr(lp) + "." : ""}` });
        } else if (ev.type === "agent_live") { const m = ev.merchant; sc.live[m.place_id] = m; putPin(m.place_id, m.lat, m.lng, "live", m.score?.total, m.slug);
          S.market.agents = S.market.agents.filter((x) => x.place_id !== m.place_id).concat(m); }
        else if (ev.type === "store_failed") { sc.failed[ev.place_id] = ev; const f = sc.found[ev.place_id]; if (f) putPin(ev.place_id, f.lat, f.lng, "failed"); }
        else if (ev.type === "done") { sc.done = ev; sc.lines.push({ agent: "Presence", text: ev.message }); }
        else if (ev.type === "error") { sc.err = ev.message; }
        render();
      });
    } catch (e) { S.scan.err = e.message; }
    S.scan.running = false;
    await loadMarket();
    if (!S.scan.err && S.scan.done?.live) Object.values(pins).forEach((p) => p.kind === "failed" || p.m.setStyle(pinStyle("live", p.score)));
    render();
  }

  /* ---------------------------------------------------------------- your agent */
  function readCard() {
    document.querySelectorAll("[data-cfg]").forEach((el) => {
      const k = el.dataset.cfg, v = el.value;
      if (["budget_inr", "cap_inr", "min_score"].includes(k)) S.cfg[k] = parseInt(v || "0", 10);
      else if (k === "radius_km") S.cfg[k] = parseFloat(v || "5");
      else if (["variants_ok", "must_haves", "deal_breakers"].includes(k)) S.cfg[k] = v.split(",").map((x) => x.trim()).filter(Boolean);
      else S.cfg[k] = v;
    });
  }

  async function saveAgent(quiet) {
    if (!S.cfg) return;
    if (S.view === 1) readCard();
    try {
      const out = await api("/api/agent", { method: "PUT", body: JSON.stringify(S.cfg) });
      S.cfg = out.config; S.authority = out.authority; S.saved = true; S.dirty = false;
      if (!quiet) { S.view = 2; }
    } catch (e) { S.parseErr = "Could not save: " + e.message; }
    render();
  }

  async function parseSentence() {
    const s = $("#sentence")?.value.trim();
    if (!s || S.parsing) return;
    S.parsing = true; S.parseErr = ""; S.parsedNote = ""; S.lastLineAt = Date.now(); render();
    try {
      const out = await api("/api/agent/parse", { method: "POST", body: JSON.stringify({ sentence: s }) });
      S.cfg = out.config; S.authority = out.authority; S.saved = true; S.dirty = false;
      S.parsedNote = "Filled in from what you said and saved. Change anything on the right.";
    } catch (e) { S.parseErr = e.message; }
    S.parsing = false; render();
  }

  /* ---------------------------------------------------------------- loading */
  async function loadMarket() {
    const m = await api("/api/market");
    S.market = { scan: m.scan, agents: m.agents, age: m.age_minutes };
    if (m.scan?.box) setBox(m.scan.box, true); else if (!S.box) setBox(DEFAULT_BOX, true);
    if (!S.scan.running) pinsFromMarket();
  }
  async function refreshLast() { try { S.last = await api("/api/runs/last"); } catch { S.last = null; } }

  async function boot() {
    initMap();
    try {
      const [agent, me] = await Promise.all([api("/api/agent"), api("/api/me").catch(() => ({})), loadMarket(), refreshLast()]);
      S.cfg = agent.config; S.authority = agent.authority; S.saved = agent.saved;
      if (me.gate && me.name) $("#who").innerHTML = `Signed in as ${esc(me.name)} · <button data-act="signout">Sign out</button>`;
    } catch (e) { S.err = e.message; }
    S.view = !S.saved ? 1 : 2;
    render();
    if (S.last?.id && (S.last.status === "running" || S.last.status === "waiting")) attach(S.last.id, false);
  }

  /* ---------------------------------------------------------------- input */
  document.addEventListener("click", (e) => {
    const step = e.target.closest(".step");
    if (step && !step.disabled) { go(+step.dataset.step, false); return; }
    const seg = e.target.closest("[data-seg]");
    if (seg) { readCard(); const k = seg.dataset.seg; S.cfg[k] = k === "pickup" ? seg.dataset.val === "true" : seg.dataset.val; S.dirty = true; render(); return; }
    const wire = e.target.closest("[data-wire]");
    if (wire) { const k = wire.dataset.wire; S.wireOpen.has(k) ? S.wireOpen.delete(k) : S.wireOpen.add(k); render(); return; }
    const row = e.target.closest(".row[data-slug]");
    if (row) { const a = S.market.agents.find((x) => x.slug === row.dataset.slug); if (a) openRecord(a.place_id); return; }
    const act = e.target.closest("[data-act]")?.dataset.act;
    if (!act) return;
    if (act === "save") saveAgent(false);
    else if (act === "parse") parseSentence();
    else if (act === "scan") scan();
    else if (act === "send") sendAgent();
    else if (act === "draw") { S.drawing = !S.drawing; S.drawing ? map.dragging.disable() : map.dragging.enable(); document.body.classList.toggle("drawing", S.drawing); render(); }
    else if (act === "dropped") { S.showDropped = !S.showDropped; render(); }
    else if (act === "approve") resolve("approve");
    else if (act === "counter") { S.counterOpen = !S.counterOpen; render(); }
    else if (act === "sendCounter") { const v = parseInt($("#counterAmt")?.value || "0", 10); if (v > 0) resolve("counter", v); }
    else if (act === "reject") resolve("reject");
    else if (act === "close") closeDrawer();
    else if (act === "replay") attach(S.last.id, true, S.last.created_at);
    else if (act === "toDecision") go(6);
    else if (act === "signout") fetch("/api/logout", { method: "POST" }).then(() => location.reload());
    else if (act === "again") { S.run = null; S.view = 3; if (radiusLayer) { radiusLayer.remove(); radiusLayer = null; } pinsFromMarket(); refreshLast().then(render); }
  });
  document.addEventListener("input", (e) => { if (e.target.matches("[data-cfg]")) { S.dirty = true; renderRail(); const b = $(".panel .cta"); if (b && !b.querySelector(".primary")) b.innerHTML = `<button class="btn primary" data-act="save">Save my agent</button>`; } });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { if ($("#drawer").classList.contains("open")) closeDrawer(); else if (S.drawing) { S.drawing = false; map.dragging.enable(); document.body.classList.remove("drawing"); render(); } }
    if (e.key === "Enter" && !e.shiftKey && e.target.id === "sentence") { e.preventDefault(); parseSentence(); }
  });
  setInterval(() => document.querySelectorAll(".secs").forEach((el) => { el.textContent = `${Math.round((Date.now() - S.lastLineAt) / 1000)} s`; }), 1000);

  boot();
})();
