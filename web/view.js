// Drawing shared by the app and the page you can send to other people.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const num = (v, d = 0) => Number(v).toLocaleString("en-US", { maximumFractionDigits: d, minimumFractionDigits: d });
const smart = (v) => num(v, v < 10 ? 2 : v < 100 ? 1 : 0);
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const MARK = { good: "Good", warn: "Look at this", bad: "Problem", none: "Not tested" };
const tag = (tone, words) => `<span class="tag ${tone}">${esc(words || MARK[tone])}</span>`;

// ---------- the chip ----------
// load 0 to 100 becomes ember dark to white hot
const RAMP = [[0, 54, 38, 31], [35, 176, 52, 18], [70, 255, 122, 69], [100, 255, 240, 226]];
function glow(load) {
  const v = Math.max(0, Math.min(100, load || 0));
  const i = Math.max(1, RAMP.findIndex((s) => v <= s[0]));
  const [a, b] = [RAMP[i - 1], RAMP[i]], f = (v - a[0]) / (b[0] - a[0]);
  return `rgb(${[1, 2, 3].map((n) => Math.round(a[n] + (b[n] - a[n]) * f)).join(",")})`;
}
function chip(el, mac) {
  const groups = [...mac.groups].sort((a, b) => b.first - a.first);
  const cells = (n, first, kind) => Array.from({ length: n }, (_, i) => `<i data-${kind}="${first + i}"></i>`).join("");
  el.classList.add("chip");
  el.innerHTML = `<div class="die">
    <div class="mem"><u></u><span>Memory<b data-v="ram"></b></span></div>
    <div class="cores">${groups.map((g, i) => `<div class="unit ${i ? "" : "big"}"><p>${g.count} ${esc(g.name)}${/core/i.test(g.name) ? "" : " cores"}<b data-group="${g.first},${g.count}"></b></p>
      <div class="cells" style="--n:${g.count > 6 ? Math.ceil(g.count / 2) : g.count}">${cells(g.count, g.first, "core")}</div></div>`).join("")}
      ${mac.gpu.cores ? `<div class="unit gpu"><p>${mac.gpu.cores} Graphics cores<b data-v="gpu"></b></p>
      <div class="cells" style="--n:${Math.min(20, Math.ceil(mac.gpu.cores / 2))}">${cells(mac.gpu.cores, 0, "gpu")}</div></div>` : ""}</div>
    <div class="mem"><u></u></div></div>
    <p class="etch"><span>${esc(mac.chip)}</span><span data-v="watts"></span></p>`;
}
function lightChip(el, now) {
  if (!el.firstChild || !now.cores) return;
  $$("[data-core]", el).forEach((c) => {
    const load = now.cores[c.dataset.core] || 0;
    c.style.background = glow(load);
    c.title = `Core ${+c.dataset.core + 1}: ${Math.round(load)}%`;
  });
  $$("[data-gpu]", el).forEach((c) => (c.style.background = glow(now.gpu)));
  $$("[data-group]", el).forEach((b) => {
    const [first, count] = b.dataset.group.split(",").map(Number);
    b.textContent = Math.round(now.cores.slice(first, first + count).reduce((a, c) => a + c, 0) / count) + "%";
  });
  $$(".mem u", el).forEach((u) => (u.style.height = now.ram + "%"));
  const set = (k, v) => { const b = $(`[data-v=${k}]`, el); if (b) b.textContent = v; };
  set("ram", Math.round(now.ram) + "%");
  set("gpu", now.gpu == null ? "" : now.gpu + "%");
  set("watts", now.watts == null ? "" : "about " + num(now.watts) + " W");
}

// ---------- line charts ----------
// series: [{ name, points: [[x, y]], tone }]. One scale for all of them.
function lines(el, series, { unit = "", digits = 0, top, xName = (x) => x, ticks, height = 190, label = "", bare = false }) {
  const draw = () => {
    const W = el.clientWidth;
    if (!W) return;
    const pad = bare ? { l: 0, r: 0, t: 3, b: 1 } : { l: 46, r: 14, t: 14, b: 26 };
    const all = series.flatMap((s) => s.points).filter((p) => p[1] != null);
    if (all.length < 2) { el.innerHTML = ""; return; }
    const xs = all.map((p) => p[0]), lo = Math.min(...xs), hi = Math.max(...xs);
    let max = top || Math.max(...all.map((p) => p[1])) * 1.08 || 1;
    if (!top) {
      const step = 10 ** Math.floor(Math.log10(max)), n = max / step;
      max = (n <= 1 ? 1 : n <= 2 ? 2 : n <= 4 ? 4 : n <= 6 ? 6 : 10) * step;
    }
    const X = (x) => pad.l + ((x - lo) / (hi - lo || 1)) * (W - pad.l - pad.r);
    const Y = (y) => height - pad.b - (Math.min(y, max) / max) * (height - pad.t - pad.b);
    const path = (pts) => pts.filter((p) => p[1] != null).map((p, i) => `${i ? "L" : "M"}${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`).join("");
    const main = series[0].points.filter((p) => p[1] != null);
    const marks = ticks || [lo, hi];
    el.innerHTML = `<svg width="${W}" height="${height}" role="img" aria-label="${esc(label)}">
      ${bare ? "" : [0, 0.5, 1].map((f) => `<line class="rule" x1="${pad.l}" x2="${W - pad.r}" y1="${Y(max * f)}" y2="${Y(max * f)}"/><text x="${pad.l - 8}" y="${Y(max * f) + 4}" text-anchor="end">${num(max * f, max < 4 ? 1 : 0)}</text>`).join("")
        + marks.map((x, i) => `<text x="${X(x)}" y="${height - 6}" text-anchor="${i === 0 ? "start" : i === marks.length - 1 ? "end" : "middle"}">${esc(xName(x))}</text>`).join("")}
      <path class="fill" d="${path(main)}L${X(main.at(-1)[0])} ${Y(0)}L${X(main[0][0])} ${Y(0)}Z"/>
      ${series.map((s) => `<path class="line ${s.tone || ""}" d="${path(s.points)}"/>`).reverse().join("")}
      <g class="aim" hidden><line y1="${pad.t}" y2="${height - pad.b}"/>${series.map((s) => `<circle class="${s.tone || ""}" r="4.5"/>`).join("")}</g></svg>`;
    const aim = $(".aim", el);
    aim.style.display = "none";
    el.onpointermove = (e) => {
      const at = lo + ((e.clientX - el.getBoundingClientRect().left - pad.l) / (W - pad.l - pad.r)) * (hi - lo);
      const near = main.reduce((a, b) => (Math.abs(b[0] - at) < Math.abs(a[0] - at) ? b : a));
      aim.style.display = "";
      $("line", aim).setAttribute("x1", X(near[0]));
      $("line", aim).setAttribute("x2", X(near[0]));
      const rows = series.map((s, i) => {
        const p = s.points.find((q) => q[0] === near[0]), dot = $$("circle", aim)[i];
        dot.style.display = p?.[1] == null ? "none" : "";
        if (p?.[1] == null) return "";
        dot.setAttribute("cx", X(p[0]));
        dot.setAttribute("cy", Y(p[1]));
        return `<b>${num(p[1], digits)} ${esc(unit)}</b>${series.length > 1 ? " " + esc(s.name) : ""}<br>`;
      }).join("");
      tip(e, rows + `<span>${esc(xName(near[0]))}</span>`);
    };
    el.onpointerleave = () => { aim.style.display = "none"; tip(); };
  };
  el.redraw = draw;
  if (!el.watch) (el.watch = new ResizeObserver(() => el.redraw())).observe(el);
  draw();
}
function tip(e, html) {
  let box = $("#tip");
  if (!box) { box = document.createElement("div"); box.id = "tip"; document.body.append(box); }
  box.hidden = !html;
  if (!html) return;
  box.innerHTML = html;
  box.style.left = Math.max(8, Math.min(e.clientX + 14, innerWidth - box.offsetWidth - 8)) + "px";
  box.style.top = Math.max(8, e.clientY - box.offsetHeight - 12) + "px";
}

// ---------- the report ----------
const noteList = (notes) => `<ul class="notes">${notes.map(([tone, title, more]) =>
  `<li>${tag(tone)}<div><b>${esc(title)}</b><p>${esc(more)}</p></div></li>`).join("")}</ul>`;
const kb = (v) => (v >= 1024 ? `${v / 1024} MB` : `${v} KB`);

// bars share one scale; the thin line marks 1x, the reference laptop
function bars(parts, other) {
  const top = Math.max(2000, ...parts.map((p) => p.score), ...(other || []).map((p) => p.score)) * 1.02;
  const bar = (v, cls = "") => `<span class="bar ${cls}"><i style="width:${(v / top) * 100}%"></i><s style="left:${100000 / top}%"></s></span>`;
  return `<div class="bars">${parts.map((p) => {
    const was = other?.find((o) => o.name === p.name), gap = was && Math.round((p.score / was.score - 1) * 100);
    return `<div class="row"><div><b>${esc(p.name)}</b><small>${esc(p.about)}</small></div>
      <div class="pair">${bar(p.score)}${was ? bar(was.score, "old") : ""}</div>
      <div class="val"><b>${esc(p.times)}</b><small>${num(p.score)}${was ? ` <em class="${Math.abs(gap) < 3 ? "" : gap > 0 ? "up" : "down"}">${gap > 0 ? "+" : ""}${gap}%</em>` : " points"}</small></div></div>`;
  }).join("")}</div>`;
}

function reportHtml(r, other) {
  const g = r.gpu, chart = (id, title, text) => `<figure><h3>${title}</h3><p>${text}</p><div class="plot" data-plot="${id}"></div></figure>`;
  const charts = [
    r.load?.length > 5 && chart("load", "Processor load during the test", "Each part of the test shows up as its own block of work."),
    new Set(r.watts).size > 20 && chart("watts", "Power use during the test", "Worked out from the battery's own meter, in watts."),
    r.stress?.length > 5 && chart("stress", `Held ${num(r.kept ?? 0)}% of its speed flat out`, "A flat line means the cooling keeps up."),
    r.scaling && chart("scaling", `${num(r.scaling.at(-1)[1] / r.scaling[0][1], 1)}x faster with every core working`, "Blue is perfect scaling. This is mostly matrix maths, which levels off early when cores share matrix hardware."),
    r.delay?.length > 2 && chart("delay", "Read time by block size", "It climbs as each cache runs out. Reads overlap here, so a single read on its own takes longer."),
  ].filter(Boolean);
  const extra = [
    g?.valid && ["Graphics", `${num(g.gflops)} GFLOPS`, `${g.browser}, ${g.estimated ? "estimated with WebGL" : "measured with WebGPU"}`],
    g?.valid && g.gflops_fp16 && ["Graphics, half precision", `${num(g.gflops_fp16)} GFLOPS`, "The kind AI models use"],
    g?.valid && g.bandwidth && ["Graphics memory", `${num(g.bandwidth)} GB/s`, "Read and write together"],
    g?.native?.tflops_fp32 && ["Graphics, direct", `${num(g.native.tflops_fp32, 1)} TFLOPS`, "Outside the browser, with MLX"],
    r.integrity?.checked_gb && ["Memory checked", `${num(r.integrity.checked_gb)} GB`, `${r.integrity.errors} errors found`],
    r.internet && ["Download", `${num(r.internet.down)} Mbps`, `Upload ${num(r.internet.up)} Mbps`],
    r.internet && ["Ping", `${num(r.internet.ping)} ms`, `Varies by ${num(r.internet.jitter, 1)} ms`],
  ].filter(Boolean);
  return `
  ${r.parts.length ? `<section class="wrap"><div class="head"><h2>How each part did</h2><p>The thin line is 1x, PowerScope's reference mid-range laptop.${other ? ` <span class="legend"><i></i>This result</span> <span class="legend old"><i></i>${esc(other.when)}</span>` : ""}</p></div>${bars(r.parts, other?.parts)}</section>` : ""}
  ${r.uses.some((u) => u.tone !== "none") ? `<section class="wrap"><div class="head"><h2>What it is good for</h2><p>Estimated from the scores above, not from testing particular apps.</p></div>
    <div class="uses">${r.uses.map((u) => `<div><b>${esc(u.name)}</b>${tag(u.tone, u.level)}<p>${esc(u.why)}</p></div>`).join("")}</div></section>` : ""}
  ${r.notes.length ? `<section class="wrap"><h2>What we noticed</h2>${noteList(r.notes)}</section>` : ""}
  ${charts.length ? `<section class="wrap"><h2>During the test</h2><div class="figures">${charts.join("")}</div></section>` : ""}
  ${extra.length ? `<section class="wrap"><h2>Also measured</h2><div class="facts">${extra.map(([k, v, s]) => `<div><span>${esc(k)}</span><b>${esc(v)}</b><small>${esc(s)}</small></div>`).join("")}</div></section>` : ""}
  ${r.metrics.length ? `<section class="wrap"><h2>Every number</h2><div class="tables">${r.metrics.map((m) => `<table><thead><tr><th>${esc(m.title)}</th><th>Result</th><th>Reference</th><th>Speed</th></tr></thead><tbody>${m.rows.map((x) =>
    `<tr><td>${esc(x.name)}</td><td><b>${smart(x.value)}</b> ${esc(x.unit)}</td><td>${smart(x.usual)}</td><td>${num(x.points / 1000, 1)}x</td></tr>`).join("")}</tbody></table>`).join("")}</div></section>` : ""}`;
}
function plotReport(r, root) {
  const at = (id) => $(`[data-plot=${id}]`, root), sec = (x) => `${Math.round(x)} s`, idx = (a) => a.map((v, i) => [i, v]);
  if (at("load")) lines(at("load"), [{ points: idx(r.load) }], { unit: "%", top: 100, xName: sec, label: "Processor load over the test" });
  if (at("watts")) lines(at("watts"), [{ points: idx(r.watts) }], { unit: "W", digits: 1, xName: sec, label: "Power use over the test" });
  if (at("stress")) lines(at("stress"), [{ points: r.stress }], { unit: "blocks/s", xName: sec, label: "Speed under long load" });
  if (at("scaling")) {
    const one = r.scaling[0][1];
    lines(at("scaling"), [{ name: "measured", points: r.scaling.map(([c, v]) => [c, v / one]) }, { name: "perfect", tone: "two", points: r.scaling.map(([c]) => [c, c]) }],
      { unit: "x", digits: 1, xName: (c) => `${c} core${c > 1 ? "s" : ""}`, label: "Speed by number of cores" });
  }
  if (at("delay")) lines(at("delay"), [{ points: r.delay.map((p, i) => [i, p[1]]) }], { unit: "ns", digits: 1, xName: (i) => kb(r.delay[i][0]),
    ticks: [0, 4, 9, r.delay.length - 1].filter((v, i, a) => v < r.delay.length && a.indexOf(v) === i), label: "Read time by block size" });
}
// the big number and its ruler
function verdict(r) {
  const top = Math.max(2000, (r.overall || 0) * 1.12), at = (v) => `${(v / top) * 100}%`;
  return `<div class="verdict"><div class="score"><b data-count="${r.overall || ""}">${r.overall ? num(r.overall) : "No score"}</b>${r.grade ? `<span>Grade ${esc(r.grade[0])}</span>` : ""}</div>
    <div><h1>${esc(r.headline)}</h1><p>${esc(r.summary)}</p><p class="meta">${esc(r.mac)}${r.chip ? `, ${esc(r.chip)}` : ""}. ${esc(r.plan)} test, ${esc(r.when)}, ${r.seconds >= 60 ? `${Math.floor(r.seconds / 60)} min ` : ""}${r.seconds % 60} s.</p></div>
    ${r.overall ? `<div class="ruler" role="img" aria-label="${r.overall} points. The reference laptop has 1000."><i style="width:${at(r.overall)}"></i><span class="ref" style="left:${at(1000)}">Reference laptop, 1,000</span><span class="you" style="left:${at(r.overall)}">This Mac</span></div>` : ""}</div>`;
}
function countUp(root) {
  $$("[data-count]", root).forEach((el) => {
    const goal = +el.dataset.count;
    if (!goal || calm()) return;
    const start = performance.now();
    const step = (t) => {
      const f = Math.min(1, (t - start) / 1100);
      el.textContent = num(goal * (1 - (1 - f) ** 4));
      if (f < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });
}
