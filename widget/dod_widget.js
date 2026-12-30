// Deadline or Die: Home Screen widget for Scriptable (iPhone).
// Get your copy in the app: Settings > Phone & locks > Home Screen widget. That one has your feed address filled in.
// It only reads a small summary (coins, streak, level, car, qualifying, next deadlines). It can't change anything.
const FEED = "";
const APP = "";

const F = await load();
const NOW = Date.now() / 1000;
const V = view(F, NOW);
const size = config.widgetFamily || "medium";
const w = size === "small" ? small() : big(size === "large" || size === "extraLarge");
if (config.runsInWidget) Script.setWidget(w);
else await w.presentMedium();
Script.complete();

// ───────── the feed: newest message, or the last one this phone saw ─────────
async function load() {
  const fm = FileManager.local();
  const path = fm.joinPath(fm.documentsDirectory(), "dod-widget-feed.json");
  if (FEED) {
    try {
      const r = new Request(FEED);
      r.timeoutInterval = 8;
      const lines = (await r.loadString()).split("\n").filter(x => x.trim()).map(x => JSON.parse(x));
      const m = lines.filter(x => x.event === "message").pop();
      const f = m && JSON.parse(m.message);
      if (f && f.v && f.days) {
        fm.writeString(path, JSON.stringify(f));
        return f;
      }
    } catch (e) { /* offline or ntfy is down: use the copy */ }
  }
  try {
    return fm.fileExists(path) ? JSON.parse(fm.readString(path)) : null;
  } catch (e) {
    return null;
  }
}

// ───────── what to shout about right now ─────────
function view(f, now) {
  const RED = ["#dc2626", "#991b1b"], ORANGE = ["#c2410c", "#8a2f0a"], GREEN = ["#15803d", "#14532d"],
    BLUE = ["#2563eb", "#1e40af"], TEAL = ["#0e7490", "#155e75"], GREY = ["#4b5563", "#1f2937"];
  if (!f) return { bg: GREY, kicker: "DEADLINE OR DIE", hero: FEED ? "No signal yet" : "Not set up",
    sub: FEED ? "Open the app once" : "Copy the script from the app's Settings", wake: now + 900 };
  const day = f.days.filter(d => d.s <= now).pop() || f.days[0];
  const later = f.days.find(d => d.s > now);
  const next = f.next.find(t => t.d > now);
  const wakes = [now + 900, later && later.s, next && next.d, day.c].filter(t => t && t > now + 5);
  const v = { wake: Math.min(...wakes), to: "mission", next: f.next.filter(t => t.d > now - 1800) };
  const today = day === f.days[0];
  if (day.k !== "away" && next && next.d - now <= 2 * 3600) {
    v.next = v.next.filter(t => t !== next);
    return Object.assign(v, { bg: RED, kicker: "RED ZONE", until: next.d, sub: next.t });
  }
  if (!later) return Object.assign(v, { bg: GREY, kicker: "LOST CONTACT", hero: "Open the app", sub: "Last update " + when(f.at) });
  if (day.k === "away") return Object.assign(v, { bg: TEAL, kicker: "OFF TRACK", hero: "Vacation",
    sub: f.back ? "Back on the grid " + when(f.back, true) : "Nothing counts today" });
  if (day.k === "rest") return Object.assign(v, { bg: TEAL, kicker: "TODAY", hero: "Pit stop", sub: "Rest. Nothing counts today" });
  if (day.q) {
    const [d, n] = today ? f.mission : [0, 0];
    return Object.assign(v, { bg: GREEN, kicker: "TODAY", hero: "Qualified",
      sub: !n ? "Now go finish it" : d >= n ? "Mission complete" : `Mission ${d} of ${n} done` });
  }
  if (day.k === "free") return Object.assign(v, { bg: BLUE, kicker: "TODAY", hero: "Free practice", sub: "Qualifying is optional" });
  if (now < day.c) return Object.assign(v, { bg: day.c - now <= 3600 ? RED : ORANGE, kicker: "NOT QUALIFIED", until: day.c,
    sub: "Lock in by " + clock(day.c) });
  return Object.assign(v, { bg: RED, kicker: "SAFETY CAR IS OUT", hero: "Missed it", sub: "30 min on anything real" });
}

// ───────── layouts ─────────
function base() {
  const x = new ListWidget();
  const g = new LinearGradient();
  g.colors = V.bg.map(c => new Color(c));
  g.locations = [0, 1];
  x.backgroundGradient = g;
  x.setPadding(13, 15, 12, 15);
  x.refreshAfterDate = new Date(V.wake * 1000);
  if (APP) x.url = APP + (V.to ? "?to=" + V.to : "");
  return x;
}

function small() {
  const x = base();
  head(x, 28);
  x.addSpacer();
  if (V.next && V.next.length) deadline(x, V.next[0], true);
  x.addSpacer(6);
  stats(x, false);
  return x;
}

function big(tall) {
  const x = base();
  const top = x.addStack();
  const left = top.addStack();
  left.layoutVertically();
  left.size = new Size(172, 0); // a ticking clock would take the whole row otherwise
  head(left, tall ? 34 : 30);
  top.addSpacer();
  if (F && F.car.art) {
    const im = top.addImage(car(F.car));
    im.imageSize = tall ? new Size(122, 48) : new Size(116, 45);
  }
  x.addSpacer();
  const rows = (V.next || []).slice(0, tall ? 4 : 2);
  rows.forEach((t, i) => {
    if (i) x.addSpacer(tall ? 10 : 4);
    deadline(x, t, false);
  });
  if (F && !rows.length) text(x, "Nothing else on the board", 13, "medium", 0.85);
  x.addSpacer(tall ? null : 7);
  stats(x, true);
  return x;
}

function head(s, pt) {
  text(s, V.kicker, 11, "bold", 0.9);
  s.addSpacer(1);
  if (V.until) { // ticks by itself, second by second, between refreshes
    const d = s.addDate(new Date(V.until * 1000));
    d.applyTimerStyle();
    d.font = Font.boldMonospacedSystemFont(pt - 2);
    d.textColor = Color.white();
    d.lineLimit = 1;
    d.minimumScaleFactor = 0.6;
  } else text(s, V.hero, pt - 4, "heavy", 1);
  s.addSpacer(1);
  text(s, V.sub, 13, "semibold", 0.95);
}

function deadline(s, t, stacked) {
  const left = t.d - NOW;
  if (stacked) {
    text(s, t.t, 12, "semibold", 1);
    text(s, "due " + when(t.d), 11, "medium", 0.85);
    return;
  }
  const r = s.addStack();
  r.centerAlignContent();
  text(r, t.t, 13, "semibold", 1);
  r.addSpacer();
  r.addSpacer(8);
  text(r, left < 0 ? "now" : left < 86400 ? span(left) : when(t.d), 12, "bold", left < 86400 ? 1 : 0.85, 1);
}

function stats(s, wide) {
  if (!F) return;
  const r = s.addStack();
  r.centerAlignContent();
  const bits = [["🪙", F.coins], ["🔥", F.day_streak]];
  if (wide) bits.push(["🧑‍✈️", "Lv " + F.level], ["🔧", F.car.pc + "%"]);
  bits.forEach(([e, n], i) => {
    if (i) r.addSpacer(wide ? 13 : 10);
    text(r, `${e} ${n}`, 13, "bold", 1);
  });
  r.addSpacer();
  if (wide && NOW - F.at > 6 * 3600) text(r, "as of " + when(F.at), 10, "medium", 0.8);
}

function text(s, str, pt, weight, alpha, scale) {
  const t = s.addText(String(str));
  t.font = Font[weight + "SystemFont"](pt);
  t.textColor = new Color("#ffffff", alpha);
  t.lineLimit = 1;
  t.minimumScaleFactor = scale || 0.75;
  return t;
}

// ───────── words for times ─────────
function clock(s) {
  const d = new Date(s * 1000), h = d.getHours(), m = d.getMinutes();
  return `${h % 12 || 12}${m ? ":" + String(m).padStart(2, "0") : ""} ${h < 12 ? "AM" : "PM"}`;
}

function when(s, dayOnly) {
  const d = new Date(s * 1000), a = new Date(NOW * 1000);
  const days = Math.round((new Date(d.getFullYear(), d.getMonth(), d.getDate()) - new Date(a.getFullYear(), a.getMonth(), a.getDate())) / 864e5);
  const name = days === 0 ? "today" : days === 1 ? "tomorrow"
    : ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][d.getDay()]
      + (days > 1 && days < 6 ? "" : ` ${["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][d.getMonth()]} ${d.getDate()}`);
  return dayOnly || days > 1 ? name : `${name} ${clock(s)}`;
}

function span(sec) {
  const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60);
  return h ? `${h}h ${m}m` : `${m}m`;
}

// ───────── your car, from its real outline ─────────
function car(c) {
  const a = c.art, [FO, WB, TD, SILL, L, H] = a.w;
  const W = 512, HT = 200, k = Math.min((W - 24) / L, (HT - 24) / H);
  const x0 = (W + L * k) / 2, y0 = HT - 10; // faces right, on the ground
  const P = (f, z) => new Point(x0 - f * k, y0 - z * k);
  const ctx = new DrawContext();
  ctx.size = new Size(W, HT);
  ctx.opaque = false;
  ctx.respectScreenScale = false;
  const pts = a.o.reduce((r, v, i) => (i % 2 ? r[r.length - 1].push(v) : r.push([v]), r), []);
  const body = new Path();
  spline(body, pts, a.k, P);
  body.addLine(P(L, SILL));
  body.addLine(P(0, SILL));
  body.addLine(P(pts[0][0], pts[0][1]));
  ctx.addPath(body);
  ctx.setFillColor(new Color(c.paint));
  ctx.fillPath();
  ctx.addPath(body);
  ctx.setStrokeColor(new Color("#ffffff", 0.9)); // any paint reads on any background
  ctx.setLineWidth(5);
  ctx.strokePath();
  const gp = a.g.reduce((r, v, i) => (i % 2 ? r[r.length - 1].push(v) : r.push([v]), r), []);
  const glass = new Path();
  gp.forEach((q, i) => (i ? glass.addLine(P(q[0], q[1])) : glass.move(P(q[0], q[1]))));
  glass.addLine(P(gp[0][0], gp[0][1]));
  ctx.addPath(glass);
  ctx.setFillColor(new Color("#0b0f16"));
  ctx.fillPath();
  for (const f of [FO, FO + WB]) for (const [r, col] of [[TD / 2 + 5, "#0b0f16"], [TD / 2 * 0.62, "#d7dbe2"], [TD / 2 * 0.16, "#0b0f16"]]) {
    const p = P(f, TD / 2 + r);
    ctx.setFillColor(new Color(col));
    ctx.fillEllipse(new Rect(p.x - r * k, p.y, 2 * r * k, 2 * r * k));
  }
  return ctx.getImage();
}

function spline(path, pts, corners, P) { // the same curve the app draws its cars with
  const T = 0.235, sharp = new Set(corners), q = pts.map(p => P(p[0], p[1]));
  path.move(q[0]);
  for (let i = 0; i < q.length - 1; i++) {
    const p1 = q[i], p2 = q[i + 1];
    const p0 = i > 0 && !sharp.has(i) ? q[i - 1] : p1, p3 = i + 2 < q.length && !sharp.has(i + 1) ? q[i + 2] : p2;
    path.addCurve(p2, new Point(p1.x + (p2.x - p0.x) * T, p1.y + (p2.y - p0.y) * T),
      new Point(p2.x - (p3.x - p1.x) * T, p2.y - (p3.y - p1.y) * T));
  }
}
