/* Agent Market: a play in four acts on one screen. The server streams; this file only draws what it is told. */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const inr = (n) => (n == null || isNaN(n) ? "—" : "₹" + Math.round(n).toLocaleString("en-IN"));
  const num = (n) => (n == null ? "—" : Math.round(n).toLocaleString("en-IN"));
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const when = (iso) => { try { return new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }); } catch { return ""; } };
  const day = (iso) => { try { return new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short" }); } catch { return ""; } };
  const ago = (m) => m == null ? "" : m < 2 ? "just now" : m < 60 ? `${m} min ago` : m < 60 * 24 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const ACTS = ["You", "The street", "The deal", "What it means"];
  const DWELL = 3200;

  const S = {
    act: 1, lastAuto: 0, actTimer: null, me: null,
    cfg: null, authority: null, saved: false, dirty: false, parsing: false, parsedNote: "", parseErr: "", stamped: new Set(),
    market: { scan: null, agents: [], age: null },
    scan: { running: false, lines: [], found: {}, live: {}, failed: {}, total: 0, err: "", done: null },
    box: null, drawing: false, boardAll: false,
    run: null, last: null, err: "", view: null,
    lanesOpen: new Set(), wireOpen: new Set(), counterOpen: false, lastLineAt: Date.now(),
  };
  S.seen = new Set();
  const fresh = (key) => { if (S.seen.has(key)) return false; S.seen.add(key); return true; };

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
  const TINTS = { 1: ["111,147,255", "150,110,255"], 2: ["82,201,143", "111,147,255"], 3: ["111,147,255", "240,166,60"], 4: ["82,201,143", "142,166,255"] };
  function light(a) { const [x, y] = TINTS[a]; const st = document.documentElement.style;
    st.setProperty("--wash-1", `rgba(${x},.16)`); st.setProperty("--wash-2", `rgba(${y},.10)`); }

  const newRun = (id, replayOf, cfg) => ({ id, status: "running", replayOf, cfg, lines: [], disc: null, shortlist: [], threads: {}, order: [],
    decision: null, escalation: null, mandates: [], receipt: null, errors: [], seq: -1, t0: null, tDecide: null, tDone: null, floorReady: false });

  /* ---------------------------------------------------------------- network */
  const detail = (b) => b && (typeof b.detail === "string" ? b.detail : b.detail && b.detail.running ? "Your agent is already shopping." : "");
  async function api(url, opts = {}) {
    const r = await fetch(url, { headers: { "Content-Type": "application/json" }, ...opts });
    let body = null; try { body = await r.json(); } catch { /* empty */ }
    if (!r.ok) { const e = new Error(detail(body) || r.statusText); e.status = r.status; e.body = body; throw e; }
    return body;
  }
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

  /* ---------------------------------------------------------------- the map */
  let map, pins = {}, boxLayer, radiusLayer, drawStart = null, mapVisible = false;
  const DEFAULT_BOX = [28.4770, 77.0690, 28.5130, 77.1100];
  const centre = () => S.run?.cfg?.centre || S.cfg?.centre || [28.495, 77.0895];

  function initMap() {
    map = L.map("map", { zoomControl: false, attributionControl: true }).setView([28.495, 77.0895], 14);
    L.control.zoom({ position: "bottomright" }).addTo(map);
    const esri = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/";
    L.tileLayer(esri + "World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}", {
      attribution: "Tiles © Esri, HERE, Garmin, © OpenStreetMap contributors", maxZoom: 16 }).addTo(map);
    L.tileLayer(esri + "World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}", { maxZoom: 16, pane: "overlayPane", opacity: 0.9 }).addTo(map);
    map.on("move zoom", placeRadar);
    const el = $("#map");
    el.addEventListener("pointerdown", (e) => {
      if (!S.drawing) return;
      e.preventDefault(); e.stopPropagation();
      drawStart = map.mouseEventToLatLng(e); el.setPointerCapture(e.pointerId);
    }, true);
    el.addEventListener("pointermove", (e) => {
      if (!S.drawing || !drawStart) return;
      const p = map.mouseEventToLatLng(e);
      setBox([Math.min(drawStart.lat, p.lat), Math.min(drawStart.lng, p.lng), Math.max(drawStart.lat, p.lat), Math.max(drawStart.lng, p.lng)], false);
    }, true);
    el.addEventListener("pointerup", () => {
      if (!S.drawing || !drawStart) return;
      drawStart = null; S.drawing = false; map.dragging.enable(); document.body.classList.remove("drawing");
      if (!S.box || S.box[2] - S.box[0] < 0.002 || S.box[3] - S.box[1] < 0.002) setBox(DEFAULT_BOX, true);
      render();
    }, true);
  }

  function setBox(b, fit) {
    S.box = b;
    const bounds = [[b[0], b[1]], [b[2], b[3]]];
    if (boxLayer) boxLayer.setBounds(bounds);
    else boxLayer = L.rectangle(bounds, { color: css("--accent"), weight: 1.2, dashArray: "6 5", fillOpacity: 0.03, interactive: false }).addTo(map);
    if (fit && mapVisible) map.fitBounds(bounds, { padding: [30, 30] });
  }

  const pinSize = (kind, score) => kind === "found" ? 12 : kind === "failed" ? 14 : kind === "drop" ? 20 : (score || 0) >= 80 ? 32 : (score || 0) >= 60 ? 28 : 24;
  function putPin(pid, lat, lng, kind, score, slug, name) {
    if (lat == null || lng == null) return;
    let p = pins[pid];
    const size = pinSize(kind, score);
    const label = ["found", "failed"].includes(kind) ? "" : (score ?? "");
    const pop = !p && (S.scan.running || kind === "found") && !reduced ? " pop" : "";
    const icon = L.divIcon({ className: "spin", html: `<span class="sp ${kind}${pop}">${label}</span>`, iconSize: [size, size], iconAnchor: [size / 2, size / 2] });
    if (!p) {
      p = pins[pid] = { m: L.marker([lat, lng], { icon, keyboard: false }).addTo(map), kind, slug, lat, lng };
      p.m.on("click", () => openRecord(pid));
      if (name) p.m.bindTooltip(esc(name), { direction: "top", offset: [0, -size / 2] });
    } else if (p.kind !== kind || p.score !== score) {
      const was = p.kind; p.m.setIcon(icon);
      if (was !== kind && ["live", "short", "win"].includes(kind)) ring(lat, lng, kind);
      if (name && !p.m.getTooltip()) p.m.bindTooltip(esc(name), { direction: "top", offset: [0, -size / 2] });
    }
    p.kind = kind; p.score = score; if (slug) p.slug = slug;
    p.m.setZIndexOffset({ win: 2000, short: 1000, lost: 800, live: 0, pass: 0, drop: -500, found: -800 }[kind] || 0);
  }
  function ring(lat, lng, kind) {
    if (reduced) return;
    const c = L.circleMarker([lat, lng], { radius: 10, color: kind === "win" ? css("--green") : css("--accent"), weight: 1.5, fill: false, interactive: false, className: "pin-ring" }).addTo(map);
    setTimeout(() => c.remove(), 1300);
  }
  function pinsFromMarket() {
    Object.values(pins).forEach((p) => p.m.remove()); pins = {};
    S.market.agents.forEach((a) => putPin(a.place_id, a.lat, a.lng, "live", a.score?.total, a.slug, a.name));
  }
  const bySlug = () => Object.fromEntries(S.market.agents.map((a) => [a.slug, a]));

  function paintRow(row) {
    const r = S.run, a = bySlug()[row.slug]; if (!a) return;
    const win = r.decision?.winner?.slug || r.escalation?.winner?.slug;
    const kind = win && row.slug === win ? "win" : r.shortlist.includes(row.slug) ? (win ? "lost" : "short") : row.passed ? "pass" : "drop";
    putPin(a.place_id, a.lat, a.lng, kind, a.score?.total, a.slug, a.name);
  }
  function recolourForRun() {
    const r = S.run;
    if (!r || !r.disc) return;
    if (r.checked == null && !r.skip && !reduced) {  // check each shop against the rules, nearest first, as it happens
      r.checked = 0;
      const rows = [...r.disc.rows].sort((x, y) => (x.distance_km ?? 99) - (y.distance_km ?? 99));
      rows.forEach((row, i) => setTimeout(() => {
        if (S.run !== r) return;
        paintRow(row); r.checked = i + 1;
        r.checking = { name: row.name, ok: row.passed, why: row.passed ? `agent-ready ${row.score} · ${row.distance_km} km · ${inr(row.start_price)}` : row.reasons[0] };
        if (S.act === 3) { const el = $("#checking"); if (el) el.innerHTML = checkingLine(); legend(); }
        if (i === rows.length - 1) setTimeout(() => { if (S.run !== r) return; r.checking = null; r.floorReady = true; render(); }, 900);
      }, 250 + i * 150));
    } else if (r.checked == null || r.checked >= r.disc.rows.length) {
      r.disc.rows.forEach(paintRow); r.checked = r.disc.rows.length; r.floorReady = true;
    }
    if (!radiusLayer) radiusLayer = L.circle(centre(), { radius: (r.cfg?.radius_km || 5) * 1000, color: css("--ink-3"), weight: 1, dashArray: "4 6", fill: false, interactive: false }).addTo(map);
  }
  function clearRunMarks() {
    if (radiusLayer) { radiusLayer.remove(); radiusLayer = null; }
    pinsFromMarket();
  }

  function placeRadar() {
    const el = $("#radar"), r = S.run;
    const on = mapVisible && S.act === 3 && r && !r.floorReady && r.status !== "error" && !reduced;
    el.classList.toggle("on", !!on);
    if (!on) return;
    const c = centre(), p = map.latLngToContainerPoint(c);
    const q = map.latLngToContainerPoint([c[0] + (r.cfg?.radius_km || 5) / 111, c[1]]);
    const d = Math.max(60, Math.abs(p.y - q.y) * 2);
    Object.assign(el.style, { left: p.x + "px", top: p.y + "px", width: d + "px", height: d + "px" });
  }

  function legend() {
    const L2 = $("#legend"), cnt = (k) => Object.values(pins).filter((p) => p.kind === k).length;
    const row = (k, label) => `<span><i class="lg-${k}" style="${legendDot(k)}"></i>${label}<b>${cnt(k)}</b></span>`;
    if (S.act === 3 && S.run?.disc) {
      const won = cnt("win");
      L2.innerHTML = (won ? row("win", "Your agent's pick") + row("lost", "Talked to, lost") : row("short", "Shortlisted")) + row("pass", "Qualified, not called") + row("drop", "Dropped by a rule");
    } else if (S.scan.running || Object.values(pins).some((p) => p.kind === "found" || p.kind === "failed"))
      L2.innerHTML = row("found", "Found, building its agent") + row("live", "Agent live · its score") + row("failed", "Could not be read");
    else L2.innerHTML = Object.keys(pins).length ? row("live", "Shop agents live · agent-ready score") : `<span>Drag a box to choose the street</span>`;
  }
  function legendDot(k) {
    const c = { found: "--ink-3", live: "--accent", failed: "--red", pass: "--green", drop: "--ink-3", short: "--accent", win: "--green", lost: "--accent" }[k];
    const fill = ["found", "failed"].includes(k) ? "transparent" : `color-mix(in srgb,var(${c}) ${k === "drop" ? 25 : 80}%,transparent)`;
    return `background:${fill};border-color:var(${c})`;
  }

  function board() {
    const el = $("#board");
    const show = S.act === 2 || (S.act === 3 && !S.run);
    const ags = [...S.market.agents].sort((a, b) => (b.score?.total ?? -1) - (a.score?.total ?? -1));
    if (!show || !ags.length) { el.style.display = "none"; return; }
    el.style.display = "";
    const list = S.boardAll ? ags : ags.slice(0, 8);
    const parts = (a) => `<span class="parts4">${["profile", "trust", "visibility", "catalogue"].map((k) => {
      const p = a.score?.parts?.[k] || {}; return `<i class="${p.state === "estimated" ? "est" : ""}" style="--v:${p.value ?? 0}%" title="${k} ${p.value ?? "not read"}"></i>`; }).join("")}</span>`;
    el.innerHTML = `<div class="bh"><div class="k">Agent-ready ranking</div><div class="t">${ags.length} shops on this street</div>
        <div class="key"><span>profile</span><span>trust</span><span>visibility</span><span>catalogue</span></div></div>
      <div class="bl">${list.map((a, i) => `<button class="brow" data-slug="${esc(a.slug)}"><span class="rk">${String(i + 1).padStart(2, "0")}</span>
        <span><span class="nm" style="display:block">${esc(a.name)}</span>${parts(a)}</span><span class="score">${a.score?.total ?? "—"}</span></button>`).join("")}</div>
      ${ags.length > 8 ? `<div class="bf"><button class="linkbtn" data-act="boardAll">${S.boardAll ? "Show the top 8" : `See all ${ags.length}`}</button></div>` : ""}`;
  }

  function mapTools() {
    const t = $("#mapTools");
    if (S.act === 2 && !S.scan.running) {
      t.innerHTML = `${S.drawing ? `<span class="pill info map-hint">Drag across the map to draw the street</span>` : ""}<button class="btn ghost" data-act="draw">${S.drawing ? "Cancel" : "Redraw the area"}</button>`;
    } else t.innerHTML = S.act === 3 && S.run?.order.length ? viewSeg() : "";
  }
  const viewSeg = () => `<div class="seg" role="group"><button data-act="viewMap" aria-pressed="${sceneFor() === "map"}">Map</button><button data-act="viewFloor" aria-pressed="${sceneFor() === "floor"}">Trading floor</button></div>`;

  /* ---------------------------------------------------------------- acts */
  const finished = (r) => !!r && (r.receipt?.confirmed || ["none", "rejected"].includes(r.decision?.guard) || (r.status === "done" && !!r.decision));
  function actState(n) {
    const r = S.run;
    const done = { 1: S.saved && !S.dirty, 2: S.market.agents.length > 0 && !S.scan.running, 3: finished(r), 4: false }[n];
    const waiting = r?.escalation && r.status === "waiting" && !r.receipt && !r.replayOf;
    const sub = {
      1: S.saved ? (S.dirty ? "Not issued" : S.cfg?.product || "") : "",
      2: S.scan.running ? `Building · ${Object.keys(S.scan.live).length} of ${S.scan.total || "…"}` : S.market.agents.length ? `${S.market.agents.length} agents` : "",
      3: waiting ? "Needs you" : r?.receipt?.confirmed ? `Paid ${inr(r.receipt.amount_inr)}` : r?.decision?.guard === "none" ? "No deal" : r?.decision?.guard === "rejected" ? "Rejected" : r?.order.length ? `${r.order.length} talking` : "",
      4: "",
    }[n];
    const reachable = n === 1 || (n === 2 && (S.saved || S.market.agents.length)) || (n === 3 && S.market.agents.length) || (n === 4 && finished(r));
    return { done, sub, reachable, warn: !!(n === 3 && waiting) };
  }
  function renderTop() {
    const firstOpen = [1, 2, 3, 4].find((n) => !actState(n).done) || 4;
    $("#acts").innerHTML = ACTS.map((name, i) => {
      const n = i + 1, st = actState(n);
      return `<li><button class="act ${st.done ? "done" : n === firstOpen ? "now" : ""} ${st.warn ? "warn" : ""}" data-go="${n}" ${st.reachable ? "" : "disabled"} aria-current="${S.act === n}">
        <span class="n">${st.done ? "✓" : String(n).padStart(2, "0")}</span><span>${name}${st.sub ? ` <span class="sub">· ${esc(st.sub)}</span>` : ""}</span></button></li>`;
    }).join("");
    $("#bar").style.width = `${([1, 2, 3, 4].filter((n) => actState(n).done).length / 3) * 100}%`;
    const r = S.run, busy = S.scan.running || (r && ["running", "waiting"].includes(r.status));
    const canReplay = S.last?.id && !["running", "waiting"].includes(S.last.status) && !busy;
    $("#who").innerHTML = `${canReplay ? `<button class="btn ghost" data-act="replay">Replay the last run</button>` : ""}
      ${S.me?.gate && S.me.name ? `<span class="nm-line">${esc(S.me.name)} · <button class="lk" data-act="signout">Sign out</button></span>` : ""}`;
  }

  function go(n, auto) {
    if (!auto) { S.act = n; S.lastAuto = 0; clearTimeout(S.actTimer); closeDrawer(); render(); return; }
    if (n <= S.act) return;
    const wait = Math.max(0, S.lastAuto + (n === 4 ? 4200 : DWELL) - Date.now());
    clearTimeout(S.actTimer);
    S.actTimer = setTimeout(() => { if (n > S.act) { S.act = n; S.lastAuto = Date.now(); render(); } }, wait);
  }

  function sceneFor() {
    if (S.act === 1) return "passport";
    if (S.act === 4) return "finale";
    if (S.act === 2) return "map";
    const r = S.run;
    if (!r || !r.order.length) return "map";
    return S.view || (r.floorReady ? "floor" : "map");
  }

  const working = (text) => `<div class="working"><span class="dots"><i></i><i></i><i></i></span><span>${esc(text)}</span><span class="secs" data-since="${S.lastLineAt}">0 s</span></div>`;
  const errBox = (m) => m ? `<div class="err">${esc(m)}</div>` : "";
  const firstName = () => (S.me?.name || "").split(" ")[0];

  function render() {
    renderTop();
    const sc = sceneFor();
    [["pbig", "passport"], ["mapWrap", "map"], ["floor", "floor"], ["finale", "finale"]].forEach(([id, k]) => $("#" + id).classList.toggle("on", sc === k));
    if (sc === "map" && map && !mapVisible) {
      mapVisible = true; map.invalidateSize({ pan: false });
      if (S.box) map.fitBounds([[S.box[0], S.box[1]], [S.box[2], S.box[3]]], { padding: [30, 30], animate: false });
    }
    if (sc !== "map") mapVisible = false;
    renderSide();
    if (sc === "passport") $("#pbig").innerHTML = S.cfg ? passportBig() : working("Loading your agent");
    if (sc === "floor") renderFloor();
    if (sc === "finale") $("#finale").innerHTML = finaleHTML();
    if (sc === "map") { if (S.act === 3) recolourForRun(); board(); legend(); mapTools(); }
    placeRadar(); light(S.act); countUp();
  }

  function renderSide() {
    const pp = S.act > 1 ? passportCompact() : "";
    const body = { 1: side1, 2: side2, 3: side3, 4: side4 }[S.act]();
    const keep = $("#sentence")?.value;
    $("#side").innerHTML = pp + body;
    if (keep != null && $("#sentence")) $("#sentence").value = keep;
  }

  /* 01 You: the passport */
  function side1() {
    const issued = S.saved && !S.dirty;
    const name = firstName();
    return `<div class="eyebrow">01 · You</div>
      <h1 class="h-hero">${name ? esc(name) + ", issue" : "Issue"} your agent its <em>passport</em></h1>
      <p class="lede">Say it the way you'd tell a friend. Your agent turns it into <b>rules it must follow</b>, stamped on its passport. Change any of them on the right.</p>
      <div class="composer"><textarea id="sentence" rows="3" placeholder="A Pixel 9 Pro 256GB under ₹1,10,000, by Saturday, pickup near CyberHub. Sealed box only, don't upsell me."></textarea>
        <button class="send" data-act="parse" aria-label="Read what I said" ${S.parsing ? "disabled" : ""}>
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none"><path d="M3 8h10M9 4l4 4-4 4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg></button></div>
      ${S.parsing ? working("Reading what you said and stamping the passport") : S.parsedNote ? `<div class="quiet">${esc(S.parsedNote)}</div>` : ""}
      ${errBox(S.parseErr)}
      <div class="cta">${issued ? `<span class="done-btn">✓ Passport issued</span><button class="btn primary" data-go="2">Go to the street</button>`
        : `<button class="btn primary" data-act="save">Issue the passport</button>`}</div>
      <p class="note">The money limits and the three lists are <b>checked in code</b> after every decision your agent makes. It can't talk its way past them.</p>`;
  }

  function passportBig() {
    const c = S.cfg, a = S.authority || { alone: [], ask: [], never: [] };
    const who = S.me?.name || c.name || "you";
    const initials = who.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
    const st = (k) => S.stamped.has(k) ? "stamp-in" : "";
    const f = (k, label, type = "text", cls = "") => `<label class="pf ${cls} ${st(k)}">${label}<input class="inp" data-cfg="${k}" type="${type}" value="${esc(Array.isArray(c[k]) ? c[k].join(", ") : c[k])}"></label>`;
    const seg = (k, label, opts, cls = "") => `<label class="pf ${cls} ${st(k)}">${label}<div class="seg" role="group">${opts.map(([v, l]) => `<button data-seg="${k}" data-val="${v}" aria-pressed="${String(c[k]) === String(v)}">${l}</button>`).join("")}</div></label>`;
    const issued = S.saved && !S.dirty;
    return `<div class="passport rise">
      <div class="band"><span>Agent passport · buying agent</span>${issued ? `<span class="pill ok">Issued</span>` : `<span class="pill warn">Not issued yet</span>`}</div>
      <div class="pid"><div class="seal">${esc(initials)}</div><div><div class="k">Shops for ${esc(who)}</div>
        <input class="ptitle ${st("product")}" data-cfg="product" value="${esc(c.product)}" aria-label="What it buys"></div></div>
      <div class="pfields">
        ${f("variants_ok", "Also fine", "text", "two")}${f("deadline", "By when")}
        ${f("area", "Where", "text", "two")}${seg("pickup", "Pickup or delivery", [["true", "Pickup"], ["false", "Delivery"]])}
        ${f("budget_inr", "Budget, never above (₹)", "number")}${f("cap_inr", "Pays alone up to (₹)", "number")}${f("radius_km", "Search radius (km)", "number")}
        ${f("must_haves", "Must-haves", "text", "full")}
        ${f("deal_breakers", "Deal-breakers", "text", "full")}
        ${seg("tone", "How it speaks", [["firm", "Firm"], ["friendly", "Friendly"], ["brief", "Brief"]])}
        ${seg("language", "Language", [["en", "English"], ["hinglish", "Hinglish"]])}
        ${f("min_score", "Lowest agent-ready score", "number")}
        <label class="pf full">Pays with<input class="inp" value="${esc(c.payment)}" disabled></label>
      </div>
      <div class="pauth"><div class="k">What it may do</div><div class="auth">
        <div class="ok"><div class="k">Does alone</div><ul>${a.alone.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
        <div class="ask"><div class="k">Asks you first</div><ul>${a.ask.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
        <div class="no"><div class="k">Never</div><ul>${a.never.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></div>
      </div></div></div>`;
  }

  function passportCompact() {
    const r = S.run, c = r?.cfg || S.cfg; if (!c) return "";
    const busy = r && ["running", "waiting"].includes(r.status);
    const tag = r?.replayOf ? `<span class="pill info">Run of ${esc(day(r.replayOf))}</span>` : busy ? `<span class="pill ok">On duty</span>` : `<button class="lk" data-go="1">Edit</button>`;
    return `<div class="pp"><div class="band"><span>Agent passport</span>${tag}</div><div class="body">
      <div class="prod">${esc(c.product)}</div>
      <div class="kv"><span>Budget</span><b>${inr(c.budget_inr)}</b><span>Pays alone up to</span><b>${inr(c.cap_inr)}</b><span>When</span><b>${esc(c.deadline || "—")}</b><span>Where</span><b>${esc(c.area || "—")}</b></div>
      ${c.must_haves?.length ? `<div class="chips">${c.must_haves.map((m) => `<span class="chip sm">${esc(m)}</span>`).join("")}</div>` : ""}</div></div>`;
  }

  /* 02 The street */
  function side2() {
    const m = S.market, sc = S.scan, live = Object.keys(sc.live).length, failed = Object.keys(sc.failed).length;
    let cta;
    if (sc.running) cta = `<span class="done-btn blue">Building agents · ${live + failed} of ${sc.total || "…"}</span>`;
    else if (liveOther()) cta = watchBtn();
    else if (m.agents.length) cta = `<button class="btn primary" data-act="send">Send my agent to shop</button><button class="btn ghost" data-act="scan">Re-scan this street</button>`;
    else cta = `<button class="btn primary" data-act="scan">Scan this street</button>`;
    const sf = sc.running || sc.done ? { found: sc.total, live, failed } : { found: m.scan?.found, live: m.agents.length, failed: m.scan?.failed };
    const top = [...m.agents].sort((a, b) => (b.score?.total ?? -1) - (a.score?.total ?? -1))[0];
    return `<div class="eyebrow">02 · The street</div>
      <h1 class="h-hero">Every shop on the street gets an <em>agent</em></h1>
      <p class="lede">We read each real business from <b>its listing, reviews, local search and website</b>, build an agent that answers for it, and score how ready it is to sell to agents.</p>
      <div class="stats c3">
        <div><b>${count(sf.found, "found" + (m.scan?.id || ""))}</b><span>Businesses found</span><small>Google listings</small></div>
        <div><b style="color:var(--accent)">${sc.running ? num(sf.live) : count(sf.live, "live" + (m.scan?.id || ""))}</b><span>Agents live</span><small>each with a card</small></div>
        <div><b ${sf.failed ? 'style="color:var(--red)"' : ""}>${num(sf.failed || 0)}</b><span>Could not be read</span><small>named below</small></div>
      </div>
      ${top && !sc.running ? `<p class="quiet">Most agent-ready: <b style="color:var(--ink);font-weight:500">${esc(top.name)}</b>, ${top.score?.total}. Tap any shop for how its score is made.</p>` : ""}
      <div class="cta">${cta}</div>
      ${sc.running ? "" : `<div class="field-row"><label>What kind of shop<input class="inp" id="cat" value="${esc(m.scan?.category || "smartphone store")}"></label>
        <label>Street name<input class="inp" id="areaName" value="${esc(m.scan?.area || S.cfg?.area || "DLF Phase 2, Gurgaon")}"></label></div>`}
      ${m.scan && !sc.running ? `<div class="quiet">Scanned ${esc(ago(m.age))} · ${esc(m.scan.area)}</div>` : ""}
      ${sc.running || sc.lines.length ? `<div class="log">${sc.lines.slice(-4).map((l, i, arr) => `<div class="ln ${i === arr.length - 1 ? "last" : ""}"><b>${esc(l.agent)}</b><span>${esc(l.text)}</span></div>`).join("")}</div>` : ""}
      ${sc.running ? working("Building agents") : ""}
      ${Object.values(sc.failed).length ? `<p class="note">${Object.values(sc.failed).map((f) => `<b>${esc(f.name)}</b>: ${esc(f.reason)}`).join("<br>")}</p>` : ""}
      ${errBox(sc.err)}
      ${sc.running || !m.agents.length ? "" : sheetBlock()}`;
  }

  /* Your own stock and prices, from a sheet: optional, shop by shop */
  function sheetBlock() {
    const sh = S.sheet || {}, p = S.sheetPreview, pl = (n, w) => `${num(n)} ${w}${n === 1 ? "" : "s"}`;
    const skipped = (list) => list?.length ? `<p class="note">Not used: ${list.map((s) => `<b>${esc(s.name)}</b> (row ${s.row}): ${esc(s.reason)}`).join("<br>")}</p>` : "";
    if (p) {
      const c = p.counts, parts = [[c.price_inr, "price"], [c.lowest_price_inr, "lowest price"], [c.units_in_stock, "stock"], [c.terms, "terms"]]
        .filter(([n]) => n).map(([n, w]) => `${w} for ${num(n)}`).join(", ");
      return `<div class="sheet"><div class="eyebrow">Your sheet · ${esc(p.file)}</div>
        <p class="lede" style="margin-top:8px">I read <b>${pl(p.shops, "shop")}</b>${parts ? `: ${esc(parts)}` : ""}. This will make their agents answer from your figures; ${pl(p.blank, "blank row")} and every blank cell stay simulated.</p>
        ${skipped(p.skipped)}${errBox(S.sheetErr)}
        <div class="cta">${p.shops ? `<button class="btn primary" data-act="sheetApply">Use it for ${pl(p.shops, "shop")}</button>` : ""}<button class="btn ghost" data-act="sheetCancel">Cancel</button></div></div>`;
    }
    const pick = `<label class="btn ghost" for="sheetFile">${sh.shops ? "Upload a new sheet" : "Upload filled sheet"}</label>
      <input type="file" id="sheetFile" accept=".xlsx,.csv" hidden>`;
    const dl = `<a class="btn ghost" href="/api/sheet/template.xlsx" download>Download the sheet</a><a class="linkbtn" href="/api/sheet/template.csv" download>or as CSV</a>`;
    if (sh.shops) return `<div class="sheet"><div class="eyebrow">Your figures</div>
      <p class="lede" style="margin-top:8px"><b>${pl(sh.shops, "shop")}</b> answer from your sheet: ${esc(sh.names.slice(0, 4).join(", "))}${sh.names.length > 4 ? ` and ${sh.names.length - 4} more` : ""}. The rest stay simulated.</p>
      <p class="quiet">Added ${esc(when(sh.at))} by ${esc(sh.by || "you")} · ${esc(sh.file || "")} · <button class="linkbtn" data-act="sheetUndo">Undo</button></p>
      ${errBox(S.sheetErr)}<div class="cta">${pick}${dl}</div></div>`;
    return `<div class="sheet"><div class="eyebrow">Stock and prices</div>
      <p class="lede" style="margin-top:8px">No public source has a shop's stock or lowest price, so each run <b>simulates</b> them. Know them for some shops? Fill only those rows; blanks stay simulated.</p>
      ${errBox(S.sheetErr)}<div class="cta">${dl}${pick}</div></div>`;
  }
  async function sheetSend(file, apply) {
    S.sheetErr = null;
    try {
      const body = apply ? S.sheetFile : file;
      const res = await api(apply ? "/api/sheet/apply" : "/api/sheet/preview", { method: "POST", body, headers: { "Content-Type": "application/octet-stream", "X-Filename": body.name } });
      if (apply) { S.sheetPreview = null; S.sheetFile = null; S.sheet = res; await loadMarket(); }
      else { S.sheetFile = file; S.sheetPreview = { ...res, file: file.name }; }
    } catch (e) { S.sheetErr = e.message; }
    renderSide();
  }

  /* 03 The deal */
  function side3() {
    const r = S.run;
    if (!r) return `<div class="eyebrow">03 · The deal</div><h1 class="h-hero">Send your agent to <em>shop</em></h1>
      <p class="lede">It asks the street's agents who sells <b>${esc(S.cfg?.product || "")}</b>, checks each against its passport, and talks to the best at the same time.</p>
      <div class="cta">${liveOther() ? watchBtn() : `<button class="btn primary" data-act="send">Send my agent to shop</button>`}</div>${errBox(S.err)}`;
    const replay = r.replayOf ? `<p class="quiet">Replaying the real run of ${esc(when(r.replayOf))}. ${r.play ? `<button class="linkbtn" data-act="skip">Skip to the end</button>` : ""}</p>` : "";
    const errs = r.errors.map(errBox).join("");
    if (r.decision || r.escalation) {
      const g = r.decision?.guard, waiting = r.escalation && r.status === "waiting" && !r.receipt && g !== "rejected";
      const head = r.receipt?.confirmed ? `Reserved. <em>No real money</em> moved.` : g === "accept" ? `Your agent <em>accepted</em> on its own` : g === "none" ? `Nobody <em>qualified</em>`
        : g === "rejected" ? `You <em>rejected</em> the deal` : waiting ? `Your agent needs <em>you</em>` : `You <em>approved</em> the deal`;
      return `<div class="eyebrow">03 · The deal</div><h1 class="h-hero">${head}</h1>${replay}${ticket()}${errs}
        ${finished(r) && !r.play ? `<div class="cta"><button class="btn primary" data-go="4">See what it means</button></div>` : ""}`;
    }
    const d = r.disc;
    if (r.order.length) {
      const ends = r.order.map((s) => r.threads[s].end);
      const offers = ends.filter((e) => e?.status === "offer").length, live = ends.filter((e) => !e).length;
      return `<div class="eyebrow">03 · The deal</div><h1 class="h-hero">Agents <em>negotiating</em> with agents</h1>${replay}
        <p class="lede">Your agent asks each shop's agent: <b>have it, by when, what price, what terms</b>. Then it pushes on price. Every message is a real A2A call.</p>
        <div class="stats c3"><div><b style="color:var(--blue)">${live}</b><span>Talking</span></div><div><b style="color:var(--green)">${offers}</b><span>Offers</span></div>
          <div><b>${r.order.length - live - offers}</b><span>Declined</span></div></div>
        ${live && r.status === "running" ? working(`Talking to ${live} shop${live > 1 ? "s" : ""}`) : r.status === "running" ? working("Comparing every offer against your passport") : ""}${errs}`;
    }
    return `<div class="eyebrow">03 · The deal</div><h1 class="h-hero">Your agent is <em>looking</em></h1>${replay}
      ${d ? `<div class="stats c3"><div><b>${count(d.searched, "ds" + r.id)}</b><span>Agents asked</span><small>on this street</small></div>
        <div><b>${count(d.matched, "dm" + r.id)}</b><span>Sell it</span><small>"${esc((d.terms || []).join(" "))}"</small></div>
        <div><b style="color:var(--green)">${num(d.rows.filter((x) => x.passed).length)}</b><span>Pass its rules</span><small>distance, score, price</small></div></div>` : ""}
      <div class="log">${r.lines.slice(-3).map((l, i, arr) => `<div class="ln ${i === arr.length - 1 ? "last" : ""}"><b>${esc(l.agent)}</b><span>${esc(l.text)}</span></div>`).join("")}</div>
      <div id="checking">${checkingLine()}</div>
      ${r.status === "running" && !d ? working("Asking the street") : ""}${errs}`;
  }
  function checkingLine() {
    const c = S.run?.checking; if (!c) return "";
    return `<div class="check ${c.ok ? "ok" : "no"}"><span class="mark">${c.ok ? "✓" : "×"}</span><span><b>${esc(c.name)}</b><small>${esc(c.why)}</small></span><span class="secs">${S.run.checked} of ${S.run.disc.rows.length}</span></div>`;
  }

  function winnerOf(r) { return r.escalation?.winner || r.decision?.winner || null; }
  function ticket() {
    const r = S.run, d = r.decision, w = winnerOf(r), g = d?.guard;
    if (g === "none") return `<div class="ticket"><div class="band"><span>Deal ticket</span><span class="pill warn">No deal</span></div>
      <div class="tb"><p class="why">${esc(d.why || d.guard_why || "")}</p>${d.recommendation ? `<p class="why">${esc(d.recommendation)}</p>` : ""}</div></div>`;
    if (!w) return "";
    const cfg = r.cfg || S.cfg || {};
    const waiting = r.escalation && r.status === "waiting" && !r.receipt && g !== "rejected";
    const resolving = r.escalation && r.status === "running" && !r.receipt && !r.mandates.length && g !== "rejected";
    const paid = r.receipt?.confirmed;
    const pill = paid ? `<span class="pill ok">Reserved</span>` : g === "rejected" ? `<span class="pill bad">Rejected</span>` : waiting ? `<span class="pill warn">Needs you</span>`
      : r.mandates.length ? `<span class="pill info live">Signing</span>` : `<span class="pill info">Chosen</span>`;
    const price = paid ? r.receipt.amount_inr : w.best_quote;
    const missing = w.missing_must_haves || [];
    const kinds = [["IntentMandate", "Intent", "what you want and your limits"], ["CartMandate", "Cart", "this item, this shop, this price"], ["PaymentMandate", "Payment", "pay this shop this amount"]];
    const shown = r.replayOf || reduced ? r.mandates.length : Math.min(r.mandates.length, r.shown || 0);
    const got = Object.fromEntries(r.mandates.slice(0, shown).map((m) => [m.kind, m.mandate]));
    const rc = shown >= 3 || r.replayOf || reduced ? r.receipt : null;
    const sigs = r.mandates.length ? `<div class="sigs">${kinds.map(([k, label, what]) => { const m = got[k], p = m?.payload || {};
        return `<div class="sigrow ${m ? "on" : ""} ${m && fresh("m:" + p.id) ? "stamp" : ""}"><span class="ck">${m ? "✓" : ""}</span>
          <span>${label} mandate<small>${m ? `${esc(m.alg)} · ${esc(String(m.signature).slice(0, 20))}…` : what}</small></span><b>${m && p.amount_inr ? inr(p.amount_inr) : ""}</b></div>`; }).join("")}
      ${rc ? `<div class="sigrow on ${fresh("rc:" + r.id) ? "stamp" : ""}"><span class="ck" style="${rc.confirmed ? "" : "color:var(--red);background:var(--red-tint)"}">${rc.confirmed ? "✓" : "×"}</span>
          <span>${rc.confirmed ? `Reserved by ${esc(rc.merchant)}'s agent` : esc(rc.text || "The shop did not confirm")}<small>${rc.confirmed ? `${esc(rc.reservation_code || "")} · ${rc.human_approved ? "approved by you" : "approved by your agent, inside your limit"}` : "nothing was reserved"}</small></span><b></b></div>
        ${rc.wire ? `<button class="wire-btn" data-wire="pay">${S.wireOpen.has("pay") ? "Hide" : "Show"} the A2A message</button>${S.wireOpen.has("pay") ? `<pre class="wire">${esc(JSON.stringify(rc.wire, null, 2))}</pre>` : ""}` : ""}` : ""}
      </div>` : "";
    return `<div class="ticket ${paid ? "paid" : ""}"><div class="band"><span>Deal ticket</span>${pill}</div><div class="tb">
      <div class="shop">${esc(w.name)}</div>
      <div class="price">${count(price, "tk" + r.id + price, "inr")}</div>
      <div class="vs">Pays alone up to ${inr(cfg.cap_inr)} · budget ${inr(cfg.budget_inr)} · ready ${esc(w.ready_by || "—")}</div>
      <div class="chips">${(w.terms || []).map((t) => `<span class="chip sm">${esc(t)}</span>`).join("")}${missing.map((t) => `<span class="chip sm miss">no ${esc(t)}</span>`).join("")}</div>
      ${waiting ? `<div class="esc"><div class="k">${r.replayOf ? "It asked you" : "Asks you first"}</div><p>${esc(r.escalation.why)}</p>
          ${r.escalation.recommendation ? `<p style="color:var(--ink-2)">${esc(r.escalation.recommendation)}</p>` : ""}
          ${r.replayOf ? "" : `<div class="cta"><button class="btn primary" data-act="approve">Approve ${inr(w.best_quote)}</button>
            <button class="btn ghost" data-act="counter">Counter</button><button class="btn ghost" data-act="reject">Reject</button></div>
          ${S.counterOpen ? `<div class="counter-row"><input class="inp" id="counterAmt" type="number" placeholder="Your price, ₹" value="${Math.min(cfg.cap_inr || 0, (w.best_quote || 0) - 1000)}"><button class="btn ghost" data-act="sendCounter">Send counter</button></div>` : ""}`}
        </div>` : ""}
      ${d?.why && !paid ? `<p class="why">${esc(d.why)}</p>` : ""}
      ${resolving && !r.replayOf ? working(`Taking your answer to ${w.name}`) : ""}
      ${sigs}
      ${paid ? `<p class="quiet">${esc(r.receipt.note || "No real money moved.")} The signatures are real; the card is a demo card.</p>` : ""}
    </div></div>`;
  }

  /* the trading floor */
  function renderFloor() {
    const el = $("#floor"), keep = {};
    el.querySelectorAll(".turns[data-slug]").forEach((t) => { keep[t.dataset.slug] = t.scrollTop; });
    const r = S.run, d = r.decision, w = winnerOf(r);
    const others = Object.fromEntries((d?.others || []).map((o) => [o.slug, o.why_not]));
    const rows = Object.fromEntries((r.disc?.rows || []).map((x) => [x.slug, x]));
    el.innerHTML = `<div class="floor-h"><div><div class="eyebrow">Trading floor</div><h2 class="h-sec">${r.order.length} conversations, <em>at once</em></h2></div>${viewSeg()}</div>
      <div class="lanes" style="--n:${r.order.length}">${r.order.map((slug) => lane(r.threads[slug], rows[slug], w, others[slug], d)).join("")}</div>
      <p class="note">Each shop's agent answers from its own record. Its lowest price is private to it; your agent only learns what it is told.</p>`;
    Object.entries(keep).forEach(([s, top]) => { const t = el.querySelector(`.turns[data-slug="${CSS.escape(s)}"]`); if (t) t.scrollTop = top; });
  }
  function lane(t, row, w, whyNot, d) {
    const e = t.end;
    const quotes = t.turns.filter((u) => u.from === "seller" && u.quote_inr).map((u) => u.quote_inr);
    if (e?.best_quote && quotes.at(-1) !== e.best_quote) quotes.push(e.best_quote);
    const now = e?.best_quote ?? quotes.at(-1) ?? null;
    const prev = quotes.length > 1 ? quotes[0] : row?.start_price && now && row.start_price > now ? row.start_price : null;
    const isWin = w && t.slug === w.slug, decided = !!(d || w);
    const cls = isWin ? "win" : decided ? "lost" : "";
    const pill = !e ? (S.run.status === "running" ? `<span class="pill info live">Talking</span>` : `<span class="pill mute">Stopped</span>`)
      : e.status === "offer" ? `<span class="pill ok">Offer</span>` : e.status === "declined" ? `<span class="pill warn">Declined</span>` : `<span class="pill bad">No answer</span>`;
    const verdict = isWin ? `★ Your agent's pick${whyNot ? "" : ""}` : whyNot || (decided ? e?.decline_reason : "") || "";
    const last = t.turns.at(-1), open = S.lanesOpen.has(t.slug);
    const tickKey = `tk:${t.slug}:${now}`;
    return `<article class="ln2 ${cls}"><div><div class="nm">${esc(t.name)}</div><div class="meta">Agent-ready ${row?.score ?? "—"} · ${row?.distance_km ?? "?"} km</div></div>
      <div class="tick ${now && fresh(tickKey) && !reduced ? "fresh" : ""}">${prev && prev !== now ? `<s>${inr(prev)}</s>` : `<s></s>`}<b>${now ? inr(now) : e ? "—" : `<span class="dots"><i></i><i></i><i></i></span>`}</b>
        <small>${now ? (e ? "final offer" : "latest quote") : e ? "no price" : "waiting for a price"}</small></div>
      ${spark(t)}
      <div>${pill}</div>
      ${verdict ? `<div class="verdict">${esc(verdict)}</div>` : ""}
      ${last && !open ? `<div class="last"><span>${last.from === "buyer" ? "Your agent" : "Shop"}</span>${esc(last.text)}</div>` : ""}
      <button class="linkbtn" data-lane="${esc(t.slug)}">${open ? "Hide the conversation" : `Read the conversation · ${t.turns.length}`}</button>
      ${open ? `<div class="turns" data-slug="${esc(t.slug)}">${t.turns.map((u, i) => bubble(t.slug, u, i)).join("")}</div>` : ""}</article>`;
  }
  function spark(t) {
    const pts = t.turns.map((u) => u.from === "seller" ? (u.quote_inr ? { v: u.quote_inr, me: false } : null) : (u.offer_inr ? { v: u.offer_inr, me: true } : null)).filter(Boolean);
    if (pts.length < 2) return `<svg class="spark" viewBox="0 0 200 34" aria-hidden="true"></svg>`;
    const vs = pts.map((p) => p.v), hi = Math.max(...vs), lo = Math.min(...vs), span = hi - lo || 1;
    const x = (i) => 6 + (i / (pts.length - 1)) * 188, y = (v) => 6 + (1 - (v - lo) / span) * 22;
    const line = pts.map((p, i) => [p, i]).filter(([p]) => !p.me).map(([p, i]) => `${x(i)},${y(p.v)}`).join(" ");
    return `<svg class="spark" viewBox="0 0 200 34" aria-hidden="true">
      <polyline points="${line}" fill="none" stroke="var(--accent)" stroke-width="1.6"/>
      ${pts.map((p, i) => p.me ? `<circle cx="${x(i)}" cy="${y(p.v)}" r="3.2" fill="var(--bg)" stroke="var(--ink-2)" stroke-width="1.3"/>`
        : `<circle cx="${x(i)}" cy="${y(p.v)}" r="3" fill="var(--accent)"/>`).join("")}</svg>`;
  }
  function bubble(slug, u, i) {
    const me = u.from === "buyer", key = `${slug}:${i}`;
    const amt = me ? (u.offer_inr ? `Offers <b>${inr(u.offer_inr)}</b>` : "") : (u.quote_inr ? `<b>${inr(u.quote_inr)}</b>${u.price_state === "estimated" ? " · list price" : ""}` : "");
    return `<div class="bub ${me ? "me" : "them"} ${u.error ? "bad" : ""}"><div class="who"><span>${me ? "Your agent" : "Shop"}</span><span>${u.round === "you" ? "your counter" : u.round ? "R" + esc(u.round) : ""}</span></div>
      ${esc(u.text)}${amt ? `<div style="margin-top:5px;color:var(--ink-2)">${amt}</div>` : ""}
      ${u.wire ? `<button class="wire-btn" data-wire="${esc(key)}">${S.wireOpen.has(key) ? "Hide" : "Show"} the A2A message</button>${S.wireOpen.has(key) ? `<pre class="wire">${esc(JSON.stringify(u.wire, null, 2))}</pre>` : ""}` : ""}</div>`;
  }

  /* 04 What it means */
  function side4() {
    const r = S.run;
    if (!r) return `<div class="eyebrow">04 · What it means</div><p class="lede">Run your agent first.</p>`;
    return `<div class="eyebrow">04 · What it means</div><h1 class="h-hero">${r.receipt?.confirmed ? `Done. <em>No real money</em> moved.` : `The deal, <em>end to end</em>`}</h1>${ticket()}
      <div class="cta"><button class="btn primary" data-act="again">Shop for something else</button></div>`;
  }
  function finaleHTML() {
    const r = S.run; if (!r) return "";
    const d = r.disc || { rows: [], searched: 0 }, w = winnerOf(r), rc = r.receipt;
    const turns = r.order.reduce((n, s) => n + r.threads[s].turns.length, 0);
    const agentSecs = r.t0 && r.tDecide ? Math.max(1, Math.round(r.tDecide - r.t0)) : null;
    const row = w ? d.rows.find((x) => x.slug === w.slug) : null;
    const list = row?.start_price, paidAmt = rc?.confirmed ? rc.amount_inr : null;
    const saved = list && paidAmt && list > paidAmt ? list - paidAmt : null;
    const others = Object.fromEntries((r.decision?.others || []).map((o) => [o.slug, o.why_not]));
    const ags = bySlug();
    const losers = r.order.filter((s) => !w || s !== w.slug).map((s) => {
      const t = r.threads[s], x = d.rows.find((y) => y.slug === s) || {};
      return { slug: s, name: t.name, score: x.score ?? ags[s]?.score?.total, why: others[s] || t.end?.decline_reason || (t.end?.status === "no_answer" ? "Its agent did not answer." : "Ranked below your agent's pick.") };
    });
    const dropped = d.rows.filter((x) => !x.passed);
    const groups = {}; dropped.forEach((x) => { const k = (x.reasons[0] || "dropped").replace(/^\w/, (c) => c.toUpperCase()); groups[k] = (groups[k] || 0) + 1; });
    const deal = !!rc?.confirmed;
    const span = agentSecs ? `${agentSecs} seconds` : `${r.order.length} conversations`;
    const head = deal ? `Your agent did the shopping in <em>${span}</em>` : `Your agent checked the street in <em>${span}</em>`;
    return `<div class="fin rise"><div class="eyebrow">04 · What it means</div>
      <h1 class="h-hero">${head}</h1>
      <p class="lede">It asked <b>${num(d.searched)} shop agents</b> and talked to <b>${r.order.length} at once</b>. ${deal
        ? `It pushed each on price, ${r.escalation ? "<b>asked you once</b> where its passport said to," : "<b>stayed inside your limits</b>,"} and signed the payment itself.`
        : `<b>None could sell it on your terms</b>, so it paid nothing and told you why, shop by shop.`}</p>
      <div class="stats c4">
        ${agentSecs ? `<div><b>${count(agentSecs, "fs" + r.id)}<i class="unit">s</i></b><span>Your agent's time</span><small>from asking to its pick</small></div>`
          : `<div><b>${count(r.order.length, "fc" + r.id)}</b><span>Conversations at once</span><small>agent to agent, over A2A</small></div>`}
        <div><b>${count(d.searched, "fa" + r.id)}</b><span>Shop agents asked</span><small>${num(d.rows.filter((x) => x.passed).length)} passed its rules</small></div>
        <div><b>${count(turns, "fm" + r.id)}</b><span>Messages, agent to agent</span><small>across ${r.order.length} conversations</small></div>
        <div><b style="color:var(--green)">${saved ? count(saved, "fv" + r.id, "inr") : paidAmt ? count(paidAmt, "fp" + r.id, "inr") : "—"}</b><span>${saved ? "Below the list price" : paidAmt ? "Paid" : "Nothing paid"}</span>
          <small>${saved ? `${inr(paidAmt)} against ${inr(list)}${row.price_state === "estimated" ? " (list price, estimated)" : ""}` : ""}</small></div>
      </div>
      <div style="margin-top:26px">
        <div class="vs-row"><span class="k">Your agent</span><span class="v"><b>${agentSecs ? `${agentSecs} seconds, ` : ""}${r.order.length} shops at once</b>, every term checked in code${deal ? ", three signed mandates" : ", nothing paid without a fit"}.</span></div>
        <div class="vs-row est"><span class="k">A person, today</span><span class="v"><b>About 2 hours</b>: calling or visiting ${r.order.length} shops one by one, asking the same questions, haggling at each. <i style="color:var(--ink-3)">Our estimate, not measured.</i></span></div>
      </div>
      <h2 class="h-sec" style="margin-top:44px">${deal ? "Why the others" : "Why every shop"} <em>lost the sale</em></h2>
      <div class="lost-rows">${losers.map((x) => `<div class="lr" data-slug="${esc(x.slug)}"><div><div class="nm">${esc(x.name)}</div><div class="why">${esc(x.why)}</div></div>
          <div class="num">${x.score ?? "—"}<small>agent-ready</small></div></div>`).join("")}</div>
      ${dropped.length ? `<p class="quiet" style="margin-top:14px">And ${dropped.length} of ${num(d.rows.length)} shops never got a call: ${Object.entries(groups).sort((a, b) => b[1] - a[1]).slice(0, 4).map(([k, n]) => `${n} · ${esc(k.toLowerCase())}`).join("; ")}.</p>` : ""}
      <p class="closing">Every shop will need an agent. The ones that can't answer <em>lose the sale</em>.</p></div>`;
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
      dr.innerHTML = `<button class="x" data-act="close" aria-label="Close">×</button><div class="eyebrow">Shop agent</div>
        <h2 class="h-sec">${esc(a.name)}</h2><p class="quiet" style="margin-top:6px">${esc(a.address)}</p>
        <div class="big">${a.score?.total ?? "—"}<small>agent-ready score · ${esc(a.score?.total_basis || "")}</small></div>
        <div style="margin-top:18px">${parts}</div>
        <div class="part"><div class="top"><span class="nm">Starting price</span><b style="font-weight:300;font-size:20px">${inr(a.sheet?.price_inr ?? a.start_price)}</b></div>
          <div class="d">${a.sheet?.price_inr != null ? `<span class="pill ok">your sheet</span> for ${esc(a.sheet.product || "any product")}` : `${a.price_state === "measured" ? `<span class="pill ok">measured</span>` : `<span class="pill info">estimated</span>`} ${esc(a.price_source || "")}`}</div></div>
        ${sheetPart(a.sheet)}
        <div class="cta">${/^https:\/\//.test(a.maps_url || "") ? `<a class="btn ghost" href="${esc(a.maps_url)}" target="_blank" rel="noopener">Open on Google</a>` : ""}
          <a class="btn ghost" href="${esc(a.agent_card_url)}" target="_blank" rel="noopener">Agent card</a></div>`;
    }
    dr.classList.add("open"); dr.setAttribute("aria-hidden", "false");
  }
  function sheetPart(g) {
    const sim = `<span class="chip sm sim">simulated</span>`;
    if (!g) return `<div class="part"><div class="top"><span class="nm">Stock, lowest price, terms</span><b style="font-weight:400;font-size:13px;color:var(--ink-2)">fresh every run</b></div>
      <div class="d">${sim} No public source has them, so each run draws them again. Add this shop to your sheet to use real figures.</div></div>`;
    const t = g.terms || {}, words = { sealed_box: "sealed box", gst_invoice: "GST invoice", official_warranty: "official warranty", mandatory_addons: "mandatory add-ons" };
    const line = (label, v) => `<div class="kv"><span>${label}</span>${v == null ? sim : `<b>${v}</b> <span class="pill ok">your sheet</span>`}</div>`;
    const terms = Object.keys(t).length ? Object.entries(t).map(([k, v]) => `${words[k]}: ${v ? "yes" : "no"}`).join(", ") : null;
    return `<div class="part"><div class="top"><span class="nm">Stock, lowest price, terms</span><b style="font-weight:400;font-size:13px;color:var(--ink-2)">for ${esc(g.product || "any product")}</b></div>
      ${line("In stock", g.units_in_stock == null ? null : num(g.units_in_stock))}${line("Lowest price", g.lowest_price_inr == null ? null : inr(g.lowest_price_inr))}${line("Terms", terms && esc(terms))}
      <div class="px">Added ${esc(when(g.at))}. Blank cells stay simulated, drawn fresh each run.</div></div>`;
  }
  const closeDrawer = () => { $("#drawer").classList.remove("open"); $("#drawer").setAttribute("aria-hidden", "true"); };

  /* ---------------------------------------------------------------- run events */
  function onRun(ev) {
    const r = S.run; if (!r) return;
    if (ev.seq != null) { if (ev.seq <= r.seq) return; r.seq = ev.seq; }
    if (ev.t && r.t0 == null) r.t0 = ev.t;
    const line = (agent, text) => { r.lines.push({ agent, text }); S.lastLineAt = Date.now(); };
    switch (ev.type) {
      case "run": r.id = ev.id; break;
      case "step": line(ev.agent || "Your agent", ev.text); break;
      case "discovered": r.disc = ev; line("Your agent", `${ev.searched} agents asked; ${ev.matched} sell it; ${ev.rows.filter((x) => x.passed).length} pass its rules.`); go(3, true); break;
      case "shortlist": r.shortlist = ev.rows.map((x) => x.slug); r.order = [...r.shortlist];
        ev.rows.forEach((x) => { r.threads[x.slug] = { slug: x.slug, name: x.name, turns: [], end: null }; }); break;
      case "turn": { const t = r.threads[ev.slug]; if (t) t.turns.push(ev); break; }
      case "turn_error": { const t = r.threads[ev.slug]; if (t) t.turns.push({ from: "buyer", text: ev.text, round: "", error: true }); break; }
      case "thread_end": { const t = r.threads[ev.slug]; if (t) t.end = ev; break; }
      case "decision": r.decision = ev; if (ev.t && !r.tDecide) r.tDecide = ev.t; if (ev.guard !== "escalate") r.escalation = null;
        if (["none", "rejected"].includes(ev.guard) && !r.play) { S.lastAuto = Date.now(); go(4, true); } break;
      case "escalation": r.escalation = ev; r.status = "waiting"; S.counterOpen = false; if (ev.t && !r.tDecide) r.tDecide = ev.t;
        if (r.decision) r.decision.winner = ev.winner; break;
      case "mandate": r.mandates = r.mandates.filter((m) => m.kind !== ev.kind).concat(ev);
        if (!r.replayOf && !r.ticking) { r.ticking = true; r.shown = r.shown || 0;
          const tick = () => { if (r.shown < r.mandates.length) { r.shown++; if (S.act === 3) renderSide(); }
            if (r.shown < 3) setTimeout(tick, 750); else { r.ticking = false; render(); } };
          setTimeout(tick, 400); }
        break;
      case "receipt": r.receipt = ev; r.tDone = ev.t || null; if (ev.confirmed && !r.play) { S.lastAuto = Date.now(); go(4, true); } break;
      case "error": r.errors.push(ev.message); break;
      case "status": r.status = ev.status; break;
    }
    if (r.disc && (r.decision || r.escalation)) { r.floorReady = true; }
    render();
  }

  async function sendAgent() {
    S.err = ""; closeDrawer(); stopReplay();
    if (S.dirty) await saveAgent(true);
    S.run = newRun(null, null, S.cfg); S.wireOpen.clear(); S.lanesOpen.clear(); S.view = null;
    clearRunMarks(); S.act = 3; S.lastAuto = Date.now(); render();
    try { await stream("/api/run/stream", { method: "POST", body: "{}" }, onRun); }
    catch (e) {
      if (e.status === 409 && e.body?.detail?.running) { await refreshLast(); return attach(e.body.detail.running); }
      S.run = null; S.err = e.message; render();
    }
    await refreshLast(); render();
  }

  /* Watch together: one live run at a time, and everyone signed in can join it */
  const liveOther = () => { const l = S.last; return l?.id && (l.status === "running" || l.status === "waiting") && S.run?.id !== l.id ? l : null; };
  const watchBtn = () => { const l = liveOther();
    return `<button class="btn primary" data-act="watch">Watch the live run</button><span class="quiet" style="margin:0">${esc(l.by || "Someone")} sent their agent ${esc(ago(Math.max(0, Math.round((Date.now() - new Date(l.created_at)) / 60000))))}</span>`; };
  async function checkLive() {
    if (document.hidden || S.run?.play || (S.run && !finished(S.run))) return;
    const before = liveOther()?.id; await refreshLast();
    if (liveOther()?.id !== before) { renderTop(); renderSide(); }
  }
  setInterval(checkLive, 10000);
  document.addEventListener("visibilitychange", checkLive);

  async function attach(id) {
    S.run = newRun(id, null, S.cfg); S.view = null; clearRunMarks();
    S.act = 3; render();
    try { await stream(`/api/run/${id}/live?since=0`, { method: "GET" }, onRun); } catch (e) { S.err = e.message; }
    render();
  }

  /* a replay plays the real run's own events, paced like the real thing: $0, no model call */
  const PACE = { run: 300, step: 900, shortlist: 1600, turn: 750, turn_error: 500, thread_end: 450, decision: 2600, escalation: 3200, status: 250, mandate: 850, receipt: 1800, error: 700 };
  let replayTimer = null, replayData = null;
  function stopReplay() { clearTimeout(replayTimer); replayTimer = null; if (S.run?.play) S.run.play = false; }
  async function replay() {
    closeDrawer(); stopReplay();
    let data;
    try { data = await api(`/api/run/${S.last.id}/events`); } catch (e) { S.err = e.message; render(); return; }
    replayData = data;
    S.run = newRun(data.id, data.created_at || S.last.created_at, data.config || S.cfg);
    S.run.play = true; S.wireOpen.clear(); S.lanesOpen.clear(); S.view = null; S.seen = new Set();
    clearRunMarks(); S.act = 3; S.lastAuto = Date.now(); render();
    const evs = data.events, r = S.run; let i = 0;
    const step = () => {
      if (S.run !== r || !r.play) return;
      if (i >= evs.length) { r.play = false; r.status = data.status; r.floorReady = true; render(); S.lastAuto = Date.now(); go(4, true); return; }
      const ev = evs[i++]; onRun(ev);
      const wait = ev.type === "discovered" ? (reduced ? 800 : 700 + ev.rows.length * 150 + 1200) : PACE[ev.type] ?? 500;
      replayTimer = setTimeout(step, reduced ? Math.min(wait, 300) : wait);
    };
    step();
  }
  function skipReplay() {
    const r = S.run; if (!r?.play || !replayData) return;
    clearTimeout(replayTimer); r.skip = true; r.checked = null;
    replayData.events.forEach((ev) => onRun(ev));
    r.play = false; r.status = replayData.status; r.floorReady = true; render();
  }

  async function resolve(action, counter) {
    const r = S.run; if (!r?.id) return;
    r.status = "running"; S.counterOpen = false; render();
    try { await stream(`/api/run/${r.id}/resolve`, { method: "POST", body: JSON.stringify({ action, counter_inr: counter ?? null }) }, onRun); }
    catch (e) { r.errors.push(e.message); r.status = "waiting"; }
    await refreshLast(); render();
  }

  /* ---------------------------------------------------------------- scan */
  async function scan() {
    closeDrawer(); stopReplay();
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
        else if (ev.type === "found") { sc.total = ev.of; sc.found[ev.place.place_id] = ev.place; putPin(ev.place.place_id, ev.place.lat, ev.place.lng, "found", null, null, ev.place.name); }
        else if (ev.type === "market_read") {
          const lp = ev.list_price?.list_price_inr;
          sc.lines.push({ agent: "Insights", text: `${ev.visibility.monthly_searches ? num(ev.visibility.monthly_searches) + " searches a month for “" + ev.visibility.keyword + "”" : "Search volume not available"}; ${ev.visibility.ranked} shops rank in local results.${lp ? " Today's list price: " + inr(lp) + "." : ""}` });
        } else if (ev.type === "agent_live") { const m = ev.merchant; sc.live[m.place_id] = m; putPin(m.place_id, m.lat, m.lng, "live", m.score?.total, m.slug, m.name);
          S.market.agents = S.market.agents.filter((x) => x.place_id !== m.place_id).concat(m); }
        else if (ev.type === "store_failed") { sc.failed[ev.place_id] = ev; const f = sc.found[ev.place_id]; if (f) putPin(ev.place_id, f.lat, f.lng, "failed", null, null, f.name); }
        else if (ev.type === "done") { sc.done = ev; sc.lines.push({ agent: "Presence", text: ev.message }); }
        else if (ev.type === "error") { sc.err = ev.message; }
        render();
      });
    } catch (e) { S.scan.err = e.message; }
    S.scan.running = false;
    await loadMarket();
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
  function stamp(before, after) {
    S.stamped = new Set(Object.keys(after || {}).filter((k) => JSON.stringify(before?.[k]) !== JSON.stringify(after[k])));
    setTimeout(() => { S.stamped.clear(); }, 1200);
  }
  async function saveAgent(quiet) {
    if (!S.cfg) return;
    if (S.act === 1) readCard();
    try {
      const out = await api("/api/agent", { method: "PUT", body: JSON.stringify(S.cfg) });
      S.cfg = out.config; S.authority = out.authority; S.saved = true; S.dirty = false; S.parseErr = "";
      if (!quiet) { S.stamped = new Set(["product"]); S.lastAuto = Date.now() - DWELL + 1600; go(2, true); }
    } catch (e) { S.parseErr = "Could not issue it: " + e.message; }
    render();
  }
  async function parseSentence() {
    const s = $("#sentence")?.value.trim();
    if (!s || S.parsing) return;
    S.parsing = true; S.parseErr = ""; S.parsedNote = ""; S.lastLineAt = Date.now(); render();
    try {
      const before = { ...S.cfg };
      const out = await api("/api/agent/parse", { method: "POST", body: JSON.stringify({ sentence: s }) });
      S.cfg = out.config; S.authority = out.authority; S.saved = true; S.dirty = false;
      stamp(before, S.cfg);
      S.parsedNote = `Stamped ${S.stamped.size} field${S.stamped.size === 1 ? "" : "s"} from what you said. The passport is issued; change anything on it.`;
    } catch (e) { S.parseErr = e.message; }
    S.parsing = false; render();
  }

  /* ---------------------------------------------------------------- loading */
  async function loadMarket() {
    const m = await api("/api/market");
    S.market = { scan: m.scan, agents: m.agents, age: m.age_minutes };
    S.sheet = await api("/api/sheet").catch(() => S.sheet);
    if (m.scan?.box) setBox(m.scan.box, true); else if (!S.box) setBox(DEFAULT_BOX, true);
    if (!S.scan.running) pinsFromMarket();
  }
  async function refreshLast() { try { S.last = await api("/api/runs/last"); } catch { S.last = null; } }

  async function boot() {
    initMap();
    try {
      const [agent, me] = await Promise.all([api("/api/agent"), api("/api/me").catch(() => ({})), loadMarket(), refreshLast()]);
      S.cfg = agent.config; S.authority = agent.authority; S.saved = agent.saved; S.me = me;
    } catch (e) { S.err = e.message; }
    S.act = !S.saved ? 1 : 2;
    render();
    if (S.last?.id && (S.last.status === "running" || S.last.status === "waiting")) attach(S.last.id);
  }

  /* ---------------------------------------------------------------- input */
  document.addEventListener("click", (e) => {
    const g = e.target.closest("[data-go]");
    if (g && !g.disabled) { if (+g.dataset.go === 1 && S.run?.replayOf && !S.run.play) S.run = null; go(+g.dataset.go, false); return; }
    const seg = e.target.closest("[data-seg]");
    if (seg) { readCard(); const k = seg.dataset.seg; S.cfg[k] = k === "pickup" ? seg.dataset.val === "true" : seg.dataset.val; S.dirty = true; render(); return; }
    const wire = e.target.closest("[data-wire]");
    if (wire) { const k = wire.dataset.wire; S.wireOpen.has(k) ? S.wireOpen.delete(k) : S.wireOpen.add(k); render(); return; }
    const ln = e.target.closest("[data-lane]");
    if (ln) { const k = ln.dataset.lane; S.lanesOpen.has(k) ? S.lanesOpen.delete(k) : S.lanesOpen.add(k); render();
      const t = document.querySelector(`.turns[data-slug="${CSS.escape(k)}"]`); if (t) t.scrollTop = t.scrollHeight; return; }
    const row = e.target.closest(".brow, .lr");
    if (row) {
      const a = S.market.agents.find((x) => x.slug === row.dataset.slug);
      if (a) { openRecord(a.place_id); if (mapVisible && a.lat != null) map.panTo([a.lat, a.lng]); }
      return;
    }
    const act = e.target.closest("[data-act]")?.dataset.act;
    if (!act) return;
    if (act === "save") saveAgent(false);
    else if (act === "parse") parseSentence();
    else if (act === "scan") scan();
    else if (act === "send") sendAgent();
    else if (act === "draw") { S.drawing = !S.drawing; S.drawing ? map.dragging.disable() : map.dragging.enable(); document.body.classList.toggle("drawing", S.drawing); render(); }
    else if (act === "boardAll") { S.boardAll = !S.boardAll; board(); }
    else if (act === "viewMap") { S.view = "map"; render(); }
    else if (act === "viewFloor") { S.view = "floor"; render(); }
    else if (act === "approve") resolve("approve");
    else if (act === "counter") { S.counterOpen = !S.counterOpen; renderSide(); }
    else if (act === "sendCounter") { const v = parseInt($("#counterAmt")?.value || "0", 10); if (v > 0) resolve("counter", v); }
    else if (act === "reject") resolve("reject");
    else if (act === "close") closeDrawer();
    else if (act === "sheetApply") sheetSend(null, true);
    else if (act === "sheetCancel") { S.sheetPreview = null; S.sheetFile = null; S.sheetErr = null; renderSide(); }
    else if (act === "sheetUndo") api("/api/sheet/undo", { method: "POST" }).then(async (r) => { S.sheet = r; await loadMarket(); renderSide(); }).catch((e) => { S.sheetErr = e.message; renderSide(); });
    else if (act === "replay") replay();
    else if (act === "watch") { stopReplay(); const l = liveOther(); if (l) attach(l.id); }
    else if (act === "skip") skipReplay();
    else if (act === "signout") fetch("/api/logout", { method: "POST" }).then(() => location.reload());
    else if (act === "again") { stopReplay(); S.run = null; S.view = null; clearRunMarks(); refreshLast().then(() => go(1, false)); }
  });
  document.addEventListener("change", (e) => {
    if (e.target.id === "sheetFile" && e.target.files[0]) sheetSend(e.target.files[0], false);
  });
  document.addEventListener("input", (e) => { if (e.target.matches("[data-cfg]")) { S.dirty = true; renderTop(); renderSide();
    const pill = $(".passport .band .pill"); if (pill) { pill.className = "pill warn"; pill.textContent = "Not issued yet"; } } });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { if ($("#drawer").classList.contains("open")) closeDrawer(); else if (S.drawing) { S.drawing = false; map.dragging.enable(); document.body.classList.remove("drawing"); render(); } }
    if (e.key === "Enter" && !e.shiftKey && e.target.id === "sentence") { e.preventDefault(); parseSentence(); }
  });
  setInterval(() => document.querySelectorAll(".secs[data-since]").forEach((el) => { el.textContent = `${Math.round((Date.now() - S.lastLineAt) / 1000)} s`; }), 1000);

  boot();
})();
