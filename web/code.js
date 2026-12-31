// Code race: every program is a lane, and the one you pick opens in the editor.
{
  const FIB = "Fibonacci, recursive";
  const STARTERS = {
    python: `def fib(n):\n    return n if n < 2 else fib(n - 1) + fib(n - 2)\n\nprint(fib(30))\n`,
    javascript: `const fib = (n) => (n < 2 ? n : fib(n - 1) + fib(n - 2));\nconsole.log(fib(30));\n`,
    c: `#include <stdio.h>\nint fib(int n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); }\nint main(void) { printf("%d\\n", fib(30)); }\n`,
    cpp: `#include <iostream>\nint fib(int n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); }\nint main() { std::cout << fib(30) << "\\n"; }\n`,
    java: `public class Main {\n    static int fib(int n) { return n < 2 ? n : fib(n - 1) + fib(n - 2); }\n    public static void main(String[] a) { System.out.println(fib(30)); }\n}\n`,
  };
  const EXTRA = [
    { name: "Primes below 2 million", lang: "python", code: `n = 2_000_000\nsieve = bytearray([1]) * n\nsieve[:2] = b"\\0\\0"\nfor i in range(2, int(n ** 0.5) + 1):\n    if sieve[i]:\n        sieve[i * i::i] = bytes(len(range(i * i, n, i)))\nprint(sum(sieve), "primes")\n` },
    { name: "Sort a million numbers", lang: "python", code: `import random\nrandom.seed(1)\nnumbers = [random.random() for _ in range(1_000_000)]\nnumbers.sort()\nprint("smallest", numbers[0])\n` },
  ];
  let langs = {}, heavy = [], list = [], at = 0, busy = false, halt = false;
  const time = (ms) => (ms < 1000 ? `${num(ms, ms < 10 ? 1 : 0)} ms` : `${num(ms / 1000, 2)} s`);
  const save = () => keep("ps2-programs", list.map(({ name, lang, code }) => ({ name, lang, code })));
  const samples = () => [...Object.keys(langs).map((lang) => ({ name: FIB, lang, code: STARTERS[lang] })), ...EXTRA.map((p) => ({ ...p }))];

  function lanes() {
    const slow = Math.max(1, ...list.map((p) => p.out?.best || 0)), fast = Math.min(...list.map((p) => p.out?.best || Infinity));
    $("#lanes").innerHTML = list.map((p, i) => `<button class="lane ${p.busy ? "busy" : ""}" data-i="${i}" aria-pressed="${i === at}"><span><b>${esc(p.name || "Untitled")}</b> <small>${esc(langs[p.lang])}${p.out?.best === fast ? ", fastest" : ""}</small></span>
      <b>${p.busy ? "Running" : p.out ? (p.out.ok ? time(p.out.best) : "Failed") : ""}</b><span class="bar"><i style="width:${((p.out?.best || 0) / slow) * 100}%"></i></span></button>`).join("") || '<p class="empty">No programs. Add one, or reset the list.</p>';
    $$("#raceAll,#addOne,#addHeavy,#resetCode").forEach((b) => (b.disabled = busy));
    $("#raceStop").hidden = !busy;
  }
  function output() {
    const p = list[at], o = p?.out, box = $("#editor pre");
    if (!box) return;
    box.hidden = !o;
    if (o) box.textContent = [o.why, o.printed.trimEnd() || "(it printed nothing)", o.ok && `\nBest ${time(o.best)} of ${o.times.length}: ${o.times.map(time).join(", ")}\nKept ${num(o.cores, 1)} cores busy, used up to ${num(o.peak_mb)} MB${o.build_ms ? `\nCompiled in ${time(o.build_ms)}` : ""}`].filter(Boolean).join("\n");
  }
  function editor() {
    const p = list[at], box = $("#editor");
    if (!p) { box.innerHTML = ""; return; }
    box.innerHTML = `<div class="acts"><input id="pName" aria-label="Program name"><select id="pLang" aria-label="Language">${Object.entries(langs).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("")}</select>
      <button class="btn hot" id="pRun">Run</button><button class="btn" id="pDrop">Remove</button></div><textarea id="pCode" aria-label="Code" spellcheck="false"></textarea><pre aria-live="polite" hidden></pre>`;
    $("#pName").value = p.name; $("#pLang").value = p.lang; $("#pCode").value = p.code;
    $("#pName").oninput = (e) => { p.name = e.target.value; save(); lanes(); };
    $("#pCode").oninput = (e) => { p.code = e.target.value; p.out = null; save(); lanes(); output(); };
    $("#pCode").onkeydown = (e) => {
      if (e.key === "Enter" && e.metaKey) return race([p]);
      if (e.key !== "Tab" || e.shiftKey) return;
      e.preventDefault();
      e.target.setRangeText("    ", e.target.selectionStart, e.target.selectionEnd, "end");
      e.target.oninput(e);
    };
    $("#pLang").onchange = (e) => { if (!p.code.trim() || Object.values(STARTERS).includes(p.code)) p.code = STARTERS[e.target.value]; p.lang = e.target.value; p.out = null; save(); lanes(); editor(); };
    $("#pRun").onclick = () => race([p]);
    $("#pDrop").onclick = () => { if (busy) return; list.splice(at, 1); at = Math.max(0, at - 1); save(); lanes(); editor(); };
    output();
  }
  async function race(some) {
    if (busy) return;
    busy = true; halt = false;
    for (const p of some) {
      if (halt) break;
      p.busy = true; p.out = null; lanes(); output();
      try { p.out = await api("code", { lang: p.lang, code: p.code, repeat: +$("#repeat").value, limit: +$("#limit").value }); }
      catch (e) { toast(e.message); halt = true; }
      p.busy = false; lanes(); output();
    }
    busy = false; lanes();
  }
  $("#lanes").onclick = (e) => { const b = e.target.closest("[data-i]"); if (b) { at = +b.dataset.i; lanes(); editor(); } };
  $("#raceAll").onclick = () => race([...list]);
  $("#raceStop").onclick = () => { halt = true; api("code/stop", {}).catch(() => {}); };
  $("#addOne").onclick = () => { const lang = Object.keys(langs)[0]; list.push({ name: "My program", lang, code: STARTERS[lang] }); at = list.length - 1; save(); lanes(); editor(); $("#pName").select(); };
  $("#addHeavy").onclick = () => {
    if (!langs.cpp) return toast("C++ needs Apple's tools. In Terminal, run: xcode-select --install");
    const fresh = heavy.filter((h) => !list.some((p) => p.name === h.name));
    if (!fresh.length) return toast("They are already in the list");
    at = list.length; list.push(...fresh.map((h) => ({ ...h }))); save(); lanes(); editor();
    toast(`Added ${fresh.length} programs. Each takes a few seconds per run.`);
  };
  $("#resetCode").onclick = async () => { if (await ask("Reset the list?", ["Programs you wrote here will be removed."], "Reset")) { list = samples(); at = 0; save(); lanes(); editor(); } };
  api("code").then((d) => { langs = d.languages; heavy = d.heavy; const kept = load("ps2-programs", null); list = (Array.isArray(kept) ? kept : samples()).filter((p) => langs[p.lang]); lanes(); editor(); }).catch((e) => toast(e.message));
}
