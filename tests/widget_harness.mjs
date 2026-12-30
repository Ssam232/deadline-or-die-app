// Runs widget/dod_widget.js the way Scriptable would, with stand-ins for its API that refuse anything Scriptable
// doesn't have. Input (stdin): {src, family, now (epoch s), reply (text or null = offline), cached}. Output: JSON.
import vm from "node:vm";
const { src, family, now, reply, cached } = JSON.parse(await new Response(process.stdin).text());
const strict = (name, o) => new Proxy(o, {
  get(t, k) { if (k in t || typeof k === "symbol" || k === "then" || k === "toJSON") return t[k]; throw new TypeError(`${name}.${String(k)} isn't in Scriptable`); },
  set(t, k, v) { if (!(k in t)) throw new TypeError(`${name}.${String(k)} isn't in Scriptable`); t[k] = v; return true; } });
const num = (...v) => { if (v.some(x => !Number.isFinite(x))) throw new TypeError("not a number: " + v); };
class Size { constructor(w, h) { num(w, h); this.width = w; this.height = h; } }
class Point { constructor(x, y) { num(x, y); this.x = x; this.y = y; } }
class Rect { constructor(x, y, w, h) { num(x, y, w, h); Object.assign(this, { x, y, width: w, height: h }); } }
class Color { constructor(hex, alpha = 1) { if (!/^#[0-9a-f]{6}$/i.test(hex)) throw new TypeError("colour " + hex); this.hex = hex; this.alpha = alpha; } static white() { return new Color("#ffffff"); } }
const Font = {};
for (const w of ["medium", "semibold", "bold", "heavy"]) for (const f of ["", "Monospaced"])
  Font[w + f + "SystemFont"] = function (s) { if (this !== Font) throw new TypeError("Font method called without Font"); num(s); return { w, s, mono: !!f }; };
class LinearGradient { constructor() { return strict("LinearGradient", { colors: [], locations: [] }); } }
class Path { constructor() { this.d = ""; } move(p) { this.d += `M${p.x},${p.y}`; } addLine(p) { this.d += `L${p.x},${p.y}`; }
  addCurve(p, a, b) { this.d += `C${a.x},${a.y} ${b.x},${b.y} ${p.x},${p.y}`; } }
class DrawContext { constructor() { let fill, stroke, lw, path; const ops = [];
  return strict("DrawContext", { size: null, opaque: true, respectScreenScale: true, addPath(p) { path = p.d; }, setFillColor(c) { fill = c; },
    setStrokeColor(c) { stroke = c; }, setLineWidth(n) { lw = n; }, fillPath() { ops.push(`<path d="${path}" fill="${fill.hex}"/>`); },
    strokePath() { ops.push(`<path d="${path}" fill="none" stroke="${stroke.hex}" stroke-opacity="${stroke.alpha}" stroke-width="${lw}"/>`); },
    fillEllipse(r) { ops.push(`<ellipse cx="${r.x + r.width / 2}" cy="${r.y + r.height / 2}" rx="${r.width / 2}" ry="${r.height / 2}" fill="${fill.hex}"/>`); },
    getImage() { return { svg: `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${this.size.width} ${this.size.height}">${ops.join("")}</svg>` }; } }); } }
const leaf = (type, o) => strict(type, { type, font: null, textColor: null, lineLimit: 0, minimumScaleFactor: 1, applyTimerStyle() { this.timer = true; }, timer: false, ...o });
const box = (type, extra = {}) => { const kids = []; return strict(type, { type, kids, dir: type === "widget" ? "v" : "h", size: null, center: false,
  addStack() { const s = box("stack"); kids.push(s); return s; }, addText(t) { if (typeof t !== "string") throw new TypeError("addText wants a string"); const x = leaf("text", { text: t }); kids.push(x); return x; },
  addDate(d) { const x = leaf("date", { date: d.getTime() / 1000 }); kids.push(x); return x; }, addImage(i) { const x = strict("image", { type: "image", svg: i.svg, imageSize: null }); kids.push(x); return x; },
  addSpacer(n) { kids.push({ type: "spacer", n: n ?? null }); }, layoutVertically() { this.dir = "v"; }, centerAlignContent() { this.center = true; }, setPadding(...p) { num(...p); this.pad = p; }, pad: [0, 0, 0, 0], ...extra }); };
const out = { requests: [], shown: null, saved: null, done: false };
const files = cached ? { "/docs/dod-widget-feed.json": cached } : {};
const fm = strict("FileManager", { documentsDirectory: () => "/docs", joinPath: (a, b) => a + "/" + b, fileExists: p => p in files, readString: p => files[p],
  writeString(p, s) { files[p] = s; out.saved = s; } });
class FakeDate extends Date { constructor(...a) { a.length ? super(...a) : super(now * 1000); } static now() { return now * 1000; } }
const ctx = vm.createContext({ Size, Point, Rect, Color, Font: strict("Font", Font), LinearGradient, Path, DrawContext, Date: FakeDate, FileManager: { local: () => fm },
  ListWidget: class { constructor() { return box("widget", { backgroundGradient: null, refreshAfterDate: null, url: null, async presentMedium() { out.shown = this; } }); } },
  Request: class { constructor(u) { out.requests.push(u); return strict("Request", { timeoutInterval: 60, async loadString() { if (reply == null) throw new Error("offline"); return reply; } }); } },
  Script: { setWidget(w) { out.shown = w; }, complete() { out.done = true; } }, config: { runsInWidget: !!family, widgetFamily: family || null } });
Font.boldSystemFont; // (Scriptable's Font methods need to be called on Font itself)
ctx.Font = Font;
await vm.runInContext(`(async () => {${src}\n})()`, ctx);
process.stdout.write(JSON.stringify(out));
