// Pages, live readings, tests and results.
let mac = null, live = null, tests = null, history_ = [], watching = false, gpuDone = "", shown = "", against = "", errorShown = false;

async function api(path, body) {
  const reply = await fetch("/api/" + path, body && { method: "POST", headers: { "Content-Type": "application/json", "X-PowerScope": "1" }, body: JSON.stringify(body) });
  const data = await reply.json();
  if (!reply.ok) throw new Error(data.error || "Something went wrong");
  return data;
}
function toast(words) {
  const el = $("#toast");
  el.textContent = words;
  el.hidden = false;
  clearTimeout(toast.t);
  toast.t = setTimeout(() => (el.hidden = true), 4000);
}
async function ask(title, list, yes) {
  $("#askTitle").textContent = title;
  $("#askList").innerHTML = list.map((l) => `<li>${esc(l)}</li>`).join("");
  $("#askYes").textContent = yes;
  const box = $("#ask");
  box.returnValue = "no";
  box.showModal();
  await new Promise((r) => box.addEventListener("close", r, { once: true }));
  return box.returnValue === "yes";
}
const load = (key, fallback) => { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; } };
const keep = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private window: just not remembered */ } };

// ---------- pages ----------
const page = () => location.hash.slice(1).split("/")[0] || "overview";
function show() {
  const [name, id] = (location.hash.slice(1) || "overview").split("/"), real = $$(".page").some((p) => p.id === name) ? name : "overview";
  $$(".page").forEach((p) => (p.hidden = p.id !== real));
  $$("nav a").forEach((a) => (a.hash === "#" + real ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current")));
  document.title = real === "overview" ? "PowerScope" : `${$(`nav a[href="#${real}"]`).textContent} · PowerScope`;
  if (real === "results") openResult(id);
  if (live) paint();
  scrollTo(0, 0);
}
addEventListener("hashchange", show);
const dark = () => (document.documentElement.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")) === "dark";
const themeWord = () => ($("#theme").textContent = dark() ? "Light mode" : "Dark mode");
$("#theme").onclick = () => { const t = dark() ? "light" : "dark"; document.documentElement.dataset.theme = t; localStorage.setItem("ps2-theme", t); themeWord(); };
themeWord();

// ---------- this mac ----------
async function readMac() {
  mac = await api("mac");
  if (mac.error || !mac.name) { $("#macName").textContent = "PowerScope"; $("#macLine").textContent = mac.error || "The Mac details could not be read."; return; }
  $("#macName").textContent = mac.name;
  $("#macLine").textContent = `${mac.chip}: ${mac.summary[0][2]}${mac.groups.length > 1 ? " cores" : ""}${mac.gpu.cores ? `, ${mac.gpu.cores} graphics cores` : ""}, ${mac.facts.ram_gb} GB of memory.`;
  chip($("#chipHome"), mac);
  chip($("#chipRun"), mac);
  $("#summary").innerHTML = mac.summary.filter((s) => s[1]).map(([k, v, s]) => `<div><span>${esc(k)}</span><b>${esc(v)}</b><small>${esc(s)}</small></div>`).join("");
  $("#healthTitle").textContent = `Health: ${mac.health_points} out of 100`;
  const order = { bad: 0, warn: 1, good: 2 };
  $("#health").innerHTML = noteList([...mac.health].sort((a, b) => order[a[0]] - order[b[0]]));
  details();
  dials();
  if (live) paint();
}
function details() {
  const find = $("#find").value.trim().toLowerCase(), secret = $("#private").checked;
  const hit = (...t) => !find || t.join(" ").toLowerCase().includes(find);
  const light = (t) => {
    const at = find ? String(t).toLowerCase().indexOf(find) : -1;
    return at < 0 ? esc(t) : `${esc(t.slice(0, at))}<mark>${esc(t.slice(at, at + find.length))}</mark>${esc(t.slice(at + find.length))}`;
  };
  $("#details").innerHTML = mac.sections.map((s) => {
    const blocks = s.blocks.map((b) => {
      const all = hit(b.title, s.title) && find;
      if (b.table) {
        if (b.private && !secret) return find ? "" : `<div class="block"><h3>${esc(b.title)}</h3><p class="fine">${b.table.length} hidden. Turn on private details to see them.</p></div>`;
        const list = b.table.filter((r) => all || hit(...r));
        return list.length ? `<div class="block grid ${list.length > 12 ? "big" : ""}"><h3>${light(b.title)}</h3><div class="scroll" tabindex="0"><table><thead><tr>${b.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${list.map((r) => `<tr>${r.map((c) => `<td>${light(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div></div>` : "";
      }
      const list = b.rows.filter((r) => all || hit(r.k, r.private && !secret ? "" : r.v));
      return list.length ? `<div class="block"><h3>${light(b.title)}</h3><table><tbody>${list.map((r) => `<tr><td>${light(r.k)}</td><td>${r.private && !secret ? "Hidden" : light(r.v)}</td></tr>`).join("")}</tbody></table></div>` : "";
    }).join("");
    return blocks && `<section class="wrap"><h2>${esc(s.title)}</h2><div class="blocks">${blocks}</div></section>`;
  }).join("") || `<section class="wrap"><p class="empty">Nothing matches "${esc(find)}".</p></section>`;
}
$("#find").oninput = $("#private").onchange = () => mac?.sections && details();
$("#copy").onclick = async () => {
  if (!mac?.sections) return;
  const secret = $("#private").checked;
  const words = mac.sections.map((s) => `${s.title}\n${s.blocks.map((b) => `  ${b.title}\n${b.table ? (b.private && !secret ? "" : b.table.map((r) => "    " + r.filter(Boolean).join(", ")).join("\n"))
    : b.rows.filter((r) => secret || !r.private).map((r) => `    ${r.k}: ${r.v}`).join("\n")}`).join("\n")}`).join("\n\n");
  try { await navigator.clipboard.writeText(words); toast(secret ? "Copied, private details included" : "Copied without private details"); } catch { toast("The browser blocked copying"); }
};
$("#reread").onclick = async () => { toast("Reading this Mac again"); try { await api("refresh", {}); await readMac(); toast("Up to date"); } catch (e) { toast(e.message); } };

// ---------- live ----------
const TRACES = [["cpu", "Processor", "%", 100, 0], ["gpu", "Graphics", "%", 100, 0], ["ram", "Memory", "%", 100, 0], ["watts", "Power use, roughly", "W", 0, 0], ["disk_read", "Drive reading", "MB/s", 0, 1],
  ["disk_write", "Drive writing", "MB/s", 0, 1], ["net_down", "Download", "Mbps", 0, 1], ["net_up", "Upload", "Mbps", 0, 1]];
$("#traces").innerHTML = TRACES.map(([k, t]) => `<figure id="t-${k}"><h3>${t}<b></b></h3><div class="plot"></div></figure>`).join("");
function paint() {
  const { now, past, apps, run } = live;
  if (now.cpu == null) return;
  if (run.running) return lightChip($("#chipRun"), now);
  if (page() === "live") {
    for (const [k, title, unit, top, digits] of TRACES) {
      const box = $("#t-" + k), pts = past[k].map((v, i) => [i - past[k].length + 1, v]);
      box.hidden = pts.every((p) => p[1] == null);
      if (box.hidden) continue;
      $("b", box).textContent = now[k] == null ? "" : `${num(now[k], digits)} ${unit}`;
      lines($(".plot", box), [{ points: pts }], { unit, digits, top, height: 130, xName: (x) => (x ? `${-x} s ago` : "Now"), label: `${title}, last three minutes` });
    }
    $("#apps").innerHTML = `<thead><tr><th>App</th><th>Processor</th><th>Memory</th></tr></thead><tbody>${apps.map((a) => `<tr><td>${esc(a.name)}${a.count > 1 ? ` <small>${a.count} processes</small>` : ""}</td><td>${num(a.cpu, 1)}%</td><td>${a.mb >= 1024 ? num(a.mb / 1024, 1) + " GB" : num(a.mb) + " MB"}</td></tr>`).join("")}</tbody>`;
  }
  if (!["", "overview"].includes(page())) return;
  lightChip($("#chipHome"), now);
  $("#strip").innerHTML = [["Processor", Math.round(now.cpu) + "%", `${now.cores.length} cores together`], now.gpu != null && ["Graphics", now.gpu + "%", "Busy right now"],
    ["Memory", `${num(now.ram_used, 1)} GB`, `of ${now.ram_total} GB in use`], now.watts != null && ["Power use", `${num(now.watts)} W`, "Rough, updates slowly"],
    now.heat_name && ["Heat", now.heat_name, now.heat < 2 ? "No slowdown" : "macOS is slowing it down"],
    now.battery != null && ["Battery", now.battery + "%", now.plugged ? (now.charging_watts > 0.5 ? `Charging at ${num(now.charging_watts)} W` : "Plugged in") : "On battery"]]
    .filter(Boolean).map(([k, v, s]) => `<div><span>${k}</span><b>${esc(v)}</b><small>${esc(s)}</small></div>`).join("");
}

// ---------- choosing a test ----------
const DIALS = [["cpu_seconds", "Seconds per processor test", "s", ["cpu", "scaling"]], ["ram_seconds", "Memory test", "s", ["ram", "latency"]], ["integrity_percent", "Free memory to check", "%", ["integrity"]],
  ["integrity_seconds", "Memory error check", "s", ["integrity"]], ["disk_mb", "Drive test file", "MB", ["disk"]], ["disk_seconds", "Small file test", "s", ["disk"]], ["gpu_seconds", "Graphics test", "s", ["gpu"]],
  ["stress_seconds", "Heat stress", "s", ["stress"]], ["threads", "Cores to use", "", ["cpu", "stress"]]];
const chosen = () => $$("#picks input:checked").map((i) => i.value);
function dials() {
  if (!tests) return;
  const saved = load("ps2-custom", { tests: ["cpu", "ram", "disk"] });
  $("#picks").innerHTML = Object.entries(tests.tests).map(([k, [name, about]]) => `<label><input type="checkbox" value="${k}" ${saved.tests.includes(k) ? "checked" : ""}><b>${esc(name)}</b><small>${esc(about)}</small></label>`).join("");
  $("#dials").innerHTML = DIALS.map(([k, name, unit, uses]) => { const [lo, hi] = tests.limits[k];
    return `<label data-uses="${uses}">${name}<output></output><input type="range" id="${k}" data-unit="${unit}" min="${lo}" max="${hi}" step="${k === "disk_mb" ? 256 : k === "stress_seconds" ? 30 : 1}" value="${saved[k] ?? tests.base[k]}"></label>`; }).join("")
    + (mac?.facts?.volumes.length > 1 ? `<label data-uses="disk">Drive<br><select id="drive">${mac.facts.volumes.map((v) => `<option value="${esc(v.mount)}">${esc(v.name)}</option>`).join("")}</select></label>` : "");
  guess();
}
const custom = () => ({ tests: chosen(), drive: $("#drive")?.value || "/", ...Object.fromEntries(DIALS.map(([k]) => [k, +$("#" + k).value])) });
function guess() {
  const c = custom(), cost = { cpu: c.cpu_seconds * 14 + 8, scaling: Math.max(2, c.cpu_seconds / 2) * 8, ram: c.ram_seconds, latency: c.ram_seconds, integrity: c.integrity_seconds, disk: c.disk_seconds * 2 + c.disk_mb / 1000,
    gpu: c.gpu_seconds + 4, stress: c.stress_seconds, internet: 18 }, total = c.tests.reduce((a, t) => a + cost[t], 0);
  $$("#dials label").forEach((l) => { l.hidden = !l.dataset.uses.split(",").some((u) => c.tests.includes(u)); const i = $("input", l); if (i) $("output", l).textContent = i.id === "threads" && i.value === "0" ? "All" : `${num(i.value)} ${i.dataset.unit}`; });
  $("#estimate").textContent = !total ? "Pick at least one test." : total < 90 ? `About ${Math.round(total)} seconds.` : `About ${Math.round(total / 60)} minutes.`;
}
$("#custom").oninput = guess;
$("#custom").onsubmit = (e) => { e.preventDefault(); const c = custom(); if (!c.tests.length) return toast("Pick at least one test"); keep("ps2-custom", c); start("custom", c.tests, c); };
async function start(plan, list, options) {
  const heads = [live?.now.plugged === false && "You are on battery. Plug in for its true speed.", list.includes("gpu") && "Keep this tab in front. A hidden tab ruins the graphics score.",
    list.includes("stress") && "It will get hot and loud. The test stops by itself if macOS reports critical heat.", list.includes("internet") && "The internet test can use several hundred MB of data."].filter(Boolean);
  if (heads.length && !(await ask("Before it starts", heads, "Start test"))) return;
  try { await api("start", { plan, custom: options }); watching = true; poll(true); } catch (e) { toast(e.message); }
}
$("#plans").onclick = (e) => { const b = e.target.closest("[data-plan]"); if (b) start(b.dataset.plan, tests.plans[b.dataset.plan].tests); };
$("#stop").onclick = (e) => { e.target.disabled = true; api("stop", {}).catch((x) => toast(x.message)); };

function paintRun(run) {
  const box = $("#running"), was = !box.hidden;
  box.hidden = !run.running;
  document.body.style.overflow = run.running ? "hidden" : "";
  if (!run.running) return;
  if (!was) { $("#stop").disabled = false; $("#stop").focus(); }
  const pct = Math.round(run.progress * 100), spent = Math.round(Date.now() / 1000 - run.started);
  $("#runPct").textContent = pct;
  $("#runBar").style.width = pct + "%";
  if ($("#runWhat").textContent !== run.message) $("#runWhat").textContent = run.message;
  const now = live.now;
  $("#runMeta").textContent = [`${run.plan} test, ${Math.floor(spent / 60)}:${String(spent % 60).padStart(2, "0")}`, now.heat_name && `heat ${now.heat_name.toLowerCase()}`].filter(Boolean).join(", ");
  $("#runSteps").innerHTML = run.steps.map((s) => `<li class="${s.status}">${esc(s.title)}</li>`).join("");
  $("#runLog").innerHTML = run.readings.slice(-9).reverse().map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("");
}

// ---------- results ----------
async function refreshHistory() {
  history_ = await api("history");
  const last = history_.find((r) => r.overall);
  $("#lastLink").hidden = !last;
  if (last) $("#lastLink").href = "#results/" + last.id;
  if (!last) $("#homeScore").innerHTML = '<section class="wrap"><h2>No score yet</h2><p class="empty">A Quick test takes one to two minutes and scores the processor, memory, drive and graphics.</p></section>';
  else {
    const r = await api("report?run=" + last.id);
    $("#homeScore").innerHTML = `<section class="wrap"><div class="head"><h2>Last score: ${num(r.overall)}, grade ${esc(r.grade[0])}</h2><p>${esc(r.when)}. The thin line is 1x, PowerScope's reference mid-range laptop.</p></div>${bars(r.parts)}</section>`;
  }
}
async function openResult(id, celebrate) {
  try {
    if (!history_.length) await refreshHistory();
    const run = history_.find((r) => r.id === id) || history_[0];
    if (!run) { shown = ""; $("#pastBox").hidden = true; $("#report").innerHTML = '<div class="band"><h1>No results yet</h1><p class="lead">Run a test and the full report appears here.</p><div class="acts"><a class="btn dark" href="#test">Choose a test</a></div></div>'; return; }
    $("#pastBox").hidden = false;
    if (against === run.id) against = "";
    const [r, other] = await Promise.all([api("report?run=" + run.id), against ? api("report?run=" + against) : null]);
    const changed = shown !== run.id;
    shown = run.id;
    const others = history_.filter((h) => h.id !== run.id && Object.keys(h.scores).length);
    $("#report").innerHTML = `<div class="band">${verdict(r)}<div class="tools"><a class="btn dark" href="/api/share?run=${r.id}" download>Download page to share</a><a class="btn line" href="/api/pdf?run=${r.id}" download>PDF</a>
      ${others.length ? `<label>Compare with <select id="versus"><option value="">Nothing</option>${others.map((h) => `<option value="${h.id}" ${h.id === against ? "selected" : ""}>${esc(h.when)}, ${esc(h.plan)}${h.overall ? `, ${num(h.overall)}` : ""}</option>`).join("")}</select></label>` : ""}</div></div>${reportHtml(r, other)}`;
    plotReport(r, $("#report"));
    if (changed || celebrate) countUp($("#report"));
    if ($("#versus")) $("#versus").onchange = (e) => { against = e.target.value; openResult(run.id); };
    const scored = history_.filter((h) => h.overall).reverse();
    $("#trend").hidden = scored.length < 3;
    if (scored.length > 2) lines($("#trend"), [{ points: scored.map((h, i) => [i, h.overall]) }], { unit: "points", xName: (i) => scored[i].when, label: "Overall score over time" });
    $("#past").innerHTML = history_.map((h) => `<div class="past" ${h.id === run.id ? 'aria-current="true"' : ""}><b>${h.overall ? num(h.overall) : "–"}</b><div>${esc(h.plan)} test${h.grade ? `, grade ${esc(h.grade[0])}` : ""}${h.stopped ? ", stopped early" : ""}<p>${esc(h.when)}</p></div>
      <div class="acts">${h.id === run.id ? "" : `<a class="btn" href="#results/${h.id}">Open</a>`}<button class="btn" data-delete="${h.id}">Delete</button></div></div>`).join("");
  } catch (e) { toast(e.message); }
}
$("#past").onclick = async (e) => {
  const id = e.target.dataset.delete;
  if (!id || !(await ask("Delete this result?", ["It cannot be brought back."], "Delete"))) return;
  try { await api("delete", { id }); if (against === id) against = ""; await refreshHistory(); if (id === shown) location.hash = "#results"; openResult(id === shown ? "" : shown); } catch (x) { toast(x.message); }
};

// ---------- once a second ----------
async function poll(once) {
  try {
    live = await api("live");
    errorShown = false;
    const run = live.run;
    paintRun(run);
    paint();
    if (run.gpu && run.gpu.id !== gpuDone) {
      gpuDone = run.gpu.id;
      runGraphics(run.gpu.seconds, () => !live.run.running).then((out) => api("gpu", { ...out, id: gpuDone })).catch(() => {});
    }
    if (run.running) watching = true;
    else if (watching) {
      watching = false;
      await refreshHistory();
      if (run.saved) { shown = ""; if (location.hash === "#results/" + run.saved) openResult(run.saved, true); else location.hash = "#results/" + run.saved; }
      else toast(run.message);
    }
  } catch (e) {
    if (!errorShown) toast("PowerScope is not answering. Open it again from the Desktop.");
    errorShown = true;
  }
  if (!once) setTimeout(poll, live?.run.running ? 500 : 1000);
}

(async () => {
  show();
  poll();
  readMac().catch((e) => toast(e.message));
  refreshHistory().catch((e) => toast(e.message));
  tests = await api("tests");
  $("#plans").innerHTML = Object.entries(tests.plans).map(([k, p], i) => `<button class="plan ${i ? "" : "lead1"}" data-plan="${k}"><b>${esc(p.name)}</b><strong>${esc(p.minutes)}</strong><span>${esc(p.about)}</span><i style="--heat:${[12, 35, 65, 100][i]}%"></i></button>`).join("");
  dials();
})();
